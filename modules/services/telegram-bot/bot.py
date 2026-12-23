"""Telegram bot: assistant chat, files, /file, /print, /status, /guests and alerts from HA"""

import argparse
import base64
import http.client
import json
import logging
import os
import socket
import threading
import time
import urllib.request
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import status
from access import DAY, Access
from printer import Printer, PrintError
from replies import SCRIPTS as REPLY_SCRIPTS
from replies import Replies, is_done
from stt import Stt, SttError
from tg import Telegram, TelegramError, TooBig

log = logging.getLogger("telegram-bot")

MB = 1024 * 1024
ASSISTANT_MAX = 10 * MB
FILE_MAX = 20 * MB
MEDIA_TYPES = {"image/jpeg", "image/png", "image/webp", "application/pdf"}
MAX_NAME = 120
MAX_NOTIFY_BODY = 64 * 1024
VOICE_MAX_SECONDS = 120
FILE_KINDS = ("photo", "document", "voice", "audio")
# value: color. Telegram allows no "-" in command names, the typed /print-color still works
PRINT_COMMANDS = {"/print": False, "/print_color": True, "/print-color": True}
PRINT_TYPES = {"application/pdf", "image/jpeg", "image/png"}
PRINT_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png")
PRINT_FALLBACK_NAMES = {"image/jpeg": "photo.jpg", "image/png": "file.png", "application/pdf": "file.pdf"}
GROUP_SECONDS = 60

TEXT_ASK_OWNER = "Доступ нужно одобрить, я спросил владельца"
TEXT_APPROVED = "Доступ открыт до {}"
TEXT_ASK_DAYS = "Режим гостей выключен. На сколько открыть доступ?"
TEXT_GUEST_MODE = "Режим гостей включён до {}"
TEXT_PICK_DAYS = "Режим гостей уже выключен, выберите срок"
TEXT_GUEST_RIGHTS = "Гость сможет: свет, жалюзи, ТВ, PS5, музыку, YouTube, температуру, погоду, таймеры до суток"
TEXT_REFUSED = "Эта команда недоступна"
TEXT_ASSISTANT_DOWN = "Ассистент сейчас недоступен"
TEXT_CANT_READ = "Такой файл я не прочитаю"
TEXT_DEFAULT_QUESTION = "Что на этом файле?"
TEXT_VOICE_TOO_LONG = "Голосовое длиннее 2 минут"
TEXT_VOICE_EMPTY = "Не разобрал, повторите"
TEXT_STT_DOWN = "Распознавание речи сейчас недоступно"
TEXT_FILE_HINT = "Пришлите файл с подписью /file или ответьте /file на сообщение с файлом"
TEXT_PRINT_HINT = (
    "Пришлите PDF, JPG или PNG с подписью /print или /print_color, или ответьте командой на сообщение с файлом"
)
TEXT_PRINT_TYPES = "Печатаю только PDF, JPG и PNG"
TEXT_PRINTER_OFFLINE = "Принтер не в сети"
TEXT_PRINT_FAILED = "Не получилось отправить на печать"
TEXT_PRINT_OFF = "Печать не настроена"
TEXT_REPLY_FAILED = "Не получилось, Home Assistant не отвечает"
TEXT_HELP_HOME = (
    "Пишите вопрос или команду для дома, можно прислать фото или PDF. Можно прислать голосовое.\n"
    "/status — состояние сервера\n"
    "/file — подпись к файлу или ответ на сообщение с файлом, чтобы сохранить его в inbox\n"
    "/print — подпись к PDF, JPG или PNG или ответ на сообщение с файлом: печать ч/б\n"
    "/print_color — то же в цвете"
)
TEXT_HELP_OWNER = TEXT_HELP_HOME + "\n/guests — гости и баны"
TEXT_HELP_GUEST = "Пишите вопрос, я отвечу. Можно прислать фото или PDF, вопрос — в подписи. Можно прислать голосовое."

GUEST_DAY_CHOICES = {1: "1 день", 2: "2 дня", 3: "3 дня", 7: "7 дней"}

CALLBACK_ANSWERS = {"ok": "Одобрено", "no": "Отклонено", "rv": "Доступ закрыт", "ub": "Разблокирован"}

COMMANDS = [
    {"command": "start", "description": "Что умеет бот"},
    {"command": "status", "description": "Состояние сервера"},
    {"command": "guests", "description": "Гости и баны"},
    {"command": "file", "description": "Сохранить файл (подпись к файлу)"},
    {"command": "print", "description": "Печать ч/б (подпись к файлу)"},
    {"command": "print_color", "description": "Печать в цвете (подпись к файлу)"},
]


class HomeAssistant:
    def __init__(self, url, token, opener=urllib.request.urlopen):
        self.url = url.rstrip("/")
        self.token = token
        self.opener = opener

    def local(self, text, language):
        body = {"text": text, "language": language, "agent_id": "conversation.home_assistant"}
        request = urllib.request.Request(
            f"{self.url}/api/conversation/process",
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self.opener(request, timeout=15) as response:
                answer = json.loads(response.read())["response"]
            if answer.get("response_type") == "error":
                return None
            return answer["speech"]["plain"]["speech"] or None
        except Exception as error:
            log.warning("HA conversation failed: %s", type(error).__name__)
            return None

    def run_script(self, entity_id):
        domain, _, name = entity_id.partition(".")
        request = urllib.request.Request(
            f"{self.url}/api/services/{domain}/{name}",
            data=b"{}",
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self.opener(request, timeout=15) as response:
                return 200 <= response.status < 300
        except Exception as error:
            log.warning("HA script failed: %s", type(error).__name__)
            return False

    def state(self, entity_id):
        request = urllib.request.Request(
            f"{self.url}/api/states/{entity_id}", headers={"Authorization": f"Bearer {self.token}"}, method="GET"
        )
        try:
            with self.opener(request, timeout=10) as response:
                return json.loads(response.read())["state"]
        except Exception as error:
            log.warning("HA state failed: %s", type(error).__name__)
            return None


class _UnixConnection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class Bridge:
    def __init__(self, path="/run/voice-agent/bridge.sock"):
        self.path = path

    def converse(self, payload, timeout=90):
        connection = _UnixConnection(self.path, timeout)
        try:
            connection.request(
                "POST", "/converse", body=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
            )
            return json.loads(connection.getresponse().read())
        finally:
            connection.close()


def inbox_path(inbox, name, today, suffix=""):
    name = (name or "").replace("\0", "").replace("\\", "/").split("/")[-1].strip().lstrip(".")
    if not name:
        name = f"file-{datetime.now():%H%M%S}{suffix}"
    stem, extension = os.path.splitext(name)
    extension = extension[:20]
    stem = stem[: MAX_NAME - len(extension) - 4]
    folder = Path(inbox) / today.isoformat()
    candidate, number = folder / f"{stem}{extension}", 2
    while candidate.exists():
        candidate, number = folder / f"{stem}-{number}{extension}", number + 1
    return candidate


def print_title(name, media_type):
    name = "".join(letter for letter in (name or "") if letter.isprintable())
    name = name.replace("\\", "/").split("/")[-1].strip()
    if not name:
        return PRINT_FALLBACK_NAMES.get(media_type, "file")
    stem, extension = os.path.splitext(name)
    extension = extension[:20]
    return stem[: MAX_NAME - len(extension)] + extension


def _printable(media_type, name):
    return media_type in PRINT_TYPES or (name or "").lower().endswith(PRINT_EXTENSIONS)


def read_id(path):
    try:
        return int(Path(path).read_text().strip())
    except (OSError, TypeError, ValueError):
        log.warning("person ID file missing or not a number, that person stays unset")
        return None


def _language(text, app_language):
    # the text decides: the Telegram app language is often English for Russian speakers
    if any("а" <= letter <= "я" or letter == "ё" for letter in text.lower()):
        return "ru"
    if any("a" <= letter <= "z" for letter in text.lower()):
        return "en"
    return "en" if str(app_language or "").startswith("en") else "ru"


def _moment(stamp):
    return datetime.fromtimestamp(stamp).strftime("%d.%m, %H:%M")


def _approval_buttons(user_id, mode_end):
    decline = ("Отклонить", f"no:{user_id}")
    if mode_end:
        return [[(f"Одобрить до {_moment(mode_end)}", f"ok:{user_id}"), decline]]
    return [[(label, f"ok:{user_id}:{days}") for days, label in GUEST_DAY_CHOICES.items()], [decline]]


def _has_file(msg):
    return any(kind in msg for kind in FILE_KINDS)


def _command(text):
    first = (text or "").split(maxsplit=1)
    return first[0].split("@")[0].lower() if first and first[0].startswith("/") else None


class Bot:
    def __init__(
        self,
        tg,
        access,
        ha,
        bridge,
        inbox,
        debug_log=False,
        clock=time.time,
        status_options=None,
        stt=None,
        printer=None,
        printer_entity=None,
        replies=None,
    ):
        self.tg = tg
        self.access = access
        self.ha = ha
        self.bridge = bridge
        self.inbox = Path(inbox)
        self.debug_log = debug_log
        self.clock = clock
        self.status_options = status_options or {}
        self.stt = stt
        self.printer = printer
        self.printer_entity = printer_entity
        self.replies = replies or Replies(None)
        # media group id → (print command, until): an album's caption is on one item only
        self.groups = {}
        self.lock = threading.Lock()

    def _access(self, method, *args):
        with self.lock:
            return getattr(self.access, method)(*args)

    def handle(self, update):
        if "callback_query" in update:
            self._callback(update["callback_query"])
        elif "message" in update:
            self._message(update["message"])
        elif "my_chat_member" in update:
            change = update["my_chat_member"]
            if change.get("new_chat_member", {}).get("status") in ("member", "administrator", "restricted"):
                self._leave(change.get("chat", {}))
        elif "channel_post" in update:
            self._leave(update["channel_post"].get("chat", {}))

    def _leave(self, chat):
        # the bot is only for private chats: it leaves any group or channel it is added to
        if chat.get("type") in (None, "private") or "id" not in chat:
            return
        log.info("leaving a %s", chat["type"])
        try:
            self.tg.leave(chat["id"])
        except Exception as error:
            log.warning("leaveChat failed: %s", type(error).__name__)

    def _message(self, msg):
        if msg.get("chat", {}).get("type") != "private" or "from" not in msg:
            self._leave(msg.get("chat", {}))
            return
        user = msg["from"]
        user_id, chat_id = user.get("id"), msg["chat"]["id"]
        role = self._access("role", user_id)
        log.info("message from %s", role)
        if self.debug_log:
            log.info("text: %s", msg.get("text") or msg.get("caption"))
        if role == "banned":
            return
        if role == "stranger":
            self._join(user, chat_id, msg.get("text") or msg.get("caption") or "")
            return
        text = msg.get("text")
        command = _command(text if text is not None else msg.get("caption")) or self._group_command(msg)
        if command in PRINT_COMMANDS:
            self._print_message(msg, text, command, user_id, chat_id)
        elif text is not None and command in ("/start", "/status", "/guests"):
            self._command(command, user_id, chat_id, role)
        elif text is not None and command == "/file":
            replied = msg.get("reply_to_message") or {}
            # in a private chat the replied message can be the bot's own
            if _has_file(replied) and replied.get("from", {}).get("id") == user_id:
                self._save_file(replied, user_id, chat_id)
            else:
                self.tg.send(chat_id, TEXT_FILE_HINT)
        elif _has_file(msg):
            if command == "/file":
                self._save_file(msg, user_id, chat_id)
            elif "voice" in msg or "audio" in msg:
                self._voice(msg, user, chat_id, role)
            else:
                self._ask_about_file(msg, user, chat_id, role)
        elif text:
            if not self._answer_notification(msg, text, chat_id):
                self._chat(text, user, chat_id, role)
        else:
            self.tg.send(chat_id, TEXT_CANT_READ)

    def _answer_notification(self, msg, text, chat_id):
        """A short "готово" in reply to a notification runs the script it named. Anything else is a chat message"""
        replied = msg.get("reply_to_message") or {}
        script = self.replies.script_for(chat_id, replied.get("message_id"))
        if script is None or not is_done(text):
            return False
        log.info("reply runs %s", script)
        self.tg.send(chat_id, REPLY_SCRIPTS[script] if self.ha.run_script(script) else TEXT_REPLY_FAILED)
        return True

    def _rest_of_albums(self, updates, offset, tries=3):
        # the rest of an album often comes a moment later, in more than one batch.
        # Asking with the next offset confirms the batch before it is handled, a restart now can lose it
        batch = updates
        for _ in range(tries):
            if not any("media_group_id" in (update.get("message") or {}) for update in batch):
                break
            later = max(update.get("update_id", 0) for update in updates) + 1
            try:
                batch = self.tg.get_updates(max(offset, later), timeout=1)
            except Exception as error:
                log.warning("getUpdates for an album failed: %s", type(error).__name__)
                break
            updates = updates + batch
        return updates

    def _group_command(self, msg):
        remembered = self.groups.get(msg.get("media_group_id"))
        if remembered and remembered[1] > self.clock():
            return remembered[0]
        return None

    def _remember_groups(self, updates):
        now = self.clock()
        self.groups = {group: entry for group, entry in self.groups.items() if entry[1] > now}
        for update in updates:
            msg = update.get("message") or {}
            command = _command(msg.get("caption"))
            if msg.get("media_group_id") and command in PRINT_COMMANDS:
                self.groups[msg["media_group_id"]] = (command, now + GROUP_SECONDS)

    def _print_message(self, msg, text, command, user_id, chat_id):
        color = PRINT_COMMANDS[command]
        if text is None:
            if _has_file(msg):
                self._print(msg, user_id, chat_id, color)
            else:
                self.tg.send(chat_id, TEXT_PRINT_TYPES)
            return
        replied = msg.get("reply_to_message") or {}
        if _has_file(replied) and replied.get("from", {}).get("id") == user_id:
            self._print(replied, user_id, chat_id, color)
        else:
            self.tg.send(chat_id, TEXT_PRINT_HINT)

    def _print(self, msg, user_id, chat_id, color):
        if not self._access("can", user_id, "print"):
            self.tg.send(chat_id, TEXT_REFUSED)
            return
        if self.printer is None:
            self.tg.send(chat_id, TEXT_PRINT_OFF)
            return
        item, name, media_type = self._file_of(msg)
        if "voice" in msg or "audio" in msg or not _printable(media_type, name):
            self.tg.send(chat_id, TEXT_PRINT_TYPES)
            return
        if self.printer_entity and self.ha.state(self.printer_entity) == "unavailable":
            self.tg.send(chat_id, TEXT_PRINTER_OFFLINE)
            return
        fetched = self._fetch(chat_id, item, FILE_MAX, "Не получилось скачать файл")
        if fetched is None:
            return
        self._typing(chat_id)
        title = print_title(name, media_type)
        if self.debug_log:
            log.info("print: %s", title)
        try:
            self.printer.submit(fetched[0], title, color)
        except PrintError as error:
            log.warning("print failed: %s", error)
            self.tg.send(chat_id, TEXT_PRINT_FAILED)
            return
        log.info("print job sent")
        self.tg.send(chat_id, f"На печать: {title}, {'цвет' if color else 'ч/б'}")

    def _guest_mode_end(self):
        """When the guest mode ends in HA. None: off, no end set or HA doesn't answer"""
        if self.ha.state("input_boolean.guests") != "on":
            return None
        try:
            end = datetime.fromisoformat(self.ha.state("input_datetime.mode_end_guests") or "").timestamp()
        except ValueError:
            return None
        return end if end > self.clock() else None

    def _join(self, user, chat_id, text):
        owners = self._access("audience", "system")
        if not owners:
            log.warning("join request dropped: owner ID is not set")
            return
        name = " ".join(part for part in (user.get("first_name"), user.get("last_name")) if part)
        person = {"id": user.get("id"), "name": name, "username": user.get("username")}
        if not self._access("request", person, text):
            return
        handle = f" @{person['username']}" if person["username"] else ""
        mode_end = self._guest_mode_end()
        term = TEXT_GUEST_MODE.format(_moment(mode_end)) if mode_end else TEXT_ASK_DAYS
        note = f"Гость просит доступ: {name}{handle} (id {person['id']})\n«{text[:500]}»\n{TEXT_GUEST_RIGHTS}\n{term}"
        buttons = _approval_buttons(person["id"], mode_end)
        try:
            for owner in owners:
                self.tg.send(owner, note, buttons)
        except Exception as error:
            # the owner never saw it, so the stranger may ask again later
            log.warning("join request not sent to the owner: %s", type(error).__name__)
            self._access("forget_pending", person["id"])
            return
        self.tg.send(chat_id, TEXT_ASK_OWNER)

    def _command(self, command, user_id, chat_id, role):
        if command == "/start":
            help_text = {"owner": TEXT_HELP_OWNER, "partner": TEXT_HELP_HOME}.get(role, TEXT_HELP_GUEST)
            self.tg.send(chat_id, help_text)
        elif not self._access("can", user_id, command[1:]):
            self.tg.send(chat_id, TEXT_REFUSED)
        elif command == "/status":
            self._typing(chat_id)
            self.tg.send(chat_id, status.render(status.collect(**self.status_options)))
        else:
            self._guests(chat_id)

    def _guests(self, chat_id):
        listing = self._access("listing")
        if not listing["guests"] and not listing["banned"]:
            self.tg.send(chat_id, "Гостей и банов нет")
        for guest in listing["guests"]:
            hours = max(0, int((guest["until"] - self.clock()) // 3600))
            text = f"Гость: {guest.get('name') or '?'} (id {guest['id']}), осталось {hours} ч"
            self.tg.send(chat_id, text, [[("Закрыть доступ", f"rv:{guest['id']}")]])
        for banned in listing["banned"]:
            text = f"Бан: {banned.get('name') or '?'} (id {banned['id']})"
            self.tg.send(chat_id, text, [[("Разблокировать", f"ub:{banned['id']}")]])

    def _callback(self, query):
        actor = query.get("from", {}).get("id")
        action, _, rest = str(query.get("data") or "").partition(":")
        raw_id, _, raw_days = rest.partition(":")
        try:
            user_id = int(raw_id)
            days = int(raw_days) if raw_days else None
        except ValueError:
            user_id = days = None
        if days is not None and (action != "ok" or days not in GUEST_DAY_CHOICES):
            user_id = None
        message = query.get("message") or {}
        if user_id is None or action not in CALLBACK_ANSWERS or message.get("chat", {}).get("type") != "private":
            self.tg.answer_callback(query["id"])
            return
        until = None
        if action == "ok" and self._access("can_decide", actor, user_id):
            until = self.clock() + days * DAY if days else self._guest_mode_end()
            if until is None:
                # the guest mode was turned off after the request came
                self.tg.answer_callback(query["id"], TEXT_PICK_DAYS)
                self.tg.edit_buttons(message["chat"]["id"], message["message_id"], _approval_buttons(user_id, None))
                return
        if action in ("ok", "no"):
            result = self._access("decide", actor, user_id, action == "ok", until)
        else:
            result = self._access("revoke" if action == "rv" else "unban", actor, user_id)
        if not result:
            self.tg.answer_callback(query["id"])
            return
        log.info("callback %s done by the owner", action)
        self.tg.answer_callback(query["id"], CALLBACK_ANSWERS[action])
        if result == "approved":
            try:
                self.tg.send(user_id, TEXT_APPROVED.format(_moment(until)))
            except Exception as error:
                log.warning("guest not told about the approval: %s", type(error).__name__)
        try:
            self.tg.edit_buttons(message["chat"]["id"], message["message_id"], [])
        except Exception as error:
            log.warning("buttons not removed: %s", type(error).__name__)

    def _typing(self, chat_id):
        try:
            self.tg.typing(chat_id)
        except Exception as error:
            log.warning("typing failed: %s", type(error).__name__)

    def _chat(self, text, user, chat_id, role, attachments=None):
        self._typing(chat_id)
        language = _language(text, user.get("language_code"))
        if not attachments:
            answer = self.ha.local(text, language)
            if answer:
                self.tg.send(chat_id, answer)
                return
        payload = {
            "text": text,
            "language": language,
            "conversation_id": f"tg:{user['id']}",
            "speaker": {"role": role, "id": str(user["id"]), "name": user.get("first_name") or ""},
            "channel": "telegram",
            "reply": "text",
            "timeout": 85,
        }
        if attachments:
            payload["attachments"] = attachments
        try:
            response = self.bridge.converse(payload, timeout=90)
        except Exception as error:
            log.warning("bridge failed: %s", type(error).__name__)
            response = {}
        if not isinstance(response, dict):
            log.warning("bridge answer is not an object")
            response = {}
        if response.get("ok") and response.get("speech"):
            self.tg.send(chat_id, response["speech"])
        else:
            self.tg.send(chat_id, TEXT_ASSISTANT_DOWN)

    def _file_of(self, msg):
        if "photo" in msg:
            biggest = max(msg["photo"], key=lambda size: size.get("width", 0) * size.get("height", 0))
            return biggest, None, "image/jpeg"
        if "voice" in msg:
            return msg["voice"], None, msg["voice"].get("mime_type", "audio/ogg")
        item = msg["audio"] if "audio" in msg else msg["document"]
        return item, item.get("file_name"), item.get("mime_type")

    def _fetch(self, chat_id, item, max_bytes, failed_text):
        # getFile itself fails above 20 MB, so check the size from the message first
        too_big = f"Файл больше {max_bytes // MB} МБ"
        if (item.get("file_size") or 0) > max_bytes:
            self.tg.send(chat_id, too_big)
            return None
        try:
            return self.tg.download(item["file_id"], max_bytes)
        except TooBig:
            self.tg.send(chat_id, too_big)
        except (TelegramError, http.client.HTTPException, OSError) as error:
            log.warning("file download failed: %s", type(error).__name__)
            self.tg.send(chat_id, failed_text)
        return None

    def _save_file(self, msg, user_id, chat_id):
        if not self._access("can", user_id, "file"):
            self.tg.send(chat_id, TEXT_REFUSED)
            return
        item, name, _ = self._file_of(msg)
        fetched = self._fetch(chat_id, item, FILE_MAX, "Не получилось скачать файл")
        if fetched is None:
            return
        data, remote_path = fetched
        today = date.fromtimestamp(self.clock())
        try:
            path = inbox_path(self.inbox, name, today, os.path.splitext(remote_path)[1][:20])
            path.parent.mkdir(parents=True, exist_ok=True)
            # "x" never overwrites and never follows a planted symlink
            with open(path, "xb") as file:
                file.write(data)
        except OSError as error:
            log.warning("file not saved: %s", type(error).__name__)
            self.tg.send(chat_id, "Не получилось сохранить файл")
            return
        self.tg.send(chat_id, f"Сохранено: inbox/{path.parent.name}/{path.name}")

    def _ask_about_file(self, msg, user, chat_id, role):
        item, _, media_type = self._file_of(msg)
        if media_type not in MEDIA_TYPES:
            self.tg.send(chat_id, TEXT_CANT_READ)
            return
        fetched = self._fetch(chat_id, item, ASSISTANT_MAX, TEXT_ASSISTANT_DOWN)
        if fetched is None:
            return
        attachment = {"media_type": media_type, "data": base64.b64encode(fetched[0]).decode()}
        question = (msg.get("caption") or "").strip() or TEXT_DEFAULT_QUESTION
        self._chat(question, user, chat_id, role, [attachment])

    def _voice(self, msg, user, chat_id, role):
        item, _, _ = self._file_of(msg)
        if (item.get("duration") or 0) > VOICE_MAX_SECONDS:
            self.tg.send(chat_id, TEXT_VOICE_TOO_LONG)
            return
        if self.stt is None:
            self.tg.send(chat_id, TEXT_STT_DOWN)
            return
        self._typing(chat_id)
        fetched = self._fetch(chat_id, item, ASSISTANT_MAX, TEXT_STT_DOWN)
        if fetched is None:
            return
        try:
            text = self.stt.text(fetched[0]).strip()
        except SttError as error:
            log.warning("speech to text failed: %s", error)
            self.tg.send(chat_id, TEXT_STT_DOWN)
            return
        if self.debug_log:
            log.info("voice: %s", text)
        if not text:
            self.tg.send(chat_id, TEXT_VOICE_EMPTY)
            return
        self._chat(text, user, chat_id, role)

    def poll_forever(self, sleep=time.sleep):
        offset, delay = 0, 1
        while True:
            try:
                updates = self.tg.get_updates(offset)
            except Exception as error:
                log.warning("getUpdates failed: %s, retry in %s s", type(error).__name__, delay)
                sleep(delay)
                delay = min(delay * 2, 60)
                continue
            delay = 1
            updates = self._rest_of_albums(updates, offset)
            self._remember_groups(updates)
            for update in updates:
                offset = max(offset, update.get("update_id", 0) + 1)
                try:
                    self.handle(update)
                except Exception as error:
                    log.error("update skipped: %s", type(error).__name__)

    def notify(self, audience, text, reply_script=None):
        for chat_id in self._access("audience", audience):
            try:
                sent = self.tg.send(chat_id, text)
            except Exception as error:
                log.warning("alert not sent: %s", type(error).__name__)
                continue
            if reply_script:
                self.replies.remember(chat_id, (sent or {}).get("message_id"), reply_script)


AUDIENCES = ("home", "system", "admin", "partner", "guest")


def notify_handler(bot):
    class NotifyHandler(BaseHTTPRequestHandler):
        # a slow client must not hold up later alerts
        timeout = 5

        def do_POST(self):
            if self.path != "/notify":
                self.send_response(404)
                self.end_headers()
                return
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= MAX_NOTIFY_BODY:
                    raise ValueError("bad length")
                body = json.loads(self.rfile.read(length))
                audience, title, message = body["audience"], body["title"], body["message"]
                names = [audience] if isinstance(audience, str) else audience
                if not isinstance(names, list) or not names or not all(name in AUDIENCES for name in names):
                    raise ValueError("bad audience")
                if not isinstance(title, str) or not isinstance(message, str):
                    raise ValueError("bad fields")
                reply_script = body.get("reply_script") or None
                if reply_script is not None and reply_script not in REPLY_SCRIPTS:
                    raise ValueError("bad reply script")
            except (ValueError, TypeError, KeyError):
                self.send_response(400)
                self.end_headers()
                return
            bot.notify(audience, f"{title}\n{message}" if title else message, reply_script)
            self.send_response(200)
            self.end_headers()

        def log_message(self, format, *args):
            pass

    return NotifyHandler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    config = json.loads(Path(parser.parse_args().config).read_text())
    debug_log = bool(config.get("debug_log"))
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    tg = Telegram(
        Path(config["token_file"]).read_text().strip(),
        base=config.get("api_base", "https://api.telegram.org"),
    )
    people = {"owner": read_id(config.get("owner_id_file")), "partner": read_id(config.get("partner_id_file"))}
    access = Access(people, config["state_file"])
    ha_url = config.get("ha_url", "http://127.0.0.1:8123")
    ha = HomeAssistant(ha_url, Path(config["ha_token_file"]).read_text().strip())
    bot = Bot(
        tg,
        access,
        ha,
        Bridge(config.get("bridge_socket", "/run/voice-agent/bridge.sock")),
        config["inbox"],
        debug_log=debug_log,
        status_options={"ha_url": ha_url},
        stt=Stt(config["stt_uri"], config.get("ffmpeg", "ffmpeg")) if config.get("stt_uri") else None,
        printer=Printer(config["lp"], config["printer"]) if config.get("lp") and config.get("printer") else None,
        printer_entity=config.get("printer_entity"),
        replies=Replies(config.get("replies_file")),
    )

    try:
        tg.call("setMyCommands", commands=COMMANDS)
    except Exception as error:
        log.warning("setMyCommands failed: %s", type(error).__name__)

    host, _, port = config.get("notify_listen", "127.0.0.1:8132").rpartition(":")
    server = HTTPServer((host, int(port)), notify_handler(bot))
    threading.Thread(target=server.serve_forever, name="notify", daemon=True).start()
    log.info("started, notify on %s:%s", host, port)
    bot.poll_forever()


if __name__ == "__main__":
    main()
