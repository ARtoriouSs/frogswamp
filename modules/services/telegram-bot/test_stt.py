import json
import socket
import subprocess
import threading

import pytest

import stt


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class FakeWyoming:
    """Wyoming server that records events and answers one transcript after audio-stop"""

    def __init__(self, text, via_data_length=False, close=False):
        self.text = text
        self.via_data_length = via_data_length
        self.close = close
        self.events = []
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.uri = f"tcp://127.0.0.1:{self.listener.getsockname()[1]}"
        self.release = threading.Event()
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        connection, _ = self.listener.accept()
        with connection, connection.makefile("rb") as reader:
            while True:
                line = reader.readline()
                if not line:
                    return
                event = json.loads(line)
                reader.read(event.get("payload_length", 0))
                self.events.append(event)
                if event["type"] == "audio-stop":
                    break
            if self.close:
                return
            if self.text is None:
                self.release.wait(5)
                return
            if self.via_data_length:
                data = json.dumps({"text": self.text}).encode()
                connection.sendall(json.dumps({"type": "transcript", "data_length": len(data)}).encode() + b"\n" + data)
            else:
                connection.sendall(json.dumps({"type": "info", "data": {}}).encode() + b"\n")
                connection.sendall(json.dumps({"type": "transcript", "data": {"text": self.text}}).encode() + b"\n")


@pytest.fixture
def wyoming():
    servers = []

    def start(text, **options):
        servers.append(FakeWyoming(text, **options))
        return servers[-1]

    yield start
    for server in servers:
        server.release.set()
        server.listener.close()


@pytest.fixture
def ogg(tmp_path):
    # one second of sine, made by the same ffmpeg
    path = tmp_path / "a.ogg"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=1", "-c:a", "libopus", str(path)],
        check=True,
    )
    return path.read_bytes()


def test_transcribe_sends_events_in_order(wyoming):
    server = wyoming(" включи свет ")
    assert stt.transcribe(b"\0\0" * 40000, server.uri) == "включи свет"
    types = [event["type"] for event in server.events]
    assert types[0] == "transcribe" and types[1] == "audio-start" and types[-1] == "audio-stop"
    assert server.events[0]["data"]["language"] == "ru"
    assert server.events[1]["data"] == {"rate": 16000, "width": 2, "channels": 1}
    assert sum(event.get("payload_length", 0) for event in server.events) == 80000
    assert max(event.get("payload_length", 0) for event in server.events) <= 65536


def test_transcribe_reads_data_length(wyoming):
    assert stt.transcribe(b"\0\0", wyoming("привет", via_data_length=True).uri) == "привет"


def test_transcribe_connection_refused():
    with pytest.raises(stt.SttError):
        stt.transcribe(b"\0\0", f"tcp://127.0.0.1:{free_port()}")


def test_transcribe_timeout(wyoming):
    with pytest.raises(stt.SttError):
        stt.transcribe(b"\0\0", wyoming(None).uri, timeout=0.5)


def test_transcribe_closed_without_transcript(wyoming):
    with pytest.raises(stt.SttError):
        stt.transcribe(b"\0\0", wyoming(None, close=True).uri)


def test_decode_real_opus(ogg):
    # 16000 samples * 2 bytes, give or take codec padding
    assert 30000 <= len(stt.decode(ogg)) <= 34000


def test_decode_garbage_raises():
    with pytest.raises(stt.SttError):
        stt.decode(b"not audio")


def test_decode_missing_ffmpeg_raises(ogg):
    with pytest.raises(stt.SttError):
        stt.decode(ogg, ffmpeg="/nonexistent/ffmpeg")


def test_stt_text_joins_both(wyoming, ogg):
    server = wyoming("да")
    assert stt.Stt(server.uri).text(ogg) == "да"
    assert 30000 <= sum(event.get("payload_length", 0) for event in server.events) <= 34000


def sine(tmp_path, seconds, name="long.ogg"):
    path = tmp_path / name
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=duration={seconds}", "-c:a", "libopus", str(path)],
        check=True,
    )
    return path


def test_decode_stops_at_max_seconds(tmp_path):
    # the duration in the message comes from the client, so ffmpeg cuts the audio itself
    pcm = stt.decode(sine(tmp_path, 3).read_bytes(), max_seconds=1)
    assert 30000 <= len(pcm) <= 34000


def test_decode_default_cap_is_two_minutes():
    assert stt.MAX_SECONDS == 121


def test_decode_does_not_follow_playlists(tmp_path):
    # a playlist from a guest must not make ffmpeg open other files or URLs
    target = sine(tmp_path, 1, "target.ogg")
    playlist = f"#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nfile://{target}\n#EXT-X-ENDLIST\n".encode()
    with pytest.raises(stt.SttError):
        stt.decode(playlist)
