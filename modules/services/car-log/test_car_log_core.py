import datetime as dt

import pytest

import car_log_core as core


def page(page_id, part, date, km=None, note="", created="2026-11-01T10:00:00.000Z"):
    properties = {
        "Name": {"type": "title", "title": [{"plain_text": f"{part} {date}"}]},
        "Part": {"type": "select", "select": {"name": part} if part else None},
        "Date": {"type": "date", "date": {"start": date} if date else None},
        "Km": {"type": "number", "number": km},
        "Note": {"type": "rich_text", "rich_text": [{"plain_text": note}] if note else []},
    }
    return {"id": page_id, "created_time": created, "properties": properties}


def test_parse_rows_reads_all_fields():
    records, skipped = core.parse_rows([page("p1", "Oil and Oil filter", "2026-05-05", 180000, "Dealer")])
    assert skipped == 0
    assert records == [core.Record("p1", "oil", dt.date(2026, 5, 5), 180000, "Dealer", "2026-11-01T10:00:00.000Z")]


def test_parse_rows_skips_unknown_part_and_missing_date():
    records, skipped = core.parse_rows([page("p1", "Oil filterr", "2026-05-05"), page("p2", "Air filter", None), page("p3", None, "2026-05-05")])
    assert records == []
    assert skipped == 3


def test_parse_rows_empty_km_is_none():
    records, _ = core.parse_rows([page("p1", "Inspection", "2026-10-08")])
    assert records[0].km is None


def test_parse_rows_reads_full_datetime_as_date():
    records, _ = core.parse_rows([page("p1", "Inspection", "2026-10-08T10:00:00.000+02:00")])
    assert records[0].date == dt.date(2026, 10, 8)


def test_latest_same_part_same_day_prefers_higher_km_then_newer_created():
    records, _ = core.parse_rows([
        page("a", "Oil and Oil filter", "2026-11-21", 184000, created="2026-11-21T10:00:00.000Z"),
        page("b", "Oil and Oil filter", "2026-11-21", 184651, created="2026-11-21T09:00:00.000Z"),
        page("c", "Front pads", "2026-11-21", 184651, created="2026-11-21T09:00:00.000Z"),
        page("d", "Front pads", "2026-11-21", 184651, created="2026-11-21T11:00:00.000Z"),
    ])
    latest = core.latest_by_part(records)
    assert latest["oil"].id == "b"
    assert latest["front_pads"].id == "d"


def test_latest_after_removing_newest_falls_back():
    records, _ = core.parse_rows([page("old", "Oil and Oil filter", "2025-04-22", 170122), page("new", "Oil and Oil filter", "2026-05-05", 180000)])
    assert core.latest_by_part(records)["oil"].id == "new"
    remaining = [record for record in records if record.id != "new"]
    assert core.latest_by_part(remaining)["oil"].id == "old"


def test_latest_missing_part_absent():
    records, _ = core.parse_rows([page("p1", "Front pads", "2025-04-22", 170122)])
    assert "rear_pads" not in core.latest_by_part(records)


def test_to_json_newest_first_and_error_flag():
    records, _ = core.parse_rows([page("old", "Air filter", "2021-05-17", 85700), page("new", "Inspection", "2026-10-08")])
    answer = core.to_json(records, core.latest_by_part(records), "2026-11-21T12:00:00+01:00", None, 1)
    assert [row["id"] for row in answer["records"]] == ["new", "old"]
    assert answer["records"][0] == {"id": "new", "part": "inspection", "label": "Inspection", "date": "2026-10-08", "km": None, "note": ""}
    assert answer["latest"]["air_filter"] == {"id": "old", "date": "2021-05-17", "km": 85700}
    assert answer["ok"] is True and answer["skipped"] == 1 and answer["error"] is None
    failed = core.to_json(records, core.latest_by_part(records), None, "notion 503", 0)
    assert failed["ok"] is False and failed["error"] == "notion 503"


@pytest.mark.parametrize("body", [
    {"part": "wheels"},
    {},
    {"part": "oil", "km": -1},
    {"part": "oil", "km": 1000000},
    {"part": "oil", "km": "12"},
    {"part": "oil", "km": True},
    {"part": "oil", "km": 12.5},
])
def test_check_add_rejects(body):
    with pytest.raises(core.LogError):
        core.check_add(body)


def test_check_add_accepts_missing_km():
    assert core.check_add({"part": "inspection"}) == ("inspection", None)
    assert core.check_add({"part": "oil", "km": None}) == ("oil", None)


def test_check_add_accepts_whole_float_km():
    # HA renders the odometer as a float
    assert core.check_add({"part": "oil", "km": 184651.0}) == ("oil", 184651)


def test_new_page_properties():
    properties = core.new_page_properties("oil", dt.date(2026, 11, 21), None)
    assert properties["Name"]["title"][0]["text"]["content"] == "Oil and Oil filter 21.11.2026"
    assert properties["Part"] == {"select": {"name": "Oil and Oil filter"}}
    assert properties["Date"] == {"date": {"start": "2026-11-21"}}
    assert properties["Km"] == {"number": None}
    assert properties["Note"]["rich_text"][0]["text"]["content"] == "HA"


def test_parse_rows_skips_malformed_pages():
    bad_select = page("p2", "Air filter", "2026-01-01")
    bad_select["properties"]["Part"]["select"] = "Air filter"
    bad_created = page("p3", "Inspection", "2026-01-01", created=None)
    records, skipped = core.parse_rows([None, "x", bad_select, {"id": "p4", "properties": []}, bad_created])
    assert skipped == 4
    assert [record.id for record in records] == ["p3"]
    assert core.sort_newest(records)[0].created == ""
