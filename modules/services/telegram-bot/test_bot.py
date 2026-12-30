import base64
import http.client
import json
import re
import threading
from datetime import date, datetime
from http.server import HTTPServer

import pytest

import bot
import stt
from access import Access
from replies import Replies
from tg import TelegramError, TooBig

OWNER, PARTNER, GUEST, STRANGER = 111, 222, 333, 444
NOW = 1_800_000_000.0
DAY_BUTTONS = [
    [
        ("1 день", f"ok:{STRANGER}:1"),
        ("2 дня", f"ok:{STRANGER}:2"),
        ("3 дня", f"ok:{STRANGER}:3"),
        ("7 дней", f"ok:{STRANGER}:7"),
    ],
    [("Отклонить", f"no:{STRANGER}")],
]


def moment(stamp):
    return datetime.fromtimestamp(stamp).strftime("%d.%m, %H:%M")


def guest_mode(ha, days=None):
    ha.states["input_boolean.guests"] = "on" if days else "off"
    end = datetime.fromtimestamp(NOW + days * 86400) if days else datetime(1970, 1, 1)
    ha.states["input_datetime.mode_end_guests"] = end.strftime("%Y-%m-%d %H:%M:%S")


class FakeTg:
    def __init__(self):
        self.sent = []
        self.typed = []
        self.answered = []
        self.edited = []
        self.files = {}
        self.downloads = []
        self.updates = []
        self.offsets = []
        self.fail_to = set()
        self.edit_error = None
        self.left = []
        self.leave_error = None

    def send(self, chat_id, text, buttons=None):
        if chat_id in self.fail_to:
            raise TelegramError("sendMessage", 403)
        self.sent.append((chat_id, text, buttons))
        return {"message_id": 1000 + len(self.sent)}

    def typing(self, chat_id):
        self.typed.append(chat_id)

    def leave(self, chat_id):
        if self.leave_error:
            raise self.leave_error
        self.left.append(chat_id)

    def answer_callback(self, callback_id, text=""):
        self.answered.append((callback_id, text))

    def edit_buttons(self, chat_id, message_id, buttons):
        if self.edit_error:
            raise self.edit_error
        self.edited.append((chat_id, message_id, buttons))

    def download(self, file_id, max_bytes):
        self.downloads.append((file_id, max_bytes))
        result = self.files[file_id]
        if isinstance(result, Exception):
            raise result
        return result

    def get_updates(self, offset, timeout=50):
        self.offsets.append(offset)
        result = self.updates.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result

    def texts_to(self, chat_id):
        return [text for target, text, _ in self.sent if target == chat_id]


class FakeHa:
    def __init__(self, answer=None):
        self.answer = answer
        self.asked = []
        self.states = {}
        self.state_asked = []
        self.scripts = []
        self.script_ok = True

    def local(self, text, language):
        self.asked.append((text, language))
        return self.answer

    def run_script(self, entity_id):
        self.scripts.append(entity_id)
        return self.script_ok

    def state(self, entity_id):
        self.state_asked.append(entity_id)
        return self.states.get(entity_id)


class FakePrinter:
    def __init__(self, error=None):
        self.error = error
        self.jobs = []

    def submit(self, data, title, color):
        if self.error:
            raise self.error
        self.jobs.append((data, title, color))
        return "tango-1"


class FakeStt:
    def __init__(self, text="включи свет", error=None):
        self.result = text
        self.error = error
        self.heard = []

    def text(self, data):
        self.heard.append(data)
        if self.error:
            raise self.error
        return self.result


class FakeBridge:
    def __init__(self, response=None, error=None):
        self.response = response or {"ok": True, "speech": "Ответ ассистента"}
        self.error = error
        self.calls = []

    def converse(self, payload, timeout):
        self.calls.append((payload, timeout))
        if self.error:
            raise self.error
        return self.response


@pytest.fixture
def access(tmp_path):
    people = {"owner": OWNER, "partner": PARTNER}
    result = Access(people, str(tmp_path / "access.json"), clock=lambda: NOW)
    result.request({"id": GUEST, "name": "Guest"}, "hi")
    result.decide(OWNER, GUEST, True)
    return result


@pytest.fixture
def parts(tmp_path, access):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    telegram, ha, bridge = FakeTg(), FakeHa(), FakeBridge()
    the_bot = bot.Bot(
        telegram,
        access,
        ha,
        bridge,
        inbox,
        clock=lambda: NOW,
        stt=FakeStt(),
        printer=FakePrinter(),
        printer_entity="sensor.office_printer",
        replies=Replies(tmp_path / "replies.json", clock=lambda: NOW),
    )
    return the_bot, telegram, ha, bridge, inbox


def message(user_id, text=None, chat_type="private", language="ru", **extra):
    body = {
        "message_id": 5,
        "from": {"id": user_id, "first_name": f"Name{user_id}", "language_code": language},
        "chat": {"id": user_id, "type": chat_type},
        **extra,
    }
    if text is not None:
        body["text"] = text
    return {"update_id": 1, "message": body}


def callback(user_id, data, chat_type="private"):
    return {
        "update_id": 2,
        "callback_query": {
            "id": "cb1",
            "from": {"id": user_id},
            "data": data,
            "message": {"message_id": 77, "chat": {"id": user_id, "type": chat_type}},
        },
    }


def photo_message(user_id, caption=None):
    sizes = [
        {"file_id": "small", "width": 90, "height": 90},
        {"file_id": "big", "width": 1280, "height": 1280},
    ]
    extra = {"photo": sizes}
    if caption is not None:
        extra["caption"] = caption
    return message(user_id, **extra)


def document_message(user_id, name, mime, caption=None, size=None):
    extra = {"document": {"file_id": "doc", "file_name": name, "mime_type": mime}}
    if size is not None:
        extra["document"]["file_size"] = size
    if caption is not None:
        extra["caption"] = caption
    return message(user_id, **extra)


def test_group_chat_ignored(parts):
    the_bot, telegram, ha, bridge, _ = parts
    the_bot.handle(message(OWNER, "включи свет", chat_type="group"))
    assert telegram.sent == [] and ha.asked == [] and bridge.calls == []
    # a group the bot is already in gets left on its first message
    assert telegram.left == [OWNER]


def membership(chat_type, status, chat_id=-100):
    return {
        "update_id": 3,
        "my_chat_member": {
            "chat": {"id": chat_id, "type": chat_type},
            "from": {"id": OWNER},
            "new_chat_member": {"status": status, "user": {"id": 999, "is_bot": True}},
        },
    }


@pytest.mark.parametrize("chat_type", ["group", "supergroup", "channel"])
@pytest.mark.parametrize("status", ["member", "administrator", "restricted"])
def test_added_to_group_or_channel_leaves(parts, chat_type, status):
    the_bot, telegram, ha, bridge, _ = parts
    the_bot.handle(membership(chat_type, status))
    assert telegram.left == [-100]
    assert telegram.sent == [] and ha.asked == [] and bridge.calls == []


@pytest.mark.parametrize("status", ["left", "kicked"])
def test_removed_from_group_does_nothing(parts, status):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(membership("group", status))
    assert telegram.left == []


def test_private_membership_change_ignored(parts):
    # a user blocking or unblocking the bot
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(membership("private", "kicked", chat_id=OWNER))
    the_bot.handle(membership("private", "member", chat_id=OWNER))
    assert telegram.left == [] and telegram.sent == []


def test_channel_post_leaves(parts):
    the_bot, telegram, ha, bridge, _ = parts
    the_bot.handle({"update_id": 4, "channel_post": {"message_id": 1, "chat": {"id": -200, "type": "channel"}, "text": "hi"}})
    assert telegram.left == [-200] and telegram.sent == [] and bridge.calls == []


def test_leave_failure_is_logged_not_raised(parts):
    the_bot, telegram, _, _, _ = parts
    telegram.leave_error = TelegramError("leaveChat", 400)
    the_bot.handle(membership("group", "member"))
    assert telegram.left == []


def test_banned_gets_no_reply(parts, access):
    the_bot, telegram, _, bridge, _ = parts
    access.request({"id": STRANGER, "name": "Bad"}, "hi")
    access.decide(OWNER, STRANGER, False)
    the_bot.handle(message(STRANGER, "привет"))
    assert telegram.sent == [] and bridge.calls == []


def test_stranger_asks_owner_once(parts):
    the_bot, telegram, _, bridge, _ = parts
    update = message(STRANGER, "привет")
    update["message"]["from"]["username"] = "someone"
    the_bot.handle(update)
    the_bot.handle(message(STRANGER, "ещё раз"))
    assert telegram.texts_to(STRANGER) == ["Доступ нужно одобрить, я спросил владельца"]
    to_owner = [(text, buttons) for target, text, buttons in telegram.sent if target == OWNER]
    assert to_owner == [
        (
            f"Гость просит доступ: Name{STRANGER} @someone (id {STRANGER})\n«привет»\n"
            "Гость сможет: свет, жалюзи, ТВ, PS5, музыку, YouTube, температуру, погоду, таймеры до суток\n"
            "Режим гостей выключен. На сколько открыть доступ?",
            DAY_BUTTONS,
        )
    ]
    assert bridge.calls == []


def test_stranger_without_owner_gets_nothing(tmp_path):
    lonely = Access({"owner": None, "partner": None}, str(tmp_path / "a.json"), clock=lambda: NOW)
    telegram = FakeTg()
    the_bot = bot.Bot(telegram, lonely, FakeHa(), FakeBridge(), tmp_path)
    the_bot.handle(message(STRANGER, "привет"))
    assert telegram.sent == [] and lonely.pending == {}


def test_owner_approves_guest(parts, access):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(message(STRANGER, "привет"))
    telegram.sent.clear()
    the_bot.handle(callback(OWNER, f"ok:{STRANGER}:3"))
    assert access.role(STRANGER) == "guest"
    assert telegram.texts_to(STRANGER) == [f"Доступ открыт до {moment(NOW + 3 * 86400)}"]
    assert access.guests[STRANGER]["until"] == NOW + 3 * 86400
    assert telegram.edited == [(OWNER, 77, [])]
    assert [callback_id for callback_id, _ in telegram.answered] == ["cb1"]


def test_guest_mode_sets_the_access_end(parts, access):
    the_bot, telegram, ha, _, _ = parts
    guest_mode(ha, 5)
    the_bot.handle(message(STRANGER, "привет"))
    end = moment(NOW + 5 * 86400)
    _, text, buttons = next(item for item in telegram.sent if item[0] == OWNER)
    assert text.endswith(f"Режим гостей включён до {end}")
    assert buttons == [[(f"Одобрить до {end}", f"ok:{STRANGER}"), ("Отклонить", f"no:{STRANGER}")]]
    the_bot.handle(callback(OWNER, f"ok:{STRANGER}"))
    assert access.guests[STRANGER]["until"] == NOW + 5 * 86400
    assert telegram.texts_to(STRANGER)[-1] == f"Доступ открыт до {end}"


def test_guest_mode_off_before_the_tap_asks_for_days(parts, access):
    the_bot, telegram, ha, _, _ = parts
    guest_mode(ha, 1)
    the_bot.handle(message(STRANGER, "привет"))
    guest_mode(ha)
    the_bot.handle(callback(OWNER, f"ok:{STRANGER}"))
    assert access.role(STRANGER) == "stranger" and STRANGER in access.pending
    assert telegram.answered == [("cb1", "Режим гостей уже выключен, выберите срок")]
    assert telegram.edited == [(OWNER, 77, DAY_BUTTONS)]


def test_guest_mode_without_an_end_asks_for_days(parts):
    the_bot, telegram, ha, _, _ = parts
    guest_mode(ha, 1)
    ha.states["input_datetime.mode_end_guests"] = "1970-01-01 00:00:00"
    the_bot.handle(message(STRANGER, "привет"))
    assert [buttons for target, _, buttons in telegram.sent if target == OWNER] == [DAY_BUTTONS]


def test_approval_survives_guest_send_failure(parts, access):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(message(STRANGER, "привет"))
    telegram.fail_to.add(STRANGER)
    the_bot.handle(callback(OWNER, f"ok:{STRANGER}:3"))
    assert access.role(STRANGER) == "guest"
    assert telegram.edited == [(OWNER, 77, [])]


def test_typing_error_does_not_stop_the_chat(parts):
    the_bot, telegram, _, bridge, _ = parts

    def broken_typing(chat_id):
        raise ConnectionResetError("reset")

    telegram.typing = broken_typing
    the_bot.handle(message(OWNER, "как дела"))
    assert telegram.texts_to(OWNER) == ["Ответ ассистента"]


def test_owner_declines_guest_silently(parts, access):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(message(STRANGER, "привет"))
    telegram.sent.clear()
    the_bot.handle(callback(OWNER, f"no:{STRANGER}"))
    assert access.role(STRANGER) == "banned"
    assert telegram.sent == []
    assert telegram.edited == [(OWNER, 77, [])]


def test_callback_from_non_owner_is_ignored(parts, access):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(message(STRANGER, "привет"))
    telegram.sent.clear()
    the_bot.handle(callback(PARTNER, f"ok:{STRANGER}"))
    assert access.role(STRANGER) == "stranger"
    assert telegram.sent == [] and telegram.edited == []
    assert telegram.answered == [("cb1", "")]


@pytest.mark.parametrize("data", ["ok:", "ok:abc", "zz:1", "nonsense", "", "ok:444:5", "ok:444:x", "ok:444:-1", "no:444:1"])
def test_malformed_callback_only_answers(parts, data):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(callback(OWNER, data))
    assert telegram.answered == [("cb1", "")]
    assert telegram.sent == [] and telegram.edited == []


def test_revoke_and_unban_buttons(parts, access):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(callback(OWNER, f"rv:{GUEST}"))
    assert access.role(GUEST) == "stranger"
    access.request({"id": STRANGER, "name": "Bad"}, "hi")
    access.decide(OWNER, STRANGER, False)
    the_bot.handle(callback(OWNER, f"ub:{STRANGER}"))
    assert access.role(STRANGER) == "stranger"
    assert len(telegram.edited) == 2


def test_start_help_differs(parts):
    the_bot, telegram, _, bridge, _ = parts
    for user_id in (OWNER, PARTNER, GUEST):
        the_bot.handle(message(user_id, "/start"))
    owner, partner, guest = (telegram.texts_to(user_id)[0] for user_id in (OWNER, PARTNER, GUEST))
    assert "/guests" in owner and "/status" in owner
    assert "/status" in partner and "/guests" not in partner
    assert "/status" not in guest
    assert bridge.calls == []


def test_local_phrase_answers_without_bridge(parts):
    the_bot, telegram, ha, bridge, _ = parts
    ha.answer = "Свет включён"
    the_bot.handle(message(OWNER, "включи свет"))
    assert ha.asked == [("включи свет", "ru")]
    assert telegram.typed == [OWNER]
    assert telegram.texts_to(OWNER) == ["Свет включён"]
    assert bridge.calls == []


@pytest.mark.parametrize("user_id,role", [(OWNER, "owner"), (PARTNER, "partner"), (GUEST, "guest")])
def test_bridge_gets_speaker_and_text_reply(parts, user_id, role):
    the_bot, telegram, _, bridge, _ = parts
    the_bot.handle(message(user_id, "what is the weather", language="en-GB"))
    payload, timeout = bridge.calls[0]
    assert payload == {
        "text": "what is the weather",
        "language": "en",
        "conversation_id": f"tg:{user_id}",
        "speaker": {"role": role, "id": str(user_id), "name": f"Name{user_id}"},
        "channel": "telegram",
        "reply": "text",
        "timeout": 85,
    }
    assert timeout == 90
    assert telegram.texts_to(user_id) == ["Ответ ассистента"]


@pytest.mark.parametrize(
    ("bridge_fake", "said"),
    [
        (FakeBridge(response={"ok": False, "speech": "Не успел ответить вовремя."}), "Не успел ответить вовремя."),
        (FakeBridge(response={"ok": False}), "Ассистент сейчас недоступен"),
        (FakeBridge(error=OSError("no socket")), "Ассистент сейчас недоступен"),
    ],
)
def test_bridge_failure_replies_error(tmp_path, access, bridge_fake, said):
    telegram = FakeTg()
    the_bot = bot.Bot(telegram, access, FakeHa(), bridge_fake, tmp_path)
    the_bot.handle(message(OWNER, "вопрос"))
    assert telegram.texts_to(OWNER) == [said]


def test_file_command_saves_to_inbox(parts):
    the_bot, telegram, _, bridge, inbox = parts
    telegram.files["doc"] = (b"%PDF-1", "documents/file_1.pdf")
    the_bot.handle(document_message(PARTNER, "счёт.pdf", "application/pdf", caption="/file"))
    today = date.fromtimestamp(NOW).isoformat()
    assert (inbox / today / "счёт.pdf").read_bytes() == b"%PDF-1"
    assert telegram.downloads == [("doc", 20 * 1024 * 1024)]
    assert telegram.texts_to(PARTNER) == [f"Сохранено: inbox/{today}/счёт.pdf"]
    assert bridge.calls == []


def test_file_command_photo_gets_a_name(parts):
    the_bot, telegram, _, _, inbox = parts
    telegram.files["big"] = (b"jpeg", "photos/file_2.jpg")
    the_bot.handle(photo_message(OWNER, caption="/file"))
    saved = list((inbox / date.fromtimestamp(NOW).isoformat()).iterdir())
    assert len(saved) == 1 and re.fullmatch(r"file-\d{6}\.jpg", saved[0].name)


def test_file_command_too_big(parts):
    the_bot, telegram, _, _, _ = parts
    telegram.files["doc"] = TooBig("big")
    the_bot.handle(document_message(OWNER, "film.mkv", "video/x-matroska", caption="/file"))
    assert telegram.texts_to(OWNER) == ["Файл больше 20 МБ"]


def test_file_command_refused_for_guest(parts):
    the_bot, telegram, _, bridge, inbox = parts
    telegram.files["doc"] = (b"x", "documents/a.pdf")
    the_bot.handle(document_message(GUEST, "a.pdf", "application/pdf", caption="/file"))
    assert telegram.texts_to(GUEST) == ["Эта команда недоступна"]
    assert telegram.downloads == [] and bridge.calls == []
    assert list(inbox.iterdir()) == []


@pytest.mark.parametrize(
    "name,expected",
    [
        ("../../etc/passwd", "passwd"),
        ("a/b\\c.txt", "c.txt"),
        ("..", None),
        (".", None),
        (".bashrc", "bashrc"),
        ("bad\0name.txt", "badname.txt"),
    ],
)
def test_inbox_name_is_safe(tmp_path, name, expected):
    today = date(2026, 11, 26)
    path = bot.inbox_path(tmp_path, name, today)
    assert path.parent == tmp_path / "2026-11-26"
    if expected:
        assert path.name == expected
    else:
        assert re.fullmatch(r"file-\d{6}", path.name)


def test_inbox_name_empty_and_taken(tmp_path):
    today = date(2026, 11, 26)
    assert re.fullmatch(r"file-\d{6}", bot.inbox_path(tmp_path, "", today).name)
    assert re.fullmatch(r"file-\d{6}", bot.inbox_path(tmp_path, None, today).name)
    folder = tmp_path / "2026-11-26"
    folder.mkdir()
    (folder / "name.ext").write_text("a")
    assert bot.inbox_path(tmp_path, "name.ext", today).name == "name-2.ext"
    (folder / "name-2.ext").write_text("b")
    assert bot.inbox_path(tmp_path, "name.ext", today).name == "name-3.ext"


def test_inbox_name_is_capped(tmp_path):
    path = bot.inbox_path(tmp_path, "x" * 300 + ".pdf", date(2026, 11, 26))
    assert len(path.name) <= 120 and path.name.endswith(".pdf")


def test_photo_goes_to_assistant(parts):
    the_bot, telegram, _, bridge, _ = parts
    telegram.files["big"] = (b"\xff\xd8jpeg", "photos/file_3.jpg")
    the_bot.handle(photo_message(GUEST))
    assert telegram.downloads == [("big", 10 * 1024 * 1024)]
    payload, _ = bridge.calls[0]
    assert payload["text"] == "Что на этом файле?"
    assert payload["attachments"] == [
        {"media_type": "image/jpeg", "data": base64.b64encode(b"\xff\xd8jpeg").decode()}
    ]
    assert telegram.texts_to(GUEST) == ["Ответ ассистента"]


def test_document_caption_is_the_question(parts):
    the_bot, telegram, _, bridge, _ = parts
    telegram.files["doc"] = (b"%PDF", "documents/a.pdf")
    the_bot.handle(document_message(OWNER, "a.pdf", "application/pdf", caption="Что в счёте?"))
    payload, _ = bridge.calls[0]
    assert payload["text"] == "Что в счёте?"
    assert payload["attachments"][0]["media_type"] == "application/pdf"


def test_unsupported_type_refused(parts):
    the_bot, telegram, _, bridge, _ = parts
    the_bot.handle(document_message(OWNER, "a.zip", "application/zip"))
    assert telegram.texts_to(OWNER) == ["Такой файл я не прочитаю"]
    assert telegram.downloads == [] and bridge.calls == []


def test_status_owner_partner_only(parts, monkeypatch):
    the_bot, telegram, _, _, _ = parts
    monkeypatch.setattr(bot.status, "collect", lambda **options: {"fake": True})
    monkeypatch.setattr(bot.status, "render", lambda info: "STATUS")
    for user_id in (OWNER, PARTNER, GUEST):
        the_bot.handle(message(user_id, "/status"))
    assert telegram.texts_to(OWNER) == ["STATUS"]
    assert telegram.texts_to(PARTNER) == ["STATUS"]
    assert telegram.texts_to(GUEST) == ["Эта команда недоступна"]


def test_guests_owner_only_with_buttons(parts):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(message(PARTNER, "/guests"))
    assert telegram.texts_to(PARTNER) == ["Эта команда недоступна"]
    the_bot.handle(message(OWNER, "/guests"))
    buttons = [buttons for target, _, buttons in telegram.sent if target == OWNER]
    assert buttons == [[[("Закрыть доступ", f"rv:{GUEST}")]]]


@pytest.fixture
def notify_server(parts):
    the_bot, telegram, _, _, _ = parts
    server = HTTPServer(("127.0.0.1", 0), bot.notify_handler(the_bot))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1], telegram
    server.shutdown()
    server.server_close()


def post(port, body, path="/notify"):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    connection.request("POST", path, body=data, headers={"Content-Type": "application/json"})
    status = connection.getresponse().status
    connection.close()
    return status


def test_notify_home_goes_to_both(notify_server):
    port, telegram = notify_server
    assert post(port, {"audience": "home", "title": "Протечка", "message": "Ванная"}) == 200
    assert sorted(target for target, _, _ in telegram.sent) == [OWNER, PARTNER]
    assert telegram.texts_to(OWNER) == ["Протечка\nВанная"]


def test_notify_system_goes_to_owner_only(notify_server):
    port, telegram = notify_server
    assert post(port, {"audience": "system", "title": "Диск", "message": "Мало места"}) == 200
    assert [target for target, _, _ in telegram.sent] == [OWNER]


def test_notify_role_list(notify_server):
    port, telegram = notify_server
    assert post(port, {"audience": ["admin", "partner"], "title": "a", "message": "b"}) == 200
    assert sorted(target for target, _, _ in telegram.sent) == [OWNER, PARTNER]


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"[]",
        {"audience": "everyone", "title": "a", "message": "b"},
        {"audience": "home", "title": 1, "message": "b"},
        {"audience": "home", "title": "a"},
        {"audience": [], "title": "a", "message": "b"},
        {"audience": ["admin", "everyone"], "title": "a", "message": "b"},
        {"audience": [1], "title": "a", "message": "b"},
    ],
)
def test_notify_bad_body_400(notify_server, body):
    port, telegram = notify_server
    assert post(port, body) == 400
    assert telegram.sent == []


LAUNDRY = "script.laundry_unloaded"


def sent_id(telegram, chat_id):
    return next(index for index, (target, _, _) in enumerate(telegram.sent, start=1001) if target == chat_id)


@pytest.mark.parametrize("text", ["готово", "Разгружено!", "уже всё разгрузила", "👍", "ок", "done"])
def test_short_reply_to_notification_runs_its_script(parts, text):
    the_bot, telegram, ha, bridge, _ = parts
    the_bot.notify("home", "Washing machine finished\nTime to unload it", LAUNDRY)
    reply = {"message_id": sent_id(telegram, PARTNER), "from": {"id": 0, "is_bot": True}}
    the_bot.handle(message(PARTNER, text, reply_to_message=reply))
    assert ha.scripts == [LAUNDRY]
    assert telegram.texts_to(PARTNER)[-1] == "Отметил: стиралка и сушилка разгружены"
    assert bridge.calls == [] and ha.asked == []


@pytest.mark.parametrize("text", ["готово", "ok", "забрал", "занесла плитку домой"])
def test_short_reply_to_hot_plate_reminder_marks_it_taken(parts, text):
    the_bot, telegram, ha, _, _ = parts
    the_bot.notify("admin", "Hot plate on the balcony\nTake the hot plate in", "script.balcony_hot_plate_taken")
    the_bot.handle(message(OWNER, text, reply_to_message={"message_id": sent_id(telegram, OWNER)}))
    assert ha.scripts == ["script.balcony_hot_plate_taken"]
    assert telegram.texts_to(OWNER)[-1] == "Отметил: плитка дома, дверь на балкон снова закрывается"


def test_reply_after_restart_still_works(parts, tmp_path):
    the_bot, telegram, ha, _, _ = parts
    the_bot.notify("home", "Washing machine finished", LAUNDRY)
    the_bot.replies = Replies(tmp_path / "replies.json", clock=lambda: NOW + 3600)
    the_bot.handle(message(OWNER, "готово", reply_to_message={"message_id": sent_id(telegram, OWNER)}))
    assert ha.scripts == [LAUNDRY]


def test_reply_failed_says_so(parts):
    the_bot, telegram, ha, _, _ = parts
    ha.script_ok = False
    the_bot.notify("home", "Washing machine finished", LAUNDRY)
    the_bot.handle(message(OWNER, "готово", reply_to_message={"message_id": sent_id(telegram, OWNER)}))
    assert telegram.texts_to(OWNER)[-1] == "Не получилось, Home Assistant не отвечает"


@pytest.mark.parametrize("text", ["когда она закончила?", "не готово", "готово, а что дальше делать с бельём сегодня"])
def test_other_reply_goes_to_chat(parts, text):
    the_bot, telegram, ha, bridge, _ = parts
    the_bot.notify("home", "Washing machine finished", LAUNDRY)
    the_bot.handle(message(OWNER, text, reply_to_message={"message_id": sent_id(telegram, OWNER)}))
    assert ha.scripts == []
    assert len(bridge.calls) == 1


def test_done_without_reply_or_to_a_plain_alert_goes_to_chat(parts):
    the_bot, telegram, ha, bridge, _ = parts
    the_bot.notify("home", "Протечка")
    the_bot.handle(message(OWNER, "готово", reply_to_message={"message_id": sent_id(telegram, OWNER)}))
    the_bot.handle(message(OWNER, "готово"))
    assert ha.scripts == []
    assert len(bridge.calls) == 2


def test_reply_expires(parts, tmp_path):
    the_bot, telegram, ha, _, _ = parts
    the_bot.notify("home", "Washing machine finished", LAUNDRY)
    the_bot.replies = Replies(tmp_path / "replies.json", clock=lambda: NOW + 3 * 86400)
    the_bot.handle(message(OWNER, "готово", reply_to_message={"message_id": sent_id(telegram, OWNER)}))
    assert ha.scripts == []


def test_notify_reply_script(notify_server, tmp_path):
    port, telegram = notify_server
    body = {"audience": "admin", "title": "a", "message": "b", "reply_script": LAUNDRY}
    assert post(port, body) == 200
    assert Replies(tmp_path / "replies.json", clock=lambda: NOW).script_for(OWNER, sent_id(telegram, OWNER)) == LAUNDRY
    assert post(port, body | {"reply_script": ""}) == 200
    assert post(port, body | {"reply_script": "script.unlock_door"}) == 400


def test_notify_wrong_path_404(notify_server):
    port, _ = notify_server
    assert post(port, {"audience": "home", "title": "a", "message": "b"}, path="/other") == 404


class Stop(BaseException):
    pass


def test_poll_backs_off_on_api_error(parts):
    the_bot, telegram, ha, _, _ = parts
    ha.answer = "ok"
    telegram.updates = [
        TelegramError("getUpdates", 502),
        KeyError("result"),
        [message(OWNER, "привет") | {"update_id": 10}],
        TelegramError("getUpdates", 502),
        Stop(),
    ]
    sleeps = []
    with pytest.raises(Stop):
        the_bot.poll_forever(sleep=sleeps.append)
    assert sleeps == [1, 2, 1]
    assert telegram.offsets == [0, 0, 0, 11, 11]


def test_poll_skips_a_broken_update(parts, monkeypatch):
    the_bot, telegram, _, _, _ = parts
    telegram.updates = [[{"update_id": 3}, {"update_id": 4}], Stop()]
    handled = []

    def handle(update):
        handled.append(update["update_id"])
        if update["update_id"] == 3:
            raise ValueError("bad update")

    monkeypatch.setattr(the_bot, "handle", handle)
    with pytest.raises(Stop):
        the_bot.poll_forever(sleep=lambda seconds: None)
    assert handled == [3, 4]
    assert telegram.offsets == [0, 5]


def test_read_id_file(tmp_path, caplog):
    good = tmp_path / "good"
    good.write_text(" 12345\n")
    bad = tmp_path / "bad"
    bad.write_text("not-a-number")
    empty = tmp_path / "empty"
    empty.write_text("")
    assert bot.read_id(str(good)) == 12345
    assert bot.read_id(str(bad)) is None
    assert bot.read_id(str(empty)) is None
    assert bot.read_id(str(tmp_path / "missing")) is None
    assert bot.read_id(None) is None


def test_join_request_not_delivered_is_forgotten(parts, access):
    the_bot, telegram, _, _, _ = parts
    telegram.fail_to.add(OWNER)
    the_bot.handle(message(STRANGER, "привет"))
    assert STRANGER not in access.pending
    assert telegram.texts_to(STRANGER) == []
    telegram.fail_to.clear()
    the_bot.handle(message(STRANGER, "ещё раз"))
    assert STRANGER in access.pending
    assert telegram.texts_to(STRANGER) == ["Доступ нужно одобрить, я спросил владельца"]


def test_callback_from_group_chat_is_ignored(parts, access):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(message(STRANGER, "привет"))
    the_bot.handle(callback(OWNER, f"ok:{STRANGER}", chat_type="group"))
    assert access.role(STRANGER) == "stranger"
    assert telegram.answered == [("cb1", "")]


def test_approval_survives_edit_failure(parts, access):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(message(STRANGER, "привет"))
    telegram.edit_error = TelegramError("editMessageReplyMarkup", 400)
    the_bot.handle(callback(OWNER, f"ok:{STRANGER}:3"))
    assert access.role(STRANGER) == "guest"
    assert telegram.texts_to(STRANGER)[-1] == f"Доступ открыт до {moment(NOW + 3 * 86400)}"


def test_file_size_checked_before_get_file(parts):
    the_bot, telegram, _, bridge, _ = parts
    # real getFile fails above 20 MB instead of giving a size
    telegram.files["doc"] = TelegramError("getFile", 400, "Bad Request: file is too big")
    the_bot.handle(document_message(OWNER, "big.mkv", "video/x-matroska", caption="/file", size=25 * 1024 * 1024))
    the_bot.handle(document_message(OWNER, "big.pdf", "application/pdf", size=11 * 1024 * 1024))
    assert telegram.texts_to(OWNER) == ["Файл больше 20 МБ", "Файл больше 10 МБ"]
    assert telegram.downloads == [] and bridge.calls == []


def test_photo_size_checked_before_get_file(parts):
    the_bot, telegram, _, _, _ = parts
    update = photo_message(OWNER)
    update["message"]["photo"][-1]["file_size"] = 11 * 1024 * 1024
    the_bot.handle(update)
    assert telegram.texts_to(OWNER) == ["Файл больше 10 МБ"]
    assert telegram.downloads == []


def test_download_broken_connection_replies(parts):
    the_bot, telegram, _, _, _ = parts
    telegram.files["doc"] = http.client.IncompleteRead(b"")
    the_bot.handle(document_message(OWNER, "a.pdf", "application/pdf", caption="/file"))
    the_bot.handle(document_message(OWNER, "a.pdf", "application/pdf"))
    assert telegram.texts_to(OWNER) == ["Не получилось скачать файл", "Ассистент сейчас недоступен"]


def test_inbox_write_failure_replies(tmp_path, access):
    blocked = tmp_path / "not-a-folder"
    blocked.write_text("x")
    telegram = FakeTg()
    telegram.files["doc"] = (b"x", "documents/a.pdf")
    the_bot = bot.Bot(telegram, access, FakeHa(), FakeBridge(), blocked, clock=lambda: NOW)
    the_bot.handle(document_message(OWNER, "a.pdf", "application/pdf", caption="/file"))
    assert telegram.texts_to(OWNER) == ["Не получилось сохранить файл"]


@pytest.mark.parametrize("answer", [["ok"], "text", None])
def test_bridge_non_object_replies_error(tmp_path, access, answer):
    telegram = FakeTg()
    bridge_fake = FakeBridge()
    bridge_fake.response = answer
    the_bot = bot.Bot(telegram, access, FakeHa(), bridge_fake, tmp_path)
    the_bot.handle(message(OWNER, "вопрос"))
    assert telegram.texts_to(OWNER) == ["Ассистент сейчас недоступен"]


def test_notify_handler_has_timeout(parts):
    assert bot.notify_handler(parts[0]).timeout == 5


def voice_message(user_id, duration=3, caption=None, file_id="voice"):
    extra = {"voice": {"file_id": file_id, "duration": duration, "mime_type": "audio/ogg"}}
    if caption is not None:
        extra["caption"] = caption
    return message(user_id, **extra)


def file_reply(user_id, replied):
    update = message(user_id, "/file")
    update["message"]["reply_to_message"] = replied["message"]
    return update


def test_voice_goes_to_ha_first(parts):
    the_bot, telegram, ha, bridge, _ = parts
    ha.answer = "Свет включён"
    telegram.files["voice"] = (b"ogg", "voice/file_1.oga")
    the_bot.handle(voice_message(OWNER))
    assert the_bot.stt.heard == [b"ogg"]
    assert ha.asked == [("включи свет", "ru")]
    assert telegram.texts_to(OWNER) == ["Свет включён"]
    assert bridge.calls == []


def test_voice_falls_through_to_claude(parts):
    the_bot, telegram, _, bridge, _ = parts
    telegram.files["voice"] = (b"ogg", "voice/file_1.oga")
    the_bot.handle(voice_message(PARTNER))
    payload = bridge.calls[0][0]
    assert payload["text"] == "включи свет" and payload["channel"] == "telegram"
    assert "attachments" not in payload
    assert telegram.texts_to(PARTNER) == ["Ответ ассистента"]


def test_voice_from_guest_allowed(parts):
    the_bot, telegram, _, bridge, _ = parts
    telegram.files["voice"] = (b"ogg", "voice/file_1.oga")
    the_bot.handle(voice_message(GUEST))
    assert bridge.calls[0][0]["speaker"]["role"] == "guest"


def test_voice_too_long_not_downloaded(parts):
    the_bot, telegram, ha, bridge, _ = parts
    the_bot.handle(voice_message(OWNER, duration=121))
    assert telegram.texts_to(OWNER) == [bot.TEXT_VOICE_TOO_LONG]
    assert telegram.downloads == [] and ha.asked == [] and bridge.calls == []


def test_voice_of_two_minutes_accepted(parts):
    the_bot, telegram, _, bridge, _ = parts
    telegram.files["voice"] = (b"ogg", "voice/file_1.oga")
    the_bot.handle(voice_message(OWNER, duration=120))
    assert len(bridge.calls) == 1


def test_voice_empty_transcript(parts):
    the_bot, telegram, ha, bridge, _ = parts
    the_bot.stt.result = "  "
    telegram.files["voice"] = (b"ogg", "voice/file_1.oga")
    the_bot.handle(voice_message(OWNER))
    assert telegram.texts_to(OWNER) == [bot.TEXT_VOICE_EMPTY]
    assert ha.asked == [] and bridge.calls == []


def test_voice_stt_down(parts):
    the_bot, telegram, ha, bridge, _ = parts
    the_bot.stt.error = stt.SttError("refused")
    telegram.files["voice"] = (b"ogg", "voice/file_1.oga")
    the_bot.handle(voice_message(OWNER))
    assert telegram.texts_to(OWNER) == [bot.TEXT_STT_DOWN]
    assert ha.asked == [] and bridge.calls == []


def test_voice_without_stt_configured(tmp_path, access):
    telegram, ha, bridge = FakeTg(), FakeHa(), FakeBridge()
    the_bot = bot.Bot(telegram, access, ha, bridge, tmp_path, clock=lambda: NOW)
    the_bot.handle(voice_message(OWNER))
    assert telegram.texts_to(OWNER) == [bot.TEXT_STT_DOWN]
    assert telegram.downloads == []


def test_voice_download_failure(parts):
    the_bot, telegram, _, bridge, _ = parts
    telegram.files["voice"] = TelegramError("getFile", 400)
    the_bot.handle(voice_message(OWNER))
    assert telegram.texts_to(OWNER) == [bot.TEXT_STT_DOWN]
    assert the_bot.stt.heard == [] and bridge.calls == []


def test_audio_file_goes_to_assistant(parts):
    the_bot, telegram, _, bridge, _ = parts
    telegram.files["song"] = (b"mp3", "music/file_2.mp3")
    the_bot.handle(message(OWNER, audio={"file_id": "song", "duration": 10, "file_name": "a.mp3", "mime_type": "audio/mpeg"}))
    assert the_bot.stt.heard == [b"mp3"]
    assert bridge.calls[0][0]["text"] == "включи свет"


def test_voice_with_file_caption_saved(parts):
    the_bot, telegram, _, bridge, inbox = parts
    telegram.files["voice"] = (b"ogg", "voice/file_1.oga")
    the_bot.handle(voice_message(OWNER, caption="/file"))
    today = date.fromtimestamp(NOW).isoformat()
    saved = list((inbox / today).glob("file-*.oga"))
    assert len(saved) == 1 and saved[0].read_bytes() == b"ogg"
    assert the_bot.stt.heard == [] and bridge.calls == []


def test_file_reply_saves_replied_voice(parts):
    the_bot, telegram, _, bridge, inbox = parts
    telegram.files["voice"] = (b"ogg", "voice/file_1.oga")
    the_bot.handle(file_reply(OWNER, voice_message(OWNER)))
    today = date.fromtimestamp(NOW).isoformat()
    saved = list((inbox / today).glob("file-*.oga"))
    assert len(saved) == 1 and saved[0].read_bytes() == b"ogg"
    assert telegram.texts_to(OWNER) == [f"Сохранено: inbox/{today}/{saved[0].name}"]
    assert the_bot.stt.heard == [] and bridge.calls == []


def test_file_reply_saves_replied_document(parts):
    the_bot, telegram, _, _, inbox = parts
    telegram.files["doc"] = (b"%PDF-1", "documents/file_1.pdf")
    the_bot.handle(file_reply(PARTNER, document_message(PARTNER, "счёт.pdf", "application/pdf")))
    today = date.fromtimestamp(NOW).isoformat()
    assert (inbox / today / "счёт.pdf").read_bytes() == b"%PDF-1"


def test_file_reply_refused_for_guest(parts):
    the_bot, telegram, _, _, inbox = parts
    telegram.files["voice"] = (b"ogg", "voice/file_1.oga")
    the_bot.handle(file_reply(GUEST, voice_message(GUEST)))
    assert telegram.texts_to(GUEST) == [bot.TEXT_REFUSED]
    assert telegram.downloads == [] and list(inbox.iterdir()) == []


def test_file_reply_to_bot_message(parts):
    the_bot, telegram, _, _, inbox = parts
    from_bot = document_message(999, "x.pdf", "application/pdf")
    the_bot.handle(file_reply(OWNER, from_bot))
    assert telegram.texts_to(OWNER) == [bot.TEXT_FILE_HINT]
    assert telegram.downloads == [] and list(inbox.iterdir()) == []


def test_file_reply_without_file(parts):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(file_reply(OWNER, message(OWNER, "просто текст")))
    assert telegram.texts_to(OWNER) == [bot.TEXT_FILE_HINT]


def test_bare_file_hint_mentions_reply(parts):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(message(OWNER, "/file"))
    assert telegram.texts_to(OWNER) == ["Пришлите файл с подписью /file или ответьте /file на сообщение с файлом"]


def test_stranger_voice_goes_to_join(parts):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(voice_message(STRANGER))
    assert telegram.texts_to(STRANGER) == ["Доступ нужно одобрить, я спросил владельца"]
    assert "«»" in telegram.texts_to(OWNER)[0]
    assert the_bot.stt.heard == [] and telegram.downloads == []


def test_help_mentions_voice(parts):
    the_bot, telegram, _, _, _ = parts
    for user_id in (OWNER, GUEST):
        the_bot.handle(message(user_id, "/start"))
        assert "Можно прислать голосовое." in telegram.texts_to(user_id)[0]
    assert "ответ на сообщение с файлом" in telegram.texts_to(OWNER)[0]


@pytest.mark.parametrize(
    "text,app_language,expected",
    [
        ("сколько градусов в гостиной", "en", "ru"),
        ("what is the weather", "ru", "en"),
        ("включи TV", "en", "ru"),
        ("123?", "en-GB", "en"),
        ("123?", "ru", "ru"),
    ],
)
def test_language_follows_the_text(parts, text, app_language, expected):
    the_bot, _, ha, bridge, _ = parts
    the_bot.handle(message(OWNER, text, language=app_language))
    assert ha.asked == [(text, expected)]
    assert bridge.calls[0][0]["language"] == expected



def test_guest_rights_text():
    assert bot.TEXT_GUEST_RIGHTS == "Гость сможет: свет, жалюзи, ТВ, PS5, музыку, YouTube, температуру, погоду, таймеры до суток"


MB = 1024 * 1024


def album_document(user_id, update_id, file_id, caption=None, group="g1"):
    extra = {
        "document": {"file_id": file_id, "file_name": f"{file_id}.pdf", "mime_type": "application/pdf"},
        "media_group_id": group,
    }
    if caption is not None:
        extra["caption"] = caption
    return message(user_id, **extra) | {"update_id": update_id}


def test_print_document_monochrome(parts):
    the_bot, telegram, _, bridge, _ = parts
    telegram.files["doc"] = (b"%PDF-1", "documents/file_1.pdf")
    the_bot.handle(document_message(OWNER, "счёт.pdf", "application/pdf", caption="/print"))
    assert the_bot.printer.jobs == [(b"%PDF-1", "счёт.pdf", False)]
    assert telegram.texts_to(OWNER) == ["На печать: счёт.pdf, ч/б"]
    assert telegram.downloads == [("doc", 20 * MB)]
    assert bridge.calls == []


@pytest.mark.parametrize("command", ["/print_color", "/print-color", "/print_color@frog_bot"])
def test_print_color_photo(parts, command):
    the_bot, telegram, _, _, _ = parts
    telegram.files["big"] = (b"jpeg", "photos/file_2.jpg")
    the_bot.handle(photo_message(PARTNER, caption=command))
    assert the_bot.printer.jobs == [(b"jpeg", "photo.jpg", True)]
    assert telegram.texts_to(PARTNER) == ["На печать: photo.jpg, цвет"]


def test_print_refused_for_guest(parts):
    the_bot, telegram, _, bridge, _ = parts
    telegram.files["doc"] = (b"x", "documents/a.pdf")
    the_bot.handle(document_message(GUEST, "a.pdf", "application/pdf", caption="/print"))
    assert telegram.texts_to(GUEST) == ["Эта команда недоступна"]
    assert telegram.downloads == [] and bridge.calls == []
    assert the_bot.printer.jobs == []


def test_print_without_file_hints(parts):
    the_bot, telegram, ha, bridge, _ = parts
    the_bot.handle(message(OWNER, "/print"))
    assert telegram.texts_to(OWNER) == [bot.TEXT_PRINT_HINT]
    assert ha.asked == [] and bridge.calls == []


def test_print_reply_prints_replied_file(parts):
    the_bot, telegram, _, _, _ = parts
    telegram.files["doc"] = (b"%PDF", "documents/a.pdf")
    replied = document_message(OWNER, "a.pdf", "application/pdf")["message"]
    the_bot.handle(message(OWNER, "/print_color", reply_to_message=replied))
    assert the_bot.printer.jobs == [(b"%PDF", "a.pdf", True)]


def test_print_reply_to_other_users_file_hints(parts):
    the_bot, telegram, _, _, _ = parts
    replied = document_message(PARTNER, "a.pdf", "application/pdf")["message"]
    the_bot.handle(message(OWNER, "/print", reply_to_message=replied))
    assert telegram.texts_to(OWNER) == [bot.TEXT_PRINT_HINT]
    assert telegram.downloads == []


@pytest.mark.parametrize("name, mime", [("a.PDF", "application/octet-stream"), ("scan.png", None)])
def test_print_type_by_extension(parts, name, mime):
    the_bot, telegram, _, _, _ = parts
    telegram.files["doc"] = (b"data", "documents/x")
    the_bot.handle(document_message(OWNER, name, mime, caption="/print"))
    assert the_bot.printer.jobs == [(b"data", name, False)]


@pytest.mark.parametrize(
    "update",
    [
        document_message(
            OWNER, "a.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", caption="/print"
        ),
        message(OWNER, voice={"file_id": "v", "duration": 3, "mime_type": "audio/ogg"}, caption="/print"),
    ],
)
def test_print_wrong_type(parts, update):
    the_bot, telegram, _, bridge, _ = parts
    the_bot.handle(update)
    assert telegram.texts_to(OWNER) == [bot.TEXT_PRINT_TYPES]
    assert telegram.downloads == [] and bridge.calls == []


def test_print_printer_offline(parts):
    the_bot, telegram, ha, _, _ = parts
    ha.states["sensor.office_printer"] = "unavailable"
    telegram.files["doc"] = (b"%PDF", "documents/a.pdf")
    the_bot.handle(document_message(OWNER, "a.pdf", "application/pdf", caption="/print"))
    assert telegram.texts_to(OWNER) == [bot.TEXT_PRINTER_OFFLINE]
    assert telegram.downloads == [] and the_bot.printer.jobs == []


def test_print_ha_down_still_prints(parts):
    the_bot, telegram, ha, _, _ = parts
    telegram.files["doc"] = (b"%PDF", "documents/a.pdf")
    the_bot.handle(document_message(OWNER, "a.pdf", "application/pdf", caption="/print"))
    assert ha.state_asked == ["sensor.office_printer"]
    assert len(the_bot.printer.jobs) == 1


def test_print_failure_replies(parts):
    the_bot, telegram, _, _, _ = parts
    the_bot.printer.error = bot.PrintError("x")
    telegram.files["doc"] = (b"%PDF", "documents/a.pdf")
    the_bot.handle(document_message(OWNER, "a.pdf", "application/pdf", caption="/print"))
    assert telegram.texts_to(OWNER) == [bot.TEXT_PRINT_FAILED]


def test_print_too_big(parts):
    the_bot, telegram, _, _, _ = parts
    the_bot.handle(document_message(OWNER, "a.pdf", "application/pdf", caption="/print", size=21 * MB))
    assert telegram.texts_to(OWNER) == ["Файл больше 20 МБ"]
    assert the_bot.printer.jobs == []


def test_print_without_printer(tmp_path, access):
    telegram = FakeTg()
    the_bot = bot.Bot(telegram, access, FakeHa(), FakeBridge(), tmp_path)
    the_bot.handle(document_message(OWNER, "a.pdf", "application/pdf", caption="/print"))
    assert telegram.texts_to(OWNER) == [bot.TEXT_PRINT_OFF]
    assert telegram.downloads == []


def test_print_album_caption_on_last(parts):
    the_bot, telegram, _, bridge, _ = parts
    for file_id in ("d1", "d2", "d3"):
        telegram.files[file_id] = (file_id.encode(), f"documents/{file_id}.pdf")
    telegram.updates = [
        [album_document(OWNER, 20, "d1"), album_document(OWNER, 21, "d2")],
        [album_document(OWNER, 22, "d3", caption="/print")],
        [],
        Stop(),
    ]
    with pytest.raises(Stop):
        the_bot.poll_forever(sleep=lambda seconds: None)
    assert [job[1] for job in the_bot.printer.jobs] == ["d1.pdf", "d2.pdf", "d3.pdf"]
    assert bridge.calls == []
    assert telegram.offsets == [0, 22, 23, 23]


def test_print_album_caption_on_first(parts):
    the_bot, telegram, _, _, _ = parts
    for file_id in ("d1", "d2", "d3"):
        telegram.files[file_id] = (file_id.encode(), f"documents/{file_id}.pdf")
    telegram.updates = [
        [
            album_document(OWNER, 20, "d1", caption="/print_color"),
            album_document(OWNER, 21, "d2"),
            album_document(OWNER, 22, "d3"),
        ],
        [],
        Stop(),
    ]
    with pytest.raises(Stop):
        the_bot.poll_forever(sleep=lambda seconds: None)
    assert [job[2] for job in the_bot.printer.jobs] == [True, True, True]


def test_print_album_memory_expires(tmp_path, access):
    now = [NOW]
    telegram, ha, bridge = FakeTg(), FakeHa(), FakeBridge()
    the_bot = bot.Bot(telegram, access, ha, bridge, tmp_path, clock=lambda: now[0], printer=FakePrinter())
    telegram.files["d2"] = (b"%PDF", "documents/d2.pdf")
    the_bot._remember_groups([album_document(OWNER, 20, "d1", caption="/print")])
    now[0] = NOW + 61
    the_bot.handle(album_document(OWNER, 21, "d2"))
    assert the_bot.printer.jobs == []
    assert len(bridge.calls) == 1


@pytest.mark.parametrize(
    "name, media_type, expected",
    [
        ("../x\n.pdf", "application/pdf", "x.pdf"),
        (None, "image/jpeg", "photo.jpg"),
        ("", "image/png", "file.png"),
        (None, "application/pdf", "file.pdf"),
    ],
)
def test_print_title_is_safe(name, media_type, expected):
    assert bot.print_title(name, media_type) == expected


def test_print_title_is_capped():
    title = bot.print_title("a" * 300 + ".pdf", "application/pdf")
    assert len(title) <= bot.MAX_NAME and title.endswith(".pdf")


def test_start_help_lists_print(parts):
    the_bot, telegram, _, _, _ = parts
    for user_id in (OWNER, PARTNER, GUEST):
        the_bot.handle(message(user_id, "/start"))
    owner, partner, guest = (telegram.texts_to(user_id)[0] for user_id in (OWNER, PARTNER, GUEST))
    assert "/print_color" in owner and "/print_color" in partner
    assert "/print" not in guest


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_ha_state_reads_entity():
    requests = []

    def opener(request, timeout):
        requests.append((request, timeout))
        return FakeResponse(json.dumps({"entity_id": "sensor.office_printer", "state": "idle"}).encode())

    ha = bot.HomeAssistant("http://ha:8123/", "secret", opener=opener)
    assert ha.state("sensor.office_printer") == "idle"
    request, timeout = requests[0]
    assert request.full_url == "http://ha:8123/api/states/sensor.office_printer"
    assert request.get_method() == "GET"
    assert request.get_header("Authorization") == "Bearer secret"
    assert timeout == 10


def test_ha_state_error_is_none():
    def opener(request, timeout):
        raise OSError("down")

    assert bot.HomeAssistant("http://ha:8123", "secret", opener=opener).state("sensor.office_printer") is None


def test_print_album_split_over_three_polls(parts):
    the_bot, telegram, _, bridge, _ = parts
    for file_id in ("d1", "d2", "d3"):
        telegram.files[file_id] = (file_id.encode(), f"documents/{file_id}.pdf")
    telegram.updates = [
        [album_document(OWNER, 20, "d1")],
        [album_document(OWNER, 21, "d2")],
        [album_document(OWNER, 22, "d3", caption="/print")],
        [],
        Stop(),
    ]
    with pytest.raises(Stop):
        the_bot.poll_forever(sleep=lambda seconds: None)
    assert [job[1] for job in the_bot.printer.jobs] == ["d1.pdf", "d2.pdf", "d3.pdf"]
    assert bridge.calls == []


def test_print_caption_on_video_answers(parts):
    the_bot, telegram, _, bridge, _ = parts
    the_bot.handle(message(OWNER, video={"file_id": "vid", "mime_type": "video/mp4"}, caption="/print"))
    assert telegram.texts_to(OWNER) == [bot.TEXT_PRINT_TYPES]
    assert bridge.calls == []
