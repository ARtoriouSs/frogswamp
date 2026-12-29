"""Voice bridge: text from Home Assistant's voice pipeline in, a short spoken answer out.

POST /converse {"text", "language", "earlier", "speaker", "channel", "reply", "attachments", "timeout"} -> {"speech", "ok"}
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
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import ThreadingMixIn, UnixStreamServer
from datetime import datetime, timezone
from typing import NamedTuple

import report
import usage

log = logging.getLogger("voice-bridge")

LANGUAGES = ("ru", "en")
ATTACHMENT_TYPES = ("image/jpeg", "image/png", "image/webp", "application/pdf")
MAX_ATTACHMENTS = 1
MAX_ATTACHMENT_BASE64 = 14 * 1024 * 1024
# one attachment plus the JSON around it
MAX_BODY = 16 * 1024 * 1024
ERROR_SPEECH = {
    "ru": "Claude сейчас недоступен",
    "en": "Claude is not available right now",
}
URL_RE = re.compile(r"https?://\S+")
# the web search tool asks for a sources list at the end, it makes no sense in speech
SOURCES_RE = re.compile(r"^\s*(?:Sources|Источники)\s*:.*", re.MULTILINE | re.DOTALL | re.IGNORECASE)
MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)?")
LIST_MARK_RE = re.compile(r"^\s*(?:[-•]|\d+\.)\s+", re.MULTILINE)
MARKDOWN_RE = re.compile(r"[*_#`>]")
REPLY_KINDS = ("speech", "text")
# an unknown voice or HA user is a guest until voice ID can tell people apart
UNKNOWN_SPEAKER = {"role": "guest", "name": "", "key": "guest:voice"}
# someone at the voice satellite while guest mode is off; HA decides that (claude_bridge/identity.py)
HOUSEHOLD_SPEAKER = {"role": "home", "name": "household member", "key": "home:voice"}
# don't start Claude with less time than this, HA would give up before the answer
MIN_RUN_SECONDS = 3
SESSION_LOST = "No conversation found"


class Reply(NamedTuple):
    text: str
    session_id: str | None
    # the tokens it used (usage.from_result), None when the result had no usage
    usage: dict | None = None


class BackendError(Exception):
    pass


class SessionLost(BackendError):
    """The backend doesn't know the session any more; only this error is safe to retry"""


def normalize_language(lang):
    base = (lang or "").split("-")[0].lower()
    return base if base in LANGUAGES else "en"


def error_speech(language):
    return ERROR_SPEECH[normalize_language(language)]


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


def sanitize_speech(text, limit=600):
    text = SOURCES_RE.sub("", text)
    text = MD_LINK_RE.sub(r"\1", text)
    text = URL_RE.sub("", text)
    text = LIST_MARK_RE.sub("", text)
    text = MARKDOWN_RE.sub("", text)
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(c) for c in ".!?")
    return cut[: end + 1] if end > 0 else cut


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
    def __init__(self, cfg, run=subprocess.run):
        self.cfg = cfg
        self.run = run

    # `--input-format stream-json` works only with `--output-format stream-json`, and `-p` needs
    # `--verbose` for that output (checked in claude-code 2.1.223, its --help names the first rule only)
    # Input is one JSON line per user turn: {"type":"user","message":{"role":"user","content":[blocks]}}
    # no_tools: the weekly report, Claude only reads the text it gets. No MCP config with
    # --strict-mcp-config means no MCP servers, and --tools "" turns the built-in tools off
    def args(self, system_prompt, session_id, stream=False, deny=(), no_tools=False):
        c = self.cfg
        formats = ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"] if stream \
            else ["--output-format", "json"]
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
        return json.dumps({"type": "user", "message": {"role": "user", "content": blocks}}) + "\n"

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
            raise BackendError("timeout")
        if SESSION_LOST in done.stdout or SESSION_LOST in done.stderr:
            raise SessionLost("session lost")
        try:
            out = self.parse_output(done.stdout, stream)
        except ValueError:
            raise BackendError(f"exit {done.returncode}, no JSON")
        used = usage.from_result(out)
        if out.get("is_error") or not out.get("result"):
            error = BackendError(out.get("subtype") or "error result")
            # a failed run used tokens too, usage.Counted records them
            error.usage = used
            raise error
        return Reply(out["result"], out.get("session_id"), used)


BACKENDS = {"claude-code": ClaudeCodeBackend}


def make_backend(cfg):
    name = cfg.get("backend")
    if name not in BACKENDS:
        raise ValueError(f"unknown backend {name!r}")
    return BACKENDS[name](cfg[name])


def converse(backend, store, req, system_prompt, timeout, debug_log=False, people=None, scopes=None, usage_store=None):
    """`timeout` is the whole budget: waiting for a busy session counts too, so HA gets an answer in time"""
    language = normalize_language(req.get("language"))
    speaker = resolve_speaker(req.get("speaker"), people or {})
    conv_id = session_key(speaker)
    # a satellite's name as the channel is voice, "assist" is typed in HA (the dashboard's Assist)
    channel = req.get("channel")
    source = "telegram" if channel == "telegram" else ("assist" if channel in (None, "", "assist") else "voice")
    backend = usage.Counted(backend, usage_store, source, speaker["role"])
    as_text = req.get("reply") == "text"
    attachments = req.get("attachments") or ()
    prompt = build_prompt(req["text"], language, req.get("earlier") or [], req.get("reply", "speech"))
    # no scopes configured means no limits
    scope = scope_for(speaker["role"], scopes) if scopes else {"name": "admin", "rules": [], "deny": []}
    # in the system prompt, so the user's own text can't pretend to be someone else or drop the rules
    parts = [system_prompt, rules_block(scope), speaking_line(speaker, req.get("channel"))]
    system_prompt = "\n\n".join(part for part in parts if part)
    started = time.monotonic()

    def left():
        return timeout - (time.monotonic() - started)

    def fail(error):
        log.warning("lang=%s ok=False %.1fs error=%s", language, time.monotonic() - started, error)
        return {"speech": error_speech(language), "ok": False}

    lock = store.lock(conv_id)
    if not lock.acquire(timeout=max(0, timeout - MIN_RUN_SECONDS)):
        return fail("busy")
    try:
        session_id = store.get(conv_id)
        try:
            try:
                reply = backend.ask(prompt, system_prompt, session_id, left(), attachments, scope["deny"])
            except SessionLost:
                if left() < MIN_RUN_SECONDS:
                    raise
                # nothing ran in a lost session, so asking again is safe
                reply = backend.ask(prompt, system_prompt, None, left(), attachments, scope["deny"])
        except BackendError as e:
            return fail(e)
        store.put(conv_id, reply.session_id)
    finally:
        lock.release()
    speech = format_text(reply.text) if as_text else sanitize_speech(reply.text)
    if not speech:
        return fail("empty answer")
    log.info("lang=%s ok=True %.1fs", language, time.monotonic() - started)
    if debug_log:
        log.info("text=%r speech=%r", req["text"], speech)
    return {"speech": speech, "ok": True}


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
            self.reply(200, converse(
                backend, store, req, prompt, timeout, cfg["debug_log"], people, scopes, usage_store
            ))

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
    server = make_server(
        cfg["listen"], make_handler(cfg, make_backend(cfg), system_prompt, home), cfg.get("socket_group")
    )
    log.info("listening on %s, backend %s", cfg["listen"], cfg["backend"])
    server.serve_forever()


if __name__ == "__main__":
    main()
