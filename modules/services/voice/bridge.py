"""Voice bridge: text from Home Assistant's voice pipeline in, a short spoken answer out.

POST /converse {"text", "language", "earlier", "speaker", "channel", "reply", "attachments", "timeout"} -> {"speech", "ok"}
With "stream": true the answer comes sentence by sentence as JSON lines: {"delta"} ..., {"done", "ok"}.
Only "text" is required. "speaker" is {"person"} from HA or {"role", "id", "name"} from the bot,
"reply" is "speech" (default) or "text". Memory is kept per person, not per HA conversation.

Listens on `host:port` or on `unix:/path`. The socket is only for the service user, its group
voice-bridge (the Telegram bot) and root (so HA's container), no other local program can talk to
Claude through it.

The answer comes from a backend (now only Claude Code run headless on the owner's
subscription). Text and tokens never reach the log or the command line.
"""

import argparse
import grp
import json
import logging
import os
import queue
import re
import select
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from contextlib import closing, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import ThreadingMixIn, UnixStreamServer
from datetime import datetime, timezone
from typing import NamedTuple

import report
import usage
import warm
from sentences import SOURCES_RE, SentenceCutter, sanitize_speech

log = logging.getLogger("voice-bridge")

LANGUAGES = ("ru", "en")
ATTACHMENT_TYPES = ("image/jpeg", "image/png", "image/webp", "application/pdf")
MAX_ATTACHMENTS = 1
MAX_ATTACHMENT_BASE64 = 14 * 1024 * 1024
# one attachment plus the JSON around it
MAX_BODY = 16 * 1024 * 1024
# by BackendError.kind; only "unavailable" may say that Claude is unavailable
ERROR_SPEECH = {
    # the request to Claude itself failed: overloaded, no internet, a bad token
    "unavailable": {
        "ru": "Claude сейчас недоступен",
        "en": "Claude is not available right now",
    },
    "limit": {
        "ru": "Лимит запросов к Claude исчерпан, попробуй позже.",
        "en": "The Claude usage limit is reached, try again later.",
    },
    # tools may have run before the time was up
    "timeout": {
        "ru": "Не успел ответить вовремя. Если просил что-то сделать, проверь, сделано ли это.",
        "en": "I ran out of time. If you asked me to do something, check whether it was done.",
    },
    "busy": {
        "ru": "Ещё занят прошлым запросом, попробуй чуть позже.",
        "en": "I am still busy with the last request, try again in a moment.",
    },
    "empty": {
        "ru": "Ответ получился пустым, спроси ещё раз.",
        "en": "The answer came out empty, ask me again.",
    },
    "broken": {
        "ru": "В голосовом помощнике произошёл сбой.",
        "en": "Something went wrong in the voice assistant.",
    },
}
# said after the part that was already spoken
BROKEN_OFF_SPEECH = {
    "ru": "Ответ оборвался, что-то сломалось.",
    "en": "The answer broke off, something went wrong.",
}
OUT_OF_TIME_SPEECH = {
    "ru": "Дальше не успел, время вышло.",
    "en": "I ran out of time for the rest.",
}
# Claude Code's words when the subscription's limit is used up
LIMIT_RE = re.compile(r"hit your .*limit|limit reached", re.IGNORECASE)
# how often a silent stream checks that the client is still there
TICK_SECONDS = 0.5
# a waiting process answers at once that it begins; one stuck on its HA connection doesn't
WAKE_SECONDS = 2.5
# from ask_stream: Claude starts another message, e.g. after a tool call
NEW_MESSAGE = "\n\n"
REPLY_KINDS = ("speech", "text")
# an unknown voice or HA user is a guest until voice ID can tell people apart
UNKNOWN_SPEAKER = {"role": "guest", "name": "", "key": "guest:voice"}
# someone at the voice satellite while guest mode is off; HA decides that (claude_bridge/identity.py)
HOUSEHOLD_SPEAKER = {"role": "home", "name": "household member", "key": "home:voice"}
# don't start Claude with less time than this, HA would give up before the answer
MIN_RUN_SECONDS = 3
SESSION_LOST = "No conversation found"


class Timing(NamedTuple):
    """Seconds from the start of the `claude` process, None when it never happened"""
    spawn: float | None
    first_text: float | None


class Reply(NamedTuple):
    text: str
    session_id: str | None
    # the tokens it used (usage.from_result), None when the result had no usage
    usage: dict | None = None
    timing: Timing | None = None


class BackendError(Exception):
    """`kind` picks the sentence in ERROR_SPEECH"""

    def __init__(self, message, kind="broken"):
        super().__init__(message)
        self.kind = kind


class NotStarted(BackendError):
    """A waiting process that can't answer and hasn't begun"""


class SessionLost(BackendError):
    """The backend doesn't know the session any more; only this error is safe to retry"""


def normalize_language(lang):
    base = (lang or "").split("-")[0].lower()
    return base if base in LANGUAGES else "en"


def error_speech(kind, language):
    return ERROR_SPEECH[kind][normalize_language(language)]


def result_error_kind(out):
    """Why a result has no answer. A failed request to Claude has is_error with the subtype "success", its
    text says what happened; a run that broke by itself has an error_... subtype"""
    if not out.get("is_error"):
        return "empty"
    if LIMIT_RE.search(str(out.get("result") or "")):
        return "limit"
    return "unavailable" if out.get("subtype") == "success" else "broken"


def clean_label(value, limit):
    # one line only, so a caller can't add more lines to the system prompt
    return " ".join(value.split())[:limit].strip()


def resolve_speaker(raw, people):
    if not isinstance(raw, dict):
        return dict(UNKNOWN_SPEAKER)
    role = raw.get("role")
    if not isinstance(role, str):
        role = None
    if "person" in raw:
        role = next((r for r, p in people.items() if p.get("person") == raw["person"]), None)
    if role == "guest" and raw.get("id"):
        return {"role": "guest", "name": clean_label(str(raw.get("name") or ""), 40), "key": f"guest:{clean_label(str(raw['id']), 40)}"}
    if role == "home":
        return dict(HOUSEHOLD_SPEAKER)
    if role in people:
        return {"role": role, "name": people[role]["name"], "key": f"person:{role}"}
    return dict(UNKNOWN_SPEAKER)


def session_key(speaker):
    return speaker["key"]


def speaking_line(speaker, channel):
    who = f"{speaker['name']} ({speaker['role']})" if speaker["name"] else f"unknown person ({speaker['role']})"
    channel = clean_label(channel, 32) if isinstance(channel, str) else ""
    return f"Speaking: {who}, via {channel or 'assist'}"


def load_scopes(cfg):
    role_scopes, scopes = cfg.get("role_scopes", {}), cfg.get("scopes", {})
    if "guest" not in scopes:
        raise ValueError("scopes: no guest scope")
    for role, name in role_scopes.items():
        if name not in scopes:
            raise ValueError(f"scopes: role {role} names unknown scope {name}")
    return {"role_scopes": role_scopes, "scopes": scopes}


def scope_for(role, scopes):
    name = scopes["role_scopes"].get(role, "guest")
    scope = scopes["scopes"][name]
    return {"name": name, "rules": list(scope.get("rules", [])), "deny": list(scope.get("deny", []))}


def rules_block(scope):
    if not scope["rules"]:
        return ""
    return "Rules for this speaker:\n" + "\n".join(f"- {rule}" for rule in scope["rules"])


def build_prompt(text, language, earlier, reply="speech"):
    lines = [f"[language: {language}]"]
    if reply == "text":
        lines.append("[reply: text]")
    if earlier:
        lines.append("Earlier in this conversation (handled by the home without you):")
        for turn in earlier:
            side = "User" if turn["role"] == "user" else "Home"
            lines.append(f"{side}: {turn['text']}")
        lines.append("")
        lines.append(f"Now the user says: {text}")
    else:
        lines.append(text)
    return "\n".join(lines)


def format_text(text, limit=4000):
    text = SOURCES_RE.sub("", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(c) for c in ".!?")
    return cut[: end + 1] if end > 0 else cut


class SessionStore:
    """Backend session per speaker key, forgotten after `ttl` seconds idle"""

    def __init__(self, ttl, clock=time.monotonic):
        self.ttl = ttl
        self.clock = clock
        self.sessions = {}
        self.locks = {}
        self.guard = threading.Lock()

    def get(self, conv_id):
        if conv_id is None:
            return None
        with self.guard:
            entry = self.sessions.get(conv_id)
            if entry is None or self.clock() - entry[1] > self.ttl:
                self.sessions.pop(conv_id, None)
                return None
            return entry[0]

    def put(self, conv_id, session_id):
        if conv_id is None:
            return
        with self.guard:
            self.sessions[conv_id] = (session_id, self.clock())

    def clear(self):
        """Every speaker starts a new session, HA asks for it each morning (claude_bridge.new_session)"""
        with self.guard:
            count = len(self.sessions)
            self.sessions.clear()
            return count

    def lock(self, conv_id):
        if conv_id is None:
            return threading.Lock()
        with self.guard:
            now = self.clock()
            for old in [c for c, (_, t) in self.sessions.items() if now - t > self.ttl]:
                self.sessions.pop(old)
                if not self.locks.get(old, threading.Lock()).locked():
                    self.locks.pop(old, None)
            return self.locks.setdefault(conv_id, threading.Lock())


class ClaudeCodeBackend:
    def __init__(self, cfg, run=subprocess.run, popen=subprocess.Popen):
        self.cfg = cfg
        self.run = run
        self.popen = popen
        self.pool = warm.WarmPool(self.start)

    def start(self, args):
        return warm.ClaudeProcess(self.popen, args, self.cfg["workdir"], self.env())

    # `--input-format stream-json` works only with `--output-format stream-json`, and `-p` needs
    # `--verbose` for that output (checked in claude-code 2.1.223, its --help names the first rule only)
    # Input is one JSON line per user turn: {"type":"user","message":{"role":"user","content":[blocks]}}
    # no_tools: the weekly report, Claude only reads the text it gets. No MCP config with
    # --strict-mcp-config means no MCP servers, and --tools "" turns the built-in tools off
    # partial: the answer's text piece by piece, the prompt goes in as plain text. With stream too, the process
    # connects to HA's tools and waits for its question (warm.py)
    def args(self, system_prompt, session_id, stream=False, deny=(), no_tools=False, partial=False):
        c = self.cfg
        formats = ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"] if stream \
            else ["--output-format", "json"]
        if partial:
            formats = [
                *(["--input-format", "stream-json"] if stream else []),
                "--output-format", "stream-json", "--verbose", "--include-partial-messages",
            ]
        model = (c.get("report_model") or c["model"]) if no_tools else c["model"]
        args = [
            c["claude"], "-p",
            *formats,
            "--model", model,
            "--append-system-prompt", system_prompt,
            *([] if no_tools else ["--mcp-config", c["mcp_config"]]),
            "--strict-mcp-config",
            "--settings", c["settings"],
        ]
        if no_tools:
            args += ["--tools", ""]
        if deny:
            args += ["--disallowedTools", *deny]
        if session_id:
            args += ["--resume", session_id]
        return args

    def secret(self, name):
        with open(os.path.join(self.cfg["credentials_dir"], name)) as f:
            return f.read().strip()

    def env(self):
        c = self.cfg
        return {
            "HOME": c["home"],
            "PATH": os.environ.get("PATH", "/run/current-system/sw/bin"),
            "CLAUDE_CONFIG_DIR": c["config_dir"],
            "CLAUDE_CODE_OAUTH_TOKEN": self.secret("claude_token"),
            # read by the MCP config as ${HA_TOKEN}
            "HA_TOKEN": self.secret("ha_token"),
            "DISABLE_AUTOUPDATER": "1",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            # HA's tools are in the prompt from the start, else Claude first spends a step on searching for them
            "ENABLE_TOOL_SEARCH": "false",
            # a waiting process connects to them before its question comes
            "MCP_CONNECTION_NONBLOCKING": "0",
        }

    @staticmethod
    def stream_input(prompt, attachments):
        blocks = [
            {
                "type": "document" if item["media_type"] == "application/pdf" else "image",
                "source": {"type": "base64", "media_type": item["media_type"], "data": item["data"]},
            }
            for item in attachments
        ]
        blocks.append({"type": "text", "text": prompt})
        return warm.input_line(blocks)

    @staticmethod
    def parse_output(stdout, stream):
        if not stream:
            return json.loads(stdout)
        results = []
        for line in stdout.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict) and event.get("type") == "result":
                results.append(event)
        if not results:
            raise ValueError("no result line")
        return results[-1]

    def ask(self, prompt, system_prompt, session_id, timeout, attachments=(), deny=(), no_tools=False):
        stream = bool(attachments)
        # the waiting process doesn't know this message
        self.pool.drop(session_id)
        env = self.env()
        if attachments:
            # read by web_guard.py: text inside a file must not control the home
            env["VOICE_ATTACHMENT"] = "1"
        try:
            done = self.run(
                self.args(system_prompt, session_id, stream, deny, no_tools),
                input=self.stream_input(prompt, attachments) if stream else prompt,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=self.cfg["workdir"],
                env=env,
            )
        except subprocess.TimeoutExpired:
            raise BackendError("timeout", "timeout")
        if SESSION_LOST in done.stdout or SESSION_LOST in done.stderr:
            raise SessionLost("session lost")
        try:
            out = self.parse_output(done.stdout, stream)
        except ValueError:
            raise BackendError(f"exit {done.returncode}, no JSON")
        return self.reply_from(out)

    @staticmethod
    def reply_from(out, timing=None, empty_ok=False):
        used = usage.from_result(out)
        if out.get("is_error") or not (out.get("result") or empty_ok):
            error = BackendError(out.get("subtype") or "error result", result_error_kind(out))
            # a failed run used tokens too, usage.Counted records them
            error.usage = used
            raise error
        return Reply(out.get("result") or "", out.get("session_id"), used, timing)

    def ask_stream(self, prompt, system_prompt, session_id, timeout, deny=()):
        """Yields the text as Claude writes it, NEW_MESSAGE where a new message starts, None at least every
        TICK_SECONDS, and a Reply at the end. The Reply comes before the process exits: the
        session is saved only when the generator ends. Closing it early stops Claude"""
        deadline = time.monotonic() + timeout

        def waiting_args(session):
            return self.args(system_prompt, session, stream=True, deny=deny, partial=True)

        def run(process, text, waited):
            with closing(self.run_stream(process, text, deadline, waited)) as items:
                for item in items:
                    if isinstance(item, Reply):
                        replies.append(item)
                    yield item

        replies = []
        generation = self.pool.generation
        process = self.pool.take(session_id, waiting_args(session_id)) if session_id else None
        try:
            if process:
                try:
                    yield from run(process, warm.input_line([{"type": "text", "text": prompt}]), True)
                    return
                except NotStarted as e:
                    log.info("the waiting Claude process wasn't usable: %s", e)
            yield from run(self.start(self.args(system_prompt, session_id, deny=deny, partial=True)), prompt, False)
        finally:
            # the session is saved by now, so the next process can read it. The caller stops reading at the Reply
            if replies and replies[-1].session_id:
                self.pool.prepare(replies[-1].session_id, waiting_args(replies[-1].session_id), generation)

    def run_stream(self, process, text, deadline, waited):
        """NotStarted: a process that waited is broken, and it has done nothing yet, so asking another is safe"""
        started = time.monotonic()
        spawn = first_text = result = None
        lost = False
        last_tick = started
        process.send(text)
        try:
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise BackendError("timeout", "timeout")
                if waited and spawn is None and time.monotonic() - started > WAKE_SECONDS:
                    raise NotStarted("no sign of life")
                if time.monotonic() - last_tick >= TICK_SECONDS:
                    yield None
                    last_tick = time.monotonic()
                try:
                    line = process.lines.get(timeout=min(TICK_SECONDS, left))
                except queue.Empty:
                    continue
                if line is None:
                    if waited and spawn is None:
                        raise NotStarted("it ended")
                    break
                if spawn is None:
                    spawn = time.monotonic() - started
                try:
                    event = json.loads(line)
                except ValueError:
                    event = None
                if not isinstance(event, dict):
                    lost = lost or SESSION_LOST in line
                    continue
                if waited and event.get("subtype") == "init" and not self.servers_connected(event):
                    raise NotStarted("no connection to the home")
                if event.get("type") == "result":
                    result = event
                    if event.get("is_error") and SESSION_LOST in line:
                        raise SessionLost("session lost")
                    # an empty last message is fine once the answer itself was written
                    yield self.reply_from(event, Timing(spawn, first_text), empty_ok=first_text is not None)
                    return
                text = self.delta_text(event)
                if text:
                    if text.strip() and first_text is None:
                        first_text = time.monotonic() - started
                    yield text
            process.process.wait(timeout=5)
            if lost or SESSION_LOST in process.error_text():
                raise SessionLost("session lost")
            raise BackendError(f"exit {process.process.returncode}, no JSON")
        except subprocess.TimeoutExpired:
            raise BackendError("no result")
        finally:
            # after a result it gets a moment to save the session
            process.stop(grace=2 if result else 0)

    @staticmethod
    def servers_connected(event):
        return all(server.get("status") == "connected" for server in event.get("mcp_servers") or [])

    @staticmethod
    def delta_text(event):
        if event.get("type") != "stream_event" or event.get("parent_tool_use_id"):
            return None
        inner = event.get("event") or {}
        if inner.get("type") == "message_start":
            return NEW_MESSAGE
        delta = inner.get("delta") or {}
        return delta.get("text") if delta.get("type") == "text_delta" else None


BACKENDS = {"claude-code": ClaudeCodeBackend}


def make_backend(cfg):
    name = cfg.get("backend")
    if name not in BACKENDS:
        raise ValueError(f"unknown backend {name!r}")
    return BACKENDS[name](cfg[name])


class Turn(NamedTuple):
    """One request, ready for the backend"""
    backend: usage.Counted
    language: str
    session: str
    prompt: str
    system_prompt: str
    deny: list


def make_turn(backend, req, system_prompt, people, scopes, usage_store):
    language = normalize_language(req.get("language"))
    speaker = resolve_speaker(req.get("speaker"), people or {})
    # a satellite's name as the channel is voice, "assist" is typed in HA (the dashboard's Assist)
    channel = req.get("channel")
    source = "telegram" if channel == "telegram" else ("assist" if channel in (None, "", "assist") else "voice")
    # no scopes configured means no limits
    scope = scope_for(speaker["role"], scopes) if scopes else {"name": "admin", "rules": [], "deny": []}
    # in the system prompt, so the user's own text can't pretend to be someone else or drop the rules
    parts = [system_prompt, rules_block(scope), speaking_line(speaker, channel)]
    return Turn(
        usage.Counted(backend, usage_store, source, speaker["role"]),
        language,
        session_key(speaker),
        build_prompt(req["text"], language, req.get("earlier") or [], req.get("reply", "speech")),
        "\n\n".join(part for part in parts if part),
        scope["deny"],
    )


def converse(backend, store, req, system_prompt, timeout, debug_log=False, people=None, scopes=None, usage_store=None):
    """`timeout` is the whole budget: waiting for a busy session counts too, so HA gets an answer in time"""
    turn = make_turn(backend, req, system_prompt, people, scopes, usage_store)
    language = turn.language
    attachments = req.get("attachments") or ()
    started = time.monotonic()

    def left():
        return timeout - (time.monotonic() - started)

    def fail(error, kind):
        log.warning("lang=%s ok=False %.1fs kind=%s error=%s", language, time.monotonic() - started, kind, error)
        return {"speech": error_speech(kind, language), "ok": False}

    lock = store.lock(turn.session)
    if not lock.acquire(timeout=max(0, timeout - MIN_RUN_SECONDS)):
        return fail("busy", "busy")
    try:
        session_id = store.get(turn.session)
        try:
            try:
                reply = turn.backend.ask(turn.prompt, turn.system_prompt, session_id, left(), attachments, turn.deny)
            except SessionLost:
                if left() < MIN_RUN_SECONDS:
                    raise
                # nothing ran in a lost session, so asking again is safe
                reply = turn.backend.ask(turn.prompt, turn.system_prompt, None, left(), attachments, turn.deny)
        except BackendError as e:
            return fail(e, e.kind)
        store.put(turn.session, reply.session_id)
    finally:
        lock.release()
    speech = format_text(reply.text) if req.get("reply") == "text" else sanitize_speech(reply.text)
    if not speech:
        return fail("empty answer", "empty")
    log.info("lang=%s ok=True %.1fs", language, time.monotonic() - started)
    if debug_log:
        log.info("text=%r speech=%r", req["text"], speech)
    return {"speech": speech, "ok": True}


def converse_stream(
    backend, store, req, system_prompt, timeout, debug_log=False, people=None, scopes=None, usage_store=None
):
    """Like converse, but yields {"delta"} per sentence, None while waiting, then {"done", "ok"}.
    Closing the generator stops Claude and frees the session"""
    turn = make_turn(backend, req, system_prompt, people, scopes, usage_store)
    language = turn.language
    started = time.monotonic()
    said = []

    def left():
        return timeout - (time.monotonic() - started)

    def say(pieces):
        for piece in pieces:
            # the space keeps the sentences apart when HA joins them
            yield {"delta": f" {piece}" if said else piece}
            said.append(piece)

    def fail(error, kind):
        log.warning("lang=%s ok=False %.1fs kind=%s error=%s", language, time.monotonic() - started, kind, error)
        broken_off = OUT_OF_TIME_SPEECH if kind == "timeout" else BROKEN_OFF_SPEECH
        yield from say([broken_off[language] if said else error_speech(kind, language)])
        yield {"done": True, "ok": False}

    def finish(reply):
        store.put(turn.session, reply.session_id)
        if not said:
            # no text events, so say the result itself
            yield from say(filter(None, [sanitize_speech(reply.text)]))
        if not said:
            yield from fail("empty answer", "empty")
            return
        log.info("lang=%s ok=True %.1fs%s", language, time.monotonic() - started, timing_note(reply.timing))
        if debug_log:
            log.info("text=%r speech=%r", req["text"], " ".join(said))
        yield {"done": True, "ok": True}

    def run(session_id):
        cutter = SentenceCutter()
        with closing(turn.backend.ask_stream(turn.prompt, turn.system_prompt, session_id, left(), turn.deny)) as items:
            for item in items:
                if item is None:
                    yield None
                elif isinstance(item, Reply):
                    yield from say(cutter.flush())
                    # the client has its whole answer now, closing waits for Claude to save the session
                    yield from finish(item)
                    return
                elif item == NEW_MESSAGE:
                    yield from say(cutter.flush())
                    cutter.feed(item)
                else:
                    yield from say(cutter.feed(item))
        raise BackendError("no result")

    lock = store.lock(turn.session)
    if not lock.acquire(timeout=max(0, timeout - MIN_RUN_SECONDS)):
        yield from fail("busy", "busy")
        return
    try:
        try:
            try:
                yield from run(store.get(turn.session))
            except SessionLost:
                if said or left() < MIN_RUN_SECONDS:
                    raise
                # nothing ran in a lost session, so asking again is safe
                yield from run(None)
        except BackendError as e:
            yield from fail(e, e.kind)
    finally:
        lock.release()


def timing_note(timing):
    if not timing:
        return ""
    return "".join(f" {name}={value:.1f}s" for name, value in timing._asdict().items() if value is not None)


def valid_attachments(items):
    return (
        isinstance(items, list)
        and len(items) <= MAX_ATTACHMENTS
        and all(
            isinstance(item, dict)
            and item.get("media_type") in ATTACHMENT_TYPES
            and isinstance(item.get("data"), str)
            and len(item["data"]) <= MAX_ATTACHMENT_BASE64
            for item in items
        )
    )


def valid_request(req):
    return (
        isinstance(req, dict)
        and isinstance(req.get("text"), str)
        and req["text"].strip() != ""
        and isinstance(req.get("earlier", []), list)
        and isinstance(req.get("speaker", {}), dict)
        and req.get("reply", "speech") in REPLY_KINDS
        and valid_attachments(req.get("attachments", []))
        # only speech is streamed
        and (req.get("stream", False) is False or (
            req["stream"] is True and req.get("reply", "speech") == "speech" and not req.get("attachments")
        ))
    )


def make_handler(cfg, backend, system_prompt, home=None):
    store = SessionStore(cfg["session_ttl"])
    people = cfg.get("people", {})
    scopes = load_scopes(cfg) if "scopes" in cfg else None
    max_timeout = cfg.get("max_timeout", cfg["timeout"])
    report_prompt = load_text(cfg["report_prompt_file"]) if cfg.get("report_prompt_file") else None
    snapshots = report.SnapshotStore(cfg["reports_dir"]) if report_prompt else None
    # one report at a time, a second request gets 409
    report_lock = threading.Lock()
    usage_store = usage.UsageStore(cfg["usage_file"]) if cfg.get("usage_file") else None

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, body=None):
            data = json.dumps(body or {}, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/usage":
                return self.reply(200, usage_store.snapshot() if usage_store else {})
            self.reply(404)

        def read_json(self):
            length = int(self.headers.get("Content-Length", 0))
            if length < 0:
                return 400, None
            if length > MAX_BODY:
                return 413, None
            return None, json.loads(self.rfile.read(length))

        def do_report(self):
            if not report_prompt:
                return self.reply(404)
            try:
                error, req = self.read_json()
            except ValueError:
                return self.reply(400)
            if error:
                return self.reply(error)
            if not isinstance(req, dict) or not isinstance(req.get("digest"), dict):
                return self.reply(400)
            if not report_lock.acquire(blocking=False):
                return self.reply(409)
            try:
                result = report.run(
                    usage.Counted(backend, usage_store, "report", None), snapshots, req["digest"], report_prompt, cfg["report_timeout"], datetime.now(timezone.utc)
                )
            except (BackendError, ValueError) as e:
                log.warning("weekly report failed: %s", e)
                return self.reply(502, {"error": str(e)[:200]})
            finally:
                report_lock.release()
            log.info("weekly report written")
            self.reply(200, result)

        def do_POST(self):
            if self.path == "/report":
                return self.do_report()
            if self.path == "/sessions/reset":
                cleared = store.clear()
                if hasattr(backend, "pool"):
                    backend.pool.close()
                log.info("sessions reset: %d", cleared)
                return self.reply(200, {"cleared": cleared})
            if self.path != "/converse":
                return self.reply(404)
            try:
                length = int(self.headers.get("Content-Length", 0))
                if length < 0:
                    return self.reply(400)
                if length > MAX_BODY:
                    return self.reply(413)
                req = json.loads(self.rfile.read(length))
            except ValueError:
                return self.reply(400)
            if not valid_request(req):
                return self.reply(400)
            prompt = system_prompt + (home.get() if home else "")
            timeout = req.get("timeout")
            if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not 0 < timeout <= max_timeout:
                timeout = cfg["timeout"]
            args = (backend, store, req, prompt, timeout, cfg["debug_log"], people, scopes, usage_store)
            if req.get("stream"):
                return self.reply_stream(converse_stream(*args))
            self.reply(200, converse(*args))

        def reply_stream(self, events):
            # no length: HTTP/1.0, the end of the connection ends the answer
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.end_headers()
            with closing(events):
                try:
                    for event in events:
                        if event is not None:
                            self.wfile.write(json.dumps(event, ensure_ascii=False).encode() + b"\n")
                        elif self.client_gone():
                            log.info("stopped by the client")
                            return
                except (BrokenPipeError, ConnectionResetError):
                    log.info("stopped by the client")

        def client_gone(self):
            try:
                readable, _, _ = select.select([self.connection], [], [], 0)
                return bool(readable) and self.connection.recv(1, socket.MSG_PEEK) == b""
            except OSError:
                return True

        def log_message(self, *args):
            pass

    return Handler


class UnixHTTPServer(ThreadingMixIn, UnixStreamServer):
    daemon_threads = True

    def get_request(self):
        conn, _ = super().get_request()
        # BaseHTTPRequestHandler expects a (host, port) address
        return conn, ("unix", 0)


def make_server(listen, handler, group=None):
    if listen.startswith("unix:"):
        path = listen[len("unix:"):]
        if os.path.exists(path):
            os.unlink(path)
        old_umask = os.umask(0o117)
        try:
            server = UnixHTTPServer(path, handler)
        finally:
            os.umask(old_umask)
        if group:
            os.chown(path, -1, grp.getgrnam(group).gr_gid)
        return server
    host, port = listen.rsplit(":", 1)
    return ThreadingHTTPServer((host, int(port)), handler)


def load_text(path):
    with open(path) as f:
        return f.read()


def load_system_prompt(cfg):
    return load_text(cfg["system_prompt_file"])


def describe_home(config):
    name = config.get("location_name")
    if not name:
        return ""
    where = ", ".join(str(x) for x in (name, config.get("country")) if x)
    text = f"\nThe owner's home location: {where}"
    if config.get("address"):
        text += f", address {config['address']}"
    lat, lon = config.get("latitude"), config.get("longitude")
    if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
        # about 100 m, enough for weather and places nearby
        text += f", coordinates {lat:.3f}, {lon:.3f}"
    if config.get("time_zone"):
        text += f", time zone {config['time_zone']}"
    return text + "\n"


class HomeLocation:
    """The home's name, place and street address from HA, so the public repo has no address.

    Read again every hour; when HA can't answer, the last known text is used
    """

    def __init__(self, url, token_file, address_url=None, ttl=3600, fetch=None, clock=time.monotonic):
        self.url, self.token_file, self.address_url = url, token_file, address_url
        self.ttl, self.clock = ttl, clock
        self.fetch = fetch or self.fetch_config
        self.text, self.read_at = "", None

    def fetch_config(self):
        with open(self.token_file) as f:
            token = f.read().strip()

        def get(url):
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
            with urllib.request.urlopen(req, timeout=2) as resp:
                return json.load(resp)

        config = get(self.url)
        if self.address_url and isinstance(config, dict):
            # the street address is a UI helper in HA, an entity of its own
            try:
                state = get(self.address_url).get("state")
            except urllib.error.HTTPError:
                state = None
            if state and state not in ("unknown", "unavailable"):
                config["address"] = state
        return config

    def get(self):
        now = self.clock()
        if self.read_at is not None and now - self.read_at < self.ttl:
            return self.text
        try:
            config = self.fetch()
            self.text = describe_home(config) if isinstance(config, dict) else ""
        except (OSError, ValueError) as e:
            log.warning("home location not read: %s", type(e).__name__)
            return self.text
        self.read_at = now
        return self.text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    with open(parser.parse_args().config) as f:
        cfg = json.load(f)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    system_prompt = load_system_prompt(cfg)
    home = (
        HomeLocation(cfg["ha_config_url"], cfg["ha_token_file"], cfg.get("ha_address_url"))
        if cfg.get("ha_config_url")
        else None
    )
    backend = make_backend(cfg)
    threading.Thread(target=warm.keep_fresh, args=(backend.pool,), daemon=True).start()
    server = make_server(cfg["listen"], make_handler(cfg, backend, system_prompt, home), cfg.get("socket_group"))
    log.info("listening on %s, backend %s", cfg["listen"], cfg["backend"])
    server.serve_forever()


if __name__ == "__main__":
    main()
