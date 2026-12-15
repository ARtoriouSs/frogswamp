import json
from datetime import datetime, timedelta, timezone

from report_digest import (
    automation_runs,
    battery_changes,
    build_digest,
    complete_days_end,
    due_soon,
    history_rows,
    is_maintenance,
    is_total,
    logbook_entries,
    log_lines,
    manual_actions,
    trim_digest,
    unavailable,
    week_buckets,
    week_means,
    week_totals,
)

END = datetime(2026, 12, 13, 19, tzinfo=timezone.utc)
H = timedelta(hours=1)
D = timedelta(days=1)


def test_week_buckets():
    buckets = week_buckets(END)
    assert len(buckets) == 5
    assert buckets[0] == (END - 7 * D, END)
    assert buckets[4][0] == END - 35 * D


def test_week_totals_sums_days():
    rows = [{"start": END - (i + 1) * D, "change": 1.5} for i in range(7)]
    rows += [{"start": END - (8 + i) * D, "change": 1.5} for i in range(2)]
    assert week_totals(rows, week_buckets(END)) == [10.5, 3.0, None, None, None]


def test_week_totals_missing_week_is_none():
    assert week_totals([], week_buckets(END)) == [None] * 5


def test_week_totals_skips_empty_change():
    rows = [{"start": END - D, "change": None}]
    assert week_totals(rows, week_buckets(END))[0] is None


def test_week_means():
    rows = [
        {"start": END - D, "mean": 20, "min": 18, "max": 23},
        {"start": END - 2 * D, "mean": 22, "min": 19, "max": 24},
    ]
    assert week_means(rows, week_buckets(END))[0] == {"mean": 21.0, "min": 18.0, "max": 24.0}
    assert week_means(rows, week_buckets(END))[1] is None


def test_battery_changes_rise():
    history = {"sensor.door_battery": [(END - 2 * D, "30"), (END - D, "100")]}
    assert battery_changes(history, set()) == [
        {"entity_id": "sensor.door_battery", "from": 30.0, "to": 100.0, "at": (END - D).isoformat()}
    ]
    assert battery_changes({"sensor.x_battery": [(END - 2 * D, "80"), (END - D, "85")]}, set()) == []


def test_battery_changes_through_unavailable():
    history = {"sensor.door_battery": [(END - 3 * D, "10"), (END - 2 * D, "unavailable"), (END - D, "100")]}
    assert battery_changes(history, set())[0]["from"] == 10.0


def test_battery_changes_skips_recharging():
    # a robot vacuum or anything that charges rises again and again in a week
    history = {"sensor.robot_battery": [
        (END - 5 * D, "40"), (END - 5 * D + H, "100"), (END - 3 * D, "35"), (END - 3 * D + H, "100"),
    ]}
    assert battery_changes(history, set()) == []


def test_battery_changes_skips_mobile_app():
    history = {"sensor.pixel_7_battery_level": [(END - 2 * D, "30"), (END - D, "100")]}
    assert battery_changes(history, {"sensor.pixel_7_battery_level"}) == []


def test_unavailable_over_an_hour():
    history = {"switch.plug": [(END - 5 * H, "unavailable"), (END - 5 * H + timedelta(minutes=90), "on")]}
    assert unavailable(history, END) == [{"entity_id": "switch.plug", "hours": 1.5, "times": 1}]
    short = {"switch.plug": [(END - 5 * H, "unavailable"), (END - 5 * H + timedelta(minutes=30), "on")]}
    assert unavailable(short, END) == []


def test_unavailable_until_end():
    history = {"sensor.t": [(END - 2 * H, "unavailable")]}
    assert unavailable(history, END) == [{"entity_id": "sensor.t", "hours": 2.0, "times": 1}]


def test_unavailable_ignores_unknown():
    history = {"sensor.template": [(END - 50 * H, "unknown")]}
    assert unavailable(history, END) == []


def test_unavailable_longest_first():
    history = {
        "sensor.a": [(END - 2 * H, "unavailable")],
        "sensor.b": [(END - 5 * H, "unavailable")],
    }
    assert [row["entity_id"] for row in unavailable(history, END)] == ["sensor.b", "sensor.a"]


def entry(entity_id, when, state="on", **context):
    return {"entity_id": entity_id, "when": when, "state": state, **context}


def test_manual_actions_daily_routine():
    monday = datetime(2026, 12, 7, 19, 5, tzinfo=timezone.utc)
    entries = [entry("light.office", monday, context_user_id="u1"), entry("light.office", monday + D, context_user_id="u1")]
    entries.append(entry("light.office", monday + 3 * D + timedelta(minutes=20)))
    entries += [entry("light.office", monday + 4 * D, context_event_type="automation_triggered") for _ in range(5)]
    entries += [entry("sensor.t", monday + i * D, context_user_id="u1") for i in range(5)]
    assert manual_actions(entries) == [
        {"entity_id": "light.office", "state": "on", "hour": 19, "days": 3, "weekdays": ["Monday", "Tuesday", "Thursday"]}
    ]


def test_manual_actions_counts_days_not_presses():
    monday = datetime(2026, 12, 7, 19, tzinfo=timezone.utc)
    entries = [entry("light.office", monday + i * timedelta(minutes=5), context_user_id="u1") for i in range(6)]
    assert manual_actions(entries) == []


def test_manual_actions_skips_unavailable():
    monday = datetime(2026, 12, 7, 19, tzinfo=timezone.utc)
    entries = [entry("switch.plug", monday + i * D, state="unavailable") for i in range(4)]
    assert manual_actions(entries) == []


def test_logbook_entries_float_and_iso():
    raw = [
        {"entity_id": "light.a", "when": END.timestamp()},
        {"entity_id": "light.b", "when": END.isoformat()},
        {"entity_id": "light.c", "when": None},
    ]
    entries = logbook_entries(raw, timezone.utc)
    assert [e["entity_id"] for e in entries] == ["light.a", "light.b"]
    assert entries[0]["when"] == END and entries[1]["when"] == END


def test_complete_days_end():
    now = datetime(2026, 12, 13, 19, 30, tzinfo=timezone.utc)
    assert complete_days_end(now) == datetime(2026, 12, 13, tzinfo=timezone.utc)


def test_is_maintenance():
    assert is_maintenance("input_datetime.fridge_filter_changed")
    assert is_maintenance("input_datetime.robot_dust_bag_changed")
    assert not is_maintenance("input_datetime.balcony_door_lease_until")
    assert not is_maintenance("input_datetime.wakeup_monday")


class FakeState:
    def __init__(self, state, last_changed):
        self.state, self.last_changed = state, last_changed


def test_history_rows_states_and_minimal_dicts():
    rows = [FakeState("on", END - 2 * H), {"state": "unavailable", "last_changed": (END - H).isoformat()}]
    assert history_rows(rows) == [(END - 2 * H, "on"), (END - H, "unavailable")]


def test_automation_runs():
    entries = [entry("automation.a", END), entry("automation.a", END), entry("automation.b", END), entry("light.x", END)]
    assert automation_runs(entries) == {"automation.a": 2, "automation.b": 1}


def record(level, count, message="m", name="homeassistant.x"):
    return {"name": name, "message": [message], "level": level, "count": count, "first_occurred": 1.0, "timestamp": 2.0}


def test_log_lines_order_and_cut():
    lines = log_lines([record("ERROR", 5), record("WARNING", 9), record("INFO", 50), record("ERROR", 1, "x" * 500)])
    assert [(line["level"], line["count"]) for line in lines] == [("WARNING", 9), ("ERROR", 5), ("ERROR", 1)]
    assert len(lines[2]["message"]) == 300
    assert lines[0]["source"] == "homeassistant.x"


def test_due_soon():
    states = [
        ("sensor.car_oil", "12", "%"),
        ("sensor.fridge_filter_capacity", "5", "%"),
        ("sensor.car_air_filter", "40", "%"),
        ("sensor.tv_power", "5", "%"),
        ("sensor.car_cabin_filter", "unknown", "%"),
        ("sensor.car_odometer", "3", "km"),
    ]
    assert due_soon(states) == [
        {"entity_id": "sensor.fridge_filter_capacity", "left": 5.0},
        {"entity_id": "sensor.car_oil", "left": 12.0},
    ]


def test_is_total():
    assert is_total("sensor.heating_total_bedroom_trv")
    assert is_total("sensor.window_open_total_office")
    assert is_total("sensor.tv_cost_total")
    assert is_total("sensor.devices_energy_total")
    assert not is_total("sensor.room_temperature_hall")


def empty_digest(**changes):
    args = dict(
        end=END, totals={}, means={}, names={}, units={}, battery=[], maintenance=[], due=[],
        unavailable=[], runs={}, manual=[], log=[], restarts=0,
    )
    args.update(changes)
    return build_digest(**args)


def test_build_digest_shape():
    digest = empty_digest(
        totals={"sensor.heating_total_office_trv": [1.0, 2.0, None, None, None]},
        means={"sensor.room_temperature_hall": [{"mean": 21.0, "min": 20.0, "max": 22.0}] + [None] * 4},
        names={"sensor.heating_total_office_trv": "Office valve", "sensor.room_temperature_hall": "Hall"},
        units={"sensor.heating_total_office_trv": "h", "sensor.room_temperature_hall": "°C"},
        restarts=2,
    )
    assert digest["period"] == {"start": (END - 7 * D).isoformat(), "end": END.isoformat()}
    assert digest["weeks"][0] == (END - 7 * D).isoformat()
    assert digest["totals"]["sensor.heating_total_office_trv"] == {
        "name": "Office valve", "unit": "h", "weeks": [1.0, 2.0, None, None, None]
    }
    assert digest["means"]["sensor.room_temperature_hall"]["unit"] == "°C"
    assert digest["restarts"] == 2
    for key in ("battery_changes", "maintenance", "due", "unavailable", "automation_runs", "manual_actions", "log"):
        assert key in digest


def test_trim_digest():
    totals = {"sensor.heating_total_office_trv": [1.0] * 5}
    log = [{"level": "ERROR", "source": "x", "message": "y" * 50, "count": 1, "first": "", "last": ""}] * 5000
    digest = empty_digest(totals=totals, log=log)
    trimmed = trim_digest(digest, limit=10_000)
    assert len(json.dumps(trimmed, ensure_ascii=False)) <= 10_000
    assert trimmed["totals"] == digest["totals"]


def test_trim_digest_measures_like_the_prompt():
    log = [{"level": "ERROR", "source": "x", "message": "y", "count": 1, "first": "", "last": ""}] * 200
    trimmed = trim_digest(empty_digest(log=log), limit=10_000)
    assert len(json.dumps(trimmed, ensure_ascii=False, indent=1)) <= 10_000
