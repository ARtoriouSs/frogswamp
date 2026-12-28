"""Music Assistant's music for the Twinkly tree. A Sendspin client without sound: it joins the group that plays, gets
the spectrum and the beats ahead of time and sends each one to twinkly-stream over UDP when it is heard.

Runs from Music Assistant's own image, so aiosendspin always matches the server"""

import argparse
import asyncio
import contextlib
import logging
import os
import signal
import socket
import sys
from pathlib import Path

from aiosendspin.client import SendspinClient
from aiosendspin.models.types import MediaCommand, PlaybackStateType, Roles
from aiosendspin.models.visualizer import (
    ClientHelloVisualizerSpectrum,
    ClientHelloVisualizerSupport,
    VisualizerStatePayload,
)
from aiosendspin.noise.keys import Identity
from aiosendspin.noise.trust_store import FileClientPairingStore

from feed_core import Levels, Playing, Timeline, message

log = logging.getLogger("music-feed")

BANDS = 8  # EQ_BANDS in twinkly_stream.py
FPS = 25
IDLE = 1.0
RETRY = 5.0
JOIN_EVERY = 3.0


def load_identity(path):
    if path.exists():
        return Identity.from_private_bytes(path.read_bytes())
    identity = Identity.generate()
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(identity.private_bytes)
    return identity


class Feed:
    def __init__(self, client, delay_ms):
        self.client = client
        self.delay_us = delay_ms * 1000
        self.levels = Levels()
        self.timeline = Timeline()
        self.playing = Playing()
        self.has_beats = False
        self.disconnected = asyncio.Event()
        client.add_group_update_listener(self.on_group)
        client.add_visualizer_listener(self.on_frames)
        client.add_stream_start_listener(self.on_stream_start)
        client.add_stream_end_listener(self.on_stream_over)
        client.add_stream_clear_listener(self.on_stream_over)
        client.add_disconnect_listener(self.disconnected.set)

    def on_group(self, update):
        if update.playback_state is not None:
            self.playing.group(update.playback_state is PlaybackStateType.PLAYING)

    def on_stream_start(self, start):
        if start.payload.visualizer:
            self.has_beats = "beat" in start.payload.visualizer.types

    def on_stream_over(self, _roles):
        self.timeline.clear()
        self.playing.stream_over()

    def on_frames(self, frames):
        for frame in frames:
            due = self.client.compute_play_time(frame.timestamp_us) + self.delay_us
            self.playing.frame(due)
            if frame.spectrum is not None:
                self.timeline.add(due, "levels", self.levels.update(frame.spectrum, due))
            elif frame.is_downbeat is not None:
                self.timeline.add(due, "downbeat" if frame.is_downbeat else "beat", True)
            # Without the track's analysis there are no beats, only the moments the sound gets louder
            elif frame.peak_strength is not None and not self.has_beats:
                self.timeline.add(due, "beat", True)

    def reset(self):
        self.playing.reset()
        self.timeline.clear()
        self.has_beats = False
        self.disconnected.clear()

    async def send(self, address):
        """To the tree: often while music plays, else only a sign of life"""
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            was_playing = False
            while True:
                now = self.client.now_us()
                playing = self.playing.value(now)
                if playing != was_playing:
                    log.info("music %s", "plays" if playing else "stopped")
                    was_playing = playing
                with contextlib.suppress(OSError):
                    sender.sendto(message(playing, self.timeline.take(now)), address)
                await asyncio.sleep(1 / FPS if self.playing.group_playing else IDLE)

    async def join(self):
        """Switch goes to the next group that plays, so never while ours does"""
        while True:
            await asyncio.sleep(JOIN_EVERY)
            if not self.playing.group_playing:
                # ValueError: the server hasn't told yet what it can do
                with contextlib.suppress(ValueError, RuntimeError):
                    await self.client.send_group_command(MediaCommand.SWITCH)

    async def stay_connected(self, url):
        error_logged = False
        while True:
            self.reset()
            try:
                await self.client.connect(url)
                log.info("connected to Music Assistant")
                error_logged = False
                await self.disconnected.wait()
                log.info("disconnected")
            except Exception as error:
                if not error_logged:
                    log.warning("no connection, trying every %d s: %r", RETRY, error)
                    error_logged = True
            await asyncio.sleep(RETRY)


async def run(args):
    state = Path(args.state_dir)
    client = SendspinClient(
        load_identity(state / "identity"),
        "Twinkly tree",
        [Roles.VISUALIZER, Roles.CONTROLLER],
        pairing_store=await FileClientPairingStore.open(state / "pairing.json"),
        visualizer_support=ClientHelloVisualizerSupport(buffer_capacity=65536),
        visualizer_state=VisualizerStatePayload(
            types=["spectrum", "beat", "peak"],
            rate_max=FPS,
            spectrum=ClientHelloVisualizerSpectrum(BANDS, "mel", 40, 16000),
        ),
    )
    # Music Assistant then lets it in without pairing
    await client.set_unpaired_access(enabled=True)
    feed = Feed(client, args.delay_ms)
    async with asyncio.TaskGroup() as tasks:
        tasks.create_task(feed.stay_connected(args.url))
        tasks.create_task(feed.join())
        tasks.create_task(feed.send(("127.0.0.1", args.port)))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="ws://127.0.0.1:8927/sendspin")
    parser.add_argument("--port", type=int, default=8135, help="twinkly-stream's --music-port")
    parser.add_argument("--delay-ms", type=int, default=0, help="higher makes the tree later")
    parser.add_argument("--state-dir", required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    # The first process of a container ignores SIGTERM unless it has a handler
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
