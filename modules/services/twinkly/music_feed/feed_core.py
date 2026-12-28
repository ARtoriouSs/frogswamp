"""The music feed's logic without the network: levels for the bars, what is due now, and is anything playing.
Times are in microseconds on the client's clock"""

import json

SECOND = 1_000_000
# The wire's levels are linear from this to 0 dB
WIRE_FLOOR = -60.0
# The bars show this many dB under the loudest band
RANGE = 30.0
CEILING_MIN = -40.0
CEILING_FALL = 0.6  # dB per second
LATE = 200_000
FRESH = 5 * SECOND


class Levels:
    """Spectrum bins to bars of 0..1. The ceiling follows the loudness, so quiet music moves the bars too. It has a
    minimum, so silence stays dark"""

    def __init__(self):
        self.ceiling = CEILING_MIN
        self.last = None

    def update(self, bins, now_us):
        decibels = [WIRE_FLOOR + value / 65535 * -WIRE_FLOOR for value in bins]
        passed = 0 if self.last is None else max(0, now_us - self.last) / SECOND
        self.last = now_us
        self.ceiling = max(CEILING_MIN, self.ceiling - CEILING_FALL * passed, *decibels)
        floor = self.ceiling - RANGE
        return [max(0.0, min(1.0, (db - floor) / RANGE)) if value else 0.0 for value, db in zip(bins, decibels)]


class Timeline:
    """Data comes ahead of the sound and waits here for its moment"""

    def __init__(self):
        self.waiting = []

    def add(self, due_us, kind, value):
        self.waiting.append((due_us, kind, value))

    def take(self, now_us):
        due = sorted((item for item in self.waiting if item[0] <= now_us), key=lambda item: item[0])
        self.waiting = [item for item in self.waiting if item[0] > now_us]
        return {kind: value for due_us, kind, value in due if now_us - due_us <= LATE}

    def clear(self):
        self.waiting = []


class Playing:
    """The group says it plays and there is data for now. A closed browser tab can leave the first without the second.
    The server sends up to 30 s ahead, so the time the data is heard counts, not the time it came"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.group_playing = False
        self.stream_over()

    def stream_over(self):
        self.last_due = None

    def group(self, playing):
        self.group_playing = playing

    def frame(self, due_us):
        self.last_due = due_us if self.last_due is None else max(self.last_due, due_us)

    def value(self, now_us):
        return self.group_playing and self.last_due is not None and now_us - self.last_due <= FRESH


def message(playing, due):
    body = {"playing": playing, "beat": due.get("beat", False), "downbeat": due.get("downbeat", False)}
    if "levels" in due:
        body["levels"] = [round(level, 3) for level in due["levels"]]
    return json.dumps(body).encode()
