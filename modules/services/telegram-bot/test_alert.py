import http.client
import json
import subprocess
import urllib.error
from datetime import datetime

import pytest

import alert
from tg import TelegramError

HOUR = 3600


class FakeTelegram:
    def __init__(self, fail=False):
        self.fail = fail
        self.sent = []

    def send(self, chat_id, text):
        if self.fail:
            raise TelegramError("sendMessage", 500, "boom")
        self.sent.append((chat_id, text))


def test_failed_alerts_once_per_6h(tmp_path):
    tg = FakeTelegram()
    args = (tg, 7, tmp_path, "media-janitor.service")
    alert.cmd_failed(*args, now=1000.0, journal="line one")
    assert tg.sent == [(7, "⚠️ media-janitor.service упал\n\nline one")]
    assert (tmp_path / "media-janitor.service.alerted").exists()
    alert.cmd_failed(*args, now=1000.0 + 5 * HOUR, journal="x")
    assert len(tg.sent) == 1
    alert.cmd_failed(*args, now=1000.0 + 6 * HOUR + 1, journal="x")
    assert len(tg.sent) == 2


def test_failed_cuts_long_journal(tmp_path):
    tg = FakeTelegram()
    alert.cmd_failed(tg, 7, tmp_path, "u.service", now=1.0, journal="x" * 10000)
    assert len(tg.sent[0][1]) <= 4096


def test_should_alert_without_stamp(tmp_path):
    assert alert.should_alert(tmp_path / "none.alerted", 1e9)


def test_ok_after_alert_sends_recovered(tmp_path):
    tg = FakeTelegram()
    (tmp_path / "a.service.open").write_text("1")
    (tmp_path / "a.service.alerted").write_text("1")
    alert.cmd_ok(tg, 7, tmp_path, "a.service")
    assert tg.sent == [(7, "✅ a.service снова работает")]
    assert not (tmp_path / "a.service.open").exists()
    # the repeat guard stays, so a quick new crash does not alert again
    assert (tmp_path / "a.service.alerted").exists()


def test_ok_without_alert_is_silent(tmp_path):
    tg = FakeTelegram()
    alert.cmd_ok(tg, 7, tmp_path, "a.service")
    assert tg.sent == []


def test_send_failure_keeps_no_stamp(tmp_path):
    tg = FakeTelegram(fail=True)
    alert.cmd_failed(tg, 7, tmp_path, "a.service", now=1.0, journal="j")
    assert not (tmp_path / "a.service.alerted").exists()
    assert not (tmp_path / "a.service.open").exists()
    tg.fail = False
    alert.cmd_failed(tg, 7, tmp_path, "a.service", now=2.0, journal="j")
    assert len(tg.sent) == 1


def test_ok_during_failed_send_says_recovered(tmp_path):
    owed = tmp_path / "a.service.open"
    ok_tg = FakeTelegram()

    class RacingTelegram(FakeTelegram):
        def send(self, chat_id, text):
            # the unit is restarted and healthy before this send returns
            alert.cmd_ok(ok_tg, 7, tmp_path, "a.service")
            super().send(chat_id, text)

    tg = RacingTelegram()
    alert.cmd_failed(tg, 7, tmp_path, "a.service", now=1.0, journal="j")
    assert len(tg.sent) == 1
    assert ok_tg.sent == [(7, "✅ a.service снова работает")]
    # the ok run paid the recovered message, so the late send must not owe it again
    assert not owed.exists()
    assert (tmp_path / "a.service.alerted").exists()


def test_failed_send_drops_the_pending_stamp(tmp_path):
    tg = FakeTelegram(fail=True)
    alert.cmd_failed(tg, 7, tmp_path, "a.service", now=1.0, journal="j")
    tg.fail = False
    # nothing reached the owner, so a later good run stays silent
    alert.cmd_ok(tg, 7, tmp_path, "a.service")
    assert tg.sent == []


def test_ok_send_failure_keeps_stamp(tmp_path):
    tg = FakeTelegram(fail=True)
    (tmp_path / "a.service.open").write_text("1")
    alert.cmd_ok(tg, 7, tmp_path, "a.service")
    assert (tmp_path / "a.service.open").exists()


def test_flapping_unit_alerts_once_per_6h(tmp_path):
    tg = FakeTelegram()
    args = (tg, 7, tmp_path, "voice-bridge.service")
    alert.cmd_failed(*args, now=1000.0, journal="crash")
    alert.cmd_ok(tg, 7, tmp_path, "voice-bridge.service")
    alert.cmd_failed(*args, now=1000.0 + HOUR, journal="crash")
    alert.cmd_ok(tg, 7, tmp_path, "voice-bridge.service")
    alert.cmd_failed(*args, now=1000.0 + 2 * HOUR, journal="crash")
    assert [text.split("\n")[0] for _, text in tg.sent] == [
        "⚠️ voice-bridge.service упал",
        "✅ voice-bridge.service снова работает",
    ]
    alert.cmd_failed(*args, now=1000.0 + 6 * HOUR + 1, journal="crash")
    alert.cmd_ok(tg, 7, tmp_path, "voice-bridge.service")
    assert len(tg.sent) == 4
    assert tg.sent[2][1].startswith("⚠️ voice-bridge.service упал")
    assert tg.sent[3][1] == "✅ voice-bridge.service снова работает"


def test_any_send_error_drops_the_owed_stamp(tmp_path):
    class BrokenTelegram(FakeTelegram):
        def send(self, chat_id, text):
            raise ConnectionResetError("reset")

    alert.cmd_failed(BrokenTelegram(), 7, tmp_path, "a.service", now=1.0, journal="j")
    assert not (tmp_path / "a.service.open").exists()
    assert not (tmp_path / "a.service.alerted").exists()

def step(tmp_path, up, now, uptime=5000.0, unit_state="active"):
    return alert.watchdog_step(tmp_path, up, now, uptime, unit_state)


def test_watchdog_waits_10_min(tmp_path):
    assert step(tmp_path, False, 1000.0) is None
    assert step(tmp_path, False, 1599.0) is None
    text = step(tmp_path, False, 1600.0)
    assert text == f"🔴 Home Assistant не отвечает с {datetime.fromtimestamp(1000.0):%H:%M}"


def test_watchdog_alerts_once(tmp_path):
    tg = FakeTelegram()
    for now in (1000.0, 1600.0, 1660.0, 1720.0):
        alert.cmd_watchdog(tg, 7, tmp_path, False, now, 5000.0, "active")
    assert len(tg.sent) == 1


def test_watchdog_failed_send_retries(tmp_path):
    tg = FakeTelegram(fail=True)
    alert.cmd_watchdog(tg, 7, tmp_path, False, 1000.0, 5000.0, "active")
    alert.cmd_watchdog(tg, 7, tmp_path, False, 1600.0, 5000.0, "active")
    assert not (tmp_path / "ha.alerted").exists()
    tg.fail = False
    alert.cmd_watchdog(tg, 7, tmp_path, False, 1660.0, 5000.0, "active")
    assert len(tg.sent) == 1


def test_watchdog_quiet_after_boot(tmp_path):
    assert step(tmp_path, False, 1000.0) is None
    assert step(tmp_path, False, 2000.0, uptime=599.0) is None
    assert not (tmp_path / "ha.down_since").exists()


@pytest.mark.parametrize("state", ["activating", "deactivating", "reloading"])
def test_watchdog_quiet_while_restarting(tmp_path, state):
    assert step(tmp_path, False, 1000.0) is None
    assert step(tmp_path, False, 2000.0, unit_state=state) is None
    assert not (tmp_path / "ha.down_since").exists()
    assert step(tmp_path, False, 2100.0) is None
    assert step(tmp_path, False, 2600.0) is None


def test_watchdog_back_up_after_alert(tmp_path):
    tg = FakeTelegram()
    for now in (1000.0, 1600.0):
        alert.cmd_watchdog(tg, 7, tmp_path, False, now, 5000.0, "active")
    alert.cmd_watchdog(tg, 7, tmp_path, True, 1660.0, 5000.0, "active")
    assert tg.sent[-1] == (7, "🟢 Home Assistant снова работает")
    assert not (tmp_path / "ha.alerted").exists()
    assert not (tmp_path / "ha.down_since").exists()
    alert.cmd_watchdog(tg, 7, tmp_path, True, 1720.0, 5000.0, "active")
    assert len(tg.sent) == 2


def test_watchdog_short_outage_is_silent(tmp_path):
    assert step(tmp_path, False, 1000.0) is None
    assert step(tmp_path, True, 1100.0) is None
    assert not (tmp_path / "ha.down_since").exists()


def test_ha_up_statuses():
    class Resp:
        def __init__(self, status):
            self.status = status

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    urls = []

    def ok(req, timeout):
        urls.append(req.full_url)
        return Resp(200)

    assert alert.ha_is_up("http://x", opener=ok)
    assert urls == ["http://x/manifest.json"]

    def unauthorized(req, timeout):
        raise urllib.error.HTTPError("http://x", 401, "no", {}, None)

    def broken(req, timeout):
        raise OSError("down")

    def server_error(req, timeout):
        raise urllib.error.HTTPError("http://x", 502, "bad", {}, None)

    assert not alert.ha_is_up("http://x", opener=unauthorized)
    assert not alert.ha_is_up("http://x", opener=broken)
    assert not alert.ha_is_up("http://x", opener=server_error)


def test_main_without_owner_exits_zero(tmp_path):
    token = tmp_path / "token"
    token.write_text("t")
    config = tmp_path / "c.json"
    config.write_text(
        json.dumps(
            {"token_file": str(token), "owner_id_file": str(tmp_path / "none"), "state_dir": str(tmp_path / "s")}
        )
    )
    assert alert.main(["--config", str(config), "ok", "a.service"]) == 0


def make_config(tmp_path):
    token = tmp_path / "token"
    token.write_text("t")
    owner = tmp_path / "owner"
    owner.write_text("7")
    config = tmp_path / "c.json"
    config.write_text(
        json.dumps(
            {
                "token_file": str(token),
                "owner_id_file": str(owner),
                "state_dir": str(tmp_path / "s"),
                "api_base": "http://127.0.0.1:1",
            }
        )
    )
    return str(config)


def test_main_bad_invocation_exits_zero(tmp_path):
    config = make_config(tmp_path)
    assert alert.main(["--config", config, "bogus"]) == 0
    assert alert.main(["failed", "x.service"]) == 0
    assert alert.main(["--config", config, "failed", "--oops"]) == 0


@pytest.mark.parametrize("unit", ["-x", "a/b", "a..b", "a b", ""])
def test_main_invalid_unit_sends_nothing(tmp_path, unit):
    config = make_config(tmp_path)
    assert alert.main(["--config", config, "failed", unit]) == 0
    assert not list((tmp_path / "s").glob("*.alerted"))
    assert not list((tmp_path / "s").glob("*.open"))


def test_journal_tail_survives_invalid_utf8(monkeypatch):
    real_run = subprocess.run

    def fake_run(cmd, **kwargs):
        assert kwargs["errors"] == "replace"
        return real_run(["printf", "ok \\377 bytes"], **kwargs)

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert "bytes" in alert.journal_tail("a.service")


def test_corrupt_down_since_is_rewritten(tmp_path):
    (tmp_path / "ha.down_since").write_text("garbage")
    assert step(tmp_path, False, 1000.0) is None
    assert (tmp_path / "ha.down_since").read_text() == "1000"


def test_ha_is_up_http_exception_is_down():
    def broken(req, timeout):
        raise http.client.RemoteDisconnected("gone")

    assert not alert.ha_is_up("http://x", opener=broken)
