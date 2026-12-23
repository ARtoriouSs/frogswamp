"""Small Telegram Bot API client on the standard library only

The bot token is part of every URL, so no error, repr or log line may carry
the URL. TelegramError holds only the method name and Telegram's own code and
description.
"""

import json
import urllib.error
import urllib.request

MAX_TEXT = 4096


class TelegramError(Exception):
    def __init__(self, method, code, description=""):
        super().__init__(method, code, description)
        self.method = method
        self.code = code
        self.description = description

    def __str__(self):
        return f"{self.method} failed: {self.code} {self.description}".rstrip()


class TooBig(Exception):
    pass


def _keyboard(buttons):
    return {
        "inline_keyboard": [
            [{"text": text, "callback_data": data} for text, data in row] for row in buttons
        ]
    }


class Telegram:
    def __init__(self, token, opener=urllib.request.urlopen, base="https://api.telegram.org"):
        self._token = token
        self._opener = opener
        self._base = base

    def _scrub(self, text):
        return str(text).replace(self._token, "***")

    def _fail(self, method, error):
        # HTTP errors still carry Telegram's JSON body with the real reason
        code, description = getattr(error, "code", 0), ""
        if isinstance(error, urllib.error.HTTPError):
            try:
                body = json.loads(error.read())
                code = body.get("error_code", code)
                description = self._scrub(body.get("description", ""))
            except (ValueError, AttributeError, OSError):
                pass
        else:
            description = type(error).__name__
        return TelegramError(method, code, description)

    def call(self, method, **params):
        request = urllib.request.Request(
            f"{self._base}/bot{self._token}/{method}",
            data=json.dumps(params).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self._opener(request, timeout=params.get("timeout", 0) + 30) as response:
                body = json.loads(response.read())
        except (urllib.error.URLError, OSError, ValueError) as error:
            raise self._fail(method, error) from None
        if not body.get("ok"):
            raise TelegramError(
                method, body.get("error_code", 0), self._scrub(body.get("description", ""))
            )
        return body["result"]

    def get_updates(self, offset, timeout=50):
        return self.call(
            "getUpdates",
            offset=offset,
            timeout=timeout,
            allowed_updates=["message", "callback_query", "my_chat_member", "channel_post"],
        )

    def send(self, chat_id, text, buttons=None):
        chunks = [text[start : start + MAX_TEXT] for start in range(0, len(text), MAX_TEXT)]
        result = {}
        for index, chunk in enumerate(chunks or [""]):
            params = {"chat_id": chat_id, "text": chunk}
            if buttons and index == len(chunks) - 1:
                params["reply_markup"] = _keyboard(buttons)
            result = self.call("sendMessage", **params)
        return result

    def typing(self, chat_id):
        self.call("sendChatAction", chat_id=chat_id, action="typing")

    def leave(self, chat_id):
        return self.call("leaveChat", chat_id=chat_id)

    def answer_callback(self, callback_id, text=""):
        self.call("answerCallbackQuery", callback_query_id=callback_id, text=text)

    def edit_buttons(self, chat_id, message_id, buttons):
        self.call(
            "editMessageReplyMarkup",
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=_keyboard(buttons or []),
        )

    def download(self, file_id, max_bytes):
        info = self.call("getFile", file_id=file_id)
        if info.get("file_size", 0) > max_bytes:
            raise TooBig(f"file is over {max_bytes} bytes")
        request = urllib.request.Request(f"{self._base}/file/bot{self._token}/{info['file_path']}")
        try:
            with self._opener(request, timeout=60) as response:
                data = response.read(max_bytes + 1)
        except (urllib.error.URLError, OSError) as error:
            raise self._fail("download", error) from None
        if len(data) > max_bytes:
            raise TooBig(f"file is over {max_bytes} bytes")
        return data, info["file_path"]
