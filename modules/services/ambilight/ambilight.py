"""Reads the Philips TV's Ambilight colours live (JointSpace API, ambilight/processed), for a test before WLED.

NOT USED YET AND NOT FINISHED. It isn't a service and nothing runs it. Our TV (65PUS7956, Android TV) has the
JointSpace ports 1925 and 1926 closed, also after the "5646877223" code on the remote, so it can't read anything
from it now. Kept for a later try; the other way is Ambilight + Hue through an emulated bridge (diyHue)

  ambilight.py pair              asks the TV for a PIN, it shows on the screen
  ambilight.py pair 1234         finishes the pairing with that PIN and saves the login
  ambilight.py watch             prints the colours per side and how fast they come

The login is kept in ~/.config/frogswamp/ambilight.json, readable only by you. The TV must be on
"""

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from pathlib import Path

DEFAULT_HOST = "192.168.101.20"
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "frogswamp" / "ambilight.json"
SIDES = ("left", "top", "right", "bottom")


def side_colors(layers):
    """Average (r, g, b) per side of the first layer, e.g. {"left": (200, 10, 10), ...}. Sides without pixels are left out"""
    if not layers:
        return {}
    layer = next(iter(layers.values()))
    result = {}
    for side in SIDES:
        pixels = list((layer.get(side) or {}).values())
        if pixels:
            result[side] = tuple(round(sum(pixel[c] for pixel in pixels) / len(pixels)) for c in "rgb")
    return result


def screen_color(colors):
    """One colour for the whole picture: the average of the sides"""
    if not colors:
        return None
    return tuple(round(sum(color[i] for color in colors.values()) / len(colors)) for i in range(3))


def to_hex(color):
    return "#%02x%02x%02x" % color


def swatch(color, width=4):
    """A block of the colour in a true-colour terminal"""
    return "\x1b[48;2;%d;%d;%dm%s\x1b[0m" % (*color, " " * width)


def frame_line(colors, fps):
    parts = [f"{side} {swatch(color)}" for side, color in colors.items()]
    whole = screen_color(colors)
    if whole:
        parts.append(f"all {swatch(whole, 8)} {to_hex(whole)}")
    return "  ".join(parts) + f"  {fps:5.1f} fps"


def summary(durations, frames, changes, seconds):
    if not durations:
        return "No frames read"
    ms = sorted(d * 1000 for d in durations)
    p95 = ms[min(len(ms) - 1, int(len(ms) * 0.95))]
    return (
        f"{frames} frames in {seconds:.1f} s ({frames / seconds:.1f} fps), {changes} with new colours. "
        f"Request {statistics.median(ms):.0f} ms median, {p95:.0f} ms p95"
    )


def load_login():
    if not CONFIG.exists():
        sys.exit(f"No login in {CONFIG}, run `pair` first")
    return json.loads(CONFIG.read_text())


def save(data):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.touch(mode=0o600)
    CONFIG.chmod(0o600)
    CONFIG.write_text(json.dumps(data, indent=2))


async def connect(host, username=None, password=None):
    from haphilipsjs import ConnectionFailure, PhilipsTV

    tv = PhilipsTV(host, api_version=6, username=username, password=password)
    try:
        system = await tv.getSystem()
    except ConnectionFailure:
        system = None
    if not system:
        await tv.aclose()
        sys.exit(f"The TV at {host} doesn't answer, is it on?")
    await tv.setTransport(tv.secured_transport, tv.api_version_detected or 6)
    return tv


async def pair(host, pin):
    from haphilipsjs import PairingFailure

    tv = await connect(host)
    try:
        if pin is None:
            state = await tv.pairRequest("frogswamp", "Frogswamp", "frogswamp", "Linux", "native")
            save({"host": host, "pairing": state})
            print("The TV shows a PIN now. Run: pair <PIN>")
            return
        saved = load_login()
        if "pairing" not in saved:
            sys.exit("No pairing in progress, run `pair` without a PIN first")
        username, password = await tv.pairGrant(saved["pairing"], pin)
        save({"host": saved["host"], "username": username, "password": password})
        print(f"Paired, the login is in {CONFIG}")
    except PairingFailure as error:
        sys.exit(f"The TV refused the pairing: {error.data}")
    finally:
        await tv.aclose()


async def watch(seconds, interval):
    login = load_login()
    if "username" not in login:
        sys.exit("The pairing isn't finished, run `pair <PIN>`")
    tv = await connect(login["host"], login["username"], login["password"])
    durations, frames, changes, last = [], 0, 0, None
    start = time.monotonic()
    try:
        while seconds is None or time.monotonic() - start < seconds:
            asked = time.monotonic()
            layers = await tv.getAmbilightProcessed()
            durations.append(time.monotonic() - asked)
            colors = side_colors(layers)
            frames += 1
            if colors != last:
                changes += 1
                last = colors
            elapsed = time.monotonic() - start
            print("\r" + frame_line(colors, frames / elapsed if elapsed else 0) + "\x1b[K", end="", flush=True)
            await asyncio.sleep(max(0, interval - (time.monotonic() - asked)))
    except KeyboardInterrupt:
        pass
    finally:
        await tv.aclose()
        print("\n" + summary(durations, frames, changes, time.monotonic() - start))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    pairing = commands.add_parser("pair", help="pair with the TV: first without a PIN, then with the PIN it shows")
    pairing.add_argument("pin", nargs="?")
    pairing.add_argument("--host", default=DEFAULT_HOST)
    watching = commands.add_parser("watch", help="print the colours live, Ctrl+C stops")
    watching.add_argument("--seconds", type=float, help="stop after this long")
    watching.add_argument("--fps", type=float, default=20, help="how often to ask, 20 by default")
    args = parser.parse_args(argv)
    try:
        if args.command == "pair":
            asyncio.run(pair(args.host, args.pin))
        else:
            asyncio.run(watch(args.seconds, 1 / args.fps))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
