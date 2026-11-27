"""Speech to text: ffmpeg decodes the voice, the local Wyoming Whisper server reads it"""

import json
import socket
import subprocess
from urllib.parse import urlsplit

RATE, WIDTH, CHANNELS = 16000, 2, 1
CHUNK = 64 * 1024
MAX_SECONDS = 121
AUDIO = {"rate": RATE, "width": WIDTH, "channels": CHANNELS}


class SttError(Exception):
    pass


def decode(data, ffmpeg="ffmpeg", timeout=30, max_seconds=MAX_SECONDS):
    # the bytes come from guests: read only the pipe, never a file or URL a playlist names
    command = [ffmpeg, "-nostdin", "-loglevel", "error", "-protocol_whitelist", "pipe", "-i", "pipe:0"]
    # the duration in the message is the client's word, so cut the audio here too
    command += ["-t", str(max_seconds), "-f", "s16le", "-ac", str(CHANNELS), "-ar", str(RATE), "pipe:1"]
    try:
        result = subprocess.run(command, input=data, capture_output=True, timeout=timeout)
    except (subprocess.TimeoutExpired, OSError) as error:
        raise SttError(f"ffmpeg: {type(error).__name__}") from error
    if result.returncode != 0 or not result.stdout:
        raise SttError(f"ffmpeg exited with {result.returncode}")
    return result.stdout


def _event(kind, data, payload=b""):
    header = {"type": kind, "data": data}
    if payload:
        header["payload_length"] = len(payload)
    return json.dumps(header).encode() + b"\n" + payload


def _read_event(reader):
    line = reader.readline()
    if not line:
        raise SttError("Whisper closed the connection")
    header = json.loads(line)
    data = header.get("data") or {}
    if header.get("data_length"):
        data.update(json.loads(_read_exact(reader, header["data_length"])))
    if header.get("payload_length"):
        _read_exact(reader, header["payload_length"])
    return header.get("type"), data


def _read_exact(reader, size):
    chunk = reader.read(size)
    if len(chunk) != size:
        raise SttError("Whisper closed the connection")
    return chunk


def transcribe(pcm, uri, language="ru", timeout=60):
    address = urlsplit(uri)
    try:
        with socket.create_connection((address.hostname, address.port), timeout=timeout) as connection:
            connection.sendall(_event("transcribe", {"language": language}) + _event("audio-start", AUDIO))
            for start in range(0, len(pcm), CHUNK):
                connection.sendall(_event("audio-chunk", AUDIO, pcm[start : start + CHUNK]))
            connection.sendall(_event("audio-stop", {}))
            with connection.makefile("rb") as reader:
                while True:
                    kind, data = _read_event(reader)
                    if kind == "transcript":
                        return str(data.get("text") or "").strip()
    except (OSError, ValueError) as error:
        raise SttError(f"Whisper: {type(error).__name__}") from error


class Stt:
    def __init__(self, uri, ffmpeg="ffmpeg"):
        self.uri = uri
        self.ffmpeg = ffmpeg

    def text(self, data):
        return transcribe(decode(data, self.ffmpeg), self.uri)
