"""Wyoming TTS server for Silero's Russian voices, so HA can use it like Piper

The model file is a torch package with Silero's own code inside; it runs in a sandboxed service
without network access (see default.nix)
"""

import argparse
import asyncio
import logging
import re
import threading
from functools import partial

from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.error import Error
from wyoming.event import Event
from wyoming.info import Attribution, Describe, Info, TtsProgram, TtsVoice
from wyoming.server import AsyncEventHandler, AsyncServer
from wyoming.tts import Synthesize, SynthesizeChunk, SynthesizeStart, SynthesizeStop, SynthesizeStopped

from ru_text import sentences

log = logging.getLogger("wyoming-silero")

SPEAKERS = ("aidar", "baya", "kseniya", "xenia", "eugene")
RATE = 24000
WIDTH = 2
SAMPLES_PER_CHUNK = 2048
# the end of a whole sentence; at the very end of the text so far, "26." may still become "26.7"
SENTENCE_END_RE = re.compile(r"[.!?…]+[»\")]*\s|(?<!\d)[.!?…]+[»\")]*$")
ATTRIBUTION = Attribution(name="Silero", url="https://github.com/snakers4/silero-models")


class Silero:
    def __init__(self, path, threads):
        import torch

        self.torch = torch
        torch.set_num_threads(threads)
        self.model = torch.package.PackageImporter(path).load_pickle("tts_models", "model")
        self.model.to(torch.device("cpu"))
        # one synthesis at a time, they would only fight for the same cores
        self.lock = threading.Lock()

    def pcm(self, text, speaker):
        with self.lock, self.torch.inference_mode():
            audio = self.model.apply_tts(text=text, speaker=speaker, sample_rate=RATE)
        return (audio.clamp(-1, 1) * 32767).to(self.torch.int16).numpy().tobytes()


def make_info(model_name):
    return Info(tts=[TtsProgram(
        name="silero",
        description=f"Silero {model_name}",
        attribution=ATTRIBUTION,
        installed=True,
        version=model_name,
        voices=[
            TtsVoice(name=s, description=s, attribution=ATTRIBUTION, installed=True, version=None, languages=["ru"])
            for s in SPEAKERS
        ],
        supports_synthesize_streaming=True,
    )])


class Handler(AsyncEventHandler):
    def __init__(self, info, engine, default_voice, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.info_event = info.event()
        self.engine = engine
        self.default_voice = default_voice
        # a streamed request: its voice, the text not spoken yet and whether it failed
        self.stream_voice = None
        self.pending = ""
        self.failed = False

    async def handle_event(self, event: Event) -> bool:
        if Describe.is_type(event.type):
            await self.write_event(self.info_event)
            return True
        try:
            if SynthesizeStart.is_type(event.type):
                self.stream_voice = self.pick_voice(SynthesizeStart.from_event(event).voice)
                self.pending, self.failed = "", False
                await self.start()
            elif SynthesizeChunk.is_type(event.type):
                await self.feed(SynthesizeChunk.from_event(event).text)
            elif SynthesizeStop.is_type(event.type):
                await self.finish()
            # inside a stream HA sends the whole text once more, for servers that can't stream
            elif Synthesize.is_type(event.type) and self.stream_voice is None:
                synthesize = Synthesize.from_event(event)
                await self.start()
                await self.speak(synthesize.text, self.pick_voice(synthesize.voice))
                await self.write_event(AudioStop().event())
        except Exception as e:
            log.exception("synthesis failed")
            self.failed = True
            await self.write_event(Error(text=str(e), code=type(e).__name__).event())
        return True

    def pick_voice(self, voice):
        return voice.name if voice and voice.name in SPEAKERS else self.default_voice

    async def feed(self, text):
        if self.stream_voice is None or self.failed:
            return
        self.pending += text
        ends = [match.end() for match in SENTENCE_END_RE.finditer(self.pending)]
        if ends:
            ready, self.pending = self.pending[:ends[-1]], self.pending[ends[-1]:]
            await self.speak(ready, self.stream_voice)

    async def finish(self):
        voice, self.stream_voice = self.stream_voice, None
        if voice is None or self.failed:
            return
        await self.speak(self.pending, voice)
        await self.write_event(AudioStop().event())
        await self.write_event(SynthesizeStopped().event())

    async def start(self):
        await self.write_event(AudioStart(rate=RATE, width=WIDTH, channels=1).event())

    async def speak(self, text, voice):
        loop = asyncio.get_running_loop()
        # sentence by sentence, so HA can start playing before the whole answer is ready
        for sentence in sentences(text):
            pcm = await loop.run_in_executor(None, self.engine.pcm, sentence, voice)
            step = SAMPLES_PER_CHUNK * WIDTH
            for i in range(0, len(pcm), step):
                await self.write_event(AudioChunk(rate=RATE, width=WIDTH, channels=1, audio=pcm[i:i + step]).event())


async def run(args):
    engine = Silero(args.model, args.threads)
    log.info("model loaded, listening on %s", args.uri)
    server = AsyncServer.from_uri(args.uri)
    await server.run(partial(Handler, make_info(args.model_name), engine, args.voice))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--uri", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--model-name", default="v5_6_ru")
    parser.add_argument("--voice", default="xenia", choices=SPEAKERS)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
