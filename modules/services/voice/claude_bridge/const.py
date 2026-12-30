DOMAIN = "claude_bridge"
# the bridge listens on a Unix socket that only root (HA's container) and its own user can open
DEFAULT_URL = "unix:/run/voice-bridge/bridge.sock"
# entries made before the socket; migrated to DEFAULT_URL
OLD_DEFAULT_URL = "http://127.0.0.1:8099"
# a bit longer than the bridge's own timeout, so the bridge answers first
TIMEOUT = 45
SESSION_TTL = 300
# the bridge says itself what went wrong with Claude, these are for when the bridge doesn't answer
BRIDGE_LOST_SPEECH = {
    "ru": "Голосовой помощник на сервере не отвечает",
    "en": "The voice assistant on the server does not answer",
}
BRIDGE_SLOW_SPEECH = {
    "ru": "Голосовой помощник на сервере не успел ответить",
    "en": "The voice assistant on the server ran out of time",
}
# same sentence as the bridge speaks
BROKEN_OFF_SPEECH = {
    "ru": "Ответ оборвался, что-то сломалось.",
    "en": "The answer broke off, something went wrong.",
}


def endpoint(url):
    """(Unix socket path or None, base URL for requests)"""
    if url.startswith("unix:"):
        return url[len("unix:"):], "http://localhost"
    return None, url.rstrip("/")


def _in_language(sentences, language):
    base = (language or "").split("-")[0].lower()
    return sentences.get(base, sentences["en"])


def bridge_error_speech(err, language):
    return _in_language(BRIDGE_SLOW_SPEECH if isinstance(err, TimeoutError) else BRIDGE_LOST_SPEECH, language)


def broken_off_speech(language):
    return _in_language(BROKEN_OFF_SPEECH, language)

# voice jobs (jobs.py, scheduler.py)
# the notification ids of script.send_notification, by who asked for the job
NOTIFY_IDS = {"owner": "voice_job", "partner": "voice_job_partner"}
STORE_KEY = "claude_bridge.jobs"
STORE_VERSION = 1
SIGNAL_JOBS = "claude_bridge_jobs"

# the weekly report (report.py): collecting and Claude writing take minutes, the bridge gives up first
REPORT_TIMEOUT = 900
REPORT_PATH = "/report"
