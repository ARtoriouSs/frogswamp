"""When a satellite keeps listening after an answer, and for how long. No Home Assistant imports, so it is
unit-tested alone; listening_ha.py puts it into HA's voice pipeline"""

import array
import math
import re
import time

# seconds to start speaking in, HA itself always waits 15
AFTER_REPLY = 5
AFTER_QUESTION = 10
# a pause this long ends what the speaker says; right after the wake word HA's own 0.7 s stays
PAUSE = 2.0
# recording voice samples: time to read the phrase, and pauses inside it are kept
RECORDING = 15
# the Satellite1 opens the microphone this soon after an answer by itself, a wake word takes longer
AT_ONCE = 0.25
# a TV that keeps "answering" must not talk to Claude forever; the wake word starts the count again
MAX_CHAIN = 10
# "через час напомни …" is a reminder for Claude's voice jobs. HA would run "напомни …" as a command later,
# with nobody to hear the answer
SPOKEN_LATER_RE = re.compile(r"\s*(?:напомни|скажи|сообщи|remind|tell)", re.IGNORECASE)


def needs_claude(command):
    return bool(SPOKEN_LATER_RE.match(command or ""))


class FollowUps:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.finished_at = None
        self.window = None
        self.chain = 0

    def replied(self, question):
        """True when the satellite should listen again after this answer"""
        self.window = None
        if self.chain < MAX_CHAIN:
            self.window = AFTER_QUESTION if question else AFTER_REPLY
        return self.window is not None

    def finished(self):
        """The answer was spoken to the end, or stopped"""
        self.finished_at = self.clock()

    def started(self, wake_word):
        """The window of the listening that starts now, None after a wake word. The Satellite1 sends the wake
        word that began the conversation with its follow-ups too, so those are known by their timing"""
        by_itself = self.finished_at is not None and self.clock() - self.finished_at < AT_ONCE
        self.finished_at = None
        window, self.window = (None if wake_word and not by_itself else self.window), None
        self.chain = self.chain + 1 if window else 0
        return window


class Loudness:
    """Finds the end of speech by loudness alone, for when HA's speech detector misses it"""

    STEP = 0.1
    # quiet is this much below the speaker's voice, and there must be this much between voice and silence
    DROP_DB = 15
    CONTRAST_DB = 12
    # loud steps that make a voice, a click is shorter
    VOICE_STEPS = 4

    def __init__(self):
        self.steps = []
        self.squares = 0.0
        self.count = 0

    def add(self, samples, rate=16000):
        size = int(self.STEP * rate)
        start = 0
        while start < len(samples):
            part = samples[start:start + size - self.count]
            start += len(part)
            self.squares += sum(s * s for s in part)
            self.count += len(part)
            if self.count == size:
                self.steps.append(10 * math.log10(max(self.squares / self.count, 1.0)))
                self.squares, self.count = 0.0, 0

    def _voice(self):
        """The level under which it is quiet, None while nobody has spoken"""
        if len(self.steps) <= self.VOICE_STEPS:
            return None
        ordered = sorted(self.steps)
        voice = ordered[-self.VOICE_STEPS]
        return voice - self.DROP_DB if voice - ordered[0] >= self.CONTRAST_DB else None

    def spoken(self):
        return self._voice() is not None

    def paused(self):
        """Seconds of quiet since the last loud step, 0 while nobody has spoken"""
        quiet = self._voice()
        if quiet is None:
            return 0.0
        count = 0
        for level in reversed(self.steps):
            if level >= quiet:
                break
            count += 1
        return count * self.STEP


class Hearing:
    """What one listening sounded like, in numbers for the log: never the sound or the words"""

    def __init__(self, window=None):
        self.window = window
        self.seconds = 0.0
        self.peak = 0
        self.clipped = 0
        self.samples = 0
        self.levels = []
        self.speech_at = None
        self.best_probability = 0.0
        self.loudness = Loudness()
        self.ended_by = "vad"

    def sound(self, chunk):
        samples = array.array("h", chunk[: len(chunk) // 2 * 2])
        if not samples:
            return
        peak = max(max(samples), -min(samples))
        self.peak = max(self.peak, peak)
        self.clipped += sum(1 for s in samples if abs(s) >= 32700) if peak >= 32700 else 0
        self.samples += len(samples)
        self.loudness.add(samples)
        self.levels.append(math.sqrt(sum(s * s for s in samples) / len(samples)))

    def heard(self, seconds, probability, in_command):
        """False when the window is over and nobody started to speak, or after a pause HA's detector missed"""
        self.seconds += seconds
        self.best_probability = max(self.best_probability, probability or 0.0)
        if self.speech_at is None and (in_command or self.loudness.spoken()):
            self.speech_at = self.seconds
        if self.loudness.paused() >= PAUSE:
            self.ended_by = "quiet"
            return False
        if self.window and self.speech_at is None and self.seconds >= self.window:
            self.ended_by = "window"
            return False
        return True

    def note(self):
        levels = sorted(self.levels) or [0]

        def db(value):
            return round(20 * math.log10(max(value, 1) / 32768))

        speech = f"{self.speech_at:.1f}s" if self.speech_at is not None else "never"
        return (
            f"listened={self.seconds:.1f}s window={self.window or '-'} speech={speech} end={self.ended_by} "
            f"vad={self.best_probability:.2f} peak={db(self.peak)}dB loud={db(levels[len(levels) * 9 // 10])}dB "
            f"quiet={db(levels[len(levels) // 10])}dB clipped={100 * self.clipped / max(self.samples, 1):.2f}%"
        )
