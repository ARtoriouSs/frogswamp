"""HA has no settings for how long a satellite listens after an answer, so this wraps a few places of its voice
pipeline. check_listening.py runs it against the pinned HA image (`just ha-check`); when an update moves
something, HA works as without it and logs a warning"""

import contextvars
import functools
import logging
from dataclasses import replace

from homeassistant.components import conversation
from homeassistant.components.assist_pipeline import PipelineEventType, default_pipeline
from homeassistant.components.assist_satellite import AssistSatelliteEntity

from .listening import PAUSE, RECORDING, FollowUps, Hearing, needs_claude

_LOGGER = logging.getLogger(__name__)
# HA logs only warnings by default; one line per listening is wanted
_LOGGER.setLevel(logging.INFO)

HEARING: contextvars.ContextVar[Hearing | None] = contextvars.ContextVar("claude_bridge_hearing", default=None)
# the firmware shows no error light for this code; silence after an answer is not an error
QUIET_CODE = "duplicate_wake_up_detected"


# on while voice samples are recorded (home-assistant/config/packages/voice_recording.yaml)
RECORDING_MODE = "input_boolean.voice_recording"


def install() -> None:
    if hasattr(AssistSatelliteEntity, "claude_bridge_listening"):
        return
    try:
        segmenter = _segmenter(default_pipeline.VoiceCommandSegmenter)
        accept = _accept(AssistSatelliteEntity.async_accept_pipeline_from_satellite)
        on_event = _on_event(AssistSatelliteEntity._internal_on_pipeline_event)
        finished = _finished(AssistSatelliteEntity.tts_response_finished)
        handle_intents = _handle_intents(conversation.async_handle_intents)
    except AttributeError as err:
        _LOGGER.warning("Home Assistant's voice pipeline changed, answers keep its own listening time: %s", err)
        return
    default_pipeline.VoiceCommandSegmenter = segmenter
    AssistSatelliteEntity.async_accept_pipeline_from_satellite = accept
    AssistSatelliteEntity._internal_on_pipeline_event = on_event
    AssistSatelliteEntity.tts_response_finished = finished
    conversation.async_handle_intents = handle_intents
    AssistSatelliteEntity.claude_bridge_listening = True


def _follow_ups(satellite) -> FollowUps:
    return satellite.__dict__.setdefault("_claude_bridge_follow_ups", FollowUps())


def _segmenter(base):
    class Segmenter(base):
        def __post_init__(self):
            hearing = HEARING.get()
            if hearing and hearing.window:
                self.silence_seconds = PAUSE
            super().__post_init__()

        def process(self, chunk_seconds, speech_probability):
            going = super().process(chunk_seconds, speech_probability)
            hearing = HEARING.get()
            if hearing is None or not going:
                return going
            if hearing.heard(chunk_seconds, speech_probability, self.in_command):
                return True
            self.reset()
            self.timed_out = True
            return False

    return Segmenter


def _accept(original):
    @functools.wraps(original)
    async def accept(self, audio_stream, *args, **kwargs):
        # also reads it when HA passes it by position: (audio_stream, start_stage, end_stage, wake_word_phrase)
        wake_word = kwargs.get("wake_word_phrase") or (args[2] if len(args) > 2 else None)
        window = _follow_ups(self).started(wake_word)
        hass = getattr(self, "hass", None)
        if hass is not None and hass.states.is_state(RECORDING_MODE, "on"):
            window = RECORDING
        hearing = Hearing(window)

        async def listened():
            async for chunk in audio_stream:
                hearing.sound(chunk)
                yield chunk

        token = HEARING.set(hearing)
        try:
            await original(self, listened(), *args, **kwargs)
        finally:
            HEARING.reset(token)
            _LOGGER.info("%s", hearing.note())

    return accept


def _on_event(original):
    @functools.wraps(original)
    def on_event(self, event):
        if event.type is PipelineEventType.INTENT_END and event.data:
            output = event.data["intent_output"]
            again = _follow_ups(self).replied(bool(output.get("continue_conversation")))
            event = replace(event, data={**event.data, "intent_output": {**output, "continue_conversation": again}})
        elif event.type is PipelineEventType.ERROR and event.data:
            hearing = HEARING.get()
            if hearing and hearing.window and event.data.get("code") == "stt-no-text-recognized":
                event = replace(event, data={**event.data, "code": QUIET_CODE})
        return original(self, event)

    return on_event


def _finished(original):
    @functools.wraps(original)
    def finished(self):
        _follow_ups(self).finished()
        return original(self)

    return finished


def _handle_intents(original):
    @functools.wraps(original)
    async def handle_intents(hass, user_input, chat_log, *, intent_filter=None):
        def skip(result):
            command = result.entities.get("conversation_command")
            if command is not None and needs_claude(str(command.value)):
                return True
            return intent_filter is not None and intent_filter(result)

        return await original(hass, user_input, chat_log, intent_filter=skip)

    return handle_intents
