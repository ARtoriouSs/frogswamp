"""The Satellite1's alarm melodies, made at build time: 57 s each, from quiet to full in the first 25 s.
Usage: alarm_melodies.py <output folder>. The names are the options of input_select.satellite_alarm_melody"""

import sys
import wave

import numpy as np

RATE = 48000
SECONDS = 57
RAMP = 25
QUIETEST_DB = -26
NOTES = {name: i for i, name in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}


def frequency(note):
    return 440 * 2 ** ((NOTES[note[:-1]] + 12 * int(note[-1]) - 57) / 12)


def tone(note, length, partials, attack=0.004):
    """partials: (times the frequency, loudness, seconds until it is 1/e as loud)"""
    t = np.arange(int(length * RATE)) / RATE
    sound = sum(level * np.exp(-t / fade) * np.sin(2 * np.pi * frequency(note) * ratio * t) for ratio, level, fade in partials)
    fade_out = np.clip((length - t) / 0.05, 0, 1)
    return sound * np.clip(t / attack, 0, 1) * fade_out


KALIMBA = [(1, 1, 0.9), (2, 0.25, 0.4), (5.4, 0.12, 0.08)]
MUSIC_BOX = [(1, 1, 1.3), (3, 0.3, 0.5), (6.2, 0.1, 0.15)]
MARIMBA = [(1, 1, 0.45), (4, 0.35, 0.12), (9.2, 0.08, 0.04)]
PAD = [(1, 1, 9), (2, 0.3, 7), (1.004, 0.8, 9)]


def play(steps, step, instrument, ring, pad=(), pad_steps=0):
    """The notes one after the other, over and over. "-" is a rest, "C5+E5" two at once"""
    out = np.zeros((SECONDS + 5) * RATE)

    def add(at, sound, level):
        start = int(at * RATE)
        out[start:start + len(sound)] += level * sound[: max(0, len(out) - start)]

    for i in range(int(SECONDS / step)):
        for note in steps[i % len(steps)].split("+"):
            if note != "-":
                add(i * step, tone(note, ring, instrument), 1 if i % 4 == 0 else 0.75)
        if pad and i % pad_steps == 0:
            for note in pad[i // pad_steps % len(pad)].split("+"):
                add(i * step, tone(note, pad_steps * step + 0.4, PAD, attack=0.8), 0.16)
    return out[: SECONDS * RATE]


MELODIES = {
    "sunrise": lambda: play(
        "C4 G4 C5 E5 G5 E5 C5 G4 A3 E4 A4 C5 E5 C5 A4 E4 F3 C4 F4 A4 C5 A4 G4 F4 G3 D4 G4 B4 D5 B4 A4 G4".split(),
        0.34, KALIMBA, 2.4, pad=["C3+G3+E4", "A2+E3+C4", "F2+C3+A3", "G2+D3+B3"], pad_steps=8,
    ),
    "music_box": lambda: play(
        ("G4+E5 - G5 C6 - B5 A5 - G5 E5 - - F4+A5 - G5 F5 - E5 D5 - E5 G5 - - "
         "G4+E5 - G5 C6 - D6 E6 - D6 C6 - - F4+A5 - C6 B5 - G5 C6 - - C5 - -").split(),
        0.27, MUSIC_BOX, 2.6,
    ),
    "marimba": lambda: play(
        ("C4+G4 - E5 G4 D5 - G4 - A3+E4 - C5 E4 B4 - E4 - F3+C4 - A4 C5 F5 - E5 - G3+D4 - D5 B4 G4 - D5 G5").split(),
        0.21, MARIMBA, 1.4,
    ),
}


def main(folder):
    t = np.arange(SECONDS * RATE) / RATE
    ramp = 10 ** (QUIETEST_DB * np.clip(1 - t / RAMP, 0, 1) / 20) * np.clip((SECONDS - t) / 2, 0, 1)
    sounds = {name: make() for name, make in MELODIES.items()}
    sounds = {name: 0.8 * sound / np.abs(sound).max() * ramp for name, sound in sounds.items()}
    # an announcement ends when another one starts, this is how HA stops the alarm (script.satellite_alarm_stop)
    sounds["silence"] = np.zeros(int(0.3 * RATE))
    for name, sound in sounds.items():
        with wave.open(f"{folder}/{name}.wav", "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(RATE)
            f.writeframes((sound * 32767).astype("<i2").tobytes())


main(sys.argv[1])
