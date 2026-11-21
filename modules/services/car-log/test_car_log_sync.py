import datetime as dt
import http.server
import json
import logging
import threading
import urllib.error
import urllib.request
import zoneinfo

import pytest

import car_log_sync as cls
from test_car_log_core import page

TZ = zoneinfo.ZoneInfo("Europe/Warsaw")
TOKEN = "secret-notion-token"
# 23:30 UTC is already the next day in Warsaw
NOW = dt.datetime(2026, 11, 21, 23, 30, tzinfo=dt.timezone.utc)


class FakeNotion:
    """Plays the Notion API. Rows live in self.rows; query answers can be replaced by an HTTP status"""

    def __init__(self):
        self.rows = [
            page("old", "Oil and Oil filter", "2025-04-22", 170122),
            page("new", "Oil and Oil filter", "2026-05-05", 180000),
            page("insp", "Inspection", "2026-10-08"),
        ]
        self.requests = []
        self.fail_with = None
        self.show_created = True
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _body(self):
                return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")

            def _send(self, status, answer):
                data = json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                body = self._body()
                fake.requests.append(("POST", self.path, body, self.headers.get("Authorization")))
                if fake.fail_with:
                    self._send(fake.fail_with, {"object": "error"})
                elif self.path == "/v1/data_sources/log-id/query":
                    self._send(200, {"results": fake.rows, "has_more": False})
                elif self.path == "/v1/pages":
                    props = body["properties"]
                    row = page(f"created{len(fake.requests)}", props["Part"]["select"]["name"], props["Date"]["date"]["start"], props["Km"]["number"], "HA")
                    if fake.show_created:
                        fake.rows.append(row)
                    self._send(200, {"id": row["id"]})
                else:
                    self._send(404, {})

            def do_PATCH(self):
                body = self._body()
                fake.requests.append(("PATCH", self.path, body, self.headers.get("Authorization")))
                if fake.fail_with:
                    self._send(fake.fail_with, {"object": "error"})
                    return
                page_id = self.path.rsplit("/", 1)[1]
                fake.rows = [row for row in fake.rows if row["id"] != page_id]
                self._send(200, {"id": page_id})

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"


@pytest.fixture
def fake():
    api = FakeNotion()
    yield api
    api.server.shutdown()


@pytest.fixture
def service(fake, tmp_path):
    cfg = cls.Config(notion_url=fake.url, notion_token=TOKEN, source="log-id", tz=TZ, state_dir=tmp_path)
    state = cls.State.load(tmp_path)
    server = cls.serve(state, 0, cfg, clock=lambda: NOW)
    cls.read_once(cfg, state, NOW)
    yield cfg, state, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def get(base):
    with urllib.request.urlopen(base + "/car/log") as response:
        return json.load(response)


def post(base, path, body):
    request = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def test_get_log_after_read(service):
    _, _, base = service
    answer = get(base)
    assert [row["id"] for row in answer["records"]] == ["insp", "new", "old"]
    assert answer["latest"]["oil"] == {"id": "new", "date": "2026-05-05", "km": 180000}
    assert answer["ok"] and answer["read_at"].startswith("2026-11-22T00:30")


def test_read_failure_keeps_last_good(service, fake):
    cfg, state, base = service
    fake.fail_with = 503
    cls.read_once(cfg, state, NOW)
    answer = get(base)
    assert len(answer["records"]) == 3
    assert answer["ok"] is False and answer["error"] == "notion 503"


def test_state_survives_restart(service, tmp_path):
    answer = cls.State.load(tmp_path).answer
    assert answer["latest"]["oil"]["km"] == 180000


def test_add_creates_page_with_today_and_rereads(service, fake):
    _, _, base = service
    status, answer = post(base, "/car/log", {"part": "inspection"})
    assert status == 200 and answer["ok"]
    creates = [r for r in fake.requests if r[1] == "/v1/pages"]
    assert len(creates) == 1
    assert creates[0][2]["properties"]["Date"] == {"date": {"start": "2026-11-22"}}
    assert creates[0][3] == f"Bearer {TOKEN}"
    assert get(base)["latest"]["inspection"]["date"] == "2026-11-22"


def test_add_shows_up_even_when_notion_query_lags(service, fake):
    _, _, base = service
    fake.show_created = False
    post(base, "/car/log", {"part": "oil", "km": 184651.0})
    assert get(base)["latest"]["oil"]["km"] == 184651


def test_add_with_bad_part_is_400(service, fake):
    _, _, base = service
    status, answer = post(base, "/car/log", {"part": "wheels"})
    assert status == 400 and answer == {"ok": False, "error": "unknown part"}
    assert not [r for r in fake.requests if r[1] == "/v1/pages"]


def test_delete_unknown_id_is_400_and_nothing_trashed(service, fake):
    _, _, base = service
    status, answer = post(base, "/car/log/delete", {"id": "nope"})
    assert status == 400 and answer["error"] == "unknown record"
    assert not [r for r in fake.requests if r[0] == "PATCH"]


def test_delete_trashes_and_latest_falls_back(service, fake):
    _, _, base = service
    status, _ = post(base, "/car/log/delete", {"id": "new"})
    assert status == 200
    patches = [r for r in fake.requests if r[0] == "PATCH"]
    assert patches == [("PATCH", "/v1/pages/new", {"in_trash": True}, f"Bearer {TOKEN}")]
    assert get(base)["latest"]["oil"]["id"] == "old"


def test_delete_last_record_removes_part_from_latest(service):
    _, _, base = service
    post(base, "/car/log/delete", {"id": "insp"})
    assert "inspection" not in get(base)["latest"]


def test_notion_down_on_add_is_502_with_reason(service, fake):
    _, _, base = service
    fake.fail_with = 503
    status, answer = post(base, "/car/log", {"part": "oil"})
    assert status == 502 and answer == {"ok": False, "error": "notion 503"}


def test_notion_unreachable_on_delete_is_502(service, fake):
    _, _, base = service
    fake.server.shutdown()
    fake.server.server_close()
    status, answer = post(base, "/car/log/delete", {"id": "new"})
    assert status == 502 and answer["error"] == "notion unreachable"


def test_bad_json_is_400(service):
    _, _, base = service
    request = urllib.request.Request(base + "/car/log", data=b"[1", method="POST")
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request)
    assert error.value.code == 400


def test_secrets_not_in_logs(service, fake, caplog):
    cfg, state, base = service
    caplog.set_level(logging.DEBUG)
    fake.fail_with = 401
    cls.read_once(cfg, state, NOW)
    post(base, "/car/log", {"part": "oil"})
    assert TOKEN not in caplog.text


def test_http_error_reason_falls_back_to_status():
    import notion_api
    assert notion_api.HttpError(502, {}).reason == "HTTP 502"
    assert notion_api.HttpError(400, {"error": "invalid_grant"}).reason == "invalid_grant"


def test_garbage_from_notion_sets_error_and_keeps_records(service, fake):
    cfg, state, base = service
    fake.rows = "not a list of pages"
    cls.read_once(cfg, state, NOW)
    answer = get(base)
    assert len(answer["records"]) == 3
    assert answer["ok"] is False and answer["error"] == "notion gave an odd answer"


def test_write_answers_while_a_read_holds_the_lock(service, fake):
    _, state, base = service
    with state.lock:
        status, answer = post(base, "/car/log", {"part": "oil", "km": 184651})
    assert status == 200 and answer["ok"]
    assert get(base)["latest"]["oil"]["km"] == 184651


def test_get_answers_while_a_read_holds_the_lock(service):
    _, state, base = service
    with state.lock:
        assert len(get(base)["records"]) == 3


def test_delete_right_after_add_hides_it_before_notion_shows_it(service, fake):
    _, _, base = service
    fake.show_created = False
    _, added = post(base, "/car/log", {"part": "oil", "km": 184651})
    assert get(base)["latest"]["oil"]["id"] == added["id"]
    status, _ = post(base, "/car/log/delete", {"id": added["id"]})
    assert status == 200
    answer = get(base)
    assert answer["latest"]["oil"]["id"] == "new"
    assert added["id"] not in [row["id"] for row in answer["records"]]
