"""The weekly report: reads the week from HA's recorder, builds the digest (report_digest.py) and asks the
bridge's /report to write the text"""

import logging
from datetime import datetime, timedelta

import aiohttp

from homeassistant.components.logbook.helpers import async_determine_event_types
from homeassistant.components.logbook.processor import EventProcessor
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.history import get_significant_states
from homeassistant.components.recorder.statistics import list_statistic_ids, statistics_during_period
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from . import report_digest as digest_lib
from .const import REPORT_PATH, REPORT_TIMEOUT, endpoint

_LOGGER = logging.getLogger(__name__)

WEEK = timedelta(days=7)
AVAILABILITY_DOMAINS = ("sensor", "binary_sensor", "switch", "light", "climate", "cover")
# a week of every sensor at once is too much for HA's memory, so the offline times are counted per chunk
CHUNK = 50


def _stat_rows(rows):
    return [{**row, "start": dt_util.utc_from_timestamp(row["start"])} for row in rows]


def _read_statistics(hass, end):
    known = {item["statistic_id"] for item in list_statistic_ids(hass)}
    total_ids = {sid for sid in known if digest_lib.is_total(sid)}
    mean_ids = {sid for sid in digest_lib.MEAN_ENTITIES if sid in known}
    start = end - 5 * WEEK
    totals = statistics_during_period(hass, start, end, total_ids, "day", None, {"change"}) if total_ids else {}
    means = statistics_during_period(hass, start, end, mean_ids, "day", None, {"mean", "min", "max"}) if mean_ids else {}
    buckets = digest_lib.week_buckets(end)
    return (
        {sid: digest_lib.week_totals(_stat_rows(rows), buckets) for sid, rows in totals.items()},
        {sid: digest_lib.week_means(_stat_rows(rows), buckets) for sid, rows in means.items()},
    )


def _read_history(hass, start, end, entity_ids):
    if not entity_ids:
        return {}
    states = get_significant_states(hass, start, end, entity_ids, no_attributes=True, minimal_response=True)
    return {entity_id: digest_lib.history_rows(rows) for entity_id, rows in states.items()}


def _read_unavailable(hass, start, end, groups, names):
    found, chunk = [], {}
    for i, (key, entity_ids) in enumerate(groups.items(), 1):
        # a device's entities stay in one chunk, they are compared with each other
        chunk[key] = entity_ids
        if sum(map(len, chunk.values())) >= CHUNK or i == len(groups):
            history = _read_history(hass, start, end, [entity_id for ids in chunk.values() for entity_id in ids])
            found += digest_lib.unavailable(history, end, chunk, names)
            chunk = {}
    return sorted(found, key=lambda row: row["hours"], reverse=True)


def _is_leftover(hass, registry, state):
    """Still in the registry, but nothing provides it anymore. An integration that failed to start leaves its
    entities `restored` too, those are really offline"""
    if not state.attributes.get("restored"):
        return False
    entry = registry.async_get(state.entity_id)
    config_entry = hass.config_entries.async_get_entry(entry.config_entry_id) if entry and entry.config_entry_id else None
    return config_entry is None or config_entry.state is ConfigEntryState.LOADED


async def collect(hass: HomeAssistant, end: datetime) -> dict:
    start = end - WEEK
    instance = get_instance(hass)
    states = hass.states.async_all()
    names = {s.entity_id: s.attributes.get("friendly_name", s.entity_id) for s in states}
    units = {s.entity_id: s.attributes.get("unit_of_measurement", "") for s in states}

    batteries = [
        s.entity_id for s in states
        if s.domain == "sensor" and s.attributes.get("device_class") == "battery"
    ]
    registry = er.async_get(hass)
    phones = {
        entity_id for entity_id in batteries
        if (entry := registry.async_get(entity_id)) and entry.platform == "mobile_app"
    }
    dates = [s.entity_id for s in states if digest_lib.is_maintenance(s.entity_id)]
    watched = [s.entity_id for s in states if s.domain in AVAILABILITY_DOMAINS and not _is_leftover(hass, registry, s)]
    device_ids = {
        entity_id: entry.device_id for entity_id in watched if (entry := registry.async_get(entity_id)) and entry.device_id
    }
    devices = dr.async_get(hass)
    device_names = {
        device_id: device.name_by_user or device.name or device_id
        for device_id in set(device_ids.values())
        if (device := devices.async_get(device_id))
    }
    groups = digest_lib.group_by_device(watched, device_ids)

    totals, means = await instance.async_add_executor_job(_read_statistics, hass, end)
    battery_history = await instance.async_add_executor_job(_read_history, hass, start, end, batteries)
    date_history = await instance.async_add_executor_job(_read_history, hass, start, end, dates)
    offline = await instance.async_add_executor_job(_read_unavailable, hass, start, end, groups, names | device_names)

    processor = EventProcessor(hass, async_determine_event_types(hass, None, None), timestamp=True)
    raw_entries = await instance.async_add_executor_job(processor.get_events, start, end)
    entries = digest_lib.logbook_entries(raw_entries, dt_util.get_default_time_zone())

    maintenance = [
        {"entity_id": entity_id, "name": names.get(entity_id, entity_id), "value": state, "changed_at": at.isoformat()}
        for entity_id, rows in date_history.items()
        for at, state in rows
        if at > start
    ]
    handler = hass.data.get("system_log")
    records = handler.records.to_list() if handler else []
    restarts = sum(
        1 for e in entries
        if e.get("domain") == "homeassistant" and "start" in str(e.get("message", ""))
    )
    return digest_lib.build_digest(
        end=end,
        totals=totals,
        means=means,
        names=names,
        units=units,
        battery=digest_lib.battery_changes(battery_history, phones),
        maintenance=maintenance,
        parts=digest_lib.parts_left([(s.entity_id, s.state, units.get(s.entity_id, "")) for s in states], names),
        unavailable=offline,
        runs=digest_lib.automation_runs(entries),
        manual=digest_lib.manual_actions(entries),
        log=digest_lib.log_lines(records),
        restarts=restarts,
    )


async def _post(url: str, digest: dict) -> tuple[int, dict]:
    socket_path, base_url = endpoint(url)
    connector = aiohttp.UnixConnector(path=socket_path) if socket_path else None
    async with aiohttp.ClientSession(connector=connector) as session:
        async with session.post(
            base_url + REPORT_PATH,
            json={"digest": digest},
            timeout=aiohttp.ClientTimeout(total=REPORT_TIMEOUT),
        ) as resp:
            try:
                body = await resp.json()
            except (aiohttp.ContentTypeError, ValueError):
                body = {}
            return resp.status, body if isinstance(body, dict) else {}


async def weekly_report(hass: HomeAssistant, url: str) -> dict:
    """Never raises: an error comes back as a short Russian reason, so the automation can send it"""
    try:
        digest = await collect(hass, digest_lib.complete_days_end(dt_util.now()))
    except Exception as err:
        _LOGGER.exception("Weekly report: collecting the data failed")
        return {"report": None, "error": f"не удалось собрать данные: {type(err).__name__}"}
    try:
        status, body = await _post(url, digest)
    except (aiohttp.ClientError, TimeoutError) as err:
        _LOGGER.warning("Weekly report: the bridge didn't answer: %s", type(err).__name__)
        return {"report": None, "error": "мост не ответил"}
    if status == 200 and body.get("report"):
        return {"report": body["report"], "error": None}
    if status == 409:
        return {"report": None, "error": "отчёт уже готовится"}
    return {"report": None, "error": f"ошибка Claude: {body.get('error') or status}"}


async def reset_sessions(url: str) -> dict:
    """Every speaker starts a new session with Claude. Never raises, an error comes back as {"error"}"""
    socket_path, base_url = endpoint(url)
    connector = aiohttp.UnixConnector(path=socket_path) if socket_path else None
    try:
        async with aiohttp.ClientSession(connector=connector) as session:
            async with session.post(base_url + "/sessions/reset", json={}, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                body = await resp.json()
                return body if resp.status == 200 and isinstance(body, dict) else {"error": f"bridge answered {resp.status}"}
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        return {"error": f"the bridge didn't answer: {err}"}
