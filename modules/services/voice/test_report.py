import json
from datetime import datetime, timezone

import pytest

import report
from bridge import Reply

NOW = datetime(2026, 12, 13, 19, tzinfo=timezone.utc)


class FakeBackend:
    def __init__(self, text):
        self.text = text
        self.calls = []

    def ask(self, prompt, system_prompt, session_id, timeout, attachments=(), deny=(), no_tools=False):
        self.calls.append({"prompt": prompt, "session_id": session_id, "no_tools": no_tools, "timeout": timeout})
        return Reply(self.text, "s1")


def test_week_id():
    assert report.week_id(datetime(2026, 12, 13)) == "2026-W50"
    assert report.week_id(datetime(2027, 1, 1)) == "2026-W53"


def test_snapshot_store_keeps_12(tmp_path):
    store = report.SnapshotStore(str(tmp_path), keep=12)
    for week in range(1, 15):
        store.save(f"2026-W{week:02d}", {"week": week})
    assert len(list(tmp_path.glob("*.json"))) == 12
    assert [s["week"] for s in store.latest(4)] == [14, 13, 12, 11]
    assert not list(tmp_path.glob("*.tmp"))


def test_snapshot_store_empty(tmp_path):
    assert report.SnapshotStore(str(tmp_path / "missing")).latest() == []


def test_snapshot_store_skips_broken_file(tmp_path):
    (tmp_path / "2026-W01.json").write_text("{broken")
    store = report.SnapshotStore(str(tmp_path))
    store.save("2026-W02", {"week": 2})
    assert [s["week"] for s in store.latest()] == [2]


def test_parse_report_plain():
    assert report.parse_report('{"report": "x", "issues": ["a"]}') == {"report": "x", "issues": ["a"], "ideas": []}


def test_parse_report_fenced():
    assert report.parse_report('Вот:\n```json\n{"report": "x"}\n```') == {"report": "x", "issues": [], "ideas": []}


def test_parse_report_rejects_empty():
    for text in ('{"report": ""}', "no json", '{"report": "x", "issues": "a"}'):
        with pytest.raises(ValueError):
            report.parse_report(text)


def test_prompt_with_no_snapshots():
    prompt = report.build_prompt({"restarts": 0}, [])
    assert "Earlier reports: 0" in prompt
    assert '"restarts": 0' in prompt


def test_prompt_has_snapshots_with_only_their_counts():
    digest = {"big": 1, "automation_runs": {"automation.blinds": 14}, "restarts": 3}
    snapshots = [{"week": "2026-W49", "digest": digest, "issues": ["valve"], "ideas": [], "report": "old"}]
    prompt = report.build_prompt({}, snapshots)
    assert "Earlier reports: 1" in prompt and "valve" in prompt
    assert "automation.blinds" in prompt and '"restarts": 3' in prompt
    assert '"big"' not in prompt


def test_run_saves_snapshot(tmp_path):
    store = report.SnapshotStore(str(tmp_path))
    backend = FakeBackend(json.dumps({"report": "Неделя спокойная", "issues": ["valve_offline"], "ideas": []}))
    result = report.run(backend, store, {"restarts": 1}, "rules", 600, NOW)
    assert result == {"report": "Неделя спокойная"}
    saved = json.loads((tmp_path / "2026-W50.json").read_text())
    assert saved["issues"] == ["valve_offline"] and saved["digest"] == {"restarts": 1}
    assert backend.calls[0]["no_tools"] is True and backend.calls[0]["session_id"] is None


def test_run_bad_answer_saves_nothing(tmp_path):
    store = report.SnapshotStore(str(tmp_path))
    with pytest.raises(ValueError):
        report.run(FakeBackend("sorry"), store, {}, "rules", 600, NOW)
    assert not list(tmp_path.glob("*.json"))


def test_run_skips_this_weeks_earlier_snapshot(tmp_path):
    store = report.SnapshotStore(str(tmp_path))
    store.save("2026-W49", {"week": "2026-W49", "issues": ["old"]})
    store.save("2026-W50", {"week": "2026-W50", "issues": ["test run"]})
    backend = FakeBackend(json.dumps({"report": "x"}))
    report.run(backend, store, {}, "rules", 600, NOW)
    prompt = backend.calls[0]["prompt"]
    assert "Earlier reports: 1" in prompt and "test run" not in prompt


def test_parse_report_brace_in_prose():
    text = 'Отчёт {кратко}: {"report": "x", "ideas": ["a"]}'
    assert report.parse_report(text) == {"report": "x", "issues": [], "ideas": ["a"]}
