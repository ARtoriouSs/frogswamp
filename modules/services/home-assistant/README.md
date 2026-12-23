# Home Assistant

Runs the official image in Podman (`podman-home-assistant.service`), host networking, Bluetooth via D-Bus.

## Where config lives

| Location | Owner | Editable in UI |
|---|---|---|
| `config/` in this repo, mounted read-only | git | No (shown read-only) |
| `/var/lib/home-assistant` on the server (`.storage/`, `automations.yaml`, …) | HA UI | Yes, covered by backups |

Integrations added in the UI (MQTT, Hue, …) always live in `.storage/`. HA doesn't support declaring them in YAML.

## Media browser

**Media → My media** shows three folders from the server, mounted read-only (`default.nix`, `homeassistant.media_dirs` in `configuration.yaml`): `inbox` (files sent with the Telegram bot's `/file`, one folder per day), `movies` and `shows` (the Jellyfin libraries). It shows only images, video and audio; other files are there but hidden, open them over Samba. A new folder needs both places, and an empty stand-in in `just ha-check`, because HA refuses a media dir that doesn't exist.

## UI integrations with keys that expire

These stop working when their key runs out. HA then shows a *Repair* or asks to re-authenticate on the integration's card.

| Integration | Key | Lifetime | Added | Renew by | How to renew |
|---|---|---|---|---|---|
| Spotify | the login made with the Spotify developer app (`Frogswamp HA`, redirect URI `https://my.home-assistant.io/redirect/oauth`, Web API) | 180 days | 2026-11-01 | 2027-04-30 | Settings → Devices & services → Spotify → *Reconfigure*, log in to Spotify again. The app's Client ID / secret stay the same (Settings → Application credentials) |
| Tailscale | API access token (admin console → Settings → Keys → *Generate access token*, not an auth key) | up to 90 days, set when made | 2026-11-01 | 2027-01-30 | Make a new access token, then Tailscale → *Reconfigure* and paste it. Tailnet name: `-` or `taila39d1b.ts.net` |
| PlayStation Network | NPSSO token (log in at playstation.com, then open `https://ca.account.sony.com/api/v1/ssocookie`) | about 2 months | 2026-11-05 | 2027-01-04 | HA asks to re-authenticate on the integration's card: get a new NPSSO the same way and paste it |

Update the *Added* and *Renew by* dates when you renew.

## Keys made on the provider side

Integrations and services whose key or app was made on the provider's website. The Integrations section of the Links tab opens each place; its `?` hints repeat what is used and how long it lasts. Integrations that only log in with an account, a code or a local key (Tuya, Roborock, Radarr, Sonarr, qBittorrent, Jellyfin) aren't listed.

| Used by | What was made | Where | Lifetime | Kept in |
|---|---|---|---|---|
| Home Connect (coffee machine) | the app `home-assistant`: Client ID and secret, Authorization Code Grant Flow, redirect URI `https://my.home-assistant.io/redirect/oauth`. The account for testing is the Home Connect app login | developer.home-connect.com | no expiry | HA Application credentials |
| Spotify | the app `Frogswamp HA`: Client ID and secret, the same redirect URI, Web API | developer.spotify.com/dashboard | the app doesn't expire, the login lasts 180 days (table above) | HA Application credentials |
| Tailscale | an API access token, not an auth key | Tailscale admin console → Settings → Keys | up to 90 days (table above) | the integration |
| PlayStation Network | the NPSSO token | `https://ca.account.sony.com/api/v1/ssocookie`, after a login at playstation.com | about 2 months (table above) | the integration |
| Remote Calendar (Home Assistant Events) | the secret iCal link | Google Calendar → the calendar's settings → *Secret address in iCal format* | no expiry, unless it is reset | the integration |
| Telegram bot (`modules/services/telegram-bot`) | the bot token | `@BotFather` | no expiry, unless it is revoked | sops `telegram/bot_token` |
| nutrition-sync, Notion | an internal integration token | notion.so/profile/integrations | no expiry, unless it is revoked | sops `notion/token` |
| nutrition-sync, Google Health | an OAuth client in a published app; the login is made with `just nutrition-google-auth` | console.cloud.google.com → APIs & Services → Credentials | the login has no expiry, only after 6 months unused or a revoke (in Testing mode it would be 7 days) | sops `google_cloud/nutrition_refresh_token` |
| myAudi (`vag_connect`) | the EU Data Act data sharing for the car | eu-data-act.vwgroup-datahub.com (user page) | no known expiry | the VW Group data hub; the integration keeps its identifiers |
| Voice bridge | a Claude OAuth token from `claude setup-token` on the PC, no website | — | 1 year | sops `voice/claude_oauth_token` |


## Promote a UI automation into the repo

1. Build it in the UI, open it → ⋮ → *Edit in YAML*, copy.
2. Save it as `config/automations/<name>.yaml` as a one-item list. Give it a unique `id:`.
3. `just check` → `just deploy`.
4. Delete the UI copy.

Scripts → `config/scripts/<name>.yaml` (mapping). Helpers/template sensors → a file in `config/packages/`. Dashboards → `config/dashboards/` + register in `configuration.yaml`.

Card colors are the same on every tab: grey (`disabled`) when off or disabled; light blue for data-only sensors; green for automations, schedules and plain on/off switches when on; deep orange for heating; yellow for lights; amber for day and deep purple for night; purple for media; blue for single-action buttons; red and green for security (red: unlocked, unsafe, attention), windows yellow when open and red on tamper; progress bars keep red / yellow / green. A card whose entity is unavailable goes grey with a red outline (`www/unavailable-outline.js`).

## UI automations in git (`just ha-pull`)

| | Edit in UI | In git | Survives reinstall without backup |
|---|---|---|---|
| UI only | yes | no | no |
| UI + `just ha-pull` | yes | yes, as of the last pull | yes, as of the last pull |
| Promoted to `config/automations/` | no (read-only) | yes | yes |

`just ha-pull` copies the server's `automations.yaml`, `scripts.yaml` and `scenes.yaml` into `ui-snapshot/`, validates them, and shows the diff. Review it and commit. On a fresh install the server files are created from this snapshot. After that the server copy is the live one again, and the UI can edit it.

## Rules for automations kept in git

1. **Use entity IDs, never device IDs.** Device IDs (`device_id: 8f3c…`) are random per install and break after a reinstall without backup. Use *State* triggers and `target: entity_id: …` actions instead of *Device* triggers/actions. `just check` fails on `device_id:` in `config/`.
2. **Give devices stable, readable names.** Rename the device in Zigbee2MQTT or HA (e.g. `living_room_lamp`) and accept "rename entity IDs", giving `light.living_room_lamp`. Keep "Use device name" on for entities.
3. **Missing entities aren't fatal.** HA loads the automation and logs "entity not found" when it runs. `just check` can't see the live entity list, so check the HA log after deploying.
4. **When promoting a UI automation**, convert device triggers/actions to entity form first.

## Topics

The rest is in `docs/`, one page per topic:

| Page | What's in it |
|---|---|
| [Devices](docs/devices.md) | Every device: room, integration, local or cloud, IP, battery. Tasmota plugs, Bluetooth recovery |
| [Integrations](docs/integrations.md) | Every integration: what for, local or cloud, costs and limits, what stops when it's down |
| [Areas, labels and categories](docs/labels.md) | How we name entities and use areas, labels and categories, and how to set them from the shell |
| [Notifications and phone alerts](docs/notifications.md) | `script.send_notification`, the Notifications tab, every phone alert |
| [Schedule and times](docs/schedule.md) | Wakeup, bedtime, actual bedtime, the Times table, Workday |
| [Modes, Arm mode and routines](docs/modes.md) | Day off, Vacation, Guests, the calendar, location, the desk, work meetings, In bed, TV mode, Arm mode |
| [Climate](docs/climate.md) | Room temperatures and their charts, radiator valves, room targets, Boost |
| [Energy](docs/energy.md) | Energy costs, prices, the Energy tab |
| [Appliances](docs/appliances.md) | Coffee machine, fridge, robot vacuum and cleaning, washing machine and dryer |
| [Lights: balcony and Cube Matrix](docs/lights.md) | Balcony string lights and their scenes, the hookah, the Cube Matrix and its quiet mode |
| [Maintenance](docs/maintenance.md) | Batteries, car service, the Links tab |
| [Nutrition and wellness charts](docs/wellness.md) | Nutrition on the dashboards, the Wellness charts |

## Update Home Assistant

`just ha-bump` (latest stable) or `just ha-bump 2026.11.0` → `just check` → `just deploy`. Roll back with `just rollback`.

## Debug

`ssh root@192.168.101.10 podman logs -f home-assistant`
