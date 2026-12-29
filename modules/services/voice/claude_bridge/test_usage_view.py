from usage_view import SERIES, value

TOTALS = {
    "total": {"tokens": 500, "cost_usd": 0.5, "requests": 3},
    "source": {"telegram": {"tokens": 200, "cost_usd": 0.2}},
    "person": {"owner": {"tokens": 450, "cost_usd": 0.45}},
}


def test_series_are_total_sources_and_people():
    assert [(s["group"], s["key"]) for s in SERIES][:9] == [
        ("total", None), ("source", "assist"), ("source", "voice"), ("source", "telegram"), ("source", "report"),
        ("person", "owner"), ("person", "partner"), ("person", "home"), ("person", "guest")]
    assert SERIES[3]["slug"] == "telegram" and SERIES[0]["slug"] == ""


def test_series_have_each_person_with_each_source():
    cells = [s["key"] for s in SERIES if s["group"] == "cell"]
    assert cells == [f"{person}_{source}" for person in ("owner", "partner", "home", "guest") for source in ("voice", "assist", "telegram")]
    assert all(s["slug"] == s["key"] for s in SERIES if s["group"] == "cell")
    assert value({"cell": {"owner_voice": {"tokens": 7}}}, "cell", "owner_voice", "tokens") == 7


def test_value_reads_a_series_and_is_zero_before_its_first_request():
    assert value(TOTALS, "total", None, "tokens") == 500
    assert value(TOTALS, "source", "telegram", "cost_usd") == 0.2
    assert value(TOTALS, "person", "guest", "tokens") == 0
    assert value({}, "total", None, "tokens") == 0
