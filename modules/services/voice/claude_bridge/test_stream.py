import asyncio

from stream import speech_pieces


async def lines(*items):
    for item in items:
        if isinstance(item, Exception):
            raise item
        yield item


def collect(*items):
    failures = []

    async def run():
        return [piece async for piece in speech_pieces(
            lines(*items), lambda err: type(err).__name__, "Оборвался", failures.append, (OSError, TimeoutError, ValueError, KeyError))]

    return asyncio.run(run()), len(failures)


DONE = b'{"done": true, "ok": true}\n'
FIRST = '{"delta": "Первая."}\n'.encode()


def test_pieces_until_done():
    assert collect(FIRST, '{"delta": " Вторая."}\n'.encode(), DONE) == (["Первая.", " Вторая."], 0)


def test_lost_bridge_before_any_text():
    for broken, error in (
        ([OSError()], "OSError"),
        ([TimeoutError()], "TimeoutError"),
        ([b"not json"], "JSONDecodeError"),
        ([b"{}"], "KeyError"),
        ([], "ValueError"),
    ):
        assert collect(*broken) == ([error], 1)


def test_lost_bridge_after_text():
    for broken in ([OSError()], []):
        assert collect(FIRST, *broken) == (["Первая.", " Оборвался"], 1)
