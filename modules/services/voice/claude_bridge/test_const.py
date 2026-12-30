from const import DEFAULT_URL, bridge_error_speech, endpoint


def test_unix_url():
    assert endpoint(DEFAULT_URL) == ("/run/voice-bridge/bridge.sock", "http://localhost")


def test_http_url():
    assert endpoint("http://127.0.0.1:8099/") == (None, "http://127.0.0.1:8099")


def test_a_lost_bridge_is_not_called_claude():
    slow, lost = (bridge_error_speech(err, "ru-RU") for err in (TimeoutError(), OSError()))
    assert slow != lost and "Claude" not in slow + lost
    assert bridge_error_speech(OSError(), "pl") == "The voice assistant on the server does not answer"
