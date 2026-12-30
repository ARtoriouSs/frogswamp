"""Claude processes that wait for the next question (warm.py), with a real child process as Claude"""

import json
import os
import subprocess
import sys
import time

import pytest

import bridge
import warm


def delta(text):
    return {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}}


def init(status="connected"):
    return {"type": "system", "subtype": "init", "mcp_servers": [{"name": "homeassistant", "status": status}]}


@pytest.fixture
def claude(tmp_path):
    """A fake claude: logs its start, waits for the prompt, then prints the steps of its kind (warm or cold)"""
    (tmp_path / "creds").mkdir()
    for name in ("claude_token", "ha_token"):
        (tmp_path / "creds" / name).write_text("x")
    script = tmp_path / "claude"
    script.write_text(f"""#!{sys.executable}
import json, os, sys, time
kind = "warm" if "--input-format" in sys.argv else "cold"
def log(what, text=""):
    with open({str(tmp_path / 'log')!r}, "a") as f:
        f.write(json.dumps([what, kind, os.getpid(), sys.argv[1:], text]) + chr(10))
log("start")
text = sys.stdin.readline() if kind == "warm" else sys.stdin.read()
if not text:
    sys.exit()
log("asked", text)
for step in json.load(open({str(tmp_path / 'steps')!r}))[kind]:
    if isinstance(step, dict):
        print(json.dumps(step), flush=True)
    else:
        time.sleep(step)
""")
    script.chmod(0o755)

    class Fake:
        backend = bridge.ClaudeCodeBackend({
            "claude": str(script), "model": "haiku", "mcp_config": "/m", "settings": "/s", "workdir": str(tmp_path),
            "config_dir": str(tmp_path), "home": str(tmp_path), "credentials_dir": str(tmp_path / "creds"),
        })

        @staticmethod
        def steps(warm=None, cold=None):
            done = {"type": "result", "is_error": False, "result": "Да.", "session_id": "s1"}
            both = [init(), delta("Да."), done]
            (tmp_path / "steps").write_text(json.dumps(
                {"warm": both if warm is None else warm, "cold": both if cold is None else cold}))

        @staticmethod
        def log(what, count=None):
            deadline = time.monotonic() + 5
            while True:
                path = tmp_path / "log"
                rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
                rows = [row for row in rows if row[0] == what]
                if count is None or len(rows) >= count or time.monotonic() > deadline:
                    return rows
                time.sleep(0.02)

    fake = Fake()
    fake.steps()
    yield fake
    fake.backend.pool.close()


def ask(fake, session="s1", system="sys", deny=()):
    return list(fake.backend.ask_stream("hi", system, session, 10, deny))


def kinds(fake, count):
    return [row[1] for row in fake.log("asked", count)]


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def test_the_second_question_is_answered_by_the_waiting_process(claude):
    ask(claude)
    waiting = claude.log("start", 2)[1]
    assert waiting[1] == "warm" and waiting[3][-2:] == ["--resume", "s1"]
    reply = [item for item in ask(claude) if isinstance(item, bridge.Reply)][0]
    assert reply.text == "Да." and kinds(claude, 2) == ["cold", "warm"]
    asked = claude.log("asked")[1]
    assert asked[2] == waiting[2]
    assert json.loads(asked[4])["message"]["content"] == [{"type": "text", "text": "hi"}]
    # and the next one waits already
    assert claude.log("start", 3)[2][1] == "warm"


def converse(fake, store):
    request = {"text": "hi", "language": "ru"}
    return [event for event in bridge.converse_stream(fake.backend, store, request, "sys", 10) if event]


def test_the_bridge_prepares_the_next_one(claude):
    # converse_stream closes ask_stream at the Reply, it doesn't read it to the end
    store = bridge.SessionStore(300)
    for _ in range(2):
        assert converse(claude, store)[-1] == {"done": True, "ok": True}
        assert claude.backend.pool.waiting() == 1
    assert kinds(claude, 2) == ["cold", "warm"]


def test_an_interrupted_answer_prepares_nothing_and_stops(claude):
    store = bridge.SessionStore(300)
    converse(claude, store)
    answer = bridge.converse_stream(claude.backend, store, {"text": "hi", "language": "ru"}, "sys", 10)
    claude.steps(warm=[init(), delta("Первая. Вторая.")])
    assert next(event for event in answer if event)["delta"] == "Первая."
    answer.close()
    assert claude.backend.pool.waiting() == 0 and not alive(claude.log("asked", 2)[1][2])
    assert not store.lock("guest:voice").locked()


@pytest.mark.parametrize("other", [{"session": "s2"}, {"system": "another speaker"}, {"deny": ["WebSearch"]}])
def test_never_used_for_other_arguments(claude, other):
    ask(claude)
    claude.log("start", 2)
    ask(claude, **other)
    assert kinds(claude, 2) == ["cold", "cold"]


def test_a_new_session_never_uses_one(claude):
    ask(claude)
    ask(claude, session=None)
    assert kinds(claude, 2) == ["cold", "cold"]


def test_a_message_from_telegram_drops_it(claude):
    # the waiting process has read the session before that message
    ask(claude)
    pid = claude.log("start", 2)[1][2]
    with pytest.raises(bridge.BackendError):
        claude.backend.ask("hi", "sys", "s1", 10)
    assert not alive(pid) and claude.backend.pool.waiting() == 0


def test_a_dead_one_is_not_used(claude):
    ask(claude)
    os.kill(claude.log("start", 2)[1][2], 9)
    time.sleep(0.1)
    ask(claude)
    assert kinds(claude, 2) == ["cold", "cold"]


@pytest.mark.parametrize("steps", [[init("failed"), delta("Нет доступа.")], [init("pending")], []])
def test_one_without_the_home_or_broken_falls_back(claude, steps):
    ask(claude)
    claude.log("start", 2)
    claude.steps(warm=steps)
    items = ask(claude)
    assert [item for item in items if isinstance(item, str)] == ["Да."]
    assert isinstance(items[-1], bridge.Reply) and kinds(claude, 3) == ["cold", "warm", "cold"]


def test_one_stuck_on_the_home_connection_falls_back(claude, monkeypatch):
    monkeypatch.setattr(bridge, "WAKE_SECONDS", 0.5)
    ask(claude)
    stuck = claude.log("start", 2)[1][2]
    claude.steps(warm=[20])
    started = time.monotonic()
    assert isinstance(ask(claude)[-1], bridge.Reply) and time.monotonic() - started < 3
    assert kinds(claude, 3) == ["cold", "warm", "cold"] and not alive(stuck)


def test_a_slow_answer_after_the_start_is_waited_for(claude, monkeypatch):
    monkeypatch.setattr(bridge, "WAKE_SECONDS", 0.5)
    ask(claude)
    claude.log("start", 2)
    claude.steps(warm=[init(), 1.2, delta("Да."), {"type": "result", "result": "Да.", "session_id": "s1"}])
    assert isinstance(ask(claude)[-1], bridge.Reply) and kinds(claude, 2) == ["cold", "warm"]


def test_a_reset_during_an_answer_leaves_none(claude):
    answer = claude.backend.ask_stream("hi", "sys", "s1", 10)
    next(answer)
    claude.backend.pool.close()
    list(answer)
    assert claude.backend.pool.waiting() == 0


def test_a_failure_after_the_start_is_not_asked_twice(claude):
    # a tool may have run already
    ask(claude)
    claude.log("start", 2)
    claude.steps(warm=[init(), delta("Включаю")])
    with pytest.raises(bridge.BackendError):
        ask(claude)
    assert kinds(claude, 2) == ["cold", "warm"]


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class FakeProcess:
    def __init__(self, args):
        self.args, self.stopped, self.dead = args, False, False

    def alive(self):
        return not self.dead

    def stop(self, grace=0):
        self.stopped = True


def test_pool_limit_age_and_close():
    clock, started = Clock(), []

    def start(args):
        started.append(FakeProcess(args))
        return started[-1]

    pool = warm.WarmPool(start, limit=2, max_age=600, clock=clock)
    for name in "abc":
        pool.prepare(name, [name])
        clock.now += 1
    a, b, c = started
    assert a.stopped and not b.stopped and pool.take("a", ["a"]) is None
    clock.now = 500
    pool.refresh()
    assert len(started) == 3
    c.dead = True
    clock.now = 700
    pool.refresh()
    # the old one is renewed, the dead one only removed
    assert b.stopped and started[3].args == ["b"] and pool.waiting() == 1
    assert pool.take("b", ["b"]) is started[3] and pool.waiting() == 0
    pool.prepare("b", ["b"])
    pool.close()
    assert started[4].stopped and pool.waiting() == 0


def test_the_least_used_one_makes_room():
    clock = Clock()
    pool = warm.WarmPool(FakeProcess, limit=2, max_age=600, clock=clock)
    pool.prepare("idle", ["idle"])
    clock.now = 590
    pool.prepare("used", ["used"])
    clock.now = 601
    pool.refresh()
    pool.prepare("new", ["new"])
    assert pool.take("idle", ["idle"]) is None and pool.take("used", ["used"])


def test_no_thread_for_the_output_stops_the_process(tmp_path, monkeypatch):
    def no_thread(self):
        raise RuntimeError("can't start new thread")

    started = []

    def popen(*args, **kw):
        started.append(subprocess.Popen(*args, **kw))
        return started[-1]

    monkeypatch.setattr(warm.threading.Thread, "start", no_thread)
    with pytest.raises(OSError):
        warm.ClaudeProcess(popen, ["sleep", "20"], str(tmp_path), None)
    assert started[0].returncode is not None


def test_a_failed_start_is_not_fatal():
    def start(args):
        raise OSError("no memory")

    pool = warm.WarmPool(start)
    pool.prepare("a", ["a"])
    assert pool.waiting() == 0 and pool.take("a", ["a"]) is None


def test_reset_closes_them(claude, monkeypatch):
    import http.client
    import threading
    from http.server import ThreadingHTTPServer

    ask(claude)
    assert claude.backend.pool.waiting() == 1
    cfg = {"session_ttl": 300, "timeout": 20, "debug_log": False}
    server = ThreadingHTTPServer(("127.0.0.1", 0), bridge.make_handler(cfg, claude.backend, "Be short."))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        client = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        client.request("POST", "/sessions/reset")
        assert client.getresponse().status == 200
    finally:
        server.shutdown()
    assert claude.backend.pool.waiting() == 0
