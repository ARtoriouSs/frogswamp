import http.client
import os
import subprocess
import urllib.error
from datetime import datetime

import status

NOW = 1_800_000_000

FILES = {
    "/proc/uptime": "273900.50 1000.00\n",
    "/proc/loadavg": "0.52 0.40 0.31 1/300 4242\n",
    "/proc/meminfo": "MemTotal:       16000000 kB\nMemFree:  1000000 kB\nMemAvailable:    6000000 kB\n",
    "/sys/class/thermal/thermal_zone0/temp": "45000\n",
    "/sys/class/thermal/thermal_zone1/temp": "61500\n",
}

SHOW = {
    "restic-backups-local.service": f"ExecMainExitTimestamp=@{NOW - 3 * 3600}\nResult=success\n",
    "restic-backups-b2.service": f"ExecMainExitTimestamp=@{NOW - 3600}\nResult=exit-code\n",
}


def fake_read(path):
    try:
        return FILES[str(path)]
    except KeyError:
        raise FileNotFoundError(str(path)) from None


def fake_run(args, **kwargs):
    if "list-units" in args:
        out = "nutrition-sync.service loaded failed failed Nutrition\nfoo.timer loaded failed failed Foo\n"
    else:
        out = SHOW[next(arg for arg in args if arg.startswith("restic-"))]
    return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")


def fake_statvfs(path):
    return os.statvfs_result((4096, 4096, 1000, 250, 250, 0, 0, 0, 0, 255))


def fake_glob(pattern):
    return sorted(key for key in FILES if key.startswith("/sys/class/thermal/"))


class Response:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def http_ok(request, timeout=None):
    assert request.full_url.endswith("/manifest.json")
    return Response()


def http_down(request, timeout=None):
    raise urllib.error.URLError(ConnectionRefusedError())


def collect(http):
    return status.collect(
        run=fake_run, read=fake_read, http=http, clock=lambda: NOW, statvfs=fake_statvfs, glob=fake_glob
    )


def test_collect_reads_fakes():
    info = collect(http_ok)
    assert info["ha"] is True
    assert info["uptime"] == 273900.5
    assert info["load"] == [0.52, 0.40, 0.31]
    assert info["cpu_temp"] == 61.5
    assert info["memory"] == {"total": 16000000 * 1024, "available": 6000000 * 1024}
    assert info["disks"]["/"] == {"free": 250 * 4096, "total": 1000 * 4096}
    assert set(info["disks"]) == {"/", "/srv/media"}
    assert info["backups"]["local"] == {"result": "success", "at": NOW - 3 * 3600}
    assert info["backups"]["b2"] == {"result": "exit-code", "at": NOW - 3600}
    assert info["failed"] == ["nutrition-sync.service", "foo.timer"]
    assert info["now"] == NOW
    assert collect(http_down)["ha"] is False


def test_collect_survives_missing_sources():
    def broken_run(args, **kwargs):
        raise FileNotFoundError("systemctl")

    def broken_statvfs(path):
        raise OSError("gone")

    info = status.collect(
        run=broken_run,
        read=lambda path: (_ for _ in ()).throw(OSError("no proc")),
        http=http_down,
        clock=lambda: NOW,
        statvfs=broken_statvfs,
        glob=lambda pattern: [],
    )
    assert info["uptime"] is None and info["cpu_temp"] is None and info["failed"] is None
    assert info["backups"]["local"] is None
    assert status.render(info)


def test_render_with_ha_down():
    info = collect(http_down)
    text = status.render(info)
    lines = text.split("\n")
    assert lines[0] == "Home Assistant: not responding"
    assert "Uptime: 3 d 4 h 5 min" in lines
    assert "Load: 0.52 0.40 0.31" in lines
    assert "CPU temperature: 62 °C" in lines
    assert "Disk /: 1.0 of 3.9 MB free" in lines
    assert "Backup local: 3 h ago" in lines
    assert "Backup b2: failed 1 h ago" in lines
    assert "Failed units: nutrition-sync.service, foo.timer" in lines


def test_render_with_ha_up_and_no_failures():
    info = collect(http_ok)
    info["failed"] = []
    text = status.render(info)
    assert text.startswith("Home Assistant: up")
    assert "Failed units: none" in text


def collect_with_down_since(content, http=http_down):
    files = dict(FILES)
    if content is not None:
        files["/run/test/ha.down_since"] = content

    def read(path):
        try:
            return files[str(path)]
        except KeyError:
            raise FileNotFoundError(str(path)) from None

    return status.collect(
        run=fake_run,
        read=read,
        http=http,
        clock=lambda: NOW,
        statvfs=fake_statvfs,
        glob=fake_glob,
        ha_down_since="/run/test/ha.down_since",
    )


def test_ha_down_shows_since_when():
    since = NOW - 1800
    text = status.render(collect_with_down_since(f"{since}\n"))
    assert text.split("\n")[0] == f"Home Assistant: not responding since {datetime.fromtimestamp(since):%H:%M}"


def test_ha_down_without_readable_stamp():
    for content in (None, "garbage", "", "inf"):
        text = status.render(collect_with_down_since(content))
        assert text.split("\n")[0] == "Home Assistant: not responding"


def test_ha_up_ignores_stale_down_stamp():
    info = collect_with_down_since(str(NOW - 1800), http=http_ok)
    assert info["ha_down_since"] is None
    assert status.render(info).startswith("Home Assistant: up\n")


def test_ha_http_exception_is_down():
    def broken(request, timeout=None):
        raise http.client.RemoteDisconnected("gone")

    assert collect(broken)["ha"] is False


def test_safe_catches_type_error():
    assert status._safe(lambda: None + 1) is None
