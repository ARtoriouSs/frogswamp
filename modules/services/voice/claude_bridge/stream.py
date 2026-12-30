"""The bridge's streamed answer: JSON lines in, text pieces out. No Home Assistant imports, so it is unit-tested alone"""

import json


async def speech_pieces(lines, error_speech, broken_off, failed, errors):
    """The bridge says its own errors, here only a lost bridge is left: `error_speech(err)` is said when nothing
    was yet, `broken_off` after some text"""
    said = False
    try:
        async for line in lines:
            event = json.loads(line)
            if event.get("done"):
                return
            yield event["delta"]
            said = True
        raise ValueError("the stream ended early")
    except errors as err:
        failed(err)
        yield f" {broken_off}" if said else error_speech(err)
