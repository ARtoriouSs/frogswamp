"""The assistant's token use: totals per source (assist: typed in HA, voice: a satellite, telegram, report), per
person (owner, partner, home, guest) and per person with source ("cell", e.g. owner_voice), kept in a JSON file over restarts. The bridge serves them on GET /usage for HA's sensors"""

import json
import logging
import os
import threading
from contextlib import closing

log = logging.getLogger("voice-bridge")

COUNTS = ("requests", "input", "cache_write", "cache_read", "output", "tokens", "cost_usd", "turns")


def from_result(event):
    """The used tokens of a claude result event, or None when it has none"""
    used = event.get("usage") if isinstance(event, dict) else None
    if not isinstance(used, dict):
        return None
    return {
        "input": int(used.get("input_tokens") or 0),
        "cache_write": int(used.get("cache_creation_input_tokens") or 0),
        "cache_read": int(used.get("cache_read_input_tokens") or 0),
        "output": int(used.get("output_tokens") or 0),
        # what it would cost at API prices: the subscription doesn't charge it, it compares requests
        "cost_usd": float(event.get("total_cost_usd") or 0),
        "turns": int(event.get("num_turns") or 0),
    }


def _added(counts, used):
    counts = {key: counts.get(key, 0) for key in COUNTS}
    counts["requests"] += 1
    for key in ("input", "cache_write", "cache_read", "output", "turns"):
        counts[key] += used[key]
    counts["tokens"] += used["input"] + used["cache_write"] + used["cache_read"] + used["output"]
    counts["cost_usd"] = round(counts["cost_usd"] + used["cost_usd"], 6)
    return counts


def add(totals, source, person, used):
    """New totals with one request added; person None counts only the total and the source"""
    totals = json.loads(json.dumps(totals))
    totals["total"] = _added(totals.get("total", {}), used)
    sources = totals.setdefault("source", {})
    sources[source] = _added(sources.get(source, {}), used)
    if person:
        people = totals.setdefault("person", {})
        people[person] = _added(people.get(person, {}), used)
        cells = totals.setdefault("cell", {})
        cells[f"{person}_{source}"] = _added(cells.get(f"{person}_{source}", {}), used)
    return totals


class UsageStore:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        try:
            with open(path) as f:
                self.totals = json.load(f)
            if not isinstance(self.totals, dict):
                raise ValueError
        except (OSError, ValueError):
            self.totals = {}

    def snapshot(self):
        with self.lock:
            return json.loads(json.dumps(self.totals))

    def record(self, source, person, used):
        log.info(
            "usage source=%s person=%s in=%d cache_write=%d cache_read=%d out=%d turns=%d cost=%.4f",
            source, person or "-", used["input"], used["cache_write"], used["cache_read"], used["output"],
            used["turns"], used["cost_usd"],
        )
        with self.lock:
            self.totals = add(self.totals, source, person, used)
            try:
                with open(self.path + ".tmp", "w") as f:
                    json.dump(self.totals, f)
                os.replace(self.path + ".tmp", self.path)
            except OSError as e:
                log.warning("usage not saved: %s", e)


class Counted:
    """A backend that records what each ask used, also an ask that failed after using tokens"""

    def __init__(self, backend, store, source, person):
        self.backend, self.store, self.source, self.person = backend, store, source, person

    def ask(self, *args, **kwargs):
        try:
            reply = self.backend.ask(*args, **kwargs)
        except Exception as e:
            if self.store and getattr(e, "usage", None):
                self.store.record(self.source, self.person, e.usage)
            raise
        if self.store and getattr(reply, "usage", None):
            self.store.record(self.source, self.person, reply.usage)
        return reply

    def ask_stream(self, *args, **kwargs):
        try:
            with closing(self.backend.ask_stream(*args, **kwargs)) as items:
                for item in items:
                    # only the reply at the end carries the usage
                    if self.store and getattr(item, "usage", None):
                        self.store.record(self.source, self.person, item.usage)
                    yield item
        except Exception as e:
            if self.store and getattr(e, "usage", None):
                self.store.record(self.source, self.person, e.usage)
            raise
