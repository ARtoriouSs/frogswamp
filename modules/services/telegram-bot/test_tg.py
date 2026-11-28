import io
import json
import urllib.error

import pytest

import tg

TOKEN = "123456:SECRET-token"


class FakeResponse:
    def __init__(self, body):
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, size=-1):
        return self.body if size < 0 else self.body[:size]


class FakeOpener:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return FakeResponse(response)


def ok(result):
    return {"ok": True, "result": result}


def sent_json(request):
    return json.loads(request.data)


def test_call_posts_json_and_returns_result():
    opener = FakeOpener(ok({"id": 1}))
    client = tg.Telegram(TOKEN, opener=opener, base="http://fake")
    assert client.call("getMe", foo="bar") == {"id": 1}
    request = opener.requests[0]
    assert request.full_url == f"http://fake/bot{TOKEN}/getMe"
    assert request.get_method() == "POST"
    assert request.get_header("Content-type") == "application/json"
    assert sent_json(request) == {"foo": "bar"}


def test_error_has_no_token():
    body = {"ok": False, "error_code": 400, "description": "Bad Request: chat not found"}
    client = tg.Telegram(TOKEN, opener=FakeOpener(body), base="http://fake")
    with pytest.raises(tg.TelegramError) as caught:
        client.call("sendMessage")
    assert TOKEN not in str(caught.value)
    assert TOKEN not in repr(caught.value)
    assert caught.value.method == "sendMessage"
    assert caught.value.code == 400
    assert "chat not found" in str(caught.value)


def test_http_error_has_no_token_or_url():
    http_error = urllib.error.HTTPError(
        f"http://fake/bot{TOKEN}/getMe", 401, "Unauthorized", {}, io.BytesIO(b"not json")
    )
    client = tg.Telegram(TOKEN, opener=FakeOpener(http_error), base="http://fake")
    with pytest.raises(tg.TelegramError) as caught:
        client.call("getMe")
    assert caught.value.code == 401
    assert TOKEN not in str(caught.value) + repr(caught.value)
    assert "http://" not in str(caught.value)


def test_network_error_has_no_token():
    network_error = urllib.error.URLError(f"failed http://fake/bot{TOKEN}/getMe")
    client = tg.Telegram(TOKEN, opener=FakeOpener(network_error), base="http://fake")
    with pytest.raises(tg.TelegramError) as caught:
        client.call("getMe")
    assert TOKEN not in str(caught.value) + repr(caught.value)


def test_get_updates_params():
    opener = FakeOpener(ok([{"update_id": 5}]))
    client = tg.Telegram(TOKEN, opener=opener, base="http://fake")
    assert client.get_updates(5, timeout=30) == [{"update_id": 5}]
    assert sent_json(opener.requests[0]) == {
        "offset": 5,
        "timeout": 30,
        "allowed_updates": ["message", "callback_query", "my_chat_member", "channel_post"],
    }


def test_leave_chat():
    opener = FakeOpener(ok(True))
    client = tg.Telegram(TOKEN, opener=opener, base="http://fake")
    client.leave(-100)
    assert opener.requests[0].full_url.endswith("/leaveChat")
    assert sent_json(opener.requests[0]) == {"chat_id": -100}


def test_send_splits_long_text():
    opener = FakeOpener(ok({"message_id": 1}), ok({"message_id": 2}), ok({"message_id": 3}))
    client = tg.Telegram(TOKEN, opener=opener, base="http://fake")
    result = client.send(7, "x" * 9000)
    assert len(opener.requests) == 3
    sizes = [len(sent_json(request)["text"]) for request in opener.requests]
    assert sizes == [4096, 4096, 808]
    assert result == {"message_id": 3}


def test_send_buttons_shape():
    opener = FakeOpener(ok({"message_id": 1}))
    client = tg.Telegram(TOKEN, opener=opener, base="http://fake")
    client.send(7, "hi", buttons=[[("Yes", "y"), ("No", "n")], [("Later", "l")]])
    payload = sent_json(opener.requests[0])
    assert payload["chat_id"] == 7
    assert payload["reply_markup"] == {
        "inline_keyboard": [
            [{"text": "Yes", "callback_data": "y"}, {"text": "No", "callback_data": "n"}],
            [{"text": "Later", "callback_data": "l"}],
        ]
    }


def test_send_buttons_only_on_last_chunk():
    opener = FakeOpener(ok({}), ok({}))
    client = tg.Telegram(TOKEN, opener=opener, base="http://fake")
    client.send(7, "x" * 5000, buttons=[[("A", "a")]])
    assert "reply_markup" not in sent_json(opener.requests[0])
    assert "reply_markup" in sent_json(opener.requests[1])


def test_typing_answer_callback_edit_buttons():
    opener = FakeOpener(ok(True), ok(True), ok(True))
    client = tg.Telegram(TOKEN, opener=opener, base="http://fake")
    client.typing(7)
    client.answer_callback("cb1", "done")
    client.edit_buttons(7, 99, [[("A", "a")]])
    typing, answer, edit = [sent_json(request) for request in opener.requests]
    assert typing == {"chat_id": 7, "action": "typing"}
    assert answer == {"callback_query_id": "cb1", "text": "done"}
    assert edit["message_id"] == 99
    assert edit["reply_markup"]["inline_keyboard"][0][0] == {"text": "A", "callback_data": "a"}
    assert opener.requests[2].full_url.endswith("/editMessageReplyMarkup")


def test_download_returns_data_and_path():
    opener = FakeOpener(ok({"file_path": "photos/a.jpg", "file_size": 3}), b"abc")
    client = tg.Telegram(TOKEN, opener=opener, base="http://fake")
    assert client.download("fid", 10) == (b"abc", "photos/a.jpg")
    assert opener.requests[1].full_url == f"http://fake/file/bot{TOKEN}/photos/a.jpg"


def test_download_too_big_by_file_size():
    opener = FakeOpener(ok({"file_path": "a.pdf", "file_size": 11}))
    client = tg.Telegram(TOKEN, opener=opener, base="http://fake")
    with pytest.raises(tg.TooBig):
        client.download("fid", 10)
    assert len(opener.requests) == 1


def test_download_too_big_by_read_size():
    opener = FakeOpener(ok({"file_path": "a.pdf"}), b"x" * 50)
    client = tg.Telegram(TOKEN, opener=opener, base="http://fake")
    with pytest.raises(tg.TooBig):
        client.download("fid", 10)
