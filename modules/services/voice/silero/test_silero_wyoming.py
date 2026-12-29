import asyncio

from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.error import Error
from wyoming.info import Describe, Info
from wyoming.tts import (
    Synthesize, SynthesizeChunk, SynthesizeStart, SynthesizeStop, SynthesizeStopped, SynthesizeVoice
)

import silero_wyoming


class FakeEngine:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def pcm(self, text, speaker):
        if self.fail:
            raise RuntimeError("boom")
        self.calls.append((text, speaker))
        return b"\x01\x00" * 3000


class Recorder(silero_wyoming.Handler):
    def __init__(self, engine):
        super().__init__(silero_wyoming.make_info("v5_6_ru"), engine, "xenia", None, None)
        self.events = []

    async def write_event(self, event):
        self.events.append(event)


def run(handler, event):
    return asyncio.run(handler.handle_event(event))


def test_describe_lists_russian_voices():
    h = Recorder(FakeEngine())
    run(h, Describe().event())
    info = Info.from_event(h.events[0])
    assert [v.name for v in info.tts[0].voices] == list(silero_wyoming.SPEAKERS)
    assert all(v.languages == ["ru"] for v in info.tts[0].voices)


def test_synthesize_speaks_normalized_sentences():
    engine = FakeEngine()
    h = Recorder(engine)
    run(h, Synthesize(text="На улице -5°. Заряд 52%").event())
    assert engine.calls == [("На улице минус пять градусов.", "xenia"), ("Заряд пятьдесят два процентов.", "xenia")]
    types = [e.type for e in h.events]
    assert AudioStart.is_type(types[0]) and AudioStop.is_type(types[-1])
    chunks = [AudioChunk.from_event(e) for e in h.events if AudioChunk.is_type(e.type)]
    assert sum(len(c.audio) for c in chunks) == 2 * 6000
    assert all(c.rate == 24000 and c.width == 2 for c in chunks)


def test_voice_from_request_or_default():
    engine = FakeEngine()
    h = Recorder(engine)
    run(h, Synthesize(text="Привет", voice=SynthesizeVoice(name="aidar")).event())
    run(h, Synthesize(text="Привет", voice=SynthesizeVoice(name="ru_RU-irina-medium")).event())
    assert [c[1] for c in engine.calls] == ["aidar", "xenia"]


def test_failure_sends_error():
    h = Recorder(FakeEngine(fail=True))
    run(h, Synthesize(text="Привет").event())
    assert any(Error.is_type(e.type) for e in h.events)


def stream(handler, *texts, voice=None):
    """What HA sends: the pieces, the whole text again, the end"""
    run(handler, SynthesizeStart(voice=voice).event())
    for text in texts:
        run(handler, SynthesizeChunk(text=text).event())
    run(handler, Synthesize(text="".join(texts), voice=voice).event())
    run(handler, SynthesizeStop().event())


def test_stream_speaks_each_sentence_once():
    engine = FakeEngine()
    h = Recorder(engine)
    stream(h, "Первая фраза.", " Вторая", " фраза.", voice=SynthesizeVoice(name="aidar"))
    assert engine.calls == [("Первая фраза.", "aidar"), ("Вторая фраза.", "aidar")]
    kinds = [e.type for e in h.events if not AudioChunk.is_type(e.type)]
    assert len(kinds) == 3
    assert AudioStart.is_type(kinds[0]) and AudioStop.is_type(kinds[1]) and SynthesizeStopped.is_type(kinds[2])


def test_stream_speaks_before_the_next_piece():
    engine = FakeEngine()
    h = Recorder(engine)
    run(h, SynthesizeStart().event())
    run(h, SynthesizeChunk(text="Первая фраза.").event())
    assert engine.calls == [("Первая фраза.", "xenia")]
    assert any(AudioChunk.is_type(e.type) for e in h.events)


def test_stream_keeps_a_split_number_and_the_rest():
    engine = FakeEngine()
    stream(Recorder(engine), "Сейчас 26.", "7 °C. Тепло")
    assert [text for text, _ in engine.calls] == ["Сейчас двадцать шесть и семь градусов.", "Тепло."]


def test_stream_failure_then_a_normal_request():
    engine = FakeEngine(fail=True)
    h = Recorder(engine)
    stream(h, "Первая.", " Вторая.")
    assert sum(Error.is_type(e.type) for e in h.events) == 1
    engine.fail = False
    run(h, Synthesize(text="Привет").event())
    stream(h, "Снова.")
    assert [text for text, _ in engine.calls] == ["Привет.", "Снова."]
