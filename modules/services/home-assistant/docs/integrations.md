# Integrations

Part of the [Home Assistant README](../README.md). What each integration is for, whether it works on the LAN or through the maker's cloud, its costs and limits, and what stops when it is down. Keys and logins that expire are in the README: [UI integrations with keys that expire](../README.md#ui-integrations-with-keys-that-expire) and [Keys made on the provider side](../README.md#keys-made-on-the-provider-side). The devices behind them are in [Devices](devices.md).

An integration that fails to start or keeps failing shows in `sensor.failed_integrations` (`packages/integration_health.yaml`): after 10 min the Integration down alert goes out once, and the cube and the tree show the orange `!` sign. The sensor's `entries` attribute and Settings → Devices & services show which one and why. Android TV Remote, Android Debug Bridge, UPnP, GIOŚ and Met.no are left out of it, because they drop for a while and come back by themselves.

Update this table when an integration is added, removed or changes plan or limits.

| Integration | For | Local / cloud | Cost, limits | When it's down |
|---|---|---|---|---|
| MQTT, Zigbee2MQTT | All Zigbee devices, the PS5 (PS5-MQTT), the Tasmota plug | Local | | Sensors, valves, windows, leak sensors, switches |
| Tuya Local | Blinds, curtains, the floor thermostats | Local, by IP | | Blinds, curtains, floor warming |
| Tuya | The desk, the guest towel heat | Cloud | | Desk moves, guest towel heat |
| LocalThings (Marketplace) | The fridge | Local, by IP | Free. Reads one public identifier from Samsung once, when the first appliance is added | Fridge temperatures, doors, power, controls |
| SmartThings | Not used | Cloud | Paid API plan since 15.12.2026 ($4.99 a month, 100 000 calls) | — |
| Home Connect | Coffee machine: select and start drinks, state | Cloud | About 50 calls a minute and 1000 a day for the whole account | Ordering coffee |
| Home Connect Alt (Marketplace) | Coffee machine: strength, aroma, phase, Start / pause | Cloud | Shares the Home Connect limit; it loads every program at start, so it can hit it (`sensor.home_connect_status_alt` = `BLOCKED`) | Those extras |
| Home Connect Local (Marketplace) | Coffee machine: water tank, drip tray, cleaning programs, strength and aroma | Local, by IP | | Maintenance cards, cleaning programs |
| Roborock | The robot vacuum | Local, the login is cloud | | Cleaning, the map |
| Govee (template light on the cloud API) | Balcony string lights | Cloud | About 10 000 requests a day; the state reads use about 1 500 | The balcony lights |
| Twinkly | The tree | Local, by IP | | The tree (the `twinkly` service draws its effects) |
| Yeelight Cube Matrix (Marketplace) | The cube | Local, by IP | | The cube's frogs and signs |
| Tasmota | Balcony plug | Local, over MQTT | | Balcony plug and its power |
| Printer (IPP) | Ink levels, state | Local | | Ink cards (printing goes through CUPS, not HA) |
| Android TV Remote, Android Debug Bridge, Google Cast, Kodi | The TV | Local | | TV control, casting, Kodi |
| Music Assistant | Music on the TV | Local | | Music |
| PlayStation Network | The PS5's game and status | Cloud | NPSSO token, about 2 months | PS5 game shown |
| VW Group Connect | The car | Cloud | | Car sensors (they come hours late anyway) |
| Mobile App | The phones and the watch | Local (the phones push to HA) | | Presence, alarms, battery, health data |
| Jellyfin, Radarr, Sonarr, qBittorrent | Media on the server | Local | | Media cards and voice commands for media |
| Remote Calendar | Home Assistant Events (modes), Work meetings (the `work-calendar` service) | Cloud / local | | Calendar modes, meeting sign |
| Spotify | Music | Cloud | The login lasts 180 days | Spotify control |
| Tailscale | Tailscale devices' state | Cloud | API token up to 90 days | Its sensors |
| Met.no, GIOŚ | Weather, air quality | Cloud | | Weather and air cards, the Thunderstorm scene |
| Wyoming (Whisper, Silero), Claude bridge, MCP server | The voice assistant, see the [voice README](../../voice/README.md) | Local; Claude is cloud | Claude subscription, see the voice README | The assistant |
| Matter | Matter devices (through the `matter-server` container) | Local | | |
| UPnP/IGD | The router's WAN state, traffic | Local | | Internet was down alert |
| Workday, Holiday, Sun | Workdays, holidays, sunrise and sunset | Local | | Schedules fall back to weekdays |
| Powercalc (Marketplace) | Estimated power of devices without a meter | Local | | Energy costs of those devices |
| Watchman (Marketplace) | Finds missing entities and actions in the config | Local | | |
| Marketplace | Installs and updates the Marketplace integrations and cards | Cloud (GitHub) | | Updates only |
