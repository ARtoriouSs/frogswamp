"""The streamed answer (converse_stream, ClaudeCodeBackend.ask_stream) with a real child process as Claude"""

import http.client
import json
import os
import sys
import threading
import time
from http.server import ThreadingHTTPServer

import pytest

import bridge
import usage

USAGE = {"usage": {"input_tokens": 5, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 100,
                   "output_tokens": 20}, "total_cost_usd": 0.01, "num_turns": 2}


def delta(text):
    return {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}}


INIT = {"type": "system", "subtype": "init"}
MESSAGE = {"type": "stream_event", "event": {"type": "message_start"}}


def result(text="Готово.", **extra):
    return {"type": "result", "is_error": False, "result": text, "session_id": "s1", **USAGE, **extra}


@pytest.fixture
def backend(tmp_path):
    """backend(steps, lost=...) runs a fake claude: a dict is an event, a number a pause, a str goes to stderr"""
    (tmp_path / "creds").mkdir()
    for name in ("claude_token", "ha_token"):
        (tmp_path / "creds" / name).write_text("x")
    script = tmp_path / "claude"
    script.write_text(f"""#!{sys.executable}
import json, os, sys, time
steps = json.load(open({str(tmp_path / 'steps')!r}))
open({str(tmp_path / 'pid')!r}, "w").write(str(os.getpid()))
with open({str(tmp_path / 'calls')!r}, "a") as f:
    f.write(json.dumps([sys.argv[1:], sys.stdin.read()]) + chr(10))
if "--resume" in sys.argv:
    steps = steps["resume"]
else:
    steps = steps["fresh"]
for step in steps:
    if isinstance(step, dict):
        print(json.dumps(step), flush=True)
    elif isinstance(step, str):
        print(step, file=sys.stderr, flush=True)
    else:
        time.sleep(step)
""")
    script.chmod(0o755)

    def make(steps, resume=None):
        (tmp_path / "steps").write_text(json.dumps({"fresh": steps, "resume": resume or steps}))
        return bridge.ClaudeCodeBackend({
            "claude": str(script), "model": "haiku", "mcp_config": "/m", "settings": "/s", "workdir": str(tmp_path),
            "config_dir": str(tmp_path), "home": str(tmp_path), "credentials_dir": str(tmp_path / "creds"),
        })

    make.calls = lambda: [json.loads(line) for line in (tmp_path / "calls").read_text().splitlines()]
    make.pid = lambda: int((tmp_path / "pid").read_text())
    return make


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def stream(backend, store=None, timeout=20, language="ru", **kw):
    return bridge.converse_stream(
        backend, store or bridge.SessionStore(300), {"text": "привет", "language": language}, "Be short.", timeout, **kw)


def events(*args, **kw):
    return [event for event in stream(*args, **kw) if event is not None]


OK = {"done": True, "ok": True}


def test_sentences_come_before_the_end(backend):
    b = backend([INIT, MESSAGE, delta("Первая фраза. Вто"), 1.5, delta("рая."), result()])
    started = time.monotonic()
    seen = [(event, time.monotonic() - started) for event in stream(b) if event]
    assert [event for event, _ in seen] == [{"delta": "Первая фраза."}, {"delta": " Вторая."}, OK]
    assert seen[1][1] - seen[0][1] > 1
    args, stdin = backend.calls()[0]
    assert "--include-partial-messages" in args and "--input-format" not in args
    assert stdin == "[language: ru]\nпривет" and "привет" not in " ".join(args)


def test_timing_and_session(backend, caplog):
    caplog.set_level("INFO")
    store = bridge.SessionStore(300)
    b = backend([INIT, 0.3, delta("Да."), 0.3, result()])
    reply = [item for item in b.ask_stream("hi", "sys", None, 20)][-1]
    assert 0 < reply.timing.spawn < reply.timing.first_text
    events(b, store)
    assert store.get("guest:voice") == "s1"
    assert "spawn=" in caplog.text and "first_text=" in caplog.text and "Да" not in caplog.text


def test_text_around_a_tool_call_stays_apart(backend):
    b = backend([MESSAGE, delta("Смотрю"), MESSAGE, delta("Дома 23 градуса."), result()])
    assert events(b) == [{"delta": "Смотрю"}, {"delta": " Дома 23 градуса."}, OK]


def test_result_without_text_events(backend):
    assert events(backend([INIT, result("**Готово.**")])) == [{"delta": "Готово."}, OK]


def test_lost_session_starts_fresh(backend):
    store = bridge.SessionStore(300)
    store.put("guest:voice", "old")
    assert events(backend([delta("Да."), result()], resume=["No conversation found with session ID: old"]), store) \
        == [{"delta": "Да."}, OK]
    store.put("guest:voice", "old")
    lost = {"type": "result", "is_error": True, "errors": ["No conversation found with session ID: old"]}
    assert events(backend([delta("Да."), result()], resume=[lost]), store) == [{"delta": "Да."}, OK]


def test_error_before_any_text(backend):
    assert events(backend([INIT, {"type": "result", "is_error": True, "subtype": "error_max_turns"}])) \
        == [{"delta": bridge.error_speech("broken", "ru")}, {"done": True, "ok": False}]
    assert events(backend(["boom"])) == [{"delta": bridge.error_speech("broken", "ru")}, {"done": True, "ok": False}]
    down = {"type": "result", "is_error": True, "subtype": "success", "result": "API Error: 529 Overloaded"}
    assert events(backend([INIT, down]))[0] == {"delta": "Claude сейчас недоступен"}


def test_error_after_text_is_said(backend):
    store = bridge.SessionStore(300)
    store.put("guest:voice", "old")
    b = backend([delta("Первая фраза. Вторая")])
    assert events(b, store) == [
        {"delta": "Первая фраза."}, {"delta": " Ответ оборвался, что-то сломалось."}, {"done": True, "ok": False}]
    assert store.get("guest:voice") == "old" and not store.lock("guest:voice").locked()


def test_timeout_is_not_called_unavailable(backend):
    assert events(backend([INIT, 30]), timeout=1) == [
        {"delta": bridge.error_speech("timeout", "ru")}, {"done": True, "ok": False}]
    assert events(backend([delta("Первая. Вт"), 30]), timeout=1) == [
        {"delta": "Первая."}, {"delta": " Дальше не успел, время вышло."}, {"done": True, "ok": False}]


def test_timeout_kills_claude(backend):
    started = time.monotonic()
    assert events(backend([delta("Первая. Вт"), 30]), timeout=1)[-1] == {"done": True, "ok": False}
    assert time.monotonic() - started < 3 and not alive(backend.pid())


def test_closing_stops_claude_and_frees_the_session(backend):
    store = bridge.SessionStore(300)
    answer = stream(backend([delta("Первая. Вторая"), 30]), store)
    assert next(event for event in answer if event) == {"delta": "Первая."}
    assert store.lock("guest:voice").locked()
    answer.close()
    assert not store.lock("guest:voice").locked() and not alive(backend.pid())


def test_busy_session(backend):
    store = bridge.SessionStore(300)
    with store.lock("guest:voice"):
        assert events(backend([result()]), store, timeout=0.2) == [
            {"delta": bridge.error_speech("busy", "ru")}, {"done": True, "ok": False}]


def thinking():
    return {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "x"}}}


def test_ticks_come_while_claude_thinks(backend):
    b = backend([step for _ in range(15) for step in (thinking(), 0.1)] + [result()])
    assert list(b.ask_stream("hi", "sys", None, 20)).count(None) >= 2


def test_answer_does_not_wait_for_the_exit(backend):
    store = bridge.SessionStore(300)
    started = time.monotonic()
    answer = stream(backend([delta("Свет включён."), result(), 1]), store)
    assert [event for event in (next(answer), next(answer)) if event] == [{"delta": "Свет включён."}, OK]
    assert time.monotonic() - started < 0.9
    # the next request resumes this session, so it waits until it is saved
    assert store.get("guest:voice") == "s1" and store.lock("guest:voice").locked()
    assert list(answer) == [] and not store.lock("guest:voice").locked()


def test_empty_last_message_after_a_spoken_answer(backend):
    assert events(backend([delta("Включаю свет."), MESSAGE, result("")])) == [{"delta": "Включаю свет."}, OK]
    assert events(backend([MESSAGE, result("")]))[-1] == {"done": True, "ok": False}


def test_child_holding_the_output_does_not_block(tmp_path, backend):
    b = backend([])
    script = tmp_path / "claude"
    script.write_text("#!/bin/sh\nsleep 8 &\nsleep 8\n")
    started = time.monotonic()
    assert events(b, timeout=1)[-1] == {"done": True, "ok": False}
    assert time.monotonic() - started < 3


def test_usage_is_counted(backend, tmp_path):
    store = usage.UsageStore(str(tmp_path / "u.json"))
    events(backend([delta("Да."), result()]), usage_store=store)
    events(backend([result(is_error=True)]), usage_store=store)
    assert store.snapshot()["total"]["requests"] == 2


@pytest.fixture
def served(backend):
    servers = []

    def serve(steps):
        cfg = {"session_ttl": 300, "timeout": 20, "debug_log": False}
        server = ThreadingHTTPServer(("127.0.0.1", 0), bridge.make_handler(cfg, backend(steps), "Be short."))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)

    yield serve
    for server in servers:
        server.shutdown()


def test_http_stream(served):
    client = served([delta("Первая. Вторая."), result()])
    client.request("POST", "/converse", json.dumps({"text": "hi", "language": "ru", "stream": True}))
    response = client.getresponse()
    assert response.headers["Content-Type"].startswith("application/x-ndjson")
    assert [json.loads(line) for line in response] == [{"delta": "Первая."}, {"delta": " Вторая."}, OK]


def test_http_client_gone_while_claude_is_silent(served, backend):
    client = served([delta("Первая. Вторая"), 30])
    client.request("POST", "/converse", json.dumps({"text": "hi", "language": "ru", "stream": True}))
    response = client.getresponse()
    assert json.loads(response.readline()) == {"delta": "Первая."}
    response.close()
    client.close()
    deadline = time.monotonic() + 5
    while alive(backend.pid()) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not alive(backend.pid())


@pytest.mark.parametrize("extra", [
    {"stream": "yes"}, {"stream": True, "reply": "text"},
    {"stream": True, "attachments": [{"media_type": "image/png", "data": "x"}]},
])
def test_http_only_speech_is_streamed(served, extra):
    client = served([result()])
    client.request("POST", "/converse", json.dumps({"text": "hi", **extra}))
    assert client.getresponse().status == 400
