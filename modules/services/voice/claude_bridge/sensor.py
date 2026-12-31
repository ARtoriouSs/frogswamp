"""sensor.voice_jobs: the number of active voice jobs, with the list for the dashboard.
sensor.assistant_tokens* and sensor.assistant_cost*: the assistant's token use from the bridge's GET /usage,
in total, per source and per person, read every minute"""

from datetime import timedelta
import logging

import aiohttp

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, SIGNAL_JOBS, endpoint
from .jobs import alarms, timeline
from .usage_view import SERIES, USAGE_PATH, value

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async def read_usage() -> dict:
        socket_path, base_url = endpoint(entry.data[CONF_URL])
        connector = aiohttp.UnixConnector(path=socket_path) if socket_path else None
        try:
            async with aiohttp.ClientSession(connector=connector) as session:
                async with session.get(base_url + USAGE_PATH, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    body = await resp.json()
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise UpdateFailed(f"the bridge didn't answer: {err}") from err
        return body if isinstance(body, dict) else {}

    coordinator = DataUpdateCoordinator(
        hass, _LOGGER, config_entry=entry, name="assistant usage", update_method=read_usage,
        update_interval=timedelta(minutes=1),
    )
    # not first_refresh: a bridge down at start must not take the conversation agent with it
    await coordinator.async_refresh()
    usage = [UsageSensor(coordinator, entry, series, field) for series in SERIES for field in ("tokens", "cost_usd")]
    async_add_entities([VoiceJobsSensor(entry, hass.data[DOMAIN]["scheduler"]), *usage])


class UsageSensor(CoordinatorEntity, SensorEntity):
    """One running total; HA's statistics turn it into tokens or dollars per hour, day and month"""

    def __init__(self, coordinator, entry: ConfigEntry, series: dict, field: str) -> None:
        super().__init__(coordinator)
        self.series, self.field = series, field
        kind = "tokens" if field == "tokens" else "cost"
        self._attr_name = " ".join(part for part in ("Assistant", kind, series["label"]) if part)
        self._attr_unique_id = f"{entry.entry_id}_usage_{series['group']}_{series['key'] or 'all'}_{field}"
        # the dashboard and Grafana use these ids, so not from the name
        self.entity_id = f"sensor.assistant_{kind}" + (f"_{series['slug']}" if series["slug"] else "")
        if field == "tokens":
            self._attr_icon = "mdi:counter"
            self._attr_native_unit_of_measurement = "tokens"
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        else:
            # what it would cost at API prices, the subscription doesn't charge it
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_native_unit_of_measurement = "USD"
            self._attr_state_class = SensorStateClass.TOTAL
            self._attr_suggested_display_precision = 2

    @property
    def native_value(self):
        return value(self.coordinator.data or {}, self.series["group"], self.series["key"], self.field)

    @property
    def extra_state_attributes(self) -> dict | None:
        if self.field != "tokens":
            return None
        totals = self.coordinator.data or {}
        return {key: value(totals, self.series["group"], self.series["key"], key)
                for key in ("requests", "input", "cache_write", "cache_read", "output", "turns")}


class VoiceJobsSensor(SensorEntity):
    _attr_name = "Voice jobs"
    _attr_icon = "mdi:clipboard-clock-outline"
    _attr_should_poll = False
    # the lists change often and are kept in .storage anyway
    _unrecorded_attributes = frozenset({"jobs", "recent", "leases", "timeline", "alarms"})

    def __init__(self, entry: ConfigEntry, scheduler) -> None:
        self.scheduler = scheduler
        self._attr_unique_id = f"{entry.entry_id}_voice_jobs"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_JOBS, self.async_write_ha_state))

    @property
    def native_value(self) -> int:
        return len(self.scheduler.listing()["jobs"])

    @property
    def extra_state_attributes(self) -> dict:
        jobs = self.scheduler.jobs
        return {**self.scheduler.listing(), "timeline": timeline(jobs), "alarms": alarms(jobs)}
