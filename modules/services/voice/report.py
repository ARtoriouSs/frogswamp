"""The weekly report: HA's claude_bridge posts the week's digest to /report, Claude writes the text with no tools,
and each week is kept as a snapshot, so the next report can say what changed since"""

import json
import logging
import os
import re

log = logging.getLogger("voice-bridge")

SNAPSHOTS_IN_PROMPT = 4
FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def week_id(now):
    year, week, _ = now.isocalendar()
    return f"{year}-W{week:02d}"


class SnapshotStore:
    def __init__(self, path, keep=12):
        self.path, self.keep = path, keep

    def _files(self):
        if not os.path.isdir(self.path):
            return []
        return sorted((f for f in os.listdir(self.path) if f.endswith(".json")), reverse=True)

    def latest(self, n=SNAPSHOTS_IN_PROMPT, skip=None):
        snapshots = []
        for name in self._files():
            if len(snapshots) == n:
                break
            if name == f"{skip}.json":
                continue
            try:
                with open(os.path.join(self.path, name)) as f:
                    snapshots.append(json.load(f))
            except (OSError, ValueError):
                continue
        return snapshots

    def save(self, week, snapshot):
        os.makedirs(self.path, exist_ok=True)
        target = os.path.join(self.path, f"{week}.json")
        with open(target + ".tmp", "w") as f:
            json.dump(snapshot, f, ensure_ascii=False)
        os.replace(target + ".tmp", target)
        for old in self._files()[self.keep:]:
            os.remove(os.path.join(self.path, old))


def build_prompt(digest, snapshots):
    # the statistics of earlier weeks are in this week's digest already, the counts below are not
    earlier = [
        {
            **{k: s.get(k) for k in ("week", "report", "issues", "ideas")},
            **{k: (s.get("digest") or {}).get(k) for k in ("automation_runs", "restarts")},
        }
        for s in snapshots
    ]
    return (
        f"Earlier reports: {len(earlier)}\n\n"
        f"Earlier reports, newest first:\n{json.dumps(earlier, ensure_ascii=False, indent=1)}\n\n"
        f"This week's digest:\n{json.dumps(digest, ensure_ascii=False, indent=1)}\n"
    )


def _first_object(text):
    fenced = FENCE_RE.search(text)
    if fenced:
        return json.loads(fenced.group(1))
    decoder = json.JSONDecoder()
    # the first brace that starts the answer object, text before it may have braces too
    for match in re.finditer(r"\{", text):
        try:
            obj, _ = decoder.raw_decode(text[match.start():])
        except ValueError:
            continue
        if isinstance(obj, dict) and "report" in obj:
            return obj
    raise ValueError("no JSON in the answer")


def parse_report(text):
    data = _first_object(text)
    if not isinstance(data, dict) or not isinstance(data.get("report"), str) or not data["report"].strip():
        raise ValueError("no report text")
    result = {"report": data["report"].strip(), "issues": data.get("issues", []), "ideas": data.get("ideas", [])}
    for key in ("issues", "ideas"):
        if not isinstance(result[key], list):
            raise ValueError(f"{key} is not a list")
    return result


def run(backend, store, digest, system_prompt, timeout, now):
    week = week_id(now)
    # a run by hand earlier this week isn't an earlier week
    earlier = store.latest(skip=week)
    reply = backend.ask(build_prompt(digest, earlier), system_prompt, None, timeout, no_tools=True)
    parsed = parse_report(reply.text)
    try:
        store.save(week, {"week": week, "digest": digest, **parsed})
    except OSError as e:
        # the report still goes out, only next week loses this one to compare with
        log.warning("weekly report snapshot not saved: %s", e)
    return {"report": parsed["report"]}
