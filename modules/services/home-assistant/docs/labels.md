# Areas, labels and categories

Part of the [Home Assistant README](../README.md). They live in HA's registries (`.storage`, kept in the backups), not in the repo, so this page is the record of how we use them. Update it when a label or category is added or its meaning changes.

## Areas

Living room (`gostinaia`), Bedroom (`spalnia`), Office, Balcony, Hall, Master bathroom, Guest bathroom, Garage. The area is set on the **device**, and its entities follow it. An entity gets its own area only when it differs from its device, or when it has no device (templates, helpers). Areas pick the sensors a room lists under Room temperature sensors (Climate tab), so a new device needs its area. There are no floors.

## Entity ids

`<area>_<device>_<thing>`, in English, with the area's English name: `sensor.living_room_refrigerator_power`, `switch.balcony_plug_1`, `climate.office_trv`. A device's name is short and plain (Fridge, Balcony plug), because HA puts it in front of each entity's name. Repo config uses entity ids, never device ids (`test-ha-no-device-ids` checks it). After a rename, update the repo, the Grafana filter and queries, and NeonPlan (`neonplan` label).

## Labels

A label says something about how an entity behaves or what it depends on, so a filter in Settings → Entities, Automations or Scripts shows everything that shares it. Put a label on the device and its entities alike.

| Label | Meaning | On |
|---|---|---|
| `tuya_cloud` | Breaks when the Tuya cloud is down | The desk and the guest towel heat, their scripts and automations |
| `tuya_local` | Runs over the LAN with Tuya Local | Blinds, curtains, floor thermostats, their scripts and automations |
| `govee` | Talks to the Govee cloud API | Everything of the balcony string lights |
| `localthings` | Samsung appliances over the LAN with LocalThings | The fridge, its entities and automations |
| `tasmota` | A Tasmota plug over MQTT | The balcony plug's entities |
| `esphome` | ESPHome device over the LAN | The Satellite1 and its entities |
| `home_connect_alt` | From Home Connect Alt, next to the official integration | Coffee machine extras |
| `trv` | Sonoff TRV-ZBT radiator valve over Zigbee2MQTT | The four valves |
| `media` | Media servers and players | TV, players, media scripts |
| `schedule` | Runs by time or sun | Scheduled automations and their time helpers |
| `vacation_aware` | Behaves differently on Vacation | Automations and scripts that check Vacation |
| `night_aware` | Uses bedtime, wakeup or Cube night | Automations and scripts that check them |
| `notification` | Sends a push to the phone | Alert automations |
| `battery` | Battery level to watch | Battery sensors |
| `uptime` | Online tracking from `packages/uptime.yaml` | The online and offline day/week/month sensors |
| `dashboard` | A template entity made for the Main dashboard | Toggles and selects of the dashboard |
| `neonplan` | Pinned in NeonPlan 3D: rebind it there after a rename | The entities on the floor plan |

## Categories

A category sorts automations, scripts and helpers into groups in their lists (each list has its own set). One category each, by the part of the home it belongs to:

- **Automations:** Alerts, Appliances, Cleaning, Covers, Cube, Heating, Light, Maintenance, Media, Modes, Office, Presence, Schedules, Security, System, Wellness.
- **Scripts:** the same, plus Notifications and Voice.
- **Helpers:** the same groups where they fit, plus Input / Constants (fixed values) and System (internal state, such as the time pickers' flags).

Pick the group of the device or room the automation acts on (the fridge's ice schedule is Appliances, not Schedules; the `schedule` label already marks the timing). Schedules is for automations that only manage times.

## Setting them from the shell

The UI is the usual way. For many entities at once, HA's WebSocket API takes the same changes, with the admin token from `just secret home_assistant/api_token`:

```json
{"type": "config/label_registry/create", "name": "localthings", "icon": "mdi:lan", "description": "LocalThings: Samsung appliances over the LAN"}
{"type": "config/device_registry/update", "device_id": "<id>", "area_id": "gostinaia", "labels": ["localthings"]}
{"type": "config/entity_registry/update", "entity_id": "sensor.x", "new_entity_id": "sensor.y", "labels": ["localthings"]}
{"type": "config/entity_registry/update", "entity_id": "automation.x", "categories": {"automation": "<category_id>"}, "labels": ["schedule"]}
```

`config/label_registry/list` and `config/category_registry/list` (with `"scope": "automation"`, `"script"` or `"helpers"`) give the ids. `labels` replaces the whole list, so send the old labels too.
