"""Pure logic of the car maintenance log: Notion rows to records, the latest record per part, request checks"""
import datetime as dt
import typing

# Key (the middle of HA entity names) to the Notion select label (the name on the dashboard)
PARTS = {
    "oil": "Oil and Oil filter",
    "air_filter": "Air filter",
    "cabin_filter": "Cabin filter",
    "fuel_filter": "Fuel filter",
    "gearbox_hydraulic": "Gearbox oil hydraulic",
    "gearbox_mechanical": "Gearbox oil mechanical",
    "timing_belt": "Timing belt",
    "inspection": "Inspection",
    "front_pads": "Front pads",
    "front_discs": "Front discs",
    "rear_pads": "Rear pads",
    "rear_discs": "Rear discs",
    "adblue": "AdBlue",
    "brake_fluid": "Brake fluid",
}
KEYS = {label: key for key, label in PARTS.items()}
MAX_KM = 999_999


class Record(typing.NamedTuple):
    id: str
    part: str
    date: dt.date
    km: typing.Optional[int]
    note: str
    created: str


class LogError(ValueError):
    pass


def _text(prop):
    items = (prop or {}).get("rich_text") or (prop or {}).get("title") or []
    return "".join(item.get("plain_text", "") for item in items)


def _record(page):
    props = page.get("properties", {})
    select = (props.get("Part") or {}).get("select") or {}
    part = KEYS.get(select.get("name"))
    start = ((props.get("Date") or {}).get("date") or {}).get("start")
    km = (props.get("Km") or {}).get("number")
    if part is None or not start:
        return None
    if km is not None and (isinstance(km, bool) or km != int(km) or not 0 <= km <= MAX_KM):
        return None
    created = page.get("created_time")
    return Record(page["id"], part, dt.date.fromisoformat(start[:10]), None if km is None else int(km), _text(props.get("Note")), created if isinstance(created, str) else "")


def parse_rows(pages):
    records, skipped = [], 0
    for page in pages:
        # Any odd row is skipped, it must never stop the read
        try:
            record = _record(page)
        except Exception:
            record = None
        if record is None:
            skipped += 1
        else:
            records.append(record)
    return records, skipped


def sort_newest(records):
    # Python sorts are stable, so sort by the least important key first
    ordered = sorted(records, key=lambda record: record.created, reverse=True)
    ordered = sorted(ordered, key=lambda record: -1 if record.km is None else record.km, reverse=True)
    return sorted(ordered, key=lambda record: record.date, reverse=True)


def latest_by_part(records):
    latest = {}
    for record in sort_newest(records):
        latest.setdefault(record.part, record)
    return latest


def to_json(records, latest, read_at, error, skipped):
    return {
        "ok": error is None,
        "read_at": read_at,
        "error": error,
        "skipped": skipped,
        "records": [
            {"id": r.id, "part": r.part, "label": PARTS[r.part], "date": r.date.isoformat(), "km": r.km, "note": r.note}
            for r in sort_newest(records)
        ],
        "latest": {part: {"id": r.id, "date": r.date.isoformat(), "km": r.km} for part, r in latest.items()},
    }


def check_add(body):
    part = body.get("part")
    if part not in PARTS:
        raise LogError("unknown part")
    km = body.get("km")
    if km is None:
        return part, None
    if isinstance(km, bool) or not isinstance(km, (int, float)) or km != int(km) or not 0 <= km <= MAX_KM:
        raise LogError("km must be a whole number from 0 to 999999")
    return part, int(km)


def _rich(text):
    return [{"type": "text", "text": {"content": text}}]


def new_page_properties(part, day, km, note="HA"):
    return {
        "Name": {"title": _rich(f"{PARTS[part]} {day:%d.%m.%Y}")},
        "Part": {"select": {"name": PARTS[part]}},
        "Date": {"date": {"start": day.isoformat()}},
        "Km": {"number": km},
        "Note": {"rich_text": _rich(note)},
    }
