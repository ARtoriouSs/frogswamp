import json

import pytest

import usage

RESULT = {
    "type": "result",
    "usage": {"input_tokens": 10, "cache_creation_input_tokens": 200, "cache_read_input_tokens": 3000, "output_tokens": 40},
    "total_cost_usd": 0.0125,
    "num_turns": 3,
}


def test_from_result_reads_the_claude_result():
    assert usage.from_result(RESULT) == {
        "input": 10, "cache_write": 200, "cache_read": 3000, "output": 40, "cost_usd": 0.0125, "turns": 3}


def test_from_result_without_usage():
    assert usage.from_result({"type": "result", "result": "ok"}) is None
    assert usage.from_result(None) is None


def test_add_counts_total_source_and_person():
    used = usage.from_result(RESULT)
    totals = usage.add(usage.add({}, "assist", "owner", used), "telegram", "partner", used)
    assert totals["total"] == {"requests": 2, "input": 20, "cache_write": 400, "cache_read": 6000, "output": 80,
                               "tokens": 6500, "cost_usd": 0.025, "turns": 6}
    assert totals["source"]["assist"]["tokens"] == 3250
    assert totals["source"]["telegram"]["requests"] == 1
    assert totals["person"]["partner"]["cost_usd"] == 0.0125


def test_add_counts_each_person_and_source_together():
    used = usage.from_result(RESULT)
    totals = usage.add(usage.add(usage.add({}, "voice", "owner", used), "voice", "owner", used), "telegram", "owner", used)
    assert totals["cell"]["owner_voice"]["requests"] == 2
    assert totals["cell"]["owner_telegram"]["tokens"] == 3250
    assert "partner_voice" not in totals["cell"]


def test_add_without_a_person_counts_only_total_and_source():
    totals = usage.add({}, "report", None, usage.from_result(RESULT))
    assert totals["source"]["report"]["requests"] == 1
    assert totals.get("person", {}) == {}
    assert totals.get("cell", {}) == {}


def test_store_keeps_totals_over_a_restart(tmp_path):
    path = tmp_path / "usage.json"
    usage.UsageStore(str(path)).record("assist", "owner", usage.from_result(RESULT))
    again = usage.UsageStore(str(path))
    assert again.snapshot()["total"]["requests"] == 1
    assert json.loads(path.read_text())["person"]["owner"]["tokens"] == 3250


def test_store_starts_empty_from_a_broken_file(tmp_path):
    path = tmp_path / "usage.json"
    path.write_text("{nope")
    assert usage.UsageStore(str(path)).snapshot() == {}


class Backend:
    def __init__(self, used=None, error=None):
        self.used, self.error = used, error

    def ask(self, *args, **kwargs):
        if self.error:
            raise self.error
        return usage_reply("hi", self.used)


def usage_reply(text, used):
    import bridge
    return bridge.Reply(text, "s1", used)


def test_counted_records_each_ask(tmp_path):
    store = usage.UsageStore(str(tmp_path / "u.json"))
    reply = usage.Counted(Backend(used=usage.from_result(RESULT)), store, "assist", "guest").ask("p", "s", None, 10)
    assert reply.text == "hi"
    assert store.snapshot()["person"]["guest"]["requests"] == 1


def test_counted_records_a_failed_ask_that_used_tokens(tmp_path):
    import bridge
    store = usage.UsageStore(str(tmp_path / "u.json"))
    error = bridge.BackendError("error_max_turns")
    error.usage = usage.from_result(RESULT)
    with pytest.raises(bridge.BackendError):
        usage.Counted(Backend(error=error), store, "telegram", "owner").ask("p", "s", None, 10)
    assert store.snapshot()["source"]["telegram"]["tokens"] == 3250


def test_counted_without_a_store_just_asks():
    assert usage.Counted(Backend(), None, "assist", "owner").ask("p", "s", None, 10).text == "hi"
