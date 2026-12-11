"""Notifications that can be answered: a short reply like "готово" runs the HA script the notification named

HA picks the script, but only the ones in SCRIPTS can be named. The message ids are kept in a file,
so a reply still works after the bot restarts
"""

import json
import logging
import os
import re
import threading
import time
from pathlib import Path

log = logging.getLogger("telegram-bot")

KEEP_SECONDS = 2 * 86400
# script: what the bot says after it ran
SCRIPTS = {
    "script.laundry_unloaded": "Отметил: стиралка и сушилка разгружены",
    "script.balcony_hot_plate_taken": "Отметил: плитка дома, дверь на балкон снова закрывается",
}

DONE_WORDS = {
    "готово",
    "готов",
    "готова",
    "разгружено",
    "разгружена",
    "разгружены",
    "разгрузил",
    "разгрузила",
    "разгрузили",
    "выгружено",
    "выгрузил",
    "выгрузила",
    "выгрузили",
    "достал",
    "достала",
    "достали",
    "вытащил",
    "вытащила",
    "вытащили",
    "забрал",
    "забрала",
    "забрали",
    "сделано",
    "сделал",
    "сделала",
    "сделали",
    "занёс",
    "занес",
    "занесла",
    "занесли",
    "done",
    "unloaded",
    "ok",
    "okay",
    "ок",
    "окей",
    "да",
    "ага",
    "+",
    "👍",
    "✅",
}
# words that may come with a done word: "уже всё разгрузила", "стиралку разгрузил"
EXTRA_WORDS = {
    "я",
    "мы",
    "уже",
    "всё",
    "все",
    "и",
    "тоже",
    "бельё",
    "белье",
    "стиралка",
    "стиралку",
    "сушилка",
    "сушилку",
    "машинка",
    "машинку",
    "плитка",
    "плитку",
    "домой",
    "дома",
    "it",
    "is",
    "all",
}
MAX_WORDS = 5
WORD = re.compile(r"[\w+👍✅]+")


def _words(text):
    return WORD.findall(text.lower().replace("ё", "е").replace("👍🏻", "👍"))


DONE = {word for text in DONE_WORDS for word in _words(text)}
EXTRA = {word for text in EXTRA_WORDS for word in _words(text)}


def is_done(text):
    words = _words(text or "")
    return 0 < len(words) <= MAX_WORDS and any(word in DONE for word in words) and set(words) <= DONE | EXTRA


class Replies:
    def __init__(self, path, clock=time.time):
        self.path = Path(path) if path else None
        self.clock = clock
        self.lock = threading.Lock()

    def _load(self):
        if self.path is None:
            return {}
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def remember(self, chat_id, message_id, script):
        if self.path is None or script not in SCRIPTS or message_id is None:
            return
        with self.lock:
            now = self.clock()
            data = {
                key: entry
                for key, entry in self._load().items()
                if isinstance(entry, dict) and entry.get("until", 0) > now
            }
            data[f"{chat_id}:{message_id}"] = {"script": script, "until": now + KEEP_SECONDS}
            try:
                temporary = self.path.with_suffix(".tmp")
                temporary.write_text(json.dumps(data))
                os.replace(temporary, self.path)
            except OSError as error:
                log.warning("reply not remembered: %s", type(error).__name__)

    def script_for(self, chat_id, message_id):
        with self.lock:
            entry = self._load().get(f"{chat_id}:{message_id}")
        if not isinstance(entry, dict) or entry.get("until", 0) <= self.clock():
            return None
        return entry.get("script") if entry.get("script") in SCRIPTS else None
