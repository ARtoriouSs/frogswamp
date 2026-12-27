"""The weekly report's digest of the home's week. Pure Python, no Home Assistant imports, so it is unit-tested alone.

report.py reads HA's recorder and hands the rows here; the digest goes to the bridge's /report as JSON
"""

import json
from collections import Counter
from datetime import datetime, timedelta
from functools import reduce

# daily statistics summed per week
TOTAL_PREFIXES = ("sensor.heating_total_", "sensor.window_open_total_")
TOTAL_SUFFIXES = ("_cost_total",)
TOTAL_ENTITIES = ("sensor.devices_energy_total", "sensor.washing_machine_energy", "sensor.dryer_energy")
# daily statistics averaged per week
MEAN_ENTITIES = (
    "sensor.room_temperature_living_room",
    "sensor.room_temperature_bedroom",
    "sensor.room_temperature_office",
    "sensor.room_temperature_master_bathroom",
    "sensor.room_temperature_guest_bathroom",
    "sensor.room_temperature_hall",
    "sensor.balcony_temperature_sensor_temperature",
)
MANUAL_DOMAINS = ("light", "switch", "cover", "climate", "fan", "media_player", "input_boolean", "scene", "script")
# the maintenance capacity sensors (packages/maintenance.yaml, the robot's parts, the printer's ink)
PART_PREFIXES = ("sensor.car_", "sensor.fridge_filter", "sensor.robot_vacuum_", "sensor.printer_")
MAX_DIGEST_CHARS = 100_000
# maintenance dates: packages/maintenance.yaml, the robot's dust bag. Leases and alarm times are input_datetime too
MAINTENANCE_SUFFIX = "_changed"
# lists dropped from the end, longest first, when the digest is too big
TRIMMED = ("log", "unavailable", "manual_actions", "battery_changes", "maintenance")


def is_total(entity_id):
    return entity_id.startswith(TOTAL_PREFIXES) or entity_id.endswith(TOTAL_SUFFIXES) or entity_id in TOTAL_ENTITIES


def is_maintenance(entity_id):
    return entity_id.startswith("input_datetime.") and entity_id.endswith(MAINTENANCE_SUFFIX)


def complete_days_end(now):
    """The last midnight: daily statistics count whole days, so this week is 7 whole days like the older ones"""
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _when(value, tz):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz)
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value).astimezone(tz)
        except ValueError:
            return None
    return value if isinstance(value, datetime) else None


def logbook_entries(raw, tz):
    """Logbook rows with `when` as a local datetime; it comes as a timestamp or as ISO text"""
    entries = []
    for e in raw:
        when = _when(e.get("when"), tz)
        if when is not None:
            entries.append({**e, "when": when})
    return entries


def history_rows(rows):
    """(time, state) from recorder history: State objects, or the small dicts of minimal_response"""
    result = []
    for row in rows:
        if isinstance(row, dict):
            at = row.get("last_changed")
            at = datetime.fromisoformat(at) if isinstance(at, str) else at
            result.append((at, row.get("state")))
        else:
            result.append((row.last_changed, row.state))
    return result


def week_buckets(end, weeks=5):
    return [(end - timedelta(days=7 * (i + 1)), end - timedelta(days=7 * i)) for i in range(weeks)]


def _bucket_rows(rows, buckets):
    grouped = [[] for _ in buckets]
    for row in rows:
        for i, (start, end) in enumerate(buckets):
            if start <= row["start"] < end:
                grouped[i].append(row)
                break
    return grouped


def week_totals(rows, buckets):
    result = []
    for group in _bucket_rows(rows, buckets):
        changes = [row["change"] for row in group if row.get("change") is not None]
        result.append(round(sum(changes), 2) if changes else None)
    return result


def week_means(rows, buckets):
    result = []
    for group in _bucket_rows(rows, buckets):
        group = [row for row in group if row.get("mean") is not None]
        if not group:
            result.append(None)
            continue
        result.append({
            "mean": round(sum(row["mean"] for row in group) / len(group), 1),
            "min": round(min(row["min"] for row in group if row.get("min") is not None), 1),
            "max": round(max(row["max"] for row in group if row.get("max") is not None), 1),
        })
    return result


def _number(state):
    try:
        return float(state)
    except (TypeError, ValueError):
        return None


def battery_changes(history, skip):
    """A new battery: a rise of 20 points or more, or to 95+ from below 50, once in the week. Phones and watches
    are in skip; anything else that rises twice or more charges (the robot vacuum), it isn't a new battery"""
    changes = []
    for entity_id, rows in history.items():
        if entity_id in skip:
            continue
        rises, last = [], None
        for at, state in rows:
            level = _number(state)
            if level is None:
                continue
            if last is not None and (level - last >= 20 or (last < 50 and level >= 95)):
                rises.append({"entity_id": entity_id, "from": last, "to": level, "at": at.isoformat()})
            last = level
        if len(rises) == 1:
            changes += rises
    return changes


def _offline_periods(rows, end):
    periods, since = [], None
    for at, state in rows:
        # only unavailable: some template sensors are unknown by design
        if state == "unavailable":
            since = since or at
        elif since is not None:
            periods.append((since, at))
            since = None
    if since is not None:
        periods.append((since, end))
    return periods


def _overlap(first, second):
    pairs = ((max(a[0], b[0]), min(a[1], b[1])) for a in first for b in second)
    return [(start, end) for start, end in pairs if start < end]


def group_by_device(entity_ids, device_ids):
    """Entities of one device together, an entity without a device alone"""
    groups = {}
    for entity_id in entity_ids:
        groups.setdefault(device_ids.get(entity_id) or entity_id, []).append(entity_id)
    return groups


def unavailable(history, end, groups, names, min_hours=1.0):
    """A device is offline only while all its entities are: one sensor without data doesn't make a phone offline"""
    rows_out = []
    for key, entity_ids in groups.items():
        periods = [_offline_periods(history[entity_id], end) for entity_id in entity_ids if history.get(entity_id)]
        if not periods:
            continue
        offline = reduce(_overlap, periods)
        hours = round(sum((stop - start).total_seconds() for start, stop in offline) / 3600, 1)
        if hours >= min_hours:
            row = {"name": names.get(key, key), "hours": hours, "times": len(offline)}
            if key in entity_ids:
                row["entity_id"] = key
            rows_out.append(row)
    return sorted(rows_out, key=lambda row: row["hours"], reverse=True)


def automation_runs(entries):
    return dict(Counter(e["entity_id"] for e in entries if (e.get("entity_id") or "").startswith("automation.")))


def manual_actions(entries, min_days=3):
    """The same thing done by a person at the same hour on min_days different days. By a person: from the app or
    the UI (a user in the context), or by hand on the device (no context at all)"""
    days = {}
    for e in entries:
        entity_id = e.get("entity_id") or ""
        state = e.get("state")
        if entity_id.split(".")[0] not in MANUAL_DOMAINS or state in ("unavailable", "unknown"):
            continue
        if not e.get("context_user_id") and e.get("context_event_type"):
            continue
        when = e["when"]
        days.setdefault((entity_id, state, when.hour), set()).add(when.date())
    rows = [
        {
            "entity_id": entity_id,
            "state": state,
            "hour": hour,
            "days": len(dates),
            "weekdays": [d.strftime("%A") for d in sorted(dates)],
        }
        for (entity_id, state, hour), dates in days.items()
        if len(dates) >= min_days
    ]
    return sorted(rows, key=lambda row: row["days"], reverse=True)


def _iso(timestamp):
    return datetime.fromtimestamp(timestamp).isoformat() if isinstance(timestamp, (int, float)) else str(timestamp)


def log_lines(records, limit=30):
    lines = [
        {
            "level": r["level"],
            "source": r.get("name", ""),
            "message": " ".join(str(m) for m in r.get("message") or [])[:300],
            "count": r.get("count", 1),
            "first": _iso(r.get("first_occurred")),
            "last": _iso(r.get("timestamp")),
        }
        for r in records
        if r.get("level") in ("WARNING", "ERROR", "CRITICAL")
    ]
    return sorted(lines, key=lambda line: line["count"], reverse=True)[:limit]


def parts_left(states, names):
    rows = []
    for entity_id, state, unit in states:
        left = _number(state)
        # sensor.printer_offline_week and the like are % of time offline, not capacity
        if entity_id.startswith(PART_PREFIXES) and "_offline_" not in entity_id and unit == "%" and left is not None:
            rows.append({"entity_id": entity_id, "name": names.get(entity_id, entity_id), "left": left})
    return sorted(rows, key=lambda row: row["left"])


def due_soon(parts, limit=20):
    return [part for part in parts if part["left"] <= limit]


def trim_digest(digest, limit=MAX_DIGEST_CHARS):
    # measured as the bridge puts it in the prompt
    while len(json.dumps(digest, ensure_ascii=False, indent=1)) > limit:
        longest = max(TRIMMED, key=lambda key: len(digest.get(key) or []))
        if not digest.get(longest):
            break
        digest[longest] = digest[longest][:-max(1, len(digest[longest]) // 10)]
    return digest


def build_digest(*, end, totals, means, names, units, battery, maintenance, parts, unavailable, runs, manual, log, restarts):
    buckets = week_buckets(end)

    def described(values):
        return {
            entity_id: {"name": names.get(entity_id, entity_id), "unit": units.get(entity_id, ""), "weeks": weeks}
            for entity_id, weeks in values.items()
        }

    digest = {
        "period": {"start": buckets[0][0].isoformat(), "end": end.isoformat()},
        "weeks": [start.isoformat() for start, _ in buckets],
        "totals": described(totals),
        "means": described(means),
        "battery_changes": battery,
        "maintenance": maintenance,
        "parts": parts,
        "due": due_soon(parts),
        "unavailable": unavailable,
        "automation_runs": runs,
        "manual_actions": manual,
        "log": log,
        "restarts": restarts,
    }
    return trim_digest(digest)
