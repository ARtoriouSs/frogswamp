import json
import math
import sys

import jinja2
import yaml

CONFIG = sys.argv[1]

env = jinja2.Environment(loader=jinja2.FileSystemLoader(f"{CONFIG}/custom_templates"), extensions=["jinja2.ext.do"])
env.filters["to_json"] = json.dumps
env.filters["from_json"] = json.loads
for name in ("tan", "cos", "atan"):
    env.filters[name] = getattr(math, name)
env.globals["pi"] = math.pi
macros = env.get_template("blind_slats.jinja").module

EMPTY = {"angle": None, "last_dir": None, "known": False, "run_turn": 0}
UNKNOWN = dict(EMPTY, pos=None)


def UNKNOWN_AT(pos_):
    return dict(EMPTY, pos=pos_)


def known_at(angle, last_dir, pos_):
    return dict(EMPTY, angle=angle, last_dir=last_dir, known=True, pos=pos_)


def ev(kind, ts, pos_):
    return {"kind": "event", "type": kind, "ts": ts, "pos": pos_}


def pos(value, ts):
    return {"kind": "position", "pos": value, "ts": ts}


def presses(kind, count, start=100.0):
    return [x for i in range(count) for x in (ev(kind, start + i, None), ev("stop", start + i + 0.1, None))]


def run(state, *inputs):
    for item in inputs:
        state = json.loads(str(macros.slats_next(state, item)))
    return state


def test_presses_from_closed_end_with_slack():
    # at 0 after closing: first open press takes up the slack
    s = run(known_at(0, "close", pos_=0), *presses("open", 2))
    assert (s["angle"], s["last_dir"]) == (3, "open")


def test_reversal_turns_half():
    s = run(known_at(9, "open", pos_=0), *presses("close", 1))
    assert s["angle"] == 8


def test_five_presses_from_either_end_give_default_open():
    assert run(known_at(0, "close", pos_=0), *presses("open", 5))["angle"] == 9
    assert run(known_at(18, "open", pos_=0), *presses("close", 5))["angle"] == 9


def test_ten_presses_cross_the_whole_range():
    assert run(known_at(0, "close", pos_=0), *presses("open", 10))["angle"] == 18


def test_stop_without_recent_command_is_ignored():
    s = run(known_at(0, "close", pos_=0), ev("stop", 5.0, 0))
    assert s["angle"] == 0


def test_travel_down_closes_slats():
    s = run(UNKNOWN, pos(80, 0.0), pos(40, 5.0))
    assert (s["angle"], s["last_dir"], s["known"]) == (0, "close", True)


def test_travel_up_turns_slats_to_the_other_end():
    s = run(UNKNOWN, pos(10, 0.0), pos(60, 5.0))
    assert (s["angle"], s["last_dir"], s["known"]) == (18, "open", True)


def test_command_without_quick_stop_is_travel():
    s = run(known_at(9, "open", pos_=50), ev("close", 0.0, 50), {"kind": "settle", "ts": 1.2}, ev("stop", 10.0, 74))
    assert (s["angle"], s["last_dir"]) == (0, "close")


def test_late_stop_alone_is_travel():
    s = run(known_at(9, "open", pos_=50), ev("close", 0.0, 50), ev("stop", 10.0, 26))
    assert (s["angle"], s["last_dir"]) == (0, "close")


def test_long_press_counts_slat_pairs_then_travel():
    # E6 shape: 2 slat pairs, then travel up
    s = run(known_at(0, "close", pos_=99), ev("open", 0.0, 99), ev("stop", 0.1, 99), ev("open", 1.0, 99),
            ev("stop", 1.1, 99), ev("open", 1.5, 99), ev("stop", 23.3, 48))
    assert (s["angle"], s["last_dir"]) == (18, "open")


def test_slat_pairs_without_travel_count_as_presses():
    # A long press let go before the travel starts
    s = run(known_at(0, "close", pos_=0), ev("open", 0.0, 0), ev("stop", 0.1, 0), ev("open", 1.0, 0), ev("stop", 1.1, 0))
    assert s["angle"] == 3


def test_lost_stops_and_a_duplicate_still_count_presses():
    # The door blind's Reset on 16.12 18:57: a close sent twice, then 5 open presses with 3 stops lost
    s = run(known_at(0, "close", pos_=0), ev("close", 39.777, 0), ev("close", 39.914, 0), ev("stop", 40.022, 0),
            ev("open", 40.932, 0), ev("open", 41.699, 0), ev("open", 42.717, 0), ev("open", 43.738, 0),
            ev("stop", 44.713, 0), ev("open", 45.003, 0), ev("stop", 45.211, 0))
    assert s["angle"] == 9


def test_ha_set_position_on_lowered_blind_closes_slats():
    s = run(known_at(9, "open", pos_=0), {"kind": "set_position", "target": 0, "pos": 0, "ts": 0.0})
    assert (s["angle"], s["last_dir"], s["known"]) == (0, "close", True)


def test_ha_set_position_up_turns_slats_to_18():
    s = run(UNKNOWN_AT(0), {"kind": "set_position", "target": 100, "pos": 0, "ts": 0.0})
    assert (s["angle"], s["known"]) == (18, True)


def test_late_report_of_ha_move_keeps_a_later_press():
    # E3 then E9: the motor reports the position only with the next slat press
    s = run(known_at(18, "open", pos_=100), {"kind": "set_position", "target": 0, "pos": 100, "ts": 0.0},
            ev("open", 100.0, 100), pos(0, 100.05), ev("stop", 100.1, 0))
    assert s["angle"] == 1


def test_presses_past_end_with_creep_keep_angle():
    s = run(known_at(0, "close", pos_=74), *[x for i in range(9) for x in (
        ev("close", i * 1.0, 74 + i // 3), ev("stop", i * 1.0 + 0.1, 74 + i // 3), pos(74 + (i + 1) // 3, i * 1.0 + 0.2))])
    assert (s["angle"], s["known"]) == (0, True)


def test_small_position_jitter_keeps_angle():
    s = run(known_at(9, "open", pos_=1), pos(0, 0.0), pos(2, 1.0), pos(1, 2.0))
    assert s["angle"] == 9


def test_clamps_at_ends():
    assert run(known_at(17, "open", pos_=0), *presses("open", 3))["angle"] == 18


def test_saturating_run_from_unknown_becomes_known():
    s = run(UNKNOWN_AT(0), *presses("close", 10))
    assert (s["angle"], s["known"]) == (0, True)


def test_short_run_from_unknown_stays_unknown():
    assert not run(UNKNOWN_AT(0), *presses("close", 9))["known"]


def test_long_unavailable_makes_unknown():
    s = run(known_at(9, "open", pos_=0), {"kind": "unavailable", "ts": 0.0}, {"kind": "available", "ts": 61.0})
    assert not s["known"]


def test_short_unavailable_keeps_state():
    s = run(known_at(9, "open", pos_=0), {"kind": "unavailable", "ts": 0.0}, {"kind": "available", "ts": 20.0})
    assert (s["angle"], s["known"]) == (9, True)


def set_position(target, pos_, ts):
    return {"kind": "set_position", "target": target, "pos": pos_, "ts": ts}


def test_ha_move_stopped_part_way_keeps_its_direction():
    s = run(known_at(18, "open", pos_=100), set_position(0, 100, 0.0), ev("stop", 20.0, 0), pos(50, 20.2))
    assert (s["angle"], s["last_dir"], s["pos"]) == (0, "close", 50)
    s = run(known_at(0, "close", pos_=0), set_position(100, 0, 0.0), ev("stop", 20.0, 100), pos(50, 20.2))
    assert (s["angle"], s["last_dir"], s["pos"]) == (18, "open", 50)


def test_ha_move_that_jumps_to_its_target_then_stops_part_way():
    # The motor reports the target at once, the real position only at the stop
    s = run(known_at(18, "open", pos_=100), set_position(0, 100, 0.0), pos(0, 0.5), ev("stop", 20.0, 0), pos(50, 20.2))
    assert (s["angle"], s["pos"]) == (0, 50)


def test_remote_press_that_stops_an_ha_move_counts():
    s = run(known_at(18, "open", pos_=100), set_position(0, 100, 0.0), ev("open", 20.0, 0), ev("stop", 20.1, 0),
            pos(50, 20.2))
    assert (s["angle"], s["last_dir"]) == (1, "open")


def test_remote_press_that_stops_remote_travel_counts():
    s = run(known_at(18, "open", pos_=100), ev("close", 0.0, 100), {"kind": "settle", "ts": 3.0},
            ev("open", 20.0, 100), ev("stop", 20.1, 100), pos(50, 20.2))
    assert (s["angle"], s["last_dir"]) == (1, "open")


def test_remote_long_press_with_its_late_report():
    # The door blind on 29.12 02:44: two presses, travel up for 42 s, the position 0.1 s after the stop
    s = run(known_at(0, "close", pos_=0), ev("open", 14.83, 0), ev("stop", 15.40, 0), ev("open", 15.76, 0),
            ev("stop", 15.87, 0), ev("open", 16.25, 0), {"kind": "settle", "ts": 19.26}, ev("stop", 58.10, 0),
            pos(100, 58.20))
    assert (s["angle"], s["last_dir"], s["pos"]) == (18, "open", 100)


def test_unreported_ha_stop_shows_up_with_a_later_remote_press():
    s = run(known_at(18, "open", pos_=100), set_position(0, 100, 0.0), ev("open", 300.0, 0), pos(50, 300.05),
            ev("stop", 300.1, 50))
    assert (s["angle"], s["last_dir"], s["pos"]) == (1, "open", 50)


def test_travel_with_missed_commands_after_an_ha_move_still_counts():
    s = run(known_at(18, "open", pos_=100), set_position(0, 100, 0.0), pos(0, 7.0), pos(60, 300.0))
    assert (s["angle"], s["last_dir"]) == (18, "open")


def test_long_unavailable_forgets_an_open_command():
    s = run(known_at(9, "open", pos_=0), ev("close", 0.0, 0), {"kind": "unavailable", "ts": 1.0},
            {"kind": "available", "ts": 101.0}, *presses("open", 1, start=200.0))
    assert not s["known"]


def test_ha_position_100_at_100_turns_slats_up():
    s = run(known_at(18, "open", pos_=100), set_position(100, 100, 0.0))
    assert (s["angle"], s["last_dir"]) == (18, "open")


def test_ha_move_replaces_an_open_remote_command():
    # A remote press whose stop got lost, then HA's move: the press's settle must not count as travel
    s = run(known_at(9, "open", pos_=0), ev("close", 0.0, 0), set_position(100, 0, 0.5), {"kind": "settle", "ts": 3.0})
    assert (s["angle"], s["last_dir"]) == (18, "open")


def slats_to(state, target, **kwargs):
    return json.loads(str(macros.slats_to(state, target, **kwargs)))


def test_slats_to_unknown_on_a_raised_blind_gives_none():
    assert slats_to(UNKNOWN_AT(60), 9) is None


def test_slats_to_unknown_on_a_lowered_blind_shuts_first():
    assert slats_to(UNKNOWN_AT(0), 9) == ["shut"] + ["open"] * 5
    assert slats_to(UNKNOWN_AT(2), 0) == ["shut"]


def test_slats_to_live_position_wins_over_the_last_seen():
    # the cover says it's up now: no position 0 command
    assert slats_to(UNKNOWN_AT(0), 9, position=100) is None
    assert slats_to(UNKNOWN_AT(60), 9, position=1) == ["shut"] + ["open"] * 5


def test_slats_to_already_there_gives_no_presses():
    assert slats_to(known_at(9, "open", pos_=0), 9) == []
    assert slats_to(known_at(10, "open", pos_=0), 9) == ["close"]


def test_slats_to_after_travel_down():
    assert slats_to(known_at(0, "close", pos_=0), 9) == ["open"] * 5
    # 1, 3, ..., 17, 18
    assert slats_to(known_at(0, "close", pos_=0), 18) == ["open"] * 10


def test_slats_to_after_travel_up():
    assert slats_to(known_at(18, "open", pos_=100), 9) == ["close"] * 5


def sun(elevation, azimuth, mode):
    return json.loads(str(macros.sun_slats(elevation, azimuth, mode)))


def test_night_shuts_like_close():
    assert sun(30, 255, "night")["target"] == 0


def test_no_direct_sun_gives_default_open():
    assert sun(-5, 255, "day") == {"target": 9, "direct": False, "profile": None}
    # morning sun from the east, behind the house
    assert sun(20, 100, "day")["target"] == 9


def test_day_slats_follow_the_sun():
    # straight in at 34 degrees: slats along the rays, room-side edge down by 34
    s = sun(34, 255, "day")
    assert (s["target"], s["direct"], s["profile"]) == (12, True, 34.0)


def test_profile_angle_grows_off_axis():
    # 60 degrees off the window's axis the sun looks higher to the slats
    assert sun(20, 315, "day")["profile"] == 36.1


def test_high_sun_stops_4_steps_above_default_open():
    for elevation in (45, 60, 80):
        assert sun(elevation, 255, "day")["target"] == 13


def test_tv_slats_stop_4_steps_below_default_open():
    # across the rays would be nearly shut (1)
    assert sun(34, 255, "tv")["target"] == 5
    assert sun(2, 255, "tv")["target"] == 5


def test_sun_target_stays_within_4_steps():
    for mode in ("day", "tv"):
        for elevation in range(1, 90):
            for azimuth in range(170, 341, 10):
                assert 5 <= sun(elevation, azimuth, mode)["target"] <= 13


def test_slat_degrees():
    assert str(macros.slat_degrees(9)) == "10"
    assert str(macros.slat_degrees(None)) == "None"


def with_tilt(state, tilt):
    return dict(state, tilt=tilt)


def test_step_setting_4_keeps_whole_numbers():
    s = run(known_at(0, "close", pos_=0), *presses("open", 2))
    assert s["angle"] == 3 and isinstance(s["angle"], int)


def test_step_setting_sizes():
    # 10 % turns half of 40 % (measured), 70 % half more, 100 % twice as much
    for setting, angle in ((1, 2.5), (4, 5), (7, 7.5), (10, 10)):
        s = run(with_tilt(known_at(0, "close", pos_=0), setting), *presses("open", 3))
        assert s["angle"] == angle, setting


def test_measured_angles_at_10_percent():
    # Middle blind, 30.12, a phone level: the start and 14 presses up, room-side edge down positive, without two
    # readings taken twice. The phone read about 5 % more than for the degree table, and in the middle one press is
    # about 10 degrees
    measured = [-67.5, -65.5, -64.5, -60, -50, -41, -29, -20, -13, -2, 12, 28, 41, 52, 65]
    s = with_tilt(known_at(0, "close", pos_=0), 1)
    misses = []
    for reading in measured:
        misses.append(float(str(macros.slat_degrees(s["angle"]))) - reading * 0.94)
        s = run(s, *presses("open", 1))
    assert (sum(miss * miss for miss in misses) / len(misses)) ** 0.5 < 10


def test_step_setting_comes_with_the_inputs():
    s = run(known_at(0, "close", pos_=0), dict(ev("open", 0.0, 0), tilt=1.0), dict(ev("stop", 0.1, 0), tilt=1.0))
    assert (s["angle"], s["tilt"]) == (0.5, 1)


def test_small_steps_need_more_presses_to_saturate():
    # setting 1: 0.5 and then 1 each, 19 presses reach the end
    assert not run(with_tilt(UNKNOWN_AT(0), 1), *presses("close", 18))["known"]
    assert run(with_tilt(UNKNOWN_AT(0), 1), *presses("close", 19))["known"]


def test_small_presses_then_a_big_one_are_not_the_end():
    # The middle blind on 30.12: a few presses at 10 %, then one at 100 %, was counted as the end
    s = run(with_tilt(known_at(6, "close", pos_=0), 1), *presses("open", 6))
    assert s["angle"] == 11.5
    s = run(with_tilt(s, 10), *presses("open", 1, start=200.0))
    assert s["angle"] == 15.5


def test_planner_uses_the_step_setting():
    # setting 1 from 0: 0.5, 1.5, ... 9.5 after 10 presses, then the slack half step back to 9
    assert slats_to(with_tilt(known_at(0, "close", pos_=0), 1), 9) == ["open"] * 10 + ["close"]


def test_planner_takes_the_nearest_angle_when_none_is_exact():
    # 100 %: 2, 6, 10
    assert slats_to(with_tilt(known_at(0, "close", pos_=0), 10), 9) == ["open"] * 3


def test_planner_goes_by_the_end_for_an_exact_angle():
    # half a step off after presses at 10 %, back at 40 %: down to 0 in 3 presses, then 1, 3, ... 9
    for position in (0, 60):
        assert slats_to(with_tilt(known_at(4.5, "open", pos_=position), 4), 9) == ["close"] * 3 + ["open"] * 5


def test_degrees_between_half_steps():
    assert str(macros.slat_degrees(8.5)) == "5"


def test_slats_to_shuts_in_one_go_when_quicker():
    # 18 down to 1: 9 close presses, or shut (3) and 1 open press
    assert slats_to(known_at(18, "open", pos_=0), 1) == ["shut", "open"]
    assert slats_to(known_at(15, "open", pos_=0), 0) == ["shut"]


def test_slats_to_presses_when_quicker_than_shutting():
    assert slats_to(known_at(9, "open", pos_=0), 18) == ["open"] * 5
    # 17 to 9: up to the end, then down with the slack half step
    assert slats_to(known_at(17, "open", pos_=0), 9) == ["open"] + ["close"] * 5


def test_slats_to_never_shuts_a_raised_blind():
    # a position 0 command would lower it
    assert slats_to(known_at(18, "open", pos_=100), 1) == ["close"] * 9


# Reset (Open) on a lowered blind: the presses to the default open

def test_reset_when_already_at_default_needs_nothing():
    assert slats_to(known_at(9, "open", pos_=0), 9) == []


def test_reset_from_either_end():
    assert slats_to(known_at(0, "close", pos_=1), 9) == ["open"] * 5
    assert slats_to(known_at(18, "open", pos_=0), 9) == ["close"] * 5


def test_reset_from_4_needs_a_reversal():
    # 6, 8, 10 never hits 9; 3 open to 10, then 1 close (slack) to 9
    assert slats_to(known_at(4, "open", pos_=0), 9) == ["open"] * 3 + ["close"]


def test_reset_one_off_default_goes_exact():
    assert slats_to(known_at(8, "open", pos_=0), 9) == ["open", "close"]
    assert slats_to(known_at(10, "close", pos_=0), 9) == ["close", "open"]


def test_every_angle_reaches_every_target_within_the_limit():
    for angle in range(0, 19):
        for last in ("open", "close", None):
            for target in range(0, 19):
                result = slats_to(known_at(angle, last, pos_=0), target)
                assert result is not None and len(result) <= 40, (angle, last, target)


# Sunny or cloudy

def shines(cover, condition="cloudy", previous=False):
    return json.loads(str(macros.sun_shines(cover, condition, previous)))


def test_sunny_below_35_cloudy_above_55():
    assert shines(34, previous=False) is True
    assert shines(56, previous=True) is False


def test_between_the_lines_keeps_the_last_state():
    assert shines(35, previous=False) is False
    assert shines(55, previous=True) is True
    assert shines(45, previous=True) is True


def test_without_cover_the_condition_decides():
    assert shines(None, "sunny") is True
    assert shines(None, "rainy", previous=True) is False


def test_unavailable_weather_keeps_the_last_state():
    assert shines(None, "unavailable", previous=True) is True
    assert shines(None, "unknown", previous=False) is False


# Package

def package():
    return yaml.safe_load(open(f"{CONFIG}/packages/blind_slats.yaml"))


def slat_sensors():
    return {
        sensor["default_entity_id"]: block
        for block in package()["template"]
        for sensor in block.get("sensor", [])
        if sensor["default_entity_id"].startswith("sensor.blind_slats_")
    }


def slat_sensor_ids():
    return set(slat_sensors())


def unavailable_triggers(sensor_id):
    block = slat_sensors()[sensor_id]
    found = set()
    for trigger in block["triggers"]:
        if trigger.get("to") == "unavailable":
            ids = trigger["entity_id"]
            found |= set(ids if isinstance(ids, list) else [ids])
    return found


def test_every_blind_has_a_slat_sensor():
    assert slat_sensor_ids() == {"sensor.blind_slats_left_door", "sensor.blind_slats_middle", "sensor.blind_slats_right"}


def test_tv_mode_and_game_time_use_the_least_sun():
    sensor = next(s for b in package()["template"] for s in b.get("sensor", []) if s["unique_id"] == "repo_blinds_sun_slats")

    def render(template, *on):
        attributes = {"elevation": 34, "azimuth": 255}
        return env.from_string(template).render(
            is_state=lambda entity, state: (entity in on) == (state == "on"),
            state_attr=lambda entity, name: attributes[name],
        ).strip()

    sunny, tv, game = "binary_sensor.blinds_sunny", "input_boolean.tv_mode", "input_boolean.game_time"
    night = "binary_sensor.blinds_night"
    for on, mode, target in (
        ((sunny,), "day", "12"),
        ((sunny, tv), "tv", "5"),
        ((sunny, game), "tv", "5"),
        ((sunny, tv, game), "tv", "5"),
        ((game,), "tv", "9"),
        ((sunny, game, night), "night", "0"),
    ):
        assert render(sensor["attributes"]["mode"], *on) == mode, on
        assert render(sensor["state"], *on) == target, on


def test_unavailable_event_entity_makes_unknown():
    assert "event.living_room_blinds_left_door_local_motor_command" in unavailable_triggers("sensor.blind_slats_left_door")


def test_ha_stop_while_the_slats_turn_makes_the_angle_unknown():
    # The Test tab's open: position 100, then a stop before the blind travels
    s = run(known_at(0, "close", pos_=0), {"kind": "set_position", "target": 100, "pos": 0, "ts": 100.0},
            {"kind": "stop_call", "ts": 101.0}, ev("stop", 101.1, 100), {"kind": "stop_call", "ts": 102.0},
            ev("stop", 102.1, 100), pos(1, 103.0))
    assert (s["angle"], s["known"], s["pos"]) == (None, False, 1)
    assert json.loads(str(macros.slats_to(s, 9, position=1)))[0] == "shut"
    # Close makes it known again
    s = run(s, {"kind": "set_position", "target": 0, "pos": 1, "ts": 120.0})
    assert (s["angle"], s["known"]) == (0, True)


def test_ha_stop_of_a_travelling_blind_keeps_its_direction():
    s = run(known_at(0, "close", pos_=0), {"kind": "set_position", "target": 100, "pos": 0, "ts": 100.0},
            {"kind": "stop_call", "ts": 110.0})
    assert (s["angle"], s["known"]) == (18, True)


def test_ha_stop_without_a_run_changes_nothing():
    s = run(known_at(9, "open", pos_=0), {"kind": "stop_call", "ts": 100.0})
    assert (s["angle"], s["known"]) == (9, True)


def test_the_motors_own_stop_after_close_keeps_the_angle():
    s = run(known_at(9, "open", pos_=0), {"kind": "set_position", "target": 0, "pos": 0, "ts": 100.0}, ev("stop", 102.0, 0))
    assert (s["angle"], s["known"]) == (0, True)


def test_every_slat_sensor_hears_ha_stop_calls():
    blocks = [b for b in package()["template"] if any(
        s["default_entity_id"].startswith("sensor.blind_slats_") for s in b.get("sensor", []))]
    assert len(blocks) == 3
    for block in blocks:
        stop = next(t for t in block["triggers"] if t.get("id") == "stop_call")
        assert stop["event_data"] == {"domain": "cover", "service": "stop_cover"}


def test_timed_open_raises_waits_and_stops():
    scripts = yaml.safe_load(open(f"{CONFIG}/scripts/blinds.yaml"))
    choose = next(step["choose"] for step in scripts["blind_run_middle"]["sequence"] if "choose" in step)
    steps = next(c["sequence"] for c in choose if "open_timed" in c["conditions"])
    assert [s.get("action", "delay") for s in steps] == [
        "cover.set_cover_position", "delay", "cover.stop_cover", "delay", "cover.stop_cover"]
    # Before the motor's own slat press, 1.75 s after the first stop
    assert steps[3]["delay"] == "00:00:01"
    assert steps[0]["data"] == {"position": 100}
    delay = env.from_string(steps[1]["delay"]["milliseconds"])
    for value, expected in (("1.0", "1000"), ("0.57", "570"), ("1.29", "1290")):
        assert delay.render(states=lambda entity: value) == expected


def test_the_test_tab_leaves_the_door_blind_alone():
    scripts = yaml.safe_load(open(f"{CONFIG}/scripts/blinds.yaml"))
    template = env.from_string(scripts["blinds_run"]["sequence"][0]["variables"]["base_blinds"])

    def blinds(**data):
        return template.render(door_open=False, **data).strip()

    assert blinds(move="full_close", skip_door=True) == "['middle', 'right']"
    assert blinds(move="open_timed", skip_door=True) == "['middle', 'right']"
    assert blinds(move="full_close") == "['left_door', 'middle', 'right']"
    timed = scripts["blinds_open_timed"]["sequence"][0]["data"]["variables"]
    assert timed == {"move": "open_timed", "skip_door": True}
    views = yaml.safe_load(open(f"{CONFIG}/dashboards/main.yaml"))["views"]
    assert views[-1]["path"] == "test"
    actions = [c["tap_action"] for c in views[-1]["sections"][0]["cards"] if "tap_action" in c]
    assert [a["target"]["entity_id"] for a in actions] == ["script.blinds_run", "script.blinds_open_timed"]
    assert actions[0]["data"]["variables"] == {"move": "full_close", "skip_door": True}


failed = 0
for name, test in list(globals().items()):
    if name.startswith("test_") and callable(test):
        try:
            test()
            print(f"{name}: ok")
        except Exception as error:
            failed += 1
            print(f"{name}: FAIL {type(error).__name__} {error}")
sys.exit(1 if failed else 0)
