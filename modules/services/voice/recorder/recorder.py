"""Saves voice samples from the Satellite1: a Wyoming speech-to-text server that never recognises anything.

HA's "Recording" pipeline uses it, and the Satellite1 uses that pipeline only while recording mode is on
(home-assistant/config/packages/voice_recording.yaml). Every answer is an empty text, so no command ever runs.
Outside recording mode it drops the sound. The samples stay in the state folder, each person has a folder.

HTTP on localhost: GET /status, POST /start {"person"}, POST /stop, POST /undo
"""

import argparse
import array
import asyncio
import json
import logging
import math
import os
import re
import threading
import time
import wave
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from wyoming.asr import Transcribe, Transcript
from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.info import AsrModel, AsrProgram, Attribution, Describe, Info
from wyoming.server import AsyncEventHandler, AsyncServer

log = logging.getLogger("voice-recorder")

RATE = 16000
MAX_SECONDS = 30
# recording ends by itself after this long without a new sample
IDLE_SECONDS = 15 * 60
STEP = RATE // 50
# a step this much over the room's quiet is speech
SPEECH_DB = 8
MIN_SPEECH = {"normal": 1.0, "whisper": 0.6, "wake": 2.0}
PERSON_RE = re.compile(r"[a-z]{1,20}")


def problem_with(pcm, kind):
    """What is wrong with a sample in a few words, None when it's good"""
    samples = array.array("h", pcm)
    levels = []
    for start in range(0, len(samples) - STEP + 1, STEP):
        part = samples[start:start + STEP]
        levels.append(10 * math.log10(max(sum(s * s for s in part) / STEP, 1)))
    if not levels:
        return "no sound"
    if sum(abs(s) >= 32700 for s in samples) > len(samples) / 200:
        return "too loud, a bit further from the Satellite1"
    quiet = sorted(levels)[len(levels) // 10]
    speech = sum(level >= quiet + SPEECH_DB for level in levels) * STEP / RATE
    return "too short or too quiet" if speech < MIN_SPEECH[kind] else None


class Store:
    def __init__(self, folder, phrases, people, clock=time.monotonic):
        self.folder = Path(folder)
        self.phrases = phrases
        self.people = people
        self.clock = clock
        self.lock = threading.Lock()
        self.person = None
        self.active_at = 0.0
        self.last = None

    def _recording(self):
        if self.person and self.clock() - self.active_at > IDLE_SECONDS:
            log.info("recording ended after %d min without a sample", IDLE_SECONDS // 60)
            self.person = None
        return self.person is not None

    def _path(self, person, phrase):
        return self.folder / person / f"{phrase['id']}.wav"

    def _missing(self, person):
        return [phrase for phrase in self.phrases if not self._path(person, phrase).exists()]

    def start(self, person):
        if person not in self.people:
            raise ValueError("unknown person")
        with self.lock:
            self.person, self.active_at, self.last = person, self.clock(), None
        log.info("recording started")

    def stop(self):
        with self.lock:
            self.person = self.last = None

    def recording(self):
        with self.lock:
            return self._recording()

    def add(self, pcm):
        with self.lock:
            if not self._recording():
                return
            self.active_at = self.clock()
            missing = self._missing(self.person)
            if not missing:
                return
            phrase = missing[0]
            seconds = round(len(pcm) / 2 / RATE, 1)
            problem = problem_with(pcm, phrase["kind"])
            self.last = {"id": phrase["id"], "seconds": seconds, "problem": problem}
            log.info("sample %s: %.1f s, %s", phrase["id"], seconds, problem or "saved")
            if problem:
                return
            path = self._path(self.person, phrase)
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            part = path.with_suffix(".part")
            with wave.open(str(part), "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(RATE)
                out.writeframes(pcm)
            os.replace(part, path)

    def undo(self):
        """Deletes the sample just saved, so its phrase comes again"""
        with self.lock:
            if self._recording() and self.last and not self.last["problem"]:
                phrase = next(p for p in self.phrases if p["id"] == self.last["id"])
                self._path(self.person, phrase).unlink(missing_ok=True)
                self.last = None
                self.active_at = self.clock()

    def status(self):
        with self.lock:
            recording = self._recording()
            missing = self._missing(self.person) if recording else []
            return {
                "recording": recording,
                "person": self.person,
                "total": len(self.phrases),
                "done": {person: len(self.phrases) - len(self._missing(person)) for person in self.people},
                "next": missing[0] if missing else None,
                "last": self.last,
            }


INFO = Info(asr=[AsrProgram(
    name="voice-recorder",
    description="Saves voice samples, recognises nothing",
    attribution=Attribution(name="frogswamp", url=""),
    installed=True,
    version="1",
    models=[AsrModel(
        name="recorder", description="Recorder", attribution=Attribution(name="frogswamp", url=""),
        installed=True, version="1", languages=["ru"],
    )],
)])


class Handler(AsyncEventHandler):
    def __init__(self, store, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.store = store
        self.pcm = None

    async def handle_event(self, event):
        if Describe.is_type(event.type):
            await self.write_event(INFO.event())
        elif Transcribe.is_type(event.type):
            pass
        elif AudioStart.is_type(event.type):
            start = AudioStart.from_event(event)
            good = (start.rate, start.width, start.channels) == (RATE, 2, 1)
            self.pcm = bytearray() if good and self.store.recording() else None
        elif AudioChunk.is_type(event.type):
            if self.pcm is not None and len(self.pcm) < MAX_SECONDS * RATE * 2:
                self.pcm += AudioChunk.from_event(event).audio
        elif AudioStop.is_type(event.type):
            pcm, self.pcm = self.pcm, None
            if pcm:
                try:
                    await asyncio.to_thread(self.store.add, bytes(pcm))
                except OSError as err:
                    log.error("sample not saved: %s", err)
            await self.write_event(Transcript(text="").event())
            return False
        return True


def make_http(store):
    class Http(BaseHTTPRequestHandler):
        def reply(self, code, body):
            data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply(200, store.status()) if self.path == "/status" else self.reply(404, {})

        def do_POST(self):
            try:
                if self.path == "/start":
                    length = min(int(self.headers.get("Content-Length", 0)), 1000)
                    store.start(json.loads(self.rfile.read(length))["person"])
                elif self.path == "/stop":
                    store.stop()
                elif self.path == "/undo":
                    store.undo()
                else:
                    return self.reply(404, {})
            except (ValueError, KeyError, TypeError):
                return self.reply(400, {})
            self.reply(200, store.status())

        def log_message(self, *args):
            pass

    return Http


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--uri", required=True)
    parser.add_argument("--http-port", type=int, required=True)
    parser.add_argument("--folder", required=True)
    parser.add_argument("--phrases", required=True)
    parser.add_argument("--person", action="append", required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not all(PERSON_RE.fullmatch(person) for person in args.person):
        parser.error("a person is a short lowercase word")
    store = Store(args.folder, json.loads(Path(args.phrases).read_text()), args.person)
    http = ThreadingHTTPServer(("127.0.0.1", args.http_port), make_http(store))
    threading.Thread(target=http.serve_forever, daemon=True).start()
    log.info("ready")
    await AsyncServer.from_uri(args.uri).run(partial(Handler, store))


if __name__ == "__main__":
    asyncio.run(main())
