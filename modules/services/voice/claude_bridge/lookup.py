"""History lookup: which entity a name means and what it did in a time window (no HA imports, so it can be
tested alone). The HA side is lookup_ha.py"""

# The recorder keeps 31 days
MAX_HOURS = 31 * 24
CHANGES_LIMIT = 50
GAPS = ("unavailable", "unknown")


def _number(state):
    try:
        return float(state)
    except (TypeError, ValueError):
        return None


def _words(text):
    return text.casefold().replace("_", " ").replace(".", " ").split()


def resolve(query, candidates):
    """candidates: [{"entity_id", "name", "aliases", "monitor"}]. {"entity_id"} when one matches, else {"error", "candidates"}"""
    candidates = [{**c, "aliases": [a for a in c.get("aliases", []) if isinstance(a, str)]} for c in candidates]
    text = query.strip().casefold()
    for candidate in candidates:
        if candidate["entity_id"] == text:
            return {"entity_id": candidate["entity_id"]}
    exact = [c for c in candidates if text in [n.casefold() for n in [c["name"], *c.get("aliases", [])] if n]]
    if len(exact) == 1:
        return {"entity_id": exact[0]["entity_id"]}
    words = _words(text)
    matches = exact or [
        c for c in candidates
        if any(all(word in _words(n) for word in words) for n in [c["name"], c["entity_id"], *c.get("aliases", [])] if n)
    ]
    if len(matches) > 1 and "online" not in words:
        # "office window" means the window, not the Monitor tab's "Office window online"
        devices = [c for c in matches if not c.get("monitor")]
        matches = devices or matches
    if len(matches) == 1:
        return {"entity_id": matches[0]["entity_id"]}
    names = sorted(c["name"] for c in matches)[:15]
    return {"error": "several entities match, ask again with one of these" if names else "no exposed entity matches",
            "candidates": names}


def summarize(rows, start, end, limit=CHANGES_LIMIT):
    """rows: [(changed, state)] sorted, the first one may be before start. Minutes per state and the newest changes"""
    clipped = []
    for at, state in rows:
        # An attribute change records the same state again
        if at < end and (not clipped or clipped[-1][1] != state):
            clipped.append((max(at, start), state))
    periods = [(state, ((clipped[i + 1][0] if i + 1 < len(clipped) else end) - at).total_seconds() / 60)
               for i, (at, state) in enumerate(clipped)]
    changes = [{"at": at.astimezone(start.tzinfo).strftime("%Y-%m-%d %H:%M"), "state": state} for at, state in clipped]
    result = {"changes": changes[-limit:], "changes_total": len(changes), "truncated": len(changes) > limit}
    numbers = [(_number(state), length) for state, length in periods if state not in GAPS]
    if numbers and all(value is not None for value, _ in numbers):
        weight = sum(length for _, length in numbers)
        values = [value for value, _ in numbers]
        result["numbers"] = {
            "min": min(values),
            "max": max(values),
            "mean": round(sum(value * length for value, length in numbers) / weight, 1) if weight else values[-1],
            "last": values[-1],
        }
    else:
        minutes = {}
        for state, length in periods:
            minutes[state] = minutes.get(state, 0) + round(length)
        result["minutes_in_state"] = minutes
    return result
