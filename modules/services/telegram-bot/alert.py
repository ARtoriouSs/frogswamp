"""System alerts straight to Telegram, so they work when HA and the bot are down

Run by systemd: telegram-alert@<unit> on failure, telegram-alert-ok@<unit> on
success and a timer for the HA watchdog. It always exits 0, a failing alert
hook must not mark units as failed.
"""

import argparse
import http.client
import json
import logging
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from tg import Telegram

log = logging.getLogger("telegram-alert")

REPEAT_SECONDS = 6 * 3600
DOWN_SECONDS = 600
QUIET_AFTER_BOOT = 600
JOURNAL_CHARS = 3000
UNIT_NAME = re.compile(r"[A-Za-z0-9@._:][A-Za-z0-9@._:\-]*")
RESTARTING = {"activating", "deactivating", "reloading"}


def read_id(path):
    try:
        return int(Path(path).read_text().strip())
    except (OSError, TypeError, ValueError):
        log.warning("owner ID file missing or not a number, nothing is sent")
        return None


def should_alert(stamp, now):
    try:
        return now - float(stamp.read_text()) >= REPEAT_SECONDS
    except (OSError, ValueError):
        return True


def _send(tg, owner, text):
    try:
        tg.send(owner, text)
    except Exception as error:
        log.error("alert not sent: %s", type(error).__name__)
        return False
    return True


def _touch(path, now):
    path.write_text(str(int(now)))


def _remove(path):
    path.unlink(missing_ok=True)


def cmd_failed(tg, owner, state_dir, unit, now, journal):
    # .alerted keeps the time of the last alert for the repeat guard, .open means a recovered
    # message is owed. A flapping unit fails and recovers many times, but alerts once per 6 h
    alerted = state_dir / f"{unit}.alerted"
    owed = state_dir / f"{unit}.open"
    if not should_alert(alerted, now):
        return
    text = f"⚠️ {unit} упал\n\n{journal.strip()[-JOURNAL_CHARS:]}".rstrip()
    # .open comes before the send, so an ok run that starts during the send still says recovered
    _touch(owed, now)
    if _send(tg, owner, text):
        _touch(alerted, now)
    else:
        _remove(owed)


def cmd_ok(tg, owner, state_dir, unit):
    owed = state_dir / f"{unit}.open"
    if owed.exists() and _send(tg, owner, f"✅ {unit} снова работает"):
        _remove(owed)


def watchdog_step(state_dir, ha_up, now, uptime, unit_state):
    """Decide the text to send, or None

    Keeps ha.down_since itself but never writes ha.alerted, the caller does
    that after a successful send so a failed send is retried
    """
    down_since = state_dir / "ha.down_since"
    alerted = state_dir / "ha.alerted"
    if uptime < QUIET_AFTER_BOOT or unit_state in RESTARTING:
        _remove(down_since)
        return None
    if ha_up:
        if alerted.exists():
            return "🟢 Home Assistant снова работает"
        _remove(down_since)
        return None
    if not down_since.exists():
        _touch(down_since, now)
        return None
    if alerted.exists():
        return None
    try:
        since = float(down_since.read_text())
    except ValueError:
        _touch(down_since, now)
        return None
    if now - since >= DOWN_SECONDS:
        return f"🔴 Home Assistant не отвечает с {datetime.fromtimestamp(since):%H:%M}"
    return None


def cmd_watchdog(tg, owner, state_dir, ha_up, now, uptime, unit_state):
    text = watchdog_step(state_dir, ha_up, now, uptime, unit_state)
    if text is None or not _send(tg, owner, text):
        return
    if ha_up:
        _remove(state_dir / "ha.alerted")
        _remove(state_dir / "ha.down_since")
    else:
        _touch(state_dir / "ha.alerted", now)


def ha_is_up(ha_url, opener=urllib.request.urlopen):
    try:
        with opener(urllib.request.Request(f"{ha_url}/api/"), timeout=5) as response:
            return response.status in (200, 401)
    except urllib.error.HTTPError as error:
        return error.code == 401
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        return False


def valid_unit(unit):
    return bool(unit) and UNIT_NAME.fullmatch(unit) is not None and ".." not in unit


def journal_tail(unit):
    try:
        result = subprocess.run(
            ["journalctl", "-u", unit, "-n", "15", "-o", "cat", "--no-pager"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout


def unit_state():
    try:
        result = subprocess.run(
            ["systemctl", "is-active", "podman-home-assistant"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip()


def uptime_seconds():
    try:
        return float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return float("inf")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("command", choices=["failed", "ok", "watchdog"])
    parser.add_argument("unit", nargs="?")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 0
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    try:
        config = json.loads(Path(args.config).read_text())
        owner = read_id(config["owner_id_file"])
        if owner is None:
            return 0
        state_dir = Path(config["state_dir"])
        state_dir.mkdir(parents=True, exist_ok=True)
        token = Path(config["token_file"]).read_text().strip()
        kwargs = {"base": config["api_base"]} if config.get("api_base") else {}
        tg = Telegram(token, **kwargs)
        now = time.time()
        if args.command == "watchdog":
            ha_url = config.get("ha_url", "http://127.0.0.1:8123")
            cmd_watchdog(tg, owner, state_dir, ha_is_up(ha_url), now, uptime_seconds(), unit_state())
        elif not valid_unit(args.unit):
            log.warning("%s needs a valid unit name", args.command)
        elif args.command == "failed":
            cmd_failed(tg, owner, state_dir, args.unit, now, journal_tail(args.unit))
        else:
            cmd_ok(tg, owner, state_dir, args.unit)
    except Exception as error:
        log.error("alert run failed: %s", type(error).__name__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
