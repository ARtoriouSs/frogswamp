"""claude_bridge/listening_ha.py against the real Home Assistant, run by `just ha-check` in the pinned image"""

import asyncio
import logging
import sys
import types

sys.path.insert(0, "/check")

from homeassistant.components import conversation
from homeassistant.components.assist_pipeline import PipelineEvent, PipelineEventType, default_pipeline
from homeassistant.components.assist_satellite import AssistSatelliteEntity

# the package's __init__ needs a running HA
package = types.ModuleType("claude_bridge")
package.__path__ = ["/check/claude_bridge"]
sys.modules["claude_bridge"] = package

calls, windows, events, pauses = [], [], [], []


async def fake_accept(self, audio_stream, *args, **kwargs):
    async def pipeline():
        segmenter = default_pipeline.VoiceCommandSegmenter(silence_seconds=0.7)
        pauses.append(segmenter.silence_seconds)
        waited = 0
        async for _ in audio_stream:
            pass
        while segmenter.process(0.01, 0.0):
            waited += 1
        windows.append(round(waited / 100))
        self._internal_on_pipeline_event(PipelineEvent(
            PipelineEventType.ERROR, {"code": "stt-no-text-recognized", "message": ""}))

    # HA runs the pipeline in its own task
    await asyncio.create_task(pipeline())


async def fake_intents(hass, user_input, chat_log, *, intent_filter=None):
    calls.append(intent_filter)


for name in ("async_accept_pipeline_from_satellite", "_internal_on_pipeline_event"):
    assert callable(getattr(AssistSatelliteEntity, name)), name
assert callable(conversation.async_handle_intents)
AssistSatelliteEntity.async_accept_pipeline_from_satellite = fake_accept
AssistSatelliteEntity._internal_on_pipeline_event = lambda self, event: events.append(event)
assert callable(AssistSatelliteEntity.tts_response_finished)
AssistSatelliteEntity.tts_response_finished = lambda self: None
conversation.async_handle_intents = fake_intents

from claude_bridge import listening_ha

logging.basicConfig(level=logging.INFO, format="%(message)s")
listening_ha.install()
listening_ha.install()


class Satellite(AssistSatelliteEntity):
    def on_pipeline_event(self, event):
        pass

    def async_get_configuration(self):
        pass

    async def async_set_configuration(self, config):
        pass


satellite = Satellite()


async def sound():
    yield b"\0\0" * 160


def reply(question):
    satellite._internal_on_pipeline_event(PipelineEvent(
        PipelineEventType.INTENT_END, {"intent_output": {"continue_conversation": question, "response": {}}}))
    return events[-1].data["intent_output"]["continue_conversation"]


async def main():
    await satellite.async_accept_pipeline_from_satellite(audio_stream=sound(), wake_word_phrase="Hey Jarvis")
    assert events[-1].data["code"] == "stt-no-text-recognized"
    assert reply(False) is True
    await satellite.async_accept_pipeline_from_satellite(audio_stream=sound(), wake_word_phrase=None)
    assert events[-1].data["code"] == listening_ha.QUIET_CODE
    assert reply(True) is True
    await satellite.async_accept_pipeline_from_satellite(audio_stream=sound(), wake_word_phrase=None)
    # the Satellite1 repeats the old wake word in a follow-up
    reply(False)
    satellite.tts_response_finished()
    await satellite.async_accept_pipeline_from_satellite(audio_stream=sound(), wake_word_phrase="Hey Jarvis")
    assert windows == [15, 5, 10, 5], windows
    assert pauses == [0.7, 2.0, 2.0, 2.0], pauses

    # recording mode waits longer and keeps the pauses, off it changes nothing
    for state in ("on", "off"):
        satellite.hass = types.SimpleNamespace(states=types.SimpleNamespace(is_state=lambda _id, wanted, s=state: s == wanted))
        await satellite.async_accept_pipeline_from_satellite(audio_stream=sound(), wake_word_phrase="Okay Nabu")
    assert windows[4:] == [15, 15] and pauses[4:] == [2.0, 0.7], (windows, pauses)

    await conversation.async_handle_intents(None, None, None)
    await conversation.async_handle_intents(None, None, None, intent_filter=lambda result: True)

    def match(command):
        entities = {"conversation_command": types.SimpleNamespace(value=command)} if command else {}
        return types.SimpleNamespace(entities=entities)

    assert calls[0](match("напомни помыть посуду")) and not calls[0](match("выключи свет")) and not calls[0](match(None))
    assert calls[1](match(None))


asyncio.run(main())
print("listening: windows, quiet follow-ups and reminders work with this Home Assistant")
