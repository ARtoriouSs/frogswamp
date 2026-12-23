"""claude_bridge.history: what an entity did in the last hours, from HA's recorder. Only entities exposed to
Assist and the Monitor tab's online sensors, so the assistant can't read past what it may see.
The function is entity_history: history is the package's conversation module history.py"""

from datetime import timedelta

from homeassistant.components.homeassistant.exposed_entities import async_should_expose
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.history import get_significant_states
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from . import lookup
from .report_digest import history_rows


def _candidates(hass: HomeAssistant) -> list[dict]:
    registry = er.async_get(hass)
    found = []
    for state in hass.states.async_all():
        entity_id = state.entity_id
        monitor = entity_id.startswith("binary_sensor.") and "uptime" in state.attributes
        if not (monitor or async_should_expose(hass, "conversation", entity_id)):
            continue
        entry = registry.async_get(entity_id)
        aliases = [alias for alias in (entry.aliases if entry else []) if isinstance(alias, str)]
        found.append({"entity_id": entity_id, "name": state.name, "aliases": aliases, "monitor": monitor})
    return found


def _read(hass, start, end, entity_id):
    states = get_significant_states(
        hass, start, end, [entity_id], significant_changes_only=False, minimal_response=True, no_attributes=True
    )
    return history_rows(states.get(entity_id, []))


async def entity_history(hass: HomeAssistant, entity: str, hours: float) -> dict:
    """Never raises: an error comes back as {"error"}, so the script passes it to Claude"""
    found = lookup.resolve(entity, _candidates(hass))
    if "entity_id" not in found:
        return found
    entity_id = found["entity_id"]
    hours = min(max(float(hours or 24), 1), lookup.MAX_HOURS)
    end = dt_util.now()
    start = end - timedelta(hours=hours)
    try:
        rows = await get_instance(hass).async_add_executor_job(_read, hass, start, end, entity_id)
    except Exception as err:  # noqa: BLE001 - the recorder can fail in many ways, Claude only needs to know it did
        return {"error": f"the recorder failed: {err}"}
    state = hass.states.get(entity_id)
    return {
        "entity_id": entity_id,
        "name": state.name if state else entity_id,
        "from": start.strftime("%Y-%m-%d %H:%M"),
        "to": end.strftime("%Y-%m-%d %H:%M"),
        "now": state.state if state else None,
        **lookup.summarize(rows, start, end),
    }
