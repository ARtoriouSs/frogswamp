"""Server status for /status, read from the host so it works when HA is down"""

import glob as globbing
import os
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime
from http.client import HTTPException
from pathlib import Path

DISKS = ["/", "/srv/media"]
BACKUPS = {"local": "restic-backups-local.service", "b2": "restic-backups-b2.service"}
THERMAL = "/sys/class/thermal/thermal_zone*/temp"
# written by ha-watchdog while HA does not answer
HA_DOWN_SINCE = "/var/lib/telegram-alert/ha.down_since"


def _safe(function):
    try:
        return function()
    except (OSError, ValueError, TypeError, IndexError, KeyError, subprocess.SubprocessError):
        return None


def _ha_up(http, url):
    try:
        with http(urllib.request.Request(f"{url}/api/"), timeout=5) as response:
            return response.status == 200
    except urllib.error.HTTPError as error:
        # no token on purpose: 401 still proves HA answers
        return error.code == 401
    except (urllib.error.URLError, HTTPException, OSError, ValueError):
        return False


def _meminfo(text):
    values = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        if rest.strip():
            values[key] = int(rest.split()[0]) * 1024
    return {"total": values["MemTotal"], "available": values["MemAvailable"]}


def _cpu_temp(read, zones):
    temps = [int(read(Path(zone)).strip()) / 1000 for zone in zones]
    return max(temps) if temps else None


def _disk(statvfs, path):
    stats = statvfs(path)
    return {"free": stats.f_bavail * stats.f_frsize, "total": stats.f_blocks * stats.f_frsize}


def _systemctl(run, *args):
    result = run(["systemctl", *args], capture_output=True, text=True, timeout=10, check=False)
    return result.stdout


def _backup(run, unit):
    fields = dict(
        line.split("=", 1)
        for line in _systemctl(run, "show", "--timestamp=unix", "-p", "ExecMainExitTimestamp,Result", unit).splitlines()
        if "=" in line
    )
    stamp = fields.get("ExecMainExitTimestamp", "").lstrip("@")
    return {"result": fields.get("Result"), "at": int(stamp) if stamp else None}


def _failed(run):
    output = _systemctl(run, "list-units", "--failed", "--plain", "--no-legend")
    return [line.split()[0] for line in output.splitlines() if line.strip()]


def collect(
    run=subprocess.run,
    read=Path.read_text,
    http=urllib.request.urlopen,
    clock=time.time,
    statvfs=os.statvfs,
    glob=globbing.glob,
    ha_url="http://127.0.0.1:8123",
    ha_down_since=HA_DOWN_SINCE,
):
    ha = _ha_up(http, ha_url)
    return {
        "now": clock(),
        "ha": ha,
        "ha_down_since": None if ha else _safe(lambda: float(read(Path(ha_down_since)))),
        "uptime": _safe(lambda: float(read(Path("/proc/uptime")).split()[0])),
        "load": _safe(lambda: [float(value) for value in read(Path("/proc/loadavg")).split()[:3]]),
        "cpu_temp": _safe(lambda: _cpu_temp(read, glob(THERMAL))),
        "memory": _safe(lambda: _meminfo(read(Path("/proc/meminfo")))),
        "disks": {path: _safe(lambda path=path: _disk(statvfs, path)) for path in DISKS},
        "backups": {name: _safe(lambda unit=unit: _backup(run, unit)) for name, unit in BACKUPS.items()},
        "failed": _safe(lambda: _failed(run)),
    }


def _duration(seconds):
    seconds = int(seconds)
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days:
        return f"{days} d {hours} h {minutes} min"
    if hours:
        return f"{hours} h {minutes} min" if minutes else f"{hours} h"
    return f"{minutes} min"


def _size_pair(used, total):
    unit, divisor = ("GB", 1024**3) if total >= 1024**3 else ("MB", 1024**2)
    return f"{used / divisor:.1f} of {total / divisor:.1f} {unit}"


def _backup_line(name, backup, now):
    if not backup or not backup.get("at"):
        return f"Backup {name}: no data"
    ago = f"{_duration(max(0, now - backup['at']))} ago"
    if backup.get("result") != "success":
        return f"Backup {name}: failed {ago}"
    return f"Backup {name}: {ago}"


def _ha_line(info):
    if info.get("ha"):
        return "Home Assistant: up"
    since = info.get("ha_down_since")
    if since is None:
        return "Home Assistant: not responding"
    try:
        return f"Home Assistant: not responding since {datetime.fromtimestamp(since):%H:%M}"
    except (OverflowError, OSError, ValueError):
        return "Home Assistant: not responding"


def render(info):
    unknown = "no data"
    lines = [_ha_line(info)]
    uptime = info.get("uptime")
    lines.append(f"Uptime: {_duration(uptime) if uptime is not None else unknown}")
    load = info.get("load")
    lines.append(f"Load: {' '.join(f'{value:.2f}' for value in load) if load else unknown}")
    temp = info.get("cpu_temp")
    lines.append(f"CPU temperature: {f'{temp:.0f} °C' if temp is not None else unknown}")
    memory = info.get("memory")
    if memory:
        lines.append(f"Memory: {_size_pair(memory['total'] - memory['available'], memory['total'])} used")
    else:
        lines.append(f"Memory: {unknown}")
    for path, disk in (info.get("disks") or {}).items():
        lines.append(f"Disk {path}: {_size_pair(disk['free'], disk['total'])} free" if disk else f"Disk {path}: {unknown}")
    now = info.get("now") or time.time()
    for name, backup in (info.get("backups") or {}).items():
        lines.append(_backup_line(name, backup, now))
    failed = info.get("failed")
    if failed is None:
        lines.append(f"Failed units: {unknown}")
    else:
        lines.append(f"Failed units: {', '.join(failed) if failed else 'none'}")
    return "\n".join(lines)
