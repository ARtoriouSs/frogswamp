"""Claude processes that are started before the question comes. Starting Claude, reading the session and connecting
to HA's tools takes most of a second, so after each answer the next process for that session waits already"""

import json
import logging
import os
import queue
import signal
import subprocess
import tempfile
import threading
import time
from contextlib import suppress

log = logging.getLogger("voice-bridge")

# each takes about 250 MB
LIMIT = 2
# an older one is started anew: its date, its HA connection and its credentials get old
MAX_AGE = 600
REFRESH_SECONDS = 30


class ClaudeProcess:
    """One `claude` run: its output lines come in a queue, None is the end"""

    def __init__(self, popen, args, cwd, env):
        self.errors = tempfile.TemporaryFile("w+")
        try:
            self.process = popen(
                args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self.errors,
                text=True,
                cwd=cwd,
                env=env,
                # its children are stopped with it
                start_new_session=True,
            )
        except BaseException:
            self.errors.close()
            raise
        self.lines = queue.Queue()
        try:
            threading.Thread(target=self._read, daemon=True).start()
        except RuntimeError as e:
            self.stop()
            raise OSError("no thread for Claude's output") from e

    def _read(self):
        with self.process.stdout:
            for line in self.process.stdout:
                self.lines.put(line)
        self.lines.put(None)

    def send(self, text):
        """The whole input, in the background: a long prompt doesn't fit in the pipe at once"""
        threading.Thread(target=self._write, args=(text,), daemon=True).start()

    def _write(self, text):
        with suppress(OSError, ValueError):
            with self.process.stdin:
                self.process.stdin.write(text)

    def alive(self):
        return self.process.poll() is None

    def error_text(self):
        self.errors.seek(0)
        return self.errors.read()

    def stop(self, grace=0):
        try:
            self.process.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            with suppress(ProcessLookupError):
                os.killpg(self.process.pid, signal.SIGKILL)
            self.process.wait()
        self.errors.close()


class WarmPool:
    """Waiting processes by session. Each serves one question, and only one with exactly its arguments (speaker,
    rules, session). Whoever adds a message to a session another way must drop its process: it has read the old one"""

    def __init__(self, start, limit=LIMIT, max_age=MAX_AGE, clock=time.monotonic):
        self.start = start
        self.limit = limit
        self.max_age = max_age
        self.clock = clock
        self.entries = {}
        # when each session was last used, a refresh doesn't count
        self.used = {}
        # goes up at every close, so an answer that began before it doesn't prepare a process after it
        self.generation = 0
        self.guard = threading.Lock()

    def prepare(self, session, args, generation=None):
        with self.guard:
            if generation not in (None, self.generation):
                return
            self._drop(session)
            while len(self.entries) >= self.limit:
                self._drop(min(self.entries, key=self.used.get))
            self.used[session] = self.clock()
            self._add(session, args)

    def take(self, session, args):
        """The waiting process, or None"""
        with self.guard:
            process, its_args, _ = self.entries.get(session, (None, None, None))
            if process and its_args == args and process.alive():
                del self.entries[session], self.used[session]
                return process
            self._drop(session)
            return None

    def drop(self, session):
        with self.guard:
            self._drop(session)

    def refresh(self):
        with self.guard:
            for session, (process, args, since) in list(self.entries.items()):
                if not process.alive():
                    self._drop(session)
                elif self.clock() - since > self.max_age:
                    used = self.used[session]
                    self._drop(session)
                    self.used[session] = used
                    self._add(session, args)

    def close(self):
        with self.guard:
            self.generation += 1
            for session in list(self.entries):
                self._drop(session)

    def waiting(self):
        with self.guard:
            return len(self.entries)

    def _add(self, session, args):
        try:
            self.entries[session] = (self.start(args), args, self.clock())
        except OSError as e:
            self.used.pop(session, None)
            log.warning("no waiting Claude process: %s", type(e).__name__)

    def _drop(self, session):
        entry = self.entries.pop(session, None)
        self.used.pop(session, None)
        if entry:
            entry[0].stop()


def keep_fresh(pool):
    """Runs for as long as the bridge"""
    while True:
        time.sleep(REFRESH_SECONDS)
        try:
            pool.refresh()
        except Exception:
            log.exception("refreshing the waiting Claude processes failed")


def input_line(blocks):
    """One user turn for --input-format stream-json"""
    return json.dumps({"type": "user", "message": {"role": "user", "content": blocks}}) + "\n"
