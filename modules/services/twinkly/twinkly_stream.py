"""Live effects on the Twinkly string over the real time (rt) UDP protocol, controlled by Home Assistant.

The effects use the LED positions from the camera scan, so a wave goes up the tree and a beam turns around it.
Two kinds: a continuous effect that loops until it is changed, and a short event animation that plays over it
(or over the string's own mode) and then gives it back.

HTTP API on localhost, for HA's rest_command and rest sensor:
  GET  /status                                   what plays now, the lists of effects and events
  GET  /layout                                   every LED's position, for the tree card
  GET  /frames                                   what the string shows, live, until the reader leaves (Handler.frames)
  POST /effect {"effect": "fire", "speed": 1}    "off" gives the string back to its own mode
  POST /event  {"event": "pulse", "color": [255, 0, 0], "duration": 5}   "while" plays until /event/stop (1 h at most)
  POST /event/stop {"event": "water_leak"}           ends that event now, or any event without a name

The protocol isn't documented by Twinkly, it follows the xled project: login and verify over HTTP, the mode set
to rt, then frames to UDP 7777. A frame is 3 bytes (RGB) per LED in wire order, sent in chunks of 900 bytes
"""

import argparse
import base64
import colorsys
import json
import logging
import math
import os
import random
import socket
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger("twinkly-stream")

UDP_PORT = 7777
CHUNK = 900
FPS = 25
# A new login a bit before the 4 h token runs out
TOKEN_MARGIN = 300
# The longest an event with the duration "while" plays without a stop
WHILE_LIMIT = 3600
# An event can be asked to start at a set time (at, a Unix time, from the clock kept in step by NTP), at most this
# far ahead. The stream starts this much before it, so the first frame is on time
EVENT_AHEAD_LIMIT = 600
EVENT_LEAD = 2
# How often the mode is read while streaming. The string has one login at a time: HA's Twinkly integration logs
# in again on its 30 s poll, and our frames are dropped until we log in again, which this read does on its 401.
# It also sees the Twinkly app or the Mode picker taking the string back
MODE_CHECK = 1
# Seconds without a word from the music feed that mean it's gone
MUSIC_SILENT = 3
# The tree card's frames a second, and how often it hears that nothing is streamed
WATCH_FPS = 12.5
WATCH_IDLE = 1
# A drawing stays this long after its last stroke, unless it was saved with its own time
DRAWING_TIME = 20 * 60
DRAWING_LIMIT = 24 * 60
DRAWING_SAVE = 3


# ---------- layout ----------


def clean_layout(points):
    """The scan's coordinates as (x, y, z), with a point far from the rest (a mis-detected LED) moved to the
    middle of its neighbours in the wire"""
    coords = [(p.get("x", 0.0), p.get("y", 0.0), p.get("z", 0.0)) for p in points]
    if len(coords) < 3:
        return coords
    centre = [sorted(c[i] for c in coords)[len(coords) // 2] for i in range(3)]
    distances = [math.dist(c, centre) for c in coords]
    limit = 2.5 * sorted(distances)[len(distances) // 2]
    cleaned = list(coords)
    for index, distance in enumerate(distances):
        if distance > limit:
            before = coords[max(index - 1, 0)]
            after = coords[min(index + 1, len(coords) - 1)]
            cleaned[index] = tuple((a + b) / 2 for a, b in zip(before, after))
    return cleaned


class Layout:
    """Per LED: height 0 (bottom) to 1 (top), angle around the vertical axis in turns (0 to 1), distance from
    the axis 0 to 1, the 3D distance from the middle 0 to 1, and side: how far left or right it is as the scan's
    camera saw it, 0 in the middle to 1 at the edges"""

    def __init__(self, coords):
        self.count = len(coords)
        xs, ys, zs = zip(*coords) if coords else ((), (), ())
        low, high = min(ys, default=0), max(ys, default=1)
        span = (high - low) or 1
        cx, cz = (sum(xs) / max(len(xs), 1)), (sum(zs) / max(len(zs), 1))
        cy = (low + high) / 2
        self.height = [(y - low) / span for y in ys]
        widest_side = max((abs(x - cx) for x in xs), default=1) or 1
        self.side = [abs(x - cx) / widest_side for x in xs]
        self.angle = [(math.atan2(z - cz, x - cx) / (2 * math.pi)) % 1 for x, z in zip(xs, zs)]
        radial = [math.hypot(x - cx, z - cz) for x, z in zip(xs, zs)]
        widest = max(radial, default=1) or 1
        self.radius = [r / widest for r in radial]
        middle = [math.dist(c, (cx, cy, cz)) for c in coords]
        farthest = max(middle, default=1) or 1
        self.middle = [d / farthest for d in middle]
        # The position around the middle, -1 to 1 on the longest axis, the others in the same scale
        extent = max((max(abs(x - cx), abs(y - cy), abs(z - cz)) for x, y, z in coords), default=1) or 1
        self.xyz = [((x - cx) / extent, (y - cy) / extent, (z - cz) / extent) for x, y, z in coords]


# ---------- colours ----------


def clamp(value):
    return max(0, min(255, int(value)))


def hsv(hue, saturation=1.0, value=1.0):
    r, g, b = colorsys.hsv_to_rgb(hue % 1, saturation, max(0.0, min(1.0, value)))
    return (clamp(r * 255), clamp(g * 255), clamp(b * 255))


def scale(color, amount):
    amount = max(0.0, min(1.0, amount))
    return tuple(clamp(c * amount) for c in color)


def mix(first, second, amount):
    amount = max(0.0, min(1.0, amount))
    return tuple(clamp(a + (b - a) * amount) for a, b in zip(first, second))


def add(first, second):
    return tuple(clamp(a + b) for a, b in zip(first, second))


def turn_distance(first, second):
    """How far apart two angles in turns are, 0 to 0.5"""
    difference = abs(first - second) % 1
    return min(difference, 1 - difference)


def parse_color(value, default=(255, 255, 255)):
    """[r, g, b], "#rrggbb" or nothing"""
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return tuple(clamp(c) for c in value)
    if isinstance(value, str) and len(value.lstrip("#")) == 6:
        try:
            raw = value.lstrip("#")
            return tuple(int(raw[i : i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            pass
    return default


# ---------- continuous effects: (layout, seconds, state) -> list of colours ----------

WARM = (255, 140, 40)


def rainbow(layout, t, state):
    return [hsv(h * 0.8 - t * 0.15) for h in layout.height]


def candy(layout, t, state):
    out = []
    for a, h in zip(layout.angle, layout.height):
        stripe = (a + h * 2 - t * 0.25) % 1
        out.append((255, 0, 0) if stripe < 0.5 else (255, 255, 255))
    return out


def fire(layout, t, state):
    heat = state.setdefault("heat", [0.0] * layout.count)
    out = []
    for i, h in enumerate(layout.height):
        target = max(0.0, 1.0 - h * 1.3) * random.uniform(0.55, 1.0)
        heat[i] += (target - heat[i]) * 0.35
        level = heat[i]
        out.append(hsv(0.0 + level * 0.11, 1.0, min(1.0, level * 1.6)))
    return out


# Fire up the whole tree, yellow-orange at the bottom and red at the top. The flames move about 35 % more than
# in fire, and slow tongues around the tree make some sides burn higher than others
def fire2(layout, t, state):
    heat = state.setdefault("heat", [0.0] * layout.count)
    out = []
    for i, (a, h) in enumerate(zip(layout.angle, layout.height)):
        tongues = 0.8 + 0.2 * math.sin(a * 2 * math.pi * 3 + t * 0.7) * math.sin(a * 2 * math.pi * 2 - t * 0.45)
        target = max(0.0, 1.0 - h * 0.65 / tongues) * random.uniform(0.3, 1.0)
        heat[i] += (target - heat[i]) * 0.47
        level = heat[i]
        out.append(hsv(0.12 * (1 - h) * (0.5 + 0.5 * min(1.0, level * 1.5)), 1.0, min(1.0, level * 1.6)))
    return out


def snow(layout, t, state):
    flakes = state.setdefault("flakes", [])
    last = state.get("last", t)
    state["last"] = t
    if random.random() < 0.25:
        flakes.append([1.05, random.random(), random.uniform(0.12, 0.25)])
    for flake in flakes:
        flake[0] -= flake[2] * (t - last)
    flakes[:] = [f for f in flakes if f[0] > -0.05]
    out = []
    for a, h in zip(layout.angle, layout.height):
        glow = 0.0
        for fh, fa, _ in flakes:
            turn = min(abs(a - fa), 1 - abs(a - fa))
            if abs(h - fh) < 0.05 and turn < 0.06:
                glow = max(glow, 1 - abs(h - fh) / 0.05)
        out.append(mix((0, 8, 40), (255, 255, 255), glow))
    return out


def lighthouse(layout, t, state):
    out = []
    for a in layout.angle:
        turn = (a - t * 0.35) % 1
        beam = max(0.0, math.cos(turn * 2 * math.pi)) ** 10
        out.append(mix((10, 4, 0), (255, 230, 170), beam))
    return out


def twinkle(layout, t, state):
    stars = state.setdefault("stars", [0.0] * layout.count)
    out = []
    for i in range(layout.count):
        if stars[i] <= 0 and random.random() < 0.01:
            stars[i] = 1.0
        stars[i] = max(0.0, stars[i] - 0.04)
        out.append(mix(scale(WARM, 0.25), (255, 245, 220), stars[i]))
    return out


def aurora(layout, t, state):
    out = []
    for a, h, r in zip(layout.angle, layout.height, layout.radius):
        wave = math.sin(a * 2 * math.pi * 2 + t * 0.6) + math.sin(h * 7 - t * 0.9) + math.sin(r * 4 + t * 0.4)
        hue = 0.33 + 0.22 * (wave / 3)
        out.append(hsv(hue, 0.9, 0.35 + 0.65 * (0.5 + wave / 6)))
    return out


def breathe(layout, t, state):
    level = 0.15 + 0.85 * (0.5 - 0.5 * math.cos(t * 2 * math.pi / 6))
    return [scale(WARM, level)] * layout.count


# A red sphere grows from the middle of the tree to past its edges, brightest on its surface, then fades and
# starts again. Only the LEDs it has reached are lit, so the red spreads from the middle up, down and out
def red_core(layout, t, state):
    phase = (t * 0.2) % 1
    radius = phase * 1.15
    fade = 1.0 if phase < 0.85 else 1 - (phase - 0.85) / 0.15
    out = []
    for d in layout.middle:
        if d > radius:
            out.append((0, 0, 0))
            continue
        surface = max(0.0, 1 - (radius - d) / 0.12)
        inside = 0.3 + 0.5 * (d / radius if radius else 0)
        color = mix(scale((255, 0, 0), inside), (255, 60, 10), surface)
        out.append(scale(color, fade))
    return out


# ---------- effects that need the LED positions in space ----------


def elapsed(state, t):
    """Effect seconds since the last frame"""
    last = state.get("last", t)
    state["last"] = t
    return max(0.0, t - last)


EQ_BANDS = 8
# How much a beat lifts the bars, and the seconds until it is gone
BEAT_LIFT = 0.2
DOWNBEAT_LIFT = 0.35
BEAT_FADE = 0.25


# A music equalizer: bars around the tree, each jumps with its own beat and a white peak falls back slowly on top
# of it. The bars turn slowly, so each side of the tree gets all of them. state["music"] has the real levels and beats
# (Music.take), without it they are made up
def equalizer(layout, t, state):
    dt = elapsed(state, t)
    levels = state.setdefault("levels", [0.0] * EQ_BANDS)
    peaks = state.setdefault("peaks", [0.0] * EQ_BANDS)
    music = state.get("music")
    kick = max(0.0, math.cos(t * math.pi * 4)) ** 6
    lift = max(0.0, state.get("lift", 0.0) - dt * DOWNBEAT_LIFT / BEAT_FADE)
    if music:
        lift = max(lift, DOWNBEAT_LIFT if music["downbeat"] else BEAT_LIFT if music["beat"] else 0.0)
    state["lift"] = lift
    for band in range(EQ_BANDS):
        if music:
            target = min(1.0, music["levels"][band] + lift)
        else:
            bass = 1 - band / EQ_BANDS
            target = 0.35 + 0.2 * math.sin(t * (1.1 + band * 0.6) + band * 2.3) + 0.12 * math.sin(t * (2.9 + band * 1.3) + band)
            target = max(0.05, min(1.0, target + kick * bass * 0.45 + random.uniform(-0.08, 0.08)))
        # Up fast, down slower, like a real meter
        levels[band] += (target - levels[band]) * (0.7 if target > levels[band] else 0.2)
        peaks[band] = max(levels[band], peaks[band] - dt * 0.4)
    out = []
    for a, h in zip(layout.angle, layout.height):
        position = ((a + t * 0.02) % 1) * EQ_BANDS
        band = int(position) % EQ_BANDS
        if position % 1 < 0.08:
            out.append((0, 0, 0))
        elif h <= levels[band]:
            out.append(hsv(0.33 * (1 - h)))
        elif abs(h - peaks[band]) < 0.035:
            out.append((255, 255, 255))
        else:
            out.append((0, 0, 0))
    return out


MATRIX_COLUMNS = 16


# Green code rain: drops fall in columns around the tree, a pale head and a tail that fades above it
def matrix(layout, t, state):
    dt = elapsed(state, t)
    drops = state.setdefault("drops", [])
    if random.random() < 0.3:
        # column, head height, fall speed, tail length
        drops.append([random.randrange(MATRIX_COLUMNS), 1.05, random.uniform(0.25, 0.6), random.uniform(0.2, 0.45)])
    for drop in drops:
        drop[1] -= drop[2] * dt
    drops[:] = [d for d in drops if d[1] + d[3] > 0]
    columns = {}
    for drop in drops:
        columns.setdefault(drop[0], []).append(drop)
    out = []
    for a, h in zip(layout.angle, layout.height):
        level, head = 0.0, False
        for _, top, _, length in columns.get(int(a * MATRIX_COLUMNS) % MATRIX_COLUMNS, ()):
            above = h - top
            if 0 <= above < length:
                level = max(level, 1 - above / length)
                head = head or above < 0.03
        out.append((200, 255, 200) if head else scale((0, 255, 40), level**1.5))
    return out


RISE = 1.0
BURST = 1.8


def burst_centre(layout, angle, height):
    """The middle of the LEDs around that place on the tree's side"""
    near = [p for p, a, h in zip(layout.xyz, layout.angle, layout.height) if turn_distance(a, angle) < 0.08 and abs(h - height) < 0.08]
    return tuple(sum(c) / len(near) for c in zip(*near)) if near else (0.0, 0.0, 0.0)


# Rockets go up the tree's side with a short tail and burst into a ball of sparks that grows, falls a little
# and fades
def fireworks(layout, t, state):
    shots = state.setdefault("shots", [])
    if len(shots) < 3 and random.random() < 0.04:
        shots.append({"angle": random.random(), "top": random.uniform(0.45, 0.85), "start": t, "hue": random.random()})
    out = [(0, 0, 0)] * layout.count
    for shot in list(shots):
        age = t - shot["start"]
        if age < RISE:
            head = shot["top"] * age / RISE
            for i, (a, h) in enumerate(zip(layout.angle, layout.height)):
                below = head - h
                if 0 <= below < 0.12 and turn_distance(a, shot["angle"]) < 0.04:
                    out[i] = add(out[i], scale((255, 200, 120), 1 - below / 0.12))
            continue
        age -= RISE
        if age > BURST:
            shots.remove(shot)
            continue
        if "centre" not in shot:
            shot["centre"] = burst_centre(layout, shot["angle"], shot["top"])
        radius = 0.8 * (1 - math.exp(-3 * age))
        x, y, z = shot["centre"]
        centre = (x, y - 0.2 * age * age, z)
        fade = (1 - age / BURST) ** 1.5
        color = mix((255, 255, 255), hsv(shot["hue"]), age * 3)
        for i, point in enumerate(layout.xyz):
            shell = 1 - abs(math.dist(point, centre) - radius) / 0.12
            if shell > 0:
                out[i] = add(out[i], scale(color, shell * fade * random.uniform(0.5, 1)))
    return out


# A lava lamp: soft warm blobs rise and sink slowly through the tree and melt into each other when they meet
def lava_lamp(layout, t, state):
    blobs = [
        (0.45 * math.sin(t * 0.13 + n * 2.1), 0.9 * math.sin(t * (0.17 + n * 0.03) + n * 1.7), 0.45 * math.cos(t * 0.11 + n * 2.9))
        for n in range(5)
    ]
    out = []
    for point in layout.xyz:
        field = sum(0.06 / (math.dist(point, blob) ** 2 + 0.01) for blob in blobs)
        if field > 1:
            out.append(mix((255, 30, 0), (255, 170, 0), (field - 1) / 2))
        else:
            out.append(mix((25, 0, 40), (160, 10, 30), field**3))
    return out


# A flat sheet of light passes through the tree again and again, each time at another tilt and colour
def scanner(layout, t, state):
    tilt, turn = 0.6 * math.sin(t * 0.13), t * 0.07 * 2 * math.pi
    normal = (math.sin(tilt) * math.cos(turn), math.cos(tilt), math.sin(tilt) * math.sin(turn))
    place = 1.2 * math.sin(t * 0.9)
    color = hsv(t * 0.025)
    out = []
    for point in layout.xyz:
        distance = abs(sum(p * n for p, n in zip(point, normal)) - place)
        out.append(scale(color, max(0.0, 1 - distance / 0.12) ** 1.5))
    return out


EFFECTS = {
    "red_core": red_core,
    "rainbow": rainbow,
    "candy": candy,
    "fire": fire,
    "fire2": fire2,
    "snow": snow,
    "lighthouse": lighthouse,
    "twinkle": twinkle,
    "aurora": aurora,
    "breathe": breathe,
    "equalizer": equalizer,
    "matrix": matrix,
    "fireworks": fireworks,
    "lava_lamp": lava_lamp,
    "scanner": scanner,
}


# ---------- event animations: (layout, progress 0 to 1, colour, state) -> list of colours or None (see through) ----------


def flash(layout, p, color, state):
    on = int(p * 6) % 2 == 0
    return [color if on else (0, 0, 0)] * layout.count


def pulse(layout, p, color, state):
    return [scale(color, math.sin(p * math.pi * 3) ** 2)] * layout.count


# The colour fills the tree in the first 60 %, then the whole tree fades out
def wipe(layout, p, color, up):
    if p >= 0.6:
        return [scale(color, 1 - (p - 0.6) / 0.4)] * layout.count
    edge = p / 0.6
    return [color if (h <= edge if up else h >= 1 - edge) else None for h in layout.height]


def wipe_up(layout, p, color, state):
    return wipe(layout, p, color, up=True)


def wipe_down(layout, p, color, state):
    return wipe(layout, p, color, up=False)


def rings(layout, p, color, state):
    out = []
    for h in layout.height:
        band = (h - p * 3) % 1
        out.append(color if band < 0.15 else None)
    return out


def spin(layout, p, color, state):
    out = []
    for a in layout.angle:
        turn = (a - p * 3) % 1
        beam = max(0.0, math.cos(turn * 2 * math.pi)) ** 6
        out.append(scale(color, beam) if beam > 0.05 else None)
    return out


def burst(layout, p, color, state):
    out = []
    for d in layout.middle:
        wave = abs(d - p * 1.3)
        out.append(hsv(d + p, 1, 1 - wave / 0.15) if wave < 0.15 else None)
    return out


def sparkle(layout, p, color, state):
    lit = state.setdefault("lit", {})
    for i in random.sample(range(layout.count), k=min(12, layout.count)):
        lit[i] = 1.0
    out = [None] * layout.count
    for i in list(lit):
        lit[i] -= 0.12
        if lit[i] <= 0:
            del lit[i]
        else:
            out[i] = scale(color, lit[i])
    return out


# Saved animations for the home's events, in their own colours (the color field is ignored)
DARK_YELLOW = (200, 120, 0)


def fill_then_fade(layout, p, color, lit):
    """lit(led, edge) says if an LED is reached when the fill is at edge (0 to 1). Fills in the first 60 %,
    then the whole tree fades out"""
    if p >= 0.6:
        return [scale(color, 1 - (p - 0.6) / 0.4)] * layout.count
    edge = p / 0.6
    return [color if lit(i, edge) else (0, 0, 0) for i in range(layout.count)]


def blinds_open(layout, p, color, state):
    return fill_then_fade(layout, p, DARK_YELLOW, lambda i, edge: layout.height[i] <= edge)


def blinds_close(layout, p, color, state):
    return fill_then_fade(layout, p, DARK_YELLOW, lambda i, edge: layout.height[i] >= 1 - edge)


def curtains_open(layout, p, color, state):
    return fill_then_fade(layout, p, (255, 255, 255), lambda i, edge: layout.side[i] >= 1 - edge)


def curtains_close(layout, p, color, state):
    return fill_then_fade(layout, p, (255, 255, 255), lambda i, edge: layout.side[i] <= edge)


# The whole tree blinks red twice a second, whatever the duration
def error(layout, p, color, state):
    on = int(p * state.get("duration", 5) * 4) % 2 == 0
    return [(255, 0, 0) if on else (0, 0, 0)] * layout.count


# The whole tree cold: cyan and white in turn, twice a second, for a fridge or freezer door left open
def fridge_door(layout, p, color, state):
    cyan = int(p * state.get("duration", 5) * 2) % 2 == 0
    return [(0, 180, 255) if cyan else (255, 255, 255)] * layout.count


# The whole tree red and blue in turn, 4 changes a second: an alarm such as a water leak
def water_leak(layout, p, color, state):
    red = int(p * state.get("duration", 5) * 4) % 2 == 0
    return [(255, 0, 0) if red else (0, 40, 255)] * layout.count


# New Year: dim warm white fills the tree from the bottom in 10 parts, one more every second (10 % at 0 s, 100 % at
# 9 s), each part arriving with a cold white flash. Then the whole tree pulses for 6 s, with a big flash at midnight
# (10 s, the start of the 10th second), then 60 s of fireworks. Always 75 s, whatever duration is asked. Random LEDs
# on the lit part glint to cold white at full brightness, more and stronger when the whole tree is lit
NEW_YEAR_FILL = 9
NEW_YEAR_FULL = 6
NEW_YEAR_FIREWORKS = 60
NEW_YEAR_PARTS = 10
FIXED_DURATIONS = {"new_year": NEW_YEAR_FILL + NEW_YEAR_FULL + NEW_YEAR_FIREWORKS}
# The lit part is a dim warm white, glints and flashes are the coldest white at full brightness
NEW_YEAR_WARM = (255, 140, 40)
NEW_YEAR_WHITE = (170, 200, 255)
NEW_YEAR_BASE = 0.4
# (new glints per frame as a share of the lit LEDs, how fast a glint fades per frame)
NEW_YEAR_FILLING = (0.04, 0.2)
NEW_YEAR_SHINING = (0.08, 0.15)
# How long a new part's flash and the midnight flash fade, in seconds
NEW_YEAR_PART_FLASH = 0.35
NEW_YEAR_MIDNIGHT_FLASH = 0.8
# The pulse of the full tree, per second, and its lowest and highest brightness
NEW_YEAR_PULSE = 1.5
NEW_YEAR_PULSE_LOW = 0.1
NEW_YEAR_PULSE_HIGH = 0.8


def new_year(layout, p, color, state):
    t = p * state.get("duration", FIXED_DURATIONS["new_year"])
    if t >= NEW_YEAR_FILL + NEW_YEAR_FULL:
        return fireworks(layout, t - NEW_YEAR_FILL - NEW_YEAR_FULL, state.setdefault("fireworks", {}))
    full = t >= NEW_YEAR_FILL
    rate, fade = NEW_YEAR_SHINING if full else NEW_YEAR_FILLING
    if full:
        edge, part_start = 1.0, NEW_YEAR_FILL
        pulse = math.sin(math.pi * NEW_YEAR_PULSE * (t - NEW_YEAR_FILL)) ** 2
        base = NEW_YEAR_PULSE_LOW + (NEW_YEAR_PULSE_HIGH - NEW_YEAR_PULSE_LOW) * pulse
        midnight = max(0.0, 1 - abs(t - (NEW_YEAR_FILL + 1)) / NEW_YEAR_MIDNIGHT_FLASH) if t >= NEW_YEAR_FILL + 1 else 0.0
        flash_bottom = 0.0
    else:
        part = int(t)
        edge, part_start = (part + 1) / NEW_YEAR_PARTS, part
        base, midnight = NEW_YEAR_BASE, 0.0
        flash_bottom = part / NEW_YEAR_PARTS
    # The newest part (or the whole tree when it becomes full) starts white and settles to the warm base
    arrival = max(0.0, 1 - (t - part_start) / NEW_YEAR_PART_FLASH)
    lit = [i for i, h in enumerate(layout.height) if full or h < edge]
    glints = state.setdefault("glints", {})
    for i in random.sample(lit, k=min(len(lit), max(1, round(len(lit) * rate)))) if lit else []:
        glints[i] = 1.0
    out = [(0, 0, 0)] * layout.count
    for i in lit:
        new = full or layout.height[i] >= flash_bottom
        white = max(glints.get(i, 0.0), arrival if new else 0.0, midnight)
        out[i] = mix(scale(NEW_YEAR_WARM, base), NEW_YEAR_WHITE, white)
    for i in list(glints):
        glints[i] -= fade
        if glints[i] <= 0:
            del glints[i]
    return out


EVENTS = {
    "blinds_open": blinds_open,
    "blinds_close": blinds_close,
    "curtains_open": curtains_open,
    "curtains_close": curtains_close,
    "error": error,
    "water_leak": water_leak,
    "fridge_door": fridge_door,
    "flash": flash,
    "pulse": pulse,
    "wipe_up": wipe_up,
    "wipe_down": wipe_down,
    "rings": rings,
    "spin": spin,
    "burst": burst,
    "sparkle": sparkle,
    "new_year": new_year,
}


# How an event looks, for the pop-up of the Notifications tab: RGB per LED, frame after frame, over a dark tree
PREVIEW_FPS = 10
PREVIEW_SECONDS = 5


def preview(layout, name):
    if name not in EVENTS:
        raise ValueError(f"unknown event {name}")
    frames = PREVIEW_FPS * PREVIEW_SECONDS
    state = {"duration": PREVIEW_SECONDS}
    dark = [(0, 0, 0)] * layout.count
    return b"".join(
        frame_bytes(overlay(dark, EVENTS[name](layout, number / frames, (255, 255, 255), state))) for number in range(frames)
    )


def overlay(base, top):
    """An event frame over the frame below it, None shows the one below"""
    return [b if t is None else t for b, t in zip(base, top)]


# ---------- protocol ----------


def frame_bytes(colors):
    return bytes(channel for color in colors for channel in color)


def packets(token, data):
    """The v3 real time packets of one frame: 0x03, the 8-byte token, two zero bytes, the chunk number, the chunk"""
    raw_token = base64.b64decode(token)
    return [
        b"\x03" + raw_token + b"\x00\x00" + bytes([number]) + data[start : start + CHUNK]
        for number, start in enumerate(range(0, len(data), CHUNK))
    ]


class Twinkly:
    def __init__(self, host, timeout=5):
        self.host = host
        self.timeout = timeout
        self.token = None
        self.expires = 0.0
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def request(self, path, body=None, auth=True, retry=True):
        headers = {"Content-Type": "application/json"}
        if auth:
            self.ensure_token()
            headers["X-Auth-Token"] = self.token
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"http://{self.host}/xled/v1/{path}", data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            # Someone else logged in (HA's integration, the app): log in again and try once more
            if error.code == 401 and auth and retry:
                self.token = None
                return self.request(path, body, auth, retry=False)
            raise

    def ensure_token(self):
        if self.token and time.time() < self.expires - TOKEN_MARGIN:
            return
        challenge = base64.b64encode(os.urandom(32)).decode()
        login = self.request("login", {"challenge": challenge}, auth=False)
        self.token = login["authentication_token"]
        self.expires = time.time() + login.get("authentication_token_expires_in", 14400)
        headers = {"Content-Type": "application/json", "X-Auth-Token": self.token}
        body = json.dumps({"challenge-response": login["challenge-response"]}).encode()
        req = urllib.request.Request(f"http://{self.host}/xled/v1/verify", data=body, headers=headers)
        with urllib.request.urlopen(req, timeout=self.timeout):
            pass
        log.info("logged in")

    def layout(self):
        return self.request("led/layout/full")["coordinates"]

    def mode(self):
        return self.request("led/mode")["mode"]

    def set_mode(self, mode):
        self.request("led/mode", {"mode": mode})

    def send(self, colors):
        for packet in packets(self.token, frame_bytes(colors)):
            self.sock.sendto(packet, (self.host, UDP_PORT))


# ---------- player ----------


def parse_drawing(text, count):
    """A drawing is sent and saved as hex, RGB per LED in the wire's order"""
    data = bytes.fromhex(text)
    if len(data) != count * 3:
        raise ValueError(f"a drawing needs {count} LEDs")
    return [tuple(data[i : i + 3]) for i in range(0, len(data), 3)]


class Music:
    """The newest levels and beats from the music feed (music_feed/), one JSON object per datagram"""

    def __init__(self):
        self.lock = threading.Lock()
        self.on = False
        self.last = None
        self.levels = [0.0] * EQ_BANDS
        self.beat = self.downbeat = False

    def receive(self, data, now):
        try:
            body = json.loads(data)
            playing, levels = body["playing"], body.get("levels")
            if type(playing) is not bool:
                return
            if levels is not None:
                if len(levels) != EQ_BANDS or not all(math.isfinite(level) for level in levels):
                    return
                levels = [max(0.0, min(1.0, level)) for level in levels]
        except (ValueError, TypeError, KeyError, AttributeError):
            return
        with self.lock:
            self.on, self.last = playing, now
            if not playing:
                self.levels = [0.0] * EQ_BANDS
                self.beat = self.downbeat = False
                return
            self.levels = levels or self.levels
            self.beat = self.beat or body.get("beat") is True
            self.downbeat = self.downbeat or body.get("downbeat") is True

    def playing(self, now):
        return self.on and now - self.last <= MUSIC_SILENT

    def take(self, now):
        with self.lock:
            if not self.playing(now):
                return None
            taken = {"levels": self.levels, "beat": self.beat, "downbeat": self.downbeat}
            self.beat = self.downbeat = False
            return taken


def music_socket(port):
    listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    listener.bind(("127.0.0.1", port))
    return listener


def listen_music(listener, music):
    while True:
        music.receive(listener.recv(4096), time.monotonic())


class Player:
    """One render thread. effect is the continuous one, event plays over it and ends by itself.
    Music time hides the effect with the equalizer, a drawing hides both.
    A drawing hides the effect for DRAWING_TIME after its last stroke or for the time it was saved with, events play over it too"""

    def __init__(self, device, state_file=None):
        self.device = device
        self.state_file = state_file
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.layout = None
        self.effect = "off"
        self.speed = 1.0
        self.event = None
        # New Year has its own place: another event can't replace it, and plays only before and after it
        self.countdown = None
        # leds: hex, colors: the same parsed, until: wall clock, so it survives a restart
        self.drawing = None
        self.drawing_saved = 0.0
        self.drawing_dirty = False
        self.saved_mode = None
        self.streaming = False
        self.error = None
        # The frame on the string now, None while it plays its own mode
        self.shown = None
        self.effect_state = {}
        self.clock = 0.0
        self.music = Music()
        # Music time, turned on and off by HA. Not saved, so a restart ends it
        self.music_on = False
        self.music_state = {}
        self.music_clock = 0.0
        self.last_check = 0.0
        self.load()

    def load(self):
        if not self.state_file or not os.path.exists(self.state_file):
            return
        try:
            with open(self.state_file) as file:
                saved = json.load(file)
            if saved.get("effect") in EFFECTS:
                self.effect = saved["effect"]
            self.speed = float(saved.get("speed", 1.0))
            # The string's own mode, when the service stopped while it was streaming
            self.saved_mode = saved.get("saved_mode")
            drawing = saved.get("drawing")
            if drawing and time.time() < drawing["until"] <= time.time() + DRAWING_LIMIT * 60:
                leds = drawing["leds"]
                self.drawing = {"leds": leds, "colors": parse_drawing(leds, len(leds) // 6), "until": drawing["until"]}
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("state file unreadable, starting with no effect")

    def save(self):
        if not self.state_file:
            return
        self.drawing_dirty = False
        self.drawing_saved = time.monotonic()
        drawing = self.drawing and {"leds": self.drawing["leds"], "until": self.drawing["until"]}
        tmp = self.state_file + ".tmp"
        with open(tmp, "w") as file:
            json.dump({"effect": self.effect, "speed": self.speed, "saved_mode": self.saved_mode, "drawing": drawing}, file)
        os.replace(tmp, self.state_file)

    def status(self):
        with self.lock:
            now = time.monotonic()
            event = self.countdown if self.countdown and (now >= self.countdown["start"] or not self.event) else self.event
            return {
                "effect": self.effect,
                "speed": self.speed,
                "event": event["name"] if event else None,
                "drawing_until": round(self.drawing["until"]) if self.drawing else None,
                "music": self.music_on,
                "music_playing": self.music.playing(now),
                "streaming": self.streaming,
                "connected": self.error is None,
                "error": self.error,
                "leds": self.layout.count if self.layout else 0,
                "effects": ["off", *EFFECTS],
                "events": list(EVENTS),
            }

    def set_effect(self, effect, speed=None):
        if effect != "off" and effect not in EFFECTS:
            raise ValueError(f"unknown effect {effect}")
        with self.lock:
            if effect != self.effect:
                self.effect_state = {}
            self.effect = effect
            if speed is not None:
                self.speed = max(0.1, min(5.0, float(speed)))
            self.save()
        self.wake.set()

    def set_music(self, on):
        if type(on) is not bool:
            raise ValueError("on must be true or false")
        with self.lock:
            if on and not self.music_on:
                self.music_state = {}
            self.music_on = on
        self.wake.set()

    # minutes: from now, given when a drawing is saved. A stroke gives none and never makes the time shorter
    def draw(self, leds, minutes=None):
        if not isinstance(leds, str):
            raise ValueError("leds must be hex")
        if minutes is not None and not (type(minutes) in (int, float) and 1 <= minutes <= DRAWING_LIMIT):
            raise ValueError(f"minutes must be 1 to {DRAWING_LIMIT}")
        colors = parse_drawing(leds, self.load_layout().count)
        with self.lock:
            if minutes is None:
                until = max(time.time() + DRAWING_TIME, self.drawing["until"] if self.drawing else 0)
            else:
                until = time.time() + minutes * 60
            self.drawing = {"leds": leds, "colors": colors, "until": until}
            self.drawing_dirty = True
        self.wake.set()

    def clear_drawing(self):
        with self.lock:
            if self.drawing:
                self.drawing = None
                self.save()
        self.wake.set()

    # Strokes come many times a second, the disk gets them every few seconds
    def keep_drawing(self):
        with self.lock:
            if self.drawing and time.time() >= self.drawing["until"]:
                self.drawing = None
                self.save()
            elif self.drawing_dirty and time.monotonic() - self.drawing_saved >= DRAWING_SAVE:
                self.save()

    def play_event(self, name, color=None, duration=5.0, at=None):
        if name not in EVENTS:
            raise ValueError(f"unknown event {name}")
        # while: until stop_event, an hour at most
        duration = WHILE_LIMIT if str(duration).lower() == "while" else max(0.5, min(120.0, float(duration)))
        duration = FIXED_DURATIONS.get(name, duration)
        # at: the wall clock time it starts. The frames count on the monotonic clock from the same moment
        ahead = 0.0 if at is None else float(at) - time.time()
        if ahead > EVENT_AHEAD_LIMIT:
            raise ValueError(f"at is more than {EVENT_AHEAD_LIMIT} s ahead")
        start = time.monotonic() + max(0.0, ahead)
        with self.lock:
            event = {"name": name, "color": parse_color(color), "duration": duration, "start": start, "state": {"duration": duration}}
            if name == "new_year":
                self.countdown = event
            else:
                self.event = event
        self.wake.set()

    def stop_event(self, name=None):
        with self.lock:
            if self.event and (not name or self.event["name"] == name):
                self.event = None
            if not name or name == "new_year":
                self.countdown = None
        self.wake.set()

    # An event that starts later needs the stream only from shortly before it
    def wanted(self, now=None):
        now = time.monotonic() if now is None else now
        return self.effect != "off" or self.music_on or self.drawing is not None or any(now >= event["start"] - EVENT_LEAD for event in self.events())

    def events(self):
        return [event for event in (self.countdown, self.event) if event is not None]

    def load_layout(self):
        if self.layout is None:
            self.layout = Layout(clean_layout(self.device.layout()))
            log.info("layout: %d LEDs", self.layout.count)
        return self.layout

    def start_stream(self):
        mode = self.device.mode()
        if mode != "rt":
            self.saved_mode = mode
            with self.lock:
                self.save()
        self.load_layout()
        self.device.set_mode("rt")
        self.streaming = True
        self.last_check = time.monotonic()
        log.info("streaming, the string was in %s", self.saved_mode)

    def stop_stream(self):
        self.streaming = False
        self.shown = None
        mode = self.saved_mode or "movie"
        # Turned off or taken by the app since the last check: it stays that way
        if self.device.mode() == "rt":
            self.device.set_mode(mode)
        self.saved_mode = None
        with self.lock:
            self.save()
        log.info("stopped, the string is back in %s", mode)

    # The string left rt on its own (the app, HA, a timeout): give it up, nothing to restore
    def check_mode(self):
        if time.monotonic() - self.last_check < MODE_CHECK:
            return True
        self.last_check = time.monotonic()
        if self.device.mode() == "rt":
            return True
        log.info("the string left rt, the effect is off")
        with self.lock:
            self.effect = "off"
            self.music_on = False
            self.event = None
            self.countdown = None
            self.drawing = None
            self.streaming = False
            self.shown = None
            self.saved_mode = None
            self.save()
        return False

    def frame(self, now):
        with self.lock:
            effect, drawing, music_on = self.effect, self.drawing, self.music_on
            if self.countdown and now >= self.countdown["start"] + self.countdown["duration"]:
                self.countdown = None
            if self.event and now >= self.event["start"] + self.event["duration"]:
                self.event = None
            event = next((event for event in self.events() if now >= event["start"]), None)
        count = self.layout.count
        if effect in EFFECTS:
            self.clock += self.speed / FPS
            colors = EFFECTS[effect](self.layout, self.clock, self.effect_state)
        else:
            colors = [(0, 0, 0)] * count
        if music_on:
            self.music_clock += 1 / FPS
            self.music_state["music"] = self.music.take(now)
            colors = equalizer(self.layout, self.music_clock, self.music_state)
        # The effect goes on unseen, and the size differs only when a saved drawing is older than a new scan
        if drawing and len(drawing["colors"]) == count:
            colors = drawing["colors"]
        if event:
            progress = (now - event["start"]) / event["duration"]
            colors = overlay(colors, EVENTS[event["name"]](self.layout, progress, event["color"], event["state"]))
        return colors

    def step(self):
        """One loop turn. Returns the seconds to wait before the next one"""
        try:
            now = time.monotonic()
            self.keep_drawing()
            if not self.wanted(now):
                if self.streaming:
                    self.stop_stream()
                self.error = None
                # An event that starts later wakes the loop shortly before it
                with self.lock:
                    starts = [event["start"] for event in self.events()]
                return max(0.05, min(starts) - EVENT_LEAD - now) if starts else None
            if not self.streaming:
                self.start_stream()
            if not self.check_mode():
                return None
            colors = self.frame(time.monotonic())
            self.device.send(colors)
            self.shown = colors
            self.error = None
            return 1 / FPS
        # streaming stays as it is: the next turn goes on, or gives the mode back if the effect was turned off
        except (OSError, urllib.error.URLError, KeyError, ValueError) as error:
            self.error = str(error)
            self.shown = None
            log.warning("twinkly: %s", error)
            return 10

    def run(self):
        while True:
            started = time.monotonic()
            wait = self.step()
            if wait is None:
                self.wake.wait()
            else:
                self.wake.wait(max(0.0, wait - (time.monotonic() - started)))
            self.wake.clear()


# ---------- HTTP ----------


def handler_for(player):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/status":
                self.reply(200, player.status())
            elif self.path == "/layout":
                try:
                    self.reply(200, {"leds": [[round(v, 3) for v in point] for point in player.load_layout().xyz]})
                except (OSError, KeyError, ValueError) as error:
                    self.reply(503, {"error": str(error)})
            elif self.path == "/drawing":
                drawing = player.drawing
                self.reply(200, {"leds": drawing["leds"] if drawing else None})
            elif self.path.startswith("/preview/"):
                self.preview(self.path.removeprefix("/preview/"))
            elif self.path == "/frames":
                self.frames()
            else:
                self.reply(404, {"error": "not found"})

        def preview(self, name):
            try:
                data = preview(player.load_layout(), name)
            except ValueError as error:
                return self.reply(404, {"error": str(error)})
            except (OSError, KeyError) as error:
                return self.reply(503, {"error": str(error)})
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def frames(self):
            """One message per frame: a byte 1 and RGB for every LED, or a single byte 0 while the string plays its
            own mode or is off"""
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.end_headers()
            self.connection.settimeout(10)
            idle_sent = None
            try:
                while True:
                    now, colors = time.monotonic(), player.shown
                    if colors is not None:
                        self.wfile.write(b"\x01" + frame_bytes(colors))
                        idle_sent = None
                    elif idle_sent is None or now - idle_sent >= WATCH_IDLE:
                        self.wfile.write(b"\x00")
                        idle_sent = now
                    time.sleep(1 / WATCH_FPS)
            except OSError:
                self.close_connection = True

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
                if self.path == "/effect":
                    player.set_effect(str(body.get("effect", "off")).lower(), body.get("speed"))
                elif self.path == "/music":
                    player.set_music(body.get("on"))
                elif self.path == "/event":
                    player.play_event(str(body.get("event", "")).lower(), body.get("color"), body.get("duration", 5), body.get("at"))
                elif self.path == "/event/stop":
                    player.stop_event(str(body.get("event") or "").lower() or None)
                elif self.path == "/drawing":
                    player.draw(body.get("leds"), body.get("minutes"))
                elif self.path == "/drawing/clear":
                    player.clear_drawing()
                else:
                    return self.reply(404, {"error": "not found"})
                self.reply(200, player.status())
            except (ValueError, TypeError) as error:
                self.reply(400, {"error": str(error)})
            # The first drawing reads the positions from the string
            except (OSError, KeyError) as error:
                self.reply(503, {"error": str(error)})

        def log_message(self, *args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", required=True, help="the Twinkly's IP")
    parser.add_argument("--port", type=int, default=8133)
    parser.add_argument("--music-port", type=int, default=8135, help="UDP on localhost, from the music feed")
    parser.add_argument("--state-dir", help="keeps the effect over a restart")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    state_file = os.path.join(args.state_dir, "state.json") if args.state_dir else None
    player = Player(Twinkly(args.host), state_file)
    threading.Thread(target=player.run, daemon=True).start()
    threading.Thread(target=listen_music, args=(music_socket(args.music_port), player.music), daemon=True).start()
    if player.wanted():
        player.wake.set()
    ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(player)).serve_forever()


if __name__ == "__main__":
    main()
