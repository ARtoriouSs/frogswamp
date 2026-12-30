import array
import asyncio
import http.client
import json
import math
import threading
import wave
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from wyoming.asr import Transcribe, Transcript
from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.info import Describe, Info

import recorder

PHRASES = [{"id": "normal-01", "kind": "normal", "text": "Раз", "hint": ""},
           {"id": "whisper-01", "kind": "whisper", "text": "Два", "hint": ""}]


def tone(seconds, level):
    return array.array("h", [int(level * math.sin(i / 5)) for i in range(int(seconds * 16000))]).tobytes()


SPEECH = tone(0.5, 20) + tone(2, 3000) + tone(0.5, 20)


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


@pytest.fixture
def store(tmp_path):
    return recorder.Store(tmp_path, PHRASES, ["owner", "partner"], Clock())


def listen(store, pcm, rate=16000):
    """What HA's speech-to-text gets back for this sound"""
    events = []

    class Fake(recorder.Handler):
        def __init__(self):
            self.store, self.pcm = store, None

        async def write_event(self, event):
            events.append(event)

    async def run():
        handler = Fake()
        await handler.handle_event(Transcribe(language="ru").event())
        await handler.handle_event(AudioStart(rate, 2, 1).event())
        for i in range(0, len(pcm), 2048):
            await handler.handle_event(AudioChunk(rate, 2, 1, pcm[i:i + 2048]).event())
        await handler.handle_event(AudioStop().event())

    asyncio.run(run())
    return [Transcript.from_event(event).text for event in events]


def files(store):
    return sorted(str(p.relative_to(store.folder)) for p in store.folder.rglob("*") if p.is_file())


def test_saves_nothing_outside_recording_mode(store):
    assert listen(store, SPEECH) == [""] and files(store) == []


def test_saves_a_sample_and_never_gives_a_text(store):
    store.start("owner")
    assert store.status()["next"]["id"] == "normal-01"
    assert listen(store, SPEECH) == [""]
    assert files(store) == ["owner/normal-01.wav"]
    with wave.open(str(store.folder / "owner/normal-01.wav")) as saved:
        assert (saved.getframerate(), saved.getnchannels(), saved.getsampwidth()) == (16000, 1, 2)
        assert saved.readframes(10**6) == SPEECH
    status = store.status()
    assert status["done"] == {"owner": 1, "partner": 0} and status["next"]["id"] == "whisper-01"
    assert status["last"] == {"id": "normal-01", "seconds": 3.0, "problem": None}


@pytest.mark.parametrize("pcm,problem", [
    (tone(3, 20), "too short"), (tone(1, 20) + tone(0.3, 3000) + tone(1, 20), "too short"), (tone(3, 60000 // 2 + 2766), "too loud"),
])
def test_a_bad_sample_is_asked_again(store, pcm, problem):
    store.start("owner")
    if problem == "too loud":
        pcm = array.array("h", [32767, -32768] * 24000).tobytes()
    listen(store, pcm)
    assert files(store) == [] and problem in store.status()["last"]["problem"]
    assert store.status()["next"]["id"] == "normal-01"


def test_a_whisper_is_loud_enough(store):
    assert recorder.problem_with(tone(0.5, 10) + tone(1.5, 45) + tone(0.5, 10), "whisper") is None


def test_undo_only_deletes_the_last_sample(store):
    store.start("owner")
    listen(store, SPEECH)
    listen(store, SPEECH)
    store.undo()
    store.undo()
    assert files(store) == ["owner/normal-01.wav"] and store.status()["next"]["id"] == "whisper-01"


def test_nothing_is_overwritten_when_all_is_done(store):
    store.start("partner")
    for _ in range(3):
        listen(store, SPEECH)
    assert files(store) == ["partner/normal-01.wav", "partner/whisper-01.wav"]
    assert store.status()["next"] is None


def test_ends_by_itself(store):
    store.start("owner")
    store.clock.now = 800
    listen(store, SPEECH)
    store.clock.now = 1600
    assert store.status()["recording"]
    store.clock.now = 1701
    listen(store, SPEECH)
    assert files(store) == ["owner/normal-01.wav"] and not store.status()["recording"]


def test_other_sound_formats_are_dropped(store):
    store.start("owner")
    assert listen(store, SPEECH, rate=48000) == [""] and files(store) == []


def test_describe():
    assert Info.from_event(recorder.INFO.event()).asr[0].models[0].languages == ["ru"]
    assert Describe.is_type(Describe().event().type)


def test_http(store):
    server = ThreadingHTTPServer(("127.0.0.1", 0), recorder.make_http(store))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def call(method, path, body=None):
        client = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        client.request(method, path, json.dumps(body) if body is not None else None)
        response = client.getresponse()
        return response.status, json.loads(response.read())

    try:
        assert call("GET", "/status")[1]["recording"] is False
        assert call("POST", "/start", {"person": "../etc"})[0] == 400
        assert call("POST", "/start", [])[0] == 400
        assert call("POST", "/start", {"person": "partner"})[1]["person"] == "partner"
        assert call("POST", "/stop")[1]["recording"] is False
        assert call("POST", "/other")[0] == 404
    finally:
        server.shutdown()


def test_the_real_phrases():
    phrases = json.loads((Path(__file__).parent / "phrases.json").read_text())
    kinds = [p["kind"] for p in phrases]
    assert [kinds.count(k) for k in ("normal", "whisper", "wake")] == [30, 15, 12]
    assert len({p["id"] for p in phrases}) == 57 and set(kinds) == set(recorder.MIN_SPEECH)
    # HA cuts a state's text at 255 characters, the card shows attributes, still keep them short
    assert all(len(p["text"]) < 120 and p["hint"] for p in phrases)
