#!/usr/bin/env python3
"""Reads the car Maintenance log from Notion and serves it to HA on localhost; HA adds and deletes records through it.

Only reaches out: Notion is polled, nothing on the internet calls this service.
The token and the notes never reach the logs, only counts, HTTP codes and Notion page ids.
"""
import argparse
import datetime as dt
import http.server
import json
import logging
import os
import pathlib
import threading
import typing
import urllib.error
import urllib.parse
import zoneinfo

import car_log_core as core
from notion_api import HttpError, NotionWriter, notion_query

LOG = logging.getLogger("car-log-sync")
MAX_BODY = 4096
# A write HA made but Notion's query doesn't show yet is kept this long, then Notion wins
PENDING_SECONDS = 3600


class Config(typing.NamedTuple):
    notion_url: str
    notion_token: str
    source: str
    tz: zoneinfo.ZoneInfo
    state_dir: pathlib.Path


class Refused(Exception):
    pass


class State:
    """answer is swapped as a whole, so GET reads it without a lock. lock only keeps two Notion reads apart"""

    def __init__(self, state_dir, answer):
        self.path = pathlib.Path(state_dir) / "last.json"
        self.records = None
        self.answer = answer
        self.added = {}
        self.removed = {}
        self.lock = threading.Lock()
        self.swap = threading.Lock()
        self.wake = threading.Event()

    @property
    def ids(self):
        return {row["id"] for row in self.answer["records"]}

    @classmethod
    def load(cls, state_dir):
        try:
            answer = json.loads((pathlib.Path(state_dir) / "last.json").read_text())
        except (OSError, ValueError):
            answer = core.to_json([], {}, None, "not read yet", 0)
        return cls(state_dir, answer)

    def save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.answer, ensure_ascii=False))
        os.replace(tmp, self.path)


def notion_reason(error):
    if isinstance(error, HttpError):
        return f"notion {error.status}"
    if isinstance(error, (urllib.error.URLError, OSError)):
        return "notion unreachable"
    return "notion gave an odd answer"


def _publish(cfg, state, records, now, error, skipped, from_notion):
    """Applies the HA writes Notion's query doesn't show yet, then swaps the answer. Call with state.swap held.
    Only a Notion read can tell that a pending write arrived, so only then are they cleared"""
    ids = {record.id for record in records}
    if from_notion:
        for page_id, (_, since) in list(state.added.items()):
            if page_id in ids or (now - since).total_seconds() > PENDING_SECONDS:
                del state.added[page_id]
        for page_id, since in list(state.removed.items()):
            if (page_id not in ids and page_id not in state.added) or (now - since).total_seconds() > PENDING_SECONDS:
                del state.removed[page_id]
    records = records + [record for page_id, (record, _) in state.added.items() if page_id not in ids]
    records = [record for record in records if record.id not in state.removed]
    read_at = state.answer.get("read_at") if error else now.astimezone(cfg.tz).isoformat()
    state.answer = core.to_json(records, core.latest_by_part(records), read_at, error, skipped)


def read_once(cfg, state, now):
    """Never raises. A failed read keeps the last good records"""
    with state.lock:
        try:
            records, skipped = core.parse_rows(notion_query(cfg.notion_url, cfg.notion_token, cfg.source))
        except Exception as error:
            reason = notion_reason(error)
            LOG.warning("Notion read failed: %s", reason)
            with state.swap:
                state.answer = {**state.answer, "ok": False, "error": reason}
            return
        with state.swap:
            state.records = records
            _publish(cfg, state, records, now, None, skipped, from_notion=True)
            state.save()
        LOG.info("Read %d records, skipped %d", len(records), skipped)


def remember(cfg, state, now, added=None, removed=None):
    """Shows an HA write at once, without waiting for a Notion read"""
    with state.swap:
        if added is not None:
            state.added[added.id] = (added, now)
        if removed is not None:
            state.removed[removed] = now
        if state.records is None:
            known = [core.Record(r["id"], r["part"], dt.date.fromisoformat(r["date"]), r["km"], r["note"], "") for r in state.answer["records"]]
        else:
            known = state.records
        _publish(cfg, state, known, now, state.answer.get("error"), state.answer.get("skipped", 0), from_notion=False)
    state.wake.set()


def add(writer, body, today):
    part, km = core.check_add(body)
    page_id = writer.create(core.new_page_properties(part, today, km))
    LOG.info("Added %s record %s", part, page_id)
    return core.Record(page_id, part, today, km, "HA", "")


def delete(state, writer, body):
    page_id = body.get("id")
    if not isinstance(page_id, str) or page_id not in state.ids:
        raise Refused("unknown record")
    writer.trash(page_id)
    LOG.info("Moved %s to the Notion trash", page_id)
    return page_id


def serve(state, port, cfg, clock=None):
    clock = clock or (lambda: dt.datetime.now(cfg.tz))
    writer = NotionWriter(cfg.notion_url, cfg.notion_token, cfg.source)

    class Handler(http.server.BaseHTTPRequestHandler):
        def _answer(self, status, answer):
            data = json.dumps(answer, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if urllib.parse.urlparse(self.path).path != "/car/log":
                self.send_error(404)
                return
            self._answer(200, state.answer)

        def do_POST(self):
            path = urllib.parse.urlparse(self.path).path
            if path not in ("/car/log", "/car/log/delete"):
                self.send_error(404)
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_BODY:
                self._answer(400, {"ok": False, "error": "request too big"})
                return
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                self._answer(400, {"ok": False, "error": "body must be a JSON object"})
                return
            now = clock().astimezone(cfg.tz)
            try:
                if path == "/car/log":
                    record = add(writer, body, now.date())
                    remember(cfg, state, now, added=record)
                    result = {"id": record.id}
                else:
                    page_id = delete(state, writer, body)
                    remember(cfg, state, now, removed=page_id)
                    result = {"id": page_id}
            except (core.LogError, Refused) as error:
                self._answer(400, {"ok": False, "error": str(error)})
                return
            except Exception as error:
                reason = notion_reason(error)
                LOG.warning("Notion refused a write: %s", reason)
                self._answer(502, {"ok": False, "error": reason})
                return
            self._answer(200, {"ok": True, **result})

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--credentials", required=True, help="Directory with the notion_token and notion_source files")
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--port", type=int, default=8134)
    parser.add_argument("--timezone", default="Europe/Warsaw")
    parser.add_argument("--interval", type=int, default=900)
    parser.add_argument("--notion-url", default="https://api.notion.com")
    return parser.parse_args(argv)


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = parse_args()
    creds = pathlib.Path(args.credentials)
    cfg = Config(
        notion_url=args.notion_url,
        notion_token=(creds / "notion_token").read_text().strip(),
        source=(creds / "notion_source").read_text().strip(),
        tz=zoneinfo.ZoneInfo(args.timezone),
        state_dir=pathlib.Path(args.state_dir),
    )
    state = State.load(cfg.state_dir)
    serve(state, args.port, cfg)
    LOG.info("Serving /car/log on 127.0.0.1:%d, reading Notion every %d s", args.port, args.interval)
    while True:
        read_once(cfg, state, dt.datetime.now(cfg.tz))
        state.wake.wait(args.interval)
        state.wake.clear()


if __name__ == "__main__":
    main()
