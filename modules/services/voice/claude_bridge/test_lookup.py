from datetime import datetime, timedelta, timezone

from lookup import MAX_HOURS, resolve, summarize

TZ = timezone(timedelta(hours=1))
START = datetime(2026, 12, 15, 0, tzinfo=TZ)
END = datetime(2026, 12, 16, 0, tzinfo=TZ)
H = timedelta(hours=1)

CANDIDATES = [
    {"entity_id": "binary_sensor.office_window_sensor_contact", "name": "Office window", "aliases": ["Окно в офисе"]},
    {"entity_id": "binary_sensor.bedroom_window_sensor_contact", "name": "Bedroom window", "aliases": []},
    {"entity_id": "binary_sensor.washing_machine_running", "name": "Washing machine running", "aliases": ["Стиралка"]},
    {"entity_id": "binary_sensor.fridge_online", "name": "Fridge online", "aliases": []},
]


def test_resolve_by_entity_id_name_or_alias():
    assert resolve("binary_sensor.fridge_online", CANDIDATES) == {"entity_id": "binary_sensor.fridge_online"}
    assert resolve("office window", CANDIDATES) == {"entity_id": "binary_sensor.office_window_sensor_contact"}
    assert resolve("стиралка", CANDIDATES) == {"entity_id": "binary_sensor.washing_machine_running"}


def test_resolve_by_words_and_several_matches():
    assert resolve("washing machine", CANDIDATES) == {"entity_id": "binary_sensor.washing_machine_running"}
    several = resolve("window", CANDIDATES)
    assert "entity_id" not in several
    assert sorted(several["candidates"]) == ["Bedroom window", "Office window"]


def test_resolve_never_returns_an_entity_outside_the_list():
    found = resolve("light.balcony_string_lights", CANDIDATES)
    assert "entity_id" not in found and found["candidates"] == []


def test_summarize_clips_to_the_window_and_counts_minutes():
    rows = [(START - 5 * H, "off"), (START + 2 * H, "on"), (START + 3 * H, "off")]
    result = summarize(rows, START, END)
    assert result["minutes_in_state"] == {"off": 23 * 60, "on": 60}
    assert result["changes"] == [
        {"at": "2026-12-15 00:00", "state": "off"},
        {"at": "2026-12-15 02:00", "state": "on"},
        {"at": "2026-12-15 03:00", "state": "off"},
    ]
    assert result["changes_total"] == 3 and result["truncated"] is False


def test_summarize_keeps_the_newest_changes_and_all_minutes():
    rows = [(START + i * H, "on" if i % 2 else "off") for i in range(24)]
    result = summarize(rows, START, END, limit=4)
    assert [change["at"] for change in result["changes"]] == [
        "2026-12-15 20:00", "2026-12-15 21:00", "2026-12-15 22:00", "2026-12-15 23:00"]
    assert result["truncated"] is True and result["changes_total"] == 24
    assert result["minutes_in_state"] == {"off": 12 * 60, "on": 12 * 60}


def test_summarize_with_no_rows():
    assert summarize([], START, END) == {"changes": [], "changes_total": 0, "truncated": False, "minutes_in_state": {}}


def test_max_hours_is_the_recorders_31_days():
    assert MAX_HOURS == 31 * 24


def test_summarize_merges_repeated_states():
    rows = [(START, "off"), (START + H, "off"), (START + 2 * H, "on"), (START + 3 * H, "on")]
    result = summarize(rows, START, END)
    assert [change["state"] for change in result["changes"]] == ["off", "on"]
    assert result["minutes_in_state"] == {"off": 120, "on": 22 * 60}


def test_summarize_numbers_gives_min_max_mean_not_minutes():
    rows = [(START, "20.0"), (START + 12 * H, "22.0"), (START + 18 * H, "unavailable")]
    result = summarize(rows, START, END)
    assert result["numbers"] == {"min": 20.0, "max": 22.0, "mean": 20.7, "last": 22.0}
    assert "minutes_in_state" not in result
    assert result["changes"][-1]["state"] == "unavailable"


def test_resolve_skips_aliases_that_are_not_text():
    # HA keeps the entity's own name in the alias list as an object, not a string
    candidates = [{"entity_id": "light.desk", "name": "Desk lamp", "aliases": [object(), "Лампа"]}]
    assert resolve("лампа", candidates) == {"entity_id": "light.desk"}
    assert resolve("desk", candidates) == {"entity_id": "light.desk"}


def test_resolve_prefers_the_entity_over_its_online_monitor():
    candidates = [
        {"entity_id": "binary_sensor.office_window_online", "name": "Office window online", "aliases": [], "monitor": True},
        {"entity_id": "binary_sensor.office_window_sensor_contact", "name": "office_window_sensor Office window", "aliases": []},
    ]
    assert resolve("office window", candidates) == {"entity_id": "binary_sensor.office_window_sensor_contact"}
    assert resolve("office window online", candidates) == {"entity_id": "binary_sensor.office_window_online"}
