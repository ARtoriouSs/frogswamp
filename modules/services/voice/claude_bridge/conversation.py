import contextlib
import logging
from collections.abc import AsyncGenerator
from typing import Literal

import aiohttp

from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_URL, MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, SESSION_TTL, TIMEOUT, bridge_error_speech, broken_off_speech, endpoint
from .history import Forwarded, pending_turns
from .identity import channel_for, speaker_for
from .jobs import snooze_minutes, snoozed_speech
from .stream import speech_pieces

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([ClaudeBridgeEntity(entry), ClaudeGuestEntity(entry)])


class ClaudeBridgeEntity(conversation.ConversationEntity, conversation.AbstractConversationAgent):
    _attr_has_entity_name = True
    # No device, so the name gives the entity ID: conversation.claude
    _attr_name = "Claude"
    # HA starts speaking while Claude still writes, once there are more than 60 characters
    _attr_supports_streaming = True
    always_guest = False

    def __init__(self, entry: ConfigEntry) -> None:
        self.entry = entry
        self._attr_unique_id = entry.entry_id
        self.forwarded = Forwarded(SESSION_TTL)
        self.socket_session: aiohttp.ClientSession | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._register()

    async def async_will_remove_from_hass(self) -> None:
        self._unregister()
        if self.socket_session:
            await self.socket_session.close()
        await super().async_will_remove_from_hass()

    def _register(self) -> None:
        conversation.async_set_agent(self.hass, self.entry, self)

    def _unregister(self) -> None:
        conversation.async_unset_agent(self.hass, self.entry)

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        return MATCH_ALL

    async def _async_handle_message(
        self, user_input: conversation.ConversationInput, chat_log: conversation.ChatLog
    ) -> conversation.ConversationResult:
        if snoozed := await self._snooze(user_input.text):
            chat_log.async_add_assistant_content_without_tools(
                conversation.AssistantContent(agent_id=user_input.agent_id, content=snoozed)
            )
            return conversation.async_get_result_from_chat_log(user_input, chat_log)
        conv_id = chat_log.conversation_id
        entries = [(c.role, getattr(c, "content", None)) for c in chat_log.content]
        payload = {
            "text": user_input.text,
            "language": user_input.language,
            "conversation_id": conv_id,
            # turns HA handled locally, so a follow-up like "and the right one too" has context
            "earlier": pending_turns(entries, self.forwarded.get(conv_id)),
            "channel": self._channel(user_input),
            "reply": "speech",
            "stream": True,
        }
        speaker = self._speaker(user_input)
        if speaker:
            payload["speaker"] = speaker
        async for _ in chat_log.async_add_delta_content_stream(user_input.agent_id, self._deltas(payload)):
            pass
        self.forwarded.set(conv_id, len(chat_log.content))
        return conversation.async_get_result_from_chat_log(user_input, chat_log)

    async def _snooze(self, text: str) -> str | None:
        """"Ещё 10 минут" right after an alarm: done here, Claude doesn't know that it rang"""
        scheduler = self.hass.data.get(DOMAIN, {}).get("scheduler")
        if scheduler is None or not scheduler.rang_lately() or (minutes := snooze_minutes(text)) is None:
            return None
        return None if "error" in await scheduler.snooze(minutes) else snoozed_speech(minutes)

    def _speaker(self, user_input: conversation.ConversationInput) -> dict | None:
        persons = [(state.entity_id, state.attributes.get("user_id")) for state in self.hass.states.async_all("person")]
        # anything but a clear "off" keeps the guest limits
        household = self._satellite(user_input) is not None and self.hass.states.is_state("input_boolean.guests", "off")
        return speaker_for(user_input.context.user_id, persons, self.always_guest, household)

    def _satellite(self, user_input: conversation.ConversationInput) -> str | None:
        # older HA versions have no satellite_id on the input
        if satellite_id := getattr(user_input, "satellite_id", None):
            return satellite_id
        # a delayed command ("выключи телевизор через час") comes back with only the device
        if not user_input.device_id:
            return None
        entries = er.async_entries_for_device(er.async_get(self.hass), user_input.device_id)
        return next((entry.entity_id for entry in entries if entry.domain == "assist_satellite"), None)

    def _channel(self, user_input: conversation.ConversationInput) -> str:
        return channel_for(self._satellite(user_input))

    async def _deltas(self, payload: dict) -> AsyncGenerator[conversation.AssistantContentDeltaDict]:
        yield {"role": "assistant"}
        language = payload["language"]
        errors = (aiohttp.ClientError, TimeoutError, ValueError, KeyError)
        async with contextlib.aclosing(self._lines(payload)) as lines:
            async for piece in speech_pieces(
                lines,
                lambda err: bridge_error_speech(err, language),
                broken_off_speech(language),
                self._failed,
                errors,
            ):
                yield {"content": piece}

    @staticmethod
    def _failed(err: Exception) -> None:
        _LOGGER.warning("Voice bridge failed: %s", type(err).__name__)

    async def _lines(self, payload: dict) -> AsyncGenerator[bytes]:
        socket_path, base_url = endpoint(self.entry.data[CONF_URL])
        if socket_path is None:
            session = async_get_clientsession(self.hass)
        else:
            if self.socket_session is None:
                self.socket_session = aiohttp.ClientSession(connector=aiohttp.UnixConnector(path=socket_path))
            session = self.socket_session
        async with session.post(
            base_url + "/converse",
            json=payload,
            timeout=aiohttp.ClientTimeout(total=TIMEOUT),
        ) as resp:
            resp.raise_for_status()
            async for line in resp.content:
                yield line


class ClaudeGuestEntity(ClaudeBridgeEntity):
    """Everyone who asks here is a guest, the owner too. For the Assistant button on the Guest tab"""

    # conversation.claude_guest
    _attr_name = "Claude guest"
    always_guest = True

    def __init__(self, entry: ConfigEntry) -> None:
        super().__init__(entry)
        self._attr_unique_id = f"{entry.entry_id}_guest"

    # HA keeps one agent per config entry, that is conversation.claude
    def _register(self) -> None:
        pass

    def _unregister(self) -> None:
        pass
