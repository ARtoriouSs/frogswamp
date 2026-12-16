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

EMPTY = {"angle": None, "last_dir": None, "known": False, "run_len": 0}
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


def plan(state, move, **kwargs):
    return json.loads(str(macros.slats_plan(state, move, **kwargs)))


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


# Planner

def test_reset_when_already_at_default_skips():
    assert plan(known_at(9, "open", pos_=0), "full_close_open") == {"action": "skip"}


def test_reset_from_closed_only_turns_slats():
    assert plan(known_at(0, "close", pos_=1), "full_close_open") == {"action": "steps", "segments": [["open", 5]]}


def test_reset_from_the_other_end():
    assert plan(known_at(18, "open", pos_=0), "full_close_open") == {"action": "steps", "segments": [["close", 5]]}


def test_open_when_gathered_skips():
    assert plan(known_at(18, "open", pos_=99), "open") == {"action": "skip"}


def test_unknown_runs_full_move():
    assert plan(UNKNOWN_AT(0), "full_close") == {"action": "full"}


def test_raised_blind_runs_full_close():
    assert plan(known_at(18, "open", pos_=60), "full_close") == {"action": "full"}


def test_plan_never_exceeds_max_presses():
    for angle in range(0, 19):
        for last in ("open", "close", None):
            for move in ("full_close", "full_close_open", "open", "open_door"):
                result = plan(known_at(angle, last, pos_=0), move)
                if result["action"] == "steps":
                    assert sum(count for _, count in result["segments"]) <= 40


def test_every_angle_can_reach_default_open():
    for angle in range(0, 19):
        for last in ("open", "close", None):
            assert plan(known_at(angle, last, pos_=0), "full_close_open")["action"] in ("skip", "steps"), (angle, last)


def test_exact_reset_needs_a_reversal_for_odd_parity():
    # 4 open: 6, 8, 10 never hits 9; 3 open to 10, then 1 close (slack) to 9
    assert plan(known_at(4, "open", pos_=0), "full_close_open", tolerance=0) == {"action": "steps", "segments": [["open", 3], ["close", 1]]}


def test_reset_from_4_needs_a_reversal():
    # 6, 8, 10 never hits 9; 3 open to 10, then 1 close (slack) to 9
    assert plan(known_at(4, "open", pos_=0), "full_close_open") == {"action": "steps", "segments": [["open", 3], ["close", 1]]}


def test_reset_one_off_default_goes_exact():
    # 8 after opening: up to 10, then the slack half step back to 9
    assert plan(known_at(8, "open", pos_=0), "full_close_open") == {"action": "steps", "segments": [["open", 1], ["close", 1]]}
    assert plan(known_at(10, "close", pos_=0), "full_close_open") == {"action": "steps", "segments": [["close", 1], ["open", 1]]}


def test_full_close_when_down_with_open_slats_only_turns_slats_the_other_way():
    # 11, 13, 15, 17, 18
    assert plan(known_at(9, "open", pos_=0), "full_close") == {"action": "steps", "segments": [["open", 5]]}


def test_full_close_when_reversed_skips():
    assert plan(known_at(18, "open", pos_=0), "full_close") == {"action": "skip"}
    assert plan(known_at(17, "open", pos_=0), "full_close") == {"action": "steps", "segments": [["open", 1]]}


def slats_to(state, target):
    return json.loads(str(macros.slats_to(state, target)))


def test_slats_to_unknown_gives_none():
    assert slats_to(UNKNOWN_AT(0), 9) is None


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


def test_night_shuts_the_other_way():
    assert sun(30, 255, "night")["target"] == 18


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


def test_tv_slats_cross_the_rays_without_shutting():
    # across the rays: -56, nearest -58
    assert sun(34, 255, "tv")["target"] == 1
    # low sun: as far as it goes short of shut
    assert sun(2, 255, "tv")["target"] == 1


def test_slat_degrees():
    assert str(macros.slat_degrees(9)) == "10"
    assert str(macros.slat_degrees(None)) == "None"


def with_tilt(state, tilt):
    return dict(state, tilt=tilt)


def test_step_setting_4_keeps_whole_numbers():
    s = run(known_at(0, "close", pos_=0), *presses("open", 2))
    assert s["angle"] == 3 and isinstance(s["angle"], int)


def test_smaller_step_setting_turns_less():
    # setting 2: half the steps, 1 and 0.5
    s = run(with_tilt(known_at(0, "close", pos_=0), 2), *presses("open", 3))
    assert s["angle"] == 2.5


def test_bigger_step_setting_turns_more():
    s = run(with_tilt(known_at(0, "close", pos_=0), 8), *presses("open", 2))
    assert s["angle"] == 6


def test_step_setting_comes_with_the_inputs():
    s = run(known_at(0, "close", pos_=0), dict(ev("open", 0.0, 0), tilt=2.0), dict(ev("stop", 0.1, 0), tilt=2.0))
    assert (s["angle"], s["tilt"]) == (0.5, 2)


def test_small_steps_need_more_presses_to_saturate():
    # setting 2: 1 + ceil(17.5 / 1) = 19 presses reach the end
    assert not run(with_tilt(UNKNOWN_AT(0), 2), *presses("close", 18))["known"]
    assert run(with_tilt(UNKNOWN_AT(0), 2), *presses("close", 19))["known"]


def test_planner_uses_the_step_setting():
    # setting 2 from 0: 0.5, 1.5, ... 9.5 after 10 presses, then the slack half step back to 9
    assert slats_to(with_tilt(known_at(0, "close", pos_=0), 2), 9) == ["open"] * 10 + ["close"]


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


def test_oversized_plan_runs_full_move():
    # max_presses is a test-only override of MAX_PRESSES
    assert plan(known_at(0, "close", pos_=1), "full_close_open", max_presses=4) == {"action": "full"}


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


def test_unavailable_event_entity_makes_unknown():
    assert "event.living_room_blinds_left_door_local_motor_command" in unavailable_triggers("sensor.blind_slats_left_door")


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
