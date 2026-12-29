# Devices

Part of the [Home Assistant README](../README.md). Every device HA talks to: where it is, how HA reaches it, and its address when HA needs one. **IP** says how the address stays fixed: a DHCP reservation in the router, a static IP set on the device, or none (HA doesn't use the IP). The reservations and static IPs are listed with their MACs in the [root README](../../../../README.md#11-router-dhcp-pool). **Battery** marks devices with a battery to charge or replace. Local means HA talks to the device on the LAN, cloud means through the maker's servers (it stops without internet, and some have limits, see [Integrations](integrations.md)).

Update this table when a device is added, removed, moved or changes integration.

| Device | Room | Integration | Local / cloud | IP | Battery |
|---|---|---|---|---|---|
| Philips TV 65PUS7956 (Android TV) | Living room | Android TV Remote, Android Debug Bridge, Google Cast, Kodi, Music Assistant | Local | `.20`, static on the TV | |
| PS5 | Living room | PS5-MQTT (wake, rest), PlayStation Network (game) | Local / cloud | `.132`, reservation (`ps5-mqtt` finds it there) | |
| Fridge Samsung RS70F64KEFEO | Living room | LocalThings | Local | `.114`, reservation | |
| Coffee machine Siemens EQ (TP551E09) | Living room | Home Connect, Home Connect Alt, Home Connect Local | Cloud, cloud, local | `.137`, reservation (Home Connect Local) | |
| Twinkly tree (TWS400STP) | Living room | Twinkly, `twinkly` service | Local | `.143`, reservation | |
| Blinds - left / door, middle, right | Living room | Tuya Local | Local | `.112`, `.104`, `.113`, reservations | |
| Living room screen (SONOFF temperature, humidity, display) | Living room | Zigbee2MQTT | Local (Zigbee) | | Battery |
| Radiator valves balcony and kitchen (SONOFF TRV-ZBT) | Living room | Zigbee2MQTT | Local (Zigbee) | | Battery |
| Windows balcony and kitchen (SONOFF contact) | Living room | Zigbee2MQTT | Local (Zigbee) | | Battery |
| Kitchen light relay (Novato ZRM01, `switch.living_room_kitchen_light_relay`). Its state in HA is wrong, a toggle works, so its card shows no state | Living room | Zigbee2MQTT | Local (Zigbee) | | |
| TV LED relay (SONOFF ZBMINIL2, `switch.living_room_tv_led_relay`). The master light switch cuts the power of both light relays, so they have no offline alert | Living room | Zigbee2MQTT | Local (Zigbee) | | |
| Kitchen leak sensor (SONOFF) | Living room | Zigbee2MQTT | Local (Zigbee) | | Battery |
| Satellite1 (FutureProofHomes voice satellite, `assist_satellite.living_room_satellite1`). Its own heat makes its temperature read 10 °C too warm, so don't pick it as a room sensor | Living room | ESPHome, Music Assistant | Local | none, found over mDNS | |
| Curtains | Bedroom | Tuya Local | Local | `.101`, reservation | |
| Bedroom radiator valve, window | Bedroom | Zigbee2MQTT | Local (Zigbee) | | Battery |
| Cube Matrix (Yeelight) | Office | Yeelight Cube Matrix (Marketplace) | Local | `.121`, reservation | |
| Desk (Tuya standing desk) | Office | Tuya | Cloud | `.117`, reservation, not needed while it's on the cloud integration | |
| Printer HP Tango X | Office | Printer (IPP), CUPS on the server | Local | `.103`, reservation | |
| Office switch (IKEA STYRBAR) | Office | Zigbee2MQTT | Local (Zigbee) | | Battery |
| Office radiator valve, window | Office | Zigbee2MQTT | Local (Zigbee) | | Battery |
| Thermostat - Master (floor warming) | Master bathroom | Tuya Local | Local | `.111`, reservation | |
| Towel heat relay (SONOFF) | Master bathroom | Zigbee2MQTT | Local (Zigbee) | | |
| Fan relay (SONOFF ZBMINIR2, `switch.master_bathroom_fan_relay`). The master switch cuts its power, so it has no offline alert | Master bathroom | Zigbee2MQTT | Local (Zigbee) | | |
| Washing machine and dryer plugs (SONOFF S60) | Master bathroom | Zigbee2MQTT | Local (Zigbee) | | |
| Master bathroom sensor, leak sensor (SONOFF) | Master bathroom | Zigbee2MQTT | Local (Zigbee) | | Battery |
| Thermostat - Guest (floor warming) | Guest bathroom | Tuya Local | Local | `.110`, reservation | |
| Towel heat - guest | Guest bathroom | Tuya | Cloud | `.108`, reservation, not needed while it's on the cloud integration | |
| Robot vacuum Roborock Qrevo 5AE and its dock | Hall | Roborock | Local, the login is cloud | none | Battery (charges on the dock) |
| Router Huawei EchoLife | Hall | UPnP/IGD | Local | `.1` | |
| Zigbee coordinator and the server's Bluetooth | Hall | Zigbee2MQTT, Bluetooth | Local | | |
| Balcony plug NOUS A4T (Tasmota) | Balcony | Tasmota (over MQTT) | Local | `.44`, static on the plug, only for its web UI | |
| Balcony string lights Govee H702A | Balcony | Govee cloud API (template light, no device) | Cloud | none | |
| Balcony sensor (SONOFF, waterproof) | Balcony | Zigbee2MQTT | Local (Zigbee) | | Battery |
| Audi A5 Sportback | Garage | VW Group Connect | Cloud | | Battery (car) |
| Pixel 7, Pixel Watch, iPhone | | Mobile App | Local (pushes to HA) | | Battery |

Zigbee devices have no IP: they talk to the coordinator, and Zigbee2MQTT passes them to HA over MQTT. A device's room is its area in HA; its entities follow it unless they have their own.

## Tasmota plugs

Wi-Fi plugs with Tasmota (now: the NOUS A4T on the balcony: its left socket `switch.balcony_plug_1` is the outdoor lights, also on the Light & media tab, the right one `switch.balcony_plug_2`, on the Appliances tab under Balcony) talk to HA through Mosquitto on the LAN port `1884`, as the `tasmota` user (`mqtt.lanClients` in `modules/services/mqtt.nix`, the password in `mosquitto/tasmota_password`). The **Tasmota** integration finds them by itself through `tasmota/discovery`. Port 1883 stays on localhost for HA and Z2M.

**A new plug:**

1. Plug it in, join its Wi-Fi `tasmota-XXXX` and open `http://192.168.4.1`. Pick the home Wi-Fi (`pupsich-network-2G`, the plugs have no 5 GHz).
2. Find its IP and MAC in the router's client list, or under *Information* in the plug's web UI. HA needs no fixed IP (it's all MQTT), but its web UI does: set a static IP below `.100` in its console (`IPAddress1–4`, see the fixed addresses in the root README) and add a row there. The router has no free reservations.
3. In the plug's web UI, *Configuration → MQTT*: host `192.168.101.10`, port `1884`, user `tasmota`, the password from `just secret mosquitto/tasmota_password`, topic `<model>_<room>` (e.g. `nous_a4t_balcony`). Save, the plug restarts.
4. In *Console*: `SetOption19 0` (Tasmota discovery, not the old HA MQTT discovery), `WebPassword <password>` (the web UI and its HTTP API are open to the LAN without it; the user is always `admin`), and the names: `Backlog DeviceName <Room> plug; FriendlyName1 Socket 1; FriendlyName2 Socket 2` (HA puts the device name in front). A new name reaches HA only after `Restart 1`.
5. In HA, rename the device and its entities to `<room>_plug` (`switch.<room>_plug_1`, `sensor.<room>_plug_power`, `sensor.<room>_plug_energy`…) and set the area on the device (the entities follow it). Put the `tasmota` label on the device and its entities. Expose the switches, power, energy, energy today, voltage and current to Assist with Russian and English aliases (keep the `null` entry, see the voice README).
6. Calibrate it (below), then add it like any other device: the offline alert, the Notifications row, the Monitor tab and, for its energy, the steps in [Energy costs](energy.md).

**Calibrate** once after setup, and after a factory reset. A plug reading 306 V instead of about 230 V needs it, and then its W and kWh are wrong too. Use a load with a known power that stays steady, like a kettle. The rating label gives its power at 240 V when it shows a range: at 230 V it is `W × (230/240)²`, e.g. 2200 W → about 2020 W. The label can be about 5% off, a plug-in meter you trust is better.

1. Fill the kettle at least half, so it doesn't stop, and leave the plug's other socket empty: the A4T has one meter for both sockets.
2. Turn it on through the plug, wait about 10 s for steady readings.
3. In *Console*, with your numbers (`CurrentSet` is in mA, `W / 230 × 1000`):
   ```
   VoltageSet 230
   PowerSet 2020
   CurrentSet 8783
   ```
4. Check in HA: about 230 V and about the kettle's W.

## Bluetooth recovery

If the Bluetooth chip hangs, the kernel resets it and it comes back under a new name (`hci0` → `hci1`). HA would keep scanning on the old one. A udev rule then reloads **only HA's Bluetooth integration** through the HA API (`home-assistant-bluetooth-recover.service`), so the rest of HA keeps running. HA finds the adapter again by its MAC address. It does nothing during boot or in HA's first 2 minutes. Check it with `just ssh journalctl -u home-assistant-bluetooth-recover`.
