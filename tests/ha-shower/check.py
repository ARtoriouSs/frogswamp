import json
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jinja2
import yaml

CONFIG = sys.argv[1]
TZ = timezone(timedelta(hours=1))

env = jinja2.Environment(loader=jinja2.FileSystemLoader(f"{CONFIG}/custom_templates"))
env.filters["to_json"] = json.dumps
env.filters["from_json"] = json.loads
shower = env.get_template("shower.jinja").module


def replay(samples, minutes=180):
    """[minute, humidity] reports and the tick of every minute; the minutes it turned on (and since when) and off"""
    inputs = sorted([(m * 60, h) for m, h in samples] + [(m * 60, None) for m in range(int(samples[0][0]), minutes)],
                    key=lambda item: item[0])
    state, humidity, changes = {}, None, []
    for ts, reported in inputs:
        humidity = reported if reported is not None else humidity
        was = state.get("on", False)
        state = json.loads(str(shower.shower_next(state, {"ts": ts, "humidity": humidity})))
        if state["on"] != was:
            changes.append((state["on"], ts / 60, state["since"] / 60))
    return changes


# Recorded in December 2026, minutes from the first report over the line
SHOWER = [(-30, 47.7), (-5, 47.7), (-0.2, 49), (0, 53.1), (0.2, 58), (0.5, 62), (1, 64), (1.5, 66), (4, 65), (9, 64), (12, 62),
          (15, 60), (18, 59), (19, 58), (21, 57), (22, 55), (22.5, 54), (24, 52), (28, 50), (42, 48), (79, 46)]
SHORT_SHOWER = [(-30, 38), (-2, 38), (-0.2, 41), (0, 43.5), (0.3, 48), (0.6, 50), (1, 52), (1.5, 56), (2.5, 54), (3, 50),
                (3.3, 47), (3.6, 45), (4, 44), (6, 42), (39, 41)]
SPIKE = [(-30, 31), (-2, 31), (-0.2, 36), (0, 46), (0.4, 44), (0.8, 35), (1.2, 34), (6, 32), (17, 34)]
SLOW_TAIL = [(-30, 34), (-8, 36), (-0.2, 39), (0, 43.6), (0.5, 46), (1, 49), (1.5, 52), (3, 51), (12, 50), (15, 47),
             (19, 45), (25, 43), (36, 42), (73, 41), (133, 40)]


def test_shower_turns_on_soon_and_off_when_most_of_the_rise_is_gone():
    (on, at, since), (off, ended, _) = replay(SHOWER)
    assert on and not off
    assert since == 0 and 1 <= at <= 2
    assert 18 <= ended <= 25


def test_short_shower():
    (_, at, since), (_, ended, _) = replay(SHORT_SHOWER)
    assert since == 0 and at <= 2 and 3 <= ended <= 7


def test_spike_of_under_a_minute_is_no_shower():
    assert replay(SPIKE) == []


def test_slow_drying_does_not_keep_it_on():
    changes = replay(SLOW_TAIL)
    assert len(changes) == 2 and changes[1][1] <= 40


def test_slow_rise_is_no_shower():
    assert replay([(m, 40 + m / 2) for m in range(0, 60)]) == []


def test_exactly_5_points_is_no_shower():
    assert replay([(-30, 40), (0, 45), (20, 40)]) == []


def test_a_rise_in_one_report_after_a_long_silence_counts():
    assert replay([(-60, 40), (0, 50), (15, 41)])[0][2] == 0


def test_humidity_that_never_falls_ends_after_2_hours():
    assert replay([(-30, 40), (0, 60)])[1][1] == 120


def test_an_offline_sensor_that_comes_back_higher_is_no_shower():
    state = json.loads(str(shower.shower_next({}, {"ts": 0, "humidity": 40})))
    state = json.loads(str(shower.shower_next(state, {"ts": 60, "humidity": None})))
    for ts in (3600, 3700):
        state = json.loads(str(shower.shower_next(state, {"ts": ts, "humidity": 50})))
    assert not state["on"]


# The bedtime template of sensor.actual_bedtime, with the few Home Assistant functions it uses

def at(text, day=30):
    hour, minute = map(int, text.split(":"))
    return datetime(2026, 12, day, hour, minute, tzinfo=TZ)


def bedtime_template():
    for block in yaml.safe_load(open(f"{CONFIG}/packages/schedule.yaml"))["template"]:
        for sensor in block.get("sensor", []):
            if sensor["unique_id"] == "repo_actual_bedtime":
                return block["actions"][0]["variables"]["bedtime"]


def set_globals(**values):
    # An imported macro keeps the globals of its first import
    env.cache.clear()
    env.globals.update(values)


def window(now, start="22:00", end="09:30"):
    """The next start and end of the late evening, as the time sensors have them (a passed one stays for 1 min)"""
    def coming(text):
        hour, minute = map(int, text.split(":"))
        time = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return time if time > now - timedelta(minutes=1) else time + timedelta(days=1)

    return {"sensor.time_late_evening_start": coming(start).isoformat(), "sensor.time_late_evening_end": coming(end).isoformat()}


def bedtime(trigger, now, planned, old=None, final=False, early=False, on=(), since=None):
    entities = {"sensor.next_bedtime": planned.isoformat(), "sensor.actual_bedtime": (old or planned).isoformat(), **window(now)}
    attributes = {"planned": planned.isoformat(), "final": final, "early": early}

    class States(SimpleNamespace):
        def __call__(self, entity):
            return entities.get(entity, "unknown")

    changed = SimpleNamespace(last_changed=now - timedelta(hours=1))
    states = States(binary_sensor=SimpleNamespace(bedtime_devices_on=changed), input_boolean=SimpleNamespace(nobody_home=changed))
    set_globals(
        trigger=SimpleNamespace(id=trigger, event=SimpleNamespace(data={"since": since.timestamp() if since else None})),
        now=lambda: now, timedelta=timedelta, states=states, state_attr=lambda entity, name: attributes.get(name),
        is_state=lambda entity, state: (entity in on) == (state == "on"),
        as_local=lambda value: value if value.tzinfo else value.replace(tzinfo=TZ),
        as_datetime=lambda value, default=None: datetime.fromtimestamp(value, TZ) if isinstance(value, float)
        else value if isinstance(value, datetime) else datetime.fromisoformat(value.strip()) if value and value != "unknown" else default,
    )
    return eval(env.from_string(bedtime_template()).render().strip())


MIDNIGHT = at("00:00", 31)


def test_shower_brings_bedtime_earlier():
    result = bedtime("shower", at("22:31"), MIDNIGHT, since=at("22:30"))
    assert result["at"] == at("23:00").isoformat()
    assert result["final"] and result["early"] and result["shower"]


def test_shower_moves_bedtime_later_and_the_screens_do_not_move_it_again():
    result = bedtime("shower", at("00:46", 31), MIDNIGHT, old=at("01:00", 31), since=at("00:45", 31),
                     on=("binary_sensor.bedtime_devices_on",))
    assert result["at"] == at("01:15", 31).isoformat()
    assert result["final"] and not result["early"]
    again = bedtime("check", at("01:14", 31), MIDNIGHT, old=at("01:15", 31), final=True,
                    on=("binary_sensor.bedtime_devices_on",))
    assert again["at"] == at("01:15", 31).isoformat()


def test_shower_after_the_bedtime_moves_it():
    result = bedtime("shower", at("02:41", 31), MIDNIGHT, final=True, since=at("02:40", 31))
    assert result["at"] == at("03:10", 31).isoformat()


def test_shower_after_an_early_bedtime_keeps_it_early():
    # The night heat ran already, its schedule must not run again
    result = bedtime("shower", at("23:56"), MIDNIGHT, old=at("22:15"), final=True, early=True, since=at("23:55"))
    assert result["at"] == at("00:25", 31).isoformat() and result["early"]


def test_shower_changes_nothing_on_vacation_or_in_bed():
    for entity in ("input_boolean.vacation", "input_boolean.in_bed"):
        result = bedtime("shower", at("22:31"), MIDNIGHT, since=at("22:30"), on=(entity,))
        assert result["at"] == MIDNIGHT.isoformat() and not result["early"], entity


def test_without_a_shower_the_plan_stays():
    result = bedtime("check", at("23:59"), MIDNIGHT)
    assert result["at"] == MIDNIGHT.isoformat() and result["final"] and not result["shower"]


def automation():
    return next(a for a in yaml.safe_load(open(f"{CONFIG}/automations/bedtime.yaml")) if a["id"] == "repo_bedtime_by_shower")


def late_evening(now, **kwargs):
    entities = window(now, **kwargs)
    set_globals(now=lambda: now, states=lambda entity: entities.get(entity, "unknown"), timedelta=timedelta,
                       as_datetime=lambda value, default=None: datetime.fromisoformat(value) if value != "unknown" else default)
    return str(env.get_template("late_evening.jinja").make_module().late_evening()) == "True"


def test_late_evening_is_from_its_start_to_its_end():
    for time, expected in (("21:59", False), ("22:00", True), ("23:59", True), ("00:00", True), ("04:35", True), ("09:29", True),
                           ("09:30", False), ("12:00", False)):
        assert late_evening(at(time)) is expected, time


def test_late_evening_can_start_after_midnight():
    assert late_evening(at("01:00"), start="00:30") and not late_evening(at("23:00"), start="00:30")


def test_in_bed_sets_the_bedtime_in_the_late_evening_only():
    for now in (at("22:05"), at("04:50", 31), at("08:00", 31)):
        assert bedtime("in_bed", now, MIDNIGHT)["at"] == now.isoformat(), now
    assert bedtime("in_bed", at("15:00"), MIDNIGHT)["at"] == MIDNIGHT.isoformat()


def test_screens_push_the_bedtime_until_the_end_of_the_late_evening():
    screens = ("binary_sensor.bedtime_devices_on",)
    assert bedtime("check", at("23:59"), MIDNIGHT, on=screens)["at"] == at("00:30", 31).isoformat()
    late = bedtime("check", at("03:59", 31), MIDNIGHT, old=at("04:00", 31), on=screens)
    assert late["at"] == at("04:30", 31).isoformat() and not late["final"]
    assert bedtime("check", at("09:14", 31), MIDNIGHT, old=at("09:15", 31), on=screens)["at"] == at("09:30", 31).isoformat()
    assert bedtime("check", at("09:29", 31), MIDNIGHT, old=at("09:30", 31), on=screens)["final"]


def test_screens_push_after_a_restart_stops_at_last_nights_end():
    result = bedtime("plan", at("11:00", 31), MIDNIGHT, on=("binary_sensor.bedtime_devices_on",))
    assert result["at"] == at("09:30", 31).isoformat()


def test_screens_push_when_the_window_starts_after_the_bedtime():
    saved = dict(window.__kwdefaults__ or {}), window.__defaults__
    window.__defaults__ = ("01:00", "09:30")
    try:
        assert bedtime("check", at("23:59"), MIDNIGHT, on=("binary_sensor.bedtime_devices_on",))["at"] == at("00:30", 31).isoformat()
    finally:
        window.__defaults__ = saved[1]


def test_screens_off_bring_the_bedtime_to_now():
    early = bedtime("early", at("22:30"), MIDNIGHT)
    assert early["at"] == at("22:30").isoformat() and early["early"]
    # pushed to 02:00, then the screens go off
    later = bedtime("early", at("01:40", 31), MIDNIGHT, old=at("02:00", 31))
    assert later["at"] == at("01:40", 31).isoformat() and later["final"] and not later["early"]
    assert bedtime("early", at("21:00"), MIDNIGHT)["at"] == MIDNIGHT.isoformat()


def shower_counts(now, bedtime_at):
    entities = {"sensor.actual_bedtime": bedtime_at.isoformat(), **window(now)}
    set_globals(now=lambda: now, states=lambda entity: entities.get(entity, "unknown"), timedelta=timedelta,
                       as_datetime=lambda value, default=None: datetime.fromisoformat(value) if value != "unknown" else default)
    return env.from_string(automation()["conditions"][0]).render().strip() == "True"


def test_showers_of_the_late_evening_count_but_not_the_morning_one():
    assert shower_counts(at("22:42"), MIDNIGHT)
    # the shower of 29.12
    assert shower_counts(at("04:33", 31), MIDNIGHT)
    # up at 08:00, before the wakeup, the bedtime was at 00:00
    assert not shower_counts(at("08:00", 31), MIDNIGHT)
    # still up all night
    assert shower_counts(at("08:00", 31), at("08:00", 31))
    assert not shower_counts(at("16:22"), MIDNIGHT)


def test_in_bed_closes_the_blinds_with_the_balcony_door_too():
    actions = next(a for a in yaml.safe_load(open(f"{CONFIG}/automations/in_bed.yaml")) if a["id"] == "repo_in_bed")["actions"]
    step = next(a for a in actions if "script.blinds_full_close" in json.dumps(a))
    # not `scheduled`: that leaves the door open for the coals
    assert step["then"] == [{"action": "script.blinds_full_close", "continue_on_error": True}]
    assert "binary_sensor.guests_in_living_room" in json.dumps(step["if"])


# The night heat after a move of the bedtime (custom_templates/night_heat.jinja): floors and towel from 1 h before it, 3 h

def night_lease(now, bedtime_at, fresh, ends=None, anchor="Bedtime", offset=-60):
    values = {"sensor.actual_bedtime": bedtime_at.isoformat(), "input_select.time_anchor_towel_master": anchor,
              "input_number.time_offset_towel_master": str(offset), "input_number.time_duration_towel_master": "3.0"}
    set_globals(
        now=lambda: now, timedelta=timedelta, states=lambda entity: values[entity],
        is_state=lambda entity, state: entity == "timer.heat_towel_master" and state == "active" and ends is not None,
        as_datetime=lambda value, default=None: datetime.fromisoformat(value),
    )
    macros = env.get_template("night_heat.jinja").make_module()
    return int(str(macros.night_lease("towel_master", "towel_master", fresh)))


def test_shower_starts_night_heat_that_has_not_run():
    assert night_lease(at("22:31"), at("23:00"), True) == 180


def test_shower_starts_night_heat_that_is_over():
    assert night_lease(at("03:11", 31), at("03:40", 31), True) == 180


def test_running_night_heat_ends_2_h_after_the_moved_bedtime():
    # 23:00 to 02:00 for a bedtime at 00:00, which moves to 01:15
    assert night_lease(at("00:45", 31), at("01:15", 31), True, ends=at("02:00", 31)) == 150


def test_screens_that_move_the_bedtime_start_nothing_that_is_off():
    assert night_lease(at("23:59"), at("00:30", 31), False) == 0
    assert night_lease(at("23:59"), at("00:30", 31), False, ends=at("02:00", 31)) == 151


def test_night_heat_after_the_bedtime_waits_for_its_time():
    assert night_lease(at("22:31"), at("23:00"), True, offset=30) == 0


def test_night_heat_at_a_set_time_does_not_follow_the_bedtime():
    assert night_lease(at("22:31"), at("23:00"), True, anchor="Time") == 0


def test_night_heat_schedules_follow_the_actual_bedtime():
    source = open(f"{CONFIG}/custom_templates/timings.jinja").read()
    keys = source.split("actual_bedtime_keys = [")[1].split("]")[0]
    for key in ("floor_master_night", "floor_guest_night", "towel_master", "tree_off", "night_target_start", "screens_dim", "cube_night_on"):
        assert f"'{key}'" in keys, key


def test_shower_closes_curtains_and_blinds():
    steps = json.dumps(automation()["actions"])
    assert "script.curtains_close_after_robot" in steps
    close = next(step for step in automation()["actions"] if "if" in step)
    assert "binary_sensor.guests_in_living_room" in json.dumps(close["if"])
    # scheduled leaves the balcony door open for the coals
    assert close["then"] == [{"action": "script.blinds_full_close", "data": {"scheduled": True}}]


def door_deferred(on=(), power=0, lease=False, scheduled=True, move="full_close"):
    template = yaml.safe_load(open(f"{CONFIG}/scripts/blinds.yaml"))["blinds_run"]["sequence"][0]["variables"]["door_deferred"]
    now = at("03:20", 31)
    return env.from_string(template).render(
        base_blinds=["left_door", "middle", "right"], move=move, scheduled=scheduled, now=lambda: now,
        is_state=lambda entity, state: (entity in on) == (state == "on"), states=lambda entity: str(power),
        state_attr=lambda entity, name: now.timestamp() + (60 if lease else -60),
    ).strip() == "True"


def test_balcony_door_stays_while_the_hot_plate_is_out():
    out = ("input_boolean.balcony_hot_plate_out",)
    assert door_deferred(on=out) and door_deferred(power=900) and door_deferred(lease=True)
    assert not door_deferred()
    # the Close button still closes it, and so does the check switched off
    assert not door_deferred(on=out, scheduled=False)
    assert not door_deferred(on=out + ("input_boolean.balcony_blind_power_hold_paused",))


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
