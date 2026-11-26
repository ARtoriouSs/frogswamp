import json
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
    (tmp_path / "a.service.alerted").write_text("1")
    alert.cmd_ok(tg, 7, tmp_path, "a.service")
    assert tg.sent == [(7, "✅ a.service снова работает")]
    assert not (tmp_path / "a.service.alerted").exists()


def test_ok_without_alert_is_silent(tmp_path):
    tg = FakeTelegram()
    alert.cmd_ok(tg, 7, tmp_path, "a.service")
    assert tg.sent == []


def test_send_failure_keeps_no_stamp(tmp_path):
    tg = FakeTelegram(fail=True)
    alert.cmd_failed(tg, 7, tmp_path, "a.service", now=1.0, journal="j")
    assert not (tmp_path / "a.service.alerted").exists()
    tg.fail = False
    alert.cmd_failed(tg, 7, tmp_path, "a.service", now=2.0, journal="j")
    assert len(tg.sent) == 1


def test_ok_send_failure_keeps_stamp(tmp_path):
    tg = FakeTelegram(fail=True)
    (tmp_path / "a.service.alerted").write_text("1")
    alert.cmd_ok(tg, 7, tmp_path, "a.service")
    assert (tmp_path / "a.service.alerted").exists()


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

    assert alert.ha_is_up("http://x", opener=lambda req, timeout: Resp(200))

    def unauthorized(req, timeout):
        import urllib.error

        raise urllib.error.HTTPError("http://x", 401, "no", {}, None)

    def broken(req, timeout):
        raise OSError("down")

    def server_error(req, timeout):
        import urllib.error

        raise urllib.error.HTTPError("http://x", 502, "bad", {}, None)

    assert alert.ha_is_up("http://x", opener=unauthorized)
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
