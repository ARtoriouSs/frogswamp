import base64
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import twinkly_stream as ts

TOKEN = base64.b64encode(b"12345678").decode()


def cone(count=60):
    """LEDs on a cone, the wire going up around it"""
    points = []
    for i in range(count):
        height = i / (count - 1)
        angle = i * 0.7
        radius = 1 - height
        points.append({"x": radius * ts.math.cos(angle), "y": height, "z": radius * ts.math.sin(angle)})
    return points


class FakeDevice:
    def __init__(self, mode="movie", count=60):
        self.current = mode
        self.points = cone(count)
        self.frames = []
        self.modes = []

    def mode(self):
        return self.current

    def set_mode(self, mode):
        self.modes.append(mode)
        self.current = mode

    def layout(self):
        return self.points

    def send(self, colors):
        self.frames.append(colors)


def test_packets_are_v3_chunks_of_900_bytes():
    data = bytes(range(256)) * 5  # 1280 bytes, 2 chunks
    first, second = ts.packets(TOKEN, data)
    assert first[:1] == b"\x03" and first[1:9] == b"12345678" and first[9:11] == b"\x00\x00"
    assert first[11] == 0 and second[11] == 1
    assert first[12:] + second[12:] == data
    assert len(first) == 12 + 900


def test_frame_is_rgb_in_wire_order():
    assert ts.frame_bytes([(1, 2, 3), (4, 5, 6)]) == bytes([1, 2, 3, 4, 5, 6])


def test_a_mis_detected_led_moves_between_its_neighbours():
    points = cone()
    points[30] = {"x": 9.0, "y": 0.5, "z": 0.0}
    cleaned = ts.clean_layout(points)
    assert abs(cleaned[30][0]) < 2
    assert cleaned[10] == (points[10]["x"], points[10]["y"], points[10]["z"])


def test_layout_values_are_between_0_and_1():
    layout = ts.Layout(ts.clean_layout(cone()))
    for values in (layout.height, layout.angle, layout.radius, layout.middle, layout.side):
        assert len(values) == 60 and all(0 <= v <= 1 for v in values)
    assert layout.height[0] == 0 and layout.height[-1] == 1
    assert all(-1 <= v <= 1 for point in layout.xyz for v in point)
    assert max(abs(v) for point in layout.xyz for v in point) == 1


def test_equalizer_bars_grow_from_the_bottom_with_a_white_peak_above():
    layout = ts.Layout(ts.clean_layout(cone(400)))
    state = {}
    for frame in range(50):
        colors = ts.equalizer(layout, frame / 25, state)
    for band in range(ts.EQ_BANDS):
        leds = []
        for i, a in enumerate(layout.angle):
            position = ((a + 49 / 25 * 0.02) % 1) * ts.EQ_BANDS
            if int(position) % ts.EQ_BANDS == band and position % 1 >= 0.08:
                leds.append(i)
        bar = [layout.height[i] for i in leds if colors[i] not in ((0, 0, 0), (255, 255, 255))]
        dark = [layout.height[i] for i in leds if colors[i] == (0, 0, 0)]
        peak = [layout.height[i] for i in leds if colors[i] == (255, 255, 255)]
        assert bar and (not dark or max(bar) < min(dark))
        assert all(h > max(bar) for h in peak)


@pytest.mark.parametrize("name", list(ts.EFFECTS))
def test_every_effect_is_fast_enough_for_400_leds(name):
    layout = ts.Layout(ts.clean_layout(cone(400)))
    state = {}
    started = ts.time.perf_counter()
    for frame in range(50):
        ts.EFFECTS[name](layout, frame / ts.FPS, state)
    assert (ts.time.perf_counter() - started) / 50 < 1 / ts.FPS / 2


@pytest.mark.parametrize("name", list(ts.EFFECTS))
def test_every_effect_gives_one_colour_per_led(name):
    layout = ts.Layout(ts.clean_layout(cone()))
    state = {}
    for t in (0.0, 0.5, 3.0):
        colors = ts.EFFECTS[name](layout, t, state)
        assert len(colors) == 60
        assert all(len(c) == 3 and all(0 <= v <= 255 for v in c) for c in colors)


@pytest.mark.parametrize("name", list(ts.EVENTS))
def test_every_event_gives_a_colour_or_see_through_per_led(name):
    layout = ts.Layout(ts.clean_layout(cone()))
    state = {}
    for p in (0.0, 0.3, 0.7, 0.99):
        colors = ts.EVENTS[name](layout, p, (255, 0, 0), state)
        assert len(colors) == 60
        assert all(c is None or (len(c) == 3 and all(0 <= v <= 255 for v in c)) for c in colors)


def test_blinds_fill_from_the_top_or_the_bottom_and_curtains_from_the_sides_or_the_middle():
    layout = ts.Layout(ts.clean_layout(cone()))
    top = layout.height.index(1)
    bottom = layout.height.index(0)
    opening = ts.EVENTS["blinds_open"](layout, 0.1, None, {})
    assert opening[bottom] == ts.DARK_YELLOW and opening[top] == (0, 0, 0)
    closing = ts.EVENTS["blinds_close"](layout, 0.1, None, {})
    assert closing[top] == ts.DARK_YELLOW and closing[bottom] == (0, 0, 0)
    edge = layout.side.index(1)
    middle = layout.side.index(min(layout.side))
    assert ts.EVENTS["curtains_open"](layout, 0.1, None, {})[edge] == (255, 255, 255)
    assert ts.EVENTS["curtains_open"](layout, 0.1, None, {})[middle] == (0, 0, 0)
    assert ts.EVENTS["curtains_close"](layout, 0.1, None, {})[middle] == (255, 255, 255)
    assert ts.EVENTS["curtains_close"](layout, 0.1, None, {})[edge] == (0, 0, 0)
    assert all(c == ts.DARK_YELLOW for c in ts.EVENTS["blinds_open"](layout, 0.6, None, {}))


def test_error_blinks_the_whole_tree_red_twice_a_second():
    layout = ts.Layout(ts.clean_layout(cone()))
    state = {"duration": 4}
    assert set(ts.EVENTS["error"](layout, 0.0, None, state)) == {(255, 0, 0)}
    assert set(ts.EVENTS["error"](layout, 0.25 / 4 + 0.001, None, state)) == {(0, 0, 0)}
    assert set(ts.EVENTS["error"](layout, 0.5 / 4 + 0.001, None, state)) == {(255, 0, 0)}


def test_water_leak_turns_the_whole_tree_red_then_blue():
    layout = ts.Layout(ts.clean_layout(cone()))
    state = {"duration": 4}
    assert set(ts.EVENTS["water_leak"](layout, 0.0, None, state)) == {(255, 0, 0)}
    assert set(ts.EVENTS["water_leak"](layout, 0.25 / 4 + 0.001, None, state)) == {(0, 40, 255)}


def test_fridge_door_turns_the_whole_tree_cyan_then_white():
    layout = ts.Layout(ts.clean_layout(cone()))
    state = {"duration": 4}
    assert set(ts.EVENTS["fridge_door"](layout, 0.0, None, state)) == {(0, 180, 255)}
    assert set(ts.EVENTS["fridge_door"](layout, 0.5 / 4 + 0.001, None, state)) == {(255, 255, 255)}


def test_a_while_event_plays_until_it_is_stopped():
    device = FakeDevice("color")
    player = ts.Player(device)
    player.play_event("water_leak", None, "while")
    assert player.event["duration"] == ts.WHILE_LIMIT
    player.step()
    player.event["start"] -= 600
    player.step()
    assert player.event is not None and device.current == "rt"
    player.stop_event("flash")
    assert player.event is not None
    player.stop_event("water_leak")
    player.step()
    assert player.event is None and device.current == "color"


def test_colours_from_a_list_or_hex_and_junk_is_white():
    assert ts.parse_color([300, -1, 10]) == (255, 0, 10)
    assert ts.parse_color("#ff8000") == (255, 128, 0)
    assert ts.parse_color("zzz") == (255, 255, 255)


def test_an_effect_starts_rt_and_off_gives_the_saved_mode_back(tmp_path):
    device = FakeDevice("color")
    player = ts.Player(device, str(tmp_path / "state.json"))
    player.set_effect("rainbow", 2)
    player.step()
    assert device.current == "rt" and len(device.frames) == 1 and len(device.frames[0]) == 60
    player.set_effect("off")
    player.step()
    assert device.current == "color"
    assert json.loads((tmp_path / "state.json").read_text()) == {"effect": "off", "speed": 2.0, "saved_mode": None, "drawing": None}


def test_an_event_with_no_effect_plays_then_restores_the_mode():
    device = FakeDevice("movie")
    player = ts.Player(device)
    player.play_event("pulse", [0, 255, 0], 1)
    player.step()
    assert device.current == "rt"
    player.event["start"] -= 2
    player.step()
    assert player.event is None
    player.step()
    assert device.current == "movie"


def test_an_event_plays_over_the_effect_and_the_effect_goes_on():
    device = FakeDevice()
    player = ts.Player(device)
    player.set_effect("breathe")
    player.play_event("flash", [255, 0, 0], 2)
    player.step()
    assert device.frames[-1][0] == (255, 0, 0)
    player.event["start"] -= 3
    player.step()
    player.step()
    assert device.current == "rt" and device.frames[-1][0] != (255, 0, 0)


def test_the_string_taken_back_turns_the_effect_off(tmp_path):
    device = FakeDevice()
    player = ts.Player(device, str(tmp_path / "state.json"))
    player.set_effect("fire")
    player.step()
    device.current = "movie"
    player.last_check -= ts.MODE_CHECK + 1
    player.step()
    assert player.effect == "off" and not player.streaming
    assert device.modes == ["rt"]


def test_the_effect_comes_back_after_a_restart(tmp_path):
    ts.Player(FakeDevice(), str(tmp_path / "state.json")).set_effect("snow", 0.5)
    player = ts.Player(FakeDevice(), str(tmp_path / "state.json"))
    assert (player.effect, player.speed) == ("snow", 0.5)


def test_a_restart_while_streaming_still_gives_back_the_first_mode(tmp_path):
    device = FakeDevice("color")
    ts.Player(device, str(tmp_path / "state.json")).set_effect("fire")
    first = ts.Player(device, str(tmp_path / "state.json"))
    first.step()
    assert device.current == "rt"
    second = ts.Player(device, str(tmp_path / "state.json"))
    second.step()
    second.set_effect("off")
    second.step()
    assert device.current == "color"


def test_unknown_names_are_refused():
    player = ts.Player(FakeDevice())
    with pytest.raises(ValueError):
        player.set_effect("nope")
    with pytest.raises(ValueError):
        player.play_event("nope")


def test_a_lost_string_reports_an_error_and_tries_again_later():
    device = FakeDevice()
    device.mode = lambda: (_ for _ in ()).throw(OSError("no route"))
    player = ts.Player(device)
    player.set_effect("rainbow")
    assert player.step() == 10
    assert player.status()["connected"] is False and "no route" in player.status()["error"]


def test_an_error_while_streaming_still_gives_the_mode_back_later():
    device = FakeDevice("color")
    player = ts.Player(device)
    player.set_effect("rainbow")
    player.step()
    send = device.send
    device.send = lambda colors: (_ for _ in ()).throw(OSError("timeout"))
    assert player.step() == 10
    device.send = send
    player.set_effect("off")
    player.step()
    assert device.current == "color"


def test_a_401_logs_in_again_and_retries_once(monkeypatch):
    device = ts.Twinkly("192.0.2.1")
    logins, calls = [], []
    monkeypatch.setattr(device, "ensure_token", lambda: logins.append(1) or setattr(device, "token", TOKEN))

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, *args):
            return b'{"mode": "rt"}'

    def urlopen(req, timeout):
        calls.append(req.full_url)
        if len(calls) == 1:
            raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)
        return Response()

    monkeypatch.setattr(ts.urllib.request, "urlopen", urlopen)
    assert device.mode() == "rt"
    assert len(calls) == 2 and len(logins) == 2


def test_http_api():
    player = ts.Player(FakeDevice())
    server = ThreadingHTTPServer(("127.0.0.1", 0), ts.handler_for(player))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"

    def post(path, body):
        req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        return json.load(urllib.request.urlopen(req))

    assert post("/effect", {"effect": "Aurora", "speed": 1.5})["effect"] == "aurora"
    assert post("/event", {"event": "spin", "color": [0, 0, 255], "duration": 3})["event"] == "spin"
    assert post("/event/stop", {"event": "spin"})["event"] is None
    status = json.load(urllib.request.urlopen(base + "/status"))
    assert "off" in status["effects"] and "spin" in status["events"]
    with pytest.raises(urllib.error.HTTPError) as error:
        post("/effect", {"effect": "nope"})
    assert error.value.code == 400
    server.shutdown()


def test_the_tree_card_gets_positions_and_live_frames():
    player = ts.Player(FakeDevice(count=60))
    server = ThreadingHTTPServer(("127.0.0.1", 0), ts.handler_for(player))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    # The positions are read from the string even when nothing was streamed yet
    leds = json.load(urllib.request.urlopen(base + "/layout"))["leds"]
    assert len(leds) == 60 and all(len(point) == 3 for point in leds)
    with urllib.request.urlopen(base + "/frames", timeout=5) as stream:
        assert stream.read(1) == b"\x00"
        player.set_effect("rainbow")
        player.step()
        message = stream.read(181)
        while message[0] == 0:
            message = message[1:] + stream.read(1)
        assert message == b"\x01" + ts.frame_bytes(player.device.frames[-1])
    player.set_effect("off")
    player.step()
    assert player.shown is None
    server.shutdown()


def test_no_live_frame_after_the_string_is_lost():
    player = ts.Player(FakeDevice())
    player.set_effect("fire")
    player.step()
    assert player.shown is not None

    def lost(colors):
        raise OSError("unreachable")

    player.device.send = lost
    player.step()
    assert player.shown is None


def test_new_year_fills_a_tenth_more_every_second_then_pulses_then_fireworks():
    layout = ts.Layout(ts.clean_layout(cone(200)))
    state = {"duration": 75}
    total = ts.FIXED_DURATIONS["new_year"]
    assert total == 75

    def frame(t):
        return ts.new_year(layout, t / total, None, state)

    def share_lit(colors):
        return sum(1 for c in colors if sum(c) > 0) / len(colors)

    # 10 % at 0 s, 50 % at 4 s, the whole tree at 9 s, in steps of one part per second
    assert abs(share_lit(frame(0.5)) - 0.1) < 0.05
    assert abs(share_lit(frame(4.5)) - 0.5) < 0.05
    assert share_lit(frame(4.0)) == share_lit(frame(4.9))
    assert all(layout.height[i] < 0.5 for i, c in enumerate(frame(4.5)) if sum(c) > 0)
    # Dim warm LEDs, the glints cold white at full brightness
    settled = frame(5.8)
    assert sum(1 for c in settled if sum(c) > 0 and c[0] > c[2] and c[0] <= 110) > 0
    assert ts.NEW_YEAR_WHITE in settled and ts.NEW_YEAR_WHITE[2] == 255 > ts.NEW_YEAR_WHITE[0]
    # A new part arrives cold white
    assert all(c == ts.NEW_YEAR_WHITE for i, c in enumerate(frame(6.0)) if 0.61 <= layout.height[i] < 0.69)
    # The full tree pulses: darker and brighter moments
    lows = [sum(c[0] for c in frame(t)) for t in (9.67, 11.0, 12.33)]
    highs = [sum(c[0] for c in frame(t)) for t in (9.33, 11.33, 12.67)]
    assert min(highs) > max(lows)
    # Midnight flashes the whole tree cold white
    assert all(c == ts.NEW_YEAR_WHITE for c in frame(10.0))
    assert share_lit(frame(12)) == 1
    assert len(frame(30)) == layout.count


def test_new_year_always_plays_75_seconds():
    player = ts.Player(FakeDevice())
    player.play_event("new_year", None, 5)
    assert player.countdown["duration"] == 75


def test_another_event_does_not_replace_the_new_year_countdown():
    player = ts.Player(FakeDevice())
    player.layout = ts.Layout(ts.clean_layout(cone()))
    now = ts.time.monotonic()
    player.play_event("new_year", None, 75, at=ts.time.time() + 30)
    player.play_event("error", None, "while")
    red = [(255, 0, 0)] * player.layout.count
    # The sign plays before the countdown and after it, never during it
    player.event["start"] = now
    assert player.frame(now + 10) == red
    # The sign blinks, at these times it's red
    for t in (31, 35, 39, 41, 60, 104):
        assert player.frame(now + t) != red
    player.frame(now + 105.5)
    assert player.countdown is None and player.event["name"] == "error"
    assert player.frame(now + 110) == red


def test_stopping_a_sign_leaves_the_new_year_countdown():
    player = ts.Player(FakeDevice())
    player.play_event("new_year", None, 75, at=ts.time.time() + 30)
    player.play_event("error", None, "while")
    player.stop_event("error")
    assert player.event is None and player.countdown is not None
    player.stop_event()
    assert player.countdown is None


def test_the_new_year_countdown_wakes_the_loop_before_a_later_event():
    player = ts.Player(FakeDevice())
    player.play_event("new_year", None, 75, at=ts.time.time() + 30)
    player.play_event("flash", None, 5, at=ts.time.time() + 60)
    assert 26 < player.step() <= 28.1


def test_an_event_can_start_later_on_the_clock():
    player = ts.Player(FakeDevice())
    player.layout = ts.Layout(ts.clean_layout(cone()))
    now = ts.time.monotonic()
    player.play_event("flash", None, 5, at=ts.time.time() + 30)
    # Not streaming until shortly before, the loop wakes then
    assert not player.wanted(now)
    assert player.wanted(now + 29)
    assert 26 < player.step() <= 28.1
    # Before the start the frame is the effect's (off: dark), from the start the event plays
    assert player.frame(now + 10) == [(0, 0, 0)] * player.layout.count
    assert (255, 255, 255) in player.frame(now + 30.05)


def test_an_event_too_far_ahead_is_refused():
    player = ts.Player(FakeDevice())
    with pytest.raises(ValueError):
        player.play_event("flash", None, 5, at=ts.time.time() + ts.EVENT_AHEAD_LIMIT + 60)


def hex_drawing(color, count=60):
    return bytes(color * count).hex()


def test_a_drawing_hides_the_effect_and_an_event_plays_over_it():
    player = ts.Player(FakeDevice())
    player.set_effect("fire")
    player.draw(hex_drawing([0, 0, 200]))
    player.step()
    assert player.device.frames[-1] == [(0, 0, 200)] * 60
    # The rotation changes the effect under the drawing
    player.set_effect("snow")
    player.step()
    assert player.device.frames[-1] == [(0, 0, 200)] * 60
    player.play_event("flash", None, 5)
    player.step()
    assert player.device.frames[-1] != [(0, 0, 200)] * 60
    player.stop_event()
    player.clear_drawing()
    player.step()
    assert player.device.frames[-1] != [(0, 0, 200)] * 60
    assert player.streaming and player.status()["drawing_until"] is None


def test_a_drawing_ends_20_minutes_after_the_last_stroke(monkeypatch):
    now = [1_000_000.0]
    monkeypatch.setattr(ts.time, "time", lambda: now[0])
    player = ts.Player(FakeDevice(mode="movie"))
    player.draw(hex_drawing([9, 9, 9]))
    player.step()
    now[0] += 19 * 60
    player.draw(hex_drawing([8, 8, 8]))
    now[0] += 19 * 60
    player.step()
    assert player.device.frames[-1] == [(8, 8, 8)] * 60
    now[0] += 61
    # No effect under it: the string gets its own mode back
    player.step()
    assert player.drawing is None and not player.streaming
    assert player.device.current == "movie"


def test_a_saved_drawing_stays_as_long_as_asked(monkeypatch):
    now = [1_000_000.0]
    monkeypatch.setattr(ts.time, "time", lambda: now[0])
    player = ts.Player(FakeDevice())
    leds = hex_drawing([9, 9, 9])
    player.draw(leds, 180)
    # Another stroke doesn't make it shorter, a new time does
    player.draw(leds)
    assert player.drawing["until"] == now[0] + 180 * 60
    player.draw(leds, 5)
    assert player.drawing["until"] == now[0] + 5 * 60
    player.draw(leds)
    assert player.drawing["until"] == now[0] + 20 * 60
    for wrong in (0, -1, 1441, "5", True, float("nan")):
        with pytest.raises(ValueError):
            player.draw(leds, wrong)


def test_a_drawing_and_its_time_survive_a_restart(tmp_path):
    state_file = str(tmp_path / "state.json")
    player = ts.Player(FakeDevice(), state_file)
    player.draw(hex_drawing([1, 2, 3]), 600)
    player.drawing_saved = -100.0
    player.step()
    again = ts.Player(FakeDevice(mode="rt"), state_file)
    assert again.wanted() and again.drawing == player.drawing
    again.clear_drawing()
    assert ts.Player(FakeDevice(), state_file).drawing is None


def test_a_drawing_is_dropped_when_the_string_is_turned_off():
    player = ts.Player(FakeDevice())
    player.draw(hex_drawing([1, 2, 3]))
    player.step()
    player.device.current = "off"
    player.last_check = -100.0
    player.step()
    assert player.drawing is None and player.device.current == "off"


def test_drawing_over_http():
    player = ts.Player(FakeDevice())
    server = ThreadingHTTPServer(("127.0.0.1", 0), ts.handler_for(player))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"

    def post(path, body):
        return json.load(urllib.request.urlopen(urllib.request.Request(base + path, data=json.dumps(body).encode())))

    def drawing():
        return json.load(urllib.request.urlopen(base + "/drawing"))["leds"]

    assert drawing() is None
    leds = hex_drawing([255, 0, 10])
    assert post("/drawing", {"leds": leds})["drawing_until"] > ts.time.time() + 1100
    assert drawing() == leds
    for wrong in ("ff", "zz" * 180, None, 5):
        with pytest.raises(urllib.error.HTTPError) as error:
            post("/drawing", {"leds": wrong})
        assert error.value.code == 400
    assert post("/drawing", {"leds": leds, "minutes": 60})["drawing_until"] > ts.time.time() + 3500
    assert post("/drawing/clear", {})["drawing_until"] is None
    assert drawing() is None
    server.shutdown()


# ---------- Music ----------


def feed(levels=None, playing=True, beat=False, downbeat=False):
    body = {"playing": playing, "beat": beat, "downbeat": downbeat}
    if levels is not None:
        body["levels"] = levels
    return json.dumps(body).encode()


def band_heights(layout, colors, t):
    """How high each bar is lit"""
    heights = [0.0] * ts.EQ_BANDS
    for a, h, color in zip(layout.angle, layout.height, colors):
        position = ((a + t * 0.02) % 1) * ts.EQ_BANDS
        if position % 1 >= 0.08 and color not in ((0, 0, 0), (255, 255, 255)):
            band = int(position) % ts.EQ_BANDS
            heights[band] = max(heights[band], h)
    return heights


def test_real_levels_move_the_bars():
    layout = ts.Layout(ts.clean_layout(cone(4000)))
    state = {"music": {"levels": [1.0] + [0.0] * 7, "beat": False, "downbeat": False}}
    for frame in range(25):
        colors = ts.equalizer(layout, frame / 25, state)
    heights = band_heights(layout, colors, 24 / 25)
    assert heights[0] > 0.9
    assert max(heights[1:]) < 0.1


def test_a_beat_lifts_the_bars_and_fades():
    layout = ts.Layout(ts.clean_layout(cone(4000)))
    state = {}

    def lit(t, beat=False, downbeat=False):
        state["music"] = {"levels": [0.3] * 8, "beat": beat, "downbeat": downbeat}
        return max(band_heights(layout, ts.equalizer(layout, t, state), t))

    for frame in range(25):
        rest = lit(frame / 25)
    beat = lit(1.0, beat=True)
    assert beat > rest + 0.08
    for frame in range(1, 40):
        after = lit(1 + frame / 25)
    assert abs(after - rest) < 0.03
    assert lit(3.0, downbeat=True) > beat


def test_music_hides_the_effect_and_gives_it_back(monkeypatch):
    device = FakeDevice()
    player = ts.Player(device)
    for name, color in (("fire", (1, 1, 1)), ("snow", (2, 2, 2))):
        monkeypatch.setitem(ts.EFFECTS, name, lambda layout, t, state, color=color: [color] * layout.count)
    monkeypatch.setattr(ts, "equalizer", lambda layout, t, state: [(9, 9, 9)] * layout.count)
    player.set_effect("fire")
    player.set_music(True)
    player.step()
    assert device.frames[-1][0] == (9, 9, 9)
    player.set_effect("snow")
    player.step()
    assert device.frames[-1][0] == (9, 9, 9)
    assert player.status()["effect"] == "snow"
    player.set_music(False)
    player.step()
    assert device.frames[-1][0] == (2, 2, 2)


def test_music_with_no_effect_gives_the_mode_back():
    device = FakeDevice("movie")
    player = ts.Player(device)
    player.set_music(True)
    player.step()
    assert device.current == "rt"
    player.set_music(False)
    player.step()
    assert device.current == "movie"


def test_an_event_and_a_drawing_play_over_music():
    device = FakeDevice()
    player = ts.Player(device)
    player.set_music(True)
    player.draw("0a0b0c" * 60)
    player.step()
    assert device.frames[-1] == [(10, 11, 12)] * 60
    player.play_event("error", duration=5)
    player.step()
    assert device.frames[-1] != [(10, 11, 12)] * 60


def test_a_silent_feed_stops_counting_as_playing():
    music = ts.Music()
    music.receive(feed([0.5] * 8, beat=True), 10.0)
    assert music.playing(12.9) and not music.playing(13.1)
    assert music.take(13.1) is None


def test_music_beats_are_given_once_and_levels_stay():
    music = ts.Music()
    music.receive(feed([0.5] * 8, beat=True), 10.0)
    music.receive(feed(), 10.01)
    assert music.take(10.02) == {"levels": [0.5] * 8, "beat": True, "downbeat": False}
    assert music.take(10.03) == {"levels": [0.5] * 8, "beat": False, "downbeat": False}


def test_old_levels_are_gone_after_a_stop():
    music = ts.Music()
    music.receive(feed([0.5] * 8), 10.0)
    music.receive(feed(playing=False), 10.1)
    assert not music.playing(10.1) and music.take(10.1) is None
    music.receive(feed(), 10.2)
    assert music.take(10.2)["levels"] == [0.0] * 8


@pytest.mark.parametrize(
    "data",
    [
        b"\xff",
        b"[]",
        b"{}",
        b'{"playing": "yes"}',
        feed([0.5] * 7),
        b'{"playing": true, "levels": [NaN, 0, 0, 0, 0, 0, 0, 0]}',
        b'{"playing": true, "levels": ["a", 0, 0, 0, 0, 0, 0, 0]}',
    ],
)
def test_junk_on_the_music_port_is_ignored(data):
    music = ts.Music()
    music.receive(data, 10.0)
    assert not music.playing(10.0)


def test_null_levels_and_levels_out_of_range():
    music = ts.Music()
    music.receive(b'{"playing": true, "levels": null}', 10.0)
    assert music.take(10.0)["levels"] == [0.0] * 8
    music.receive(feed([7, -7] + [0] * 6), 10.0)
    assert music.take(10.0)["levels"][:2] == [1.0, 0.0]


def test_the_string_taken_back_ends_music(monkeypatch):
    device = FakeDevice()
    player = ts.Player(device)
    player.set_music(True)
    player.step()
    device.current = "movie"
    player.last_check -= ts.MODE_CHECK + 1
    player.step()
    assert not player.music_on and device.current == "movie"


def test_music_is_not_kept_over_a_restart(tmp_path):
    state = str(tmp_path / "state.json")
    player = ts.Player(FakeDevice(), state)
    player.set_music(True)
    player.step()
    assert not ts.Player(FakeDevice("rt"), state).music_on


def test_music_over_http_and_udp():
    player = ts.Player(FakeDevice())
    listener = ts.music_socket(0)
    threading.Thread(target=ts.listen_music, args=(listener, player.music), daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", 0), ts.handler_for(player))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"

    def post(body):
        request = urllib.request.Request(base + "/music", json.dumps(body).encode(), {"Content-Type": "application/json"})
        return json.load(urllib.request.urlopen(request))

    assert post({"on": True})["music"] is True
    with pytest.raises(urllib.error.HTTPError) as refused:
        post({"on": "yes"})
    assert refused.value.code == 400
    assert post({"on": False})["music"] is False
    sender = ts.socket.socket(ts.socket.AF_INET, ts.socket.SOCK_DGRAM)
    sender.sendto(feed([0.5] * 8), listener.getsockname())
    for _ in range(100):
        if player.status()["music_playing"]:
            break
        ts.time.sleep(0.01)
    assert player.status()["music_playing"] is True
    server.shutdown()


def test_a_string_turned_off_during_music_stays_off():
    device = FakeDevice("movie")
    player = ts.Player(device)
    player.set_music(True)
    player.step()
    device.current = "off"
    player.set_music(False)
    player.step()
    assert device.current == "off" and not player.streaming


def test_preview_is_whole_frames_of_every_event():
    layout = ts.Layout(ts.clean_layout(cone()))
    frames = ts.PREVIEW_FPS * ts.PREVIEW_SECONDS
    for name in ts.EVENTS:
        assert len(ts.preview(layout, name)) == frames * layout.count * 3, name
    leak = ts.preview(layout, "water_leak")
    assert leak[:3] == bytes((255, 0, 0)) and bytes((0, 40, 255)) in leak
    with pytest.raises(ValueError):
        ts.preview(layout, "nope")
