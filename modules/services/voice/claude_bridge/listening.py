"""When a satellite keeps listening after an answer, and for how long. No Home Assistant imports, so it is
unit-tested alone; listening_ha.py puts it into HA's voice pipeline"""

import array
import math
import re

# seconds to start speaking in, HA itself always waits 15
AFTER_REPLY = 5
AFTER_QUESTION = 10
# a TV that keeps "answering" must not talk to Claude forever; the wake word starts the count again
MAX_CHAIN = 10
# "через час напомни …" is a reminder for Claude's voice jobs. HA would run "напомни …" as a command later,
# with nobody to hear the answer
SPOKEN_LATER_RE = re.compile(r"\s*(?:напомни|скажи|сообщи|remind|tell)", re.IGNORECASE)


def needs_claude(command):
    return bool(SPOKEN_LATER_RE.match(command or ""))


class FollowUps:
    def __init__(self):
        self.window = None
        self.chain = 0

    def replied(self, question):
        """True when the satellite should listen again after this answer"""
        self.window = None
        if self.chain < MAX_CHAIN:
            self.window = AFTER_QUESTION if question else AFTER_REPLY
        return self.window is not None

    def started(self, wake_word):
        """The window of the listening that starts now, None after a wake word"""
        window, self.window = (None if wake_word else self.window), None
        self.chain = self.chain + 1 if window else 0
        return window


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

    def sound(self, chunk):
        samples = array.array("h", chunk[: len(chunk) // 2 * 2])
        if not samples:
            return
        peak = max(max(samples), -min(samples))
        self.peak = max(self.peak, peak)
        self.clipped += sum(1 for s in samples if abs(s) >= 32700) if peak >= 32700 else 0
        self.samples += len(samples)
        self.levels.append(math.sqrt(sum(s * s for s in samples) / len(samples)))

    def heard(self, seconds, probability, in_command):
        """False when the window is over and nobody started to speak"""
        self.seconds += seconds
        self.best_probability = max(self.best_probability, probability or 0.0)
        if in_command and self.speech_at is None:
            self.speech_at = self.seconds
        return self.window is None or self.speech_at is not None or self.seconds < self.window

    def note(self):
        levels = sorted(self.levels) or [0]

        def db(value):
            return round(20 * math.log10(max(value, 1) / 32768))

        speech = f"{self.speech_at:.1f}s" if self.speech_at is not None else "never"
        return (
            f"listened={self.seconds:.1f}s window={self.window or '-'} speech={speech} "
            f"vad={self.best_probability:.2f} peak={db(self.peak)}dB loud={db(levels[len(levels) * 9 // 10])}dB "
            f"quiet={db(levels[len(levels) // 10])}dB clipped={100 * self.clipped / max(self.samples, 1):.2f}%"
        )
