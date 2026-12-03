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

Integrations and services whose key or app was made on the provider's website. The Integrations section of the Links tab opens each place; its `?` hints repeat what is used and how long it lasts. Integrations that only log in with an account, a code or a local key (Tuya, SmartThings, Roborock, Radarr, Sonarr, qBittorrent, Jellyfin) aren't listed.

| Used by | What was made | Where | Lifetime | Kept in |
|---|---|---|---|---|
| Home Connect (coffee machine) | the app `home-assistant`: Client ID and secret, Authorization Code Grant Flow, redirect URI `https://my.home-assistant.io/redirect/oauth`. The account for testing is the Home Connect app login | developer.home-connect.com | no expiry | HA Application credentials |
| Spotify | the app `Frogswamp HA`: Client ID and secret, the same redirect URI, Web API | developer.spotify.com/dashboard | the app doesn't expire, the login lasts 180 days (table above) | HA Application credentials |
| Tailscale | an API access token, not an auth key | Tailscale admin console → Settings → Keys | up to 90 days (table above) | the integration |
| PlayStation Network | the NPSSO token | `https://ca.account.sony.com/api/v1/ssocookie`, after a login at playstation.com | about 2 months (table above) | the integration |
| Remote Calendar (Home Assistant Events) | the secret iCal link | Google Calendar → the calendar's settings → *Secret address in iCal format* | no expiry, unless it is reset | the integration |
| Telegram bot (`modules/services/telegram-bot`) | the bot token | `@BotFather` | no expiry, unless it is revoked | sops `telegram/bot_token` |
| nutrition-sync, Notion | an internal integration token | notion.so/profile/integrations | no expiry, unless it is revoked | sops `nutrition/notion_token` |
| nutrition-sync, Google Health | an OAuth client in a published app; the login is made with `just nutrition-google-auth` | console.cloud.google.com → APIs & Services → Credentials | the login has no expiry, only after 6 months unused or a revoke (in Testing mode it would be 7 days) | sops `nutrition/google_refresh_token` |
| myAudi (`vag_connect`) | the EU Data Act data sharing for the car | eu-data-act.vwgroup-datahub.com (user page) | no known expiry | the VW Group data hub; the integration keeps its identifiers |
| Voice bridge | a Claude OAuth token from `claude setup-token` on the PC, no website | — | 1 year | sops `voice/claude_oauth_token` |


## Promote a UI automation into the repo

1. Build it in the UI, open it → ⋮ → *Edit in YAML*, copy.
2. Save it as `config/automations/<name>.yaml` as a one-item list. Give it a unique `id:`.
3. `just check` → `just deploy`.
4. Delete the UI copy.

Scripts → `config/scripts/<name>.yaml` (mapping). Helpers/template sensors → a file in `config/packages/`. Dashboards → `config/dashboards/` + register in `configuration.yaml`.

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

## Notifications

Every notification HA sends goes through `script.send_notification` (`config/packages/notifications.yaml`) with its id. The **Notifications** tab (only Aleksander sees it) has one row per notification with a `?` for when it fires, and checkboxes for Push and Telegram × Admin (the Pixel, the bot's owner), Partner (Natallia's iPhone, the bot's partner) and Guest (other Companion app phones, Telegram guests with active access). The two **Satellite1** boxes, Say (announce it on the voice satellite) and Guests (also while guests are at home), are only stored for now (`satellite`, `satellite_guests`), nothing reads them. The column names have tooltips. Each row is stored in `input_text.notification_<id>` as a list like `push_admin, telegram_admin`: empty means the default (marked "default" on the tab), `none` means nobody. Device offline and Integration down have a row per device (each entity of the offline alert) and per integration (by domain) under a ▸. A child row with **Own** off follows its parent; with Own on it has its own boxes (stored in `input_text.notification_<id>_<key>`, empty = Own off). Integration down sends one message per integration. A new device for the offline alert also needs its child row in the catalogue and its helper: the `test-notification-catalog` check fails otherwise. A new integration follows the parent until it gets a row. **Battery low** has a row per battery device (the Zigbee sensors of the Batteries list on the Maintenance tab) and the radiator valves, and fires once when a battery drops below its level. The battery notifications (Battery low and its devices, Phone won't last till the evening, Phone charges while warm) have a field for the battery % that triggers them, stored in `input_number.notification_level_<id>` and `_<id>_<key>`, 0 = not set. An empty field shows the level that applies in grey: a device follows Battery low, the others the `level` in the catalogue. A device's level doesn't need Own. A level raised above the current charge alerts only at the next drop through it. The valves have their own alert for its message, under the same row. A child row's `?` shows the full device name (Device offline) or the battery sensor's name (battery rows) with the entity id, read live from HA. Every row has **Test**: after a Yes it sends `[TEST] <title>` with the hint as the message to exactly the people and channels that row picks now. A new notification needs a row in `config/custom_templates/notifications.jinja` (id, group, title, hint, default), an `input_text.notification_<id>` in `packages/notifications.yaml`, and a `script.send_notification` call. The iPhone and guests' iPhones get `tag`, `clickAction` as `url`, and time-sensitive delivery for the alarm-channel and high-priority alerts; other Android extras are dropped for them.

## Phone alerts

`config/automations/alerts.yaml` sends these. Each one fires once per problem. Who gets them is set on the Notifications tab (below).

| Alert | When |
|---|---|
| Backup is old | Newest local or B2 snapshot older than 48 h, or the repo is unreachable |
| Backup disk missing | `sensor.backup_disk` is `missing` for 30 min. The sensor is refreshed hourly, so it can take up to 1.5 h |
| Server disk almost full | The server's disk is above 85% for 10 min |
| Server CPU is hot | The CPU is above 85 °C for 10 min |
| Device offline | A listed device is `unavailable` for 1 h, or the coffee machine is disconnected from Home Connect for 1 h. **Add new devices to its list**. Skipped while its whole integration is down. Zigbee devices on battery count as unavailable only after 25 h without a message, so the leak sensors alert after about 26 h |
| Integration down | An integration with entities failed (`sensor.failed_integrations`) for 10 min. It's reloaded once by itself; the message says whether that helped. UPnP, Android TV Remote, GIOŚ and Met.no are skipped, because they often drop and come back |
| Zigbee bridge down | Z2M disconnected for 10 min |
| Work calendar is old | Outside a day off, the work-calendar service hasn't read the calendar for 2 h, or can't be reached, for 30 min |
| Nutrition sync is old | The nutrition-sync service hasn't read Notion for 1 h, or can't be reached, for 30 min |
| Google Health sync | nutrition-sync can't write to Google Health for 1 h. The message says whether the login is gone (run `just nutrition-google-auth`, put the new token in `just secrets`, deploy) or Google refused one meal (see the journal; the other meals still go) |
| Over the nutrition goal | Eaten today crossed 115 % of a daily goal (kcal, fat, protein or carbs from the Wellness tab), or 150 %, which most likely means a wrong entry. Once per crossing; the day starts at 04:00 |
| Set the alarm | At 22:30, tomorrow has a work meeting from 04:00 to before 12:00 and the phone's next alarm rings at its start or later, or no alarm is set. Skipped when tomorrow is a holiday, weekend, day off or vacation. |
| Log today's food | At 22:00, eaten today is under 75 % of the calories goal, so the day wouldn't be full |
| Internet was down | Router WAN back on after at least 1 min down. Also written to the logbook |
| Printer ink low | A cartridge drops below 15% |
| Charge the phone | At 16:00, the Pixel is below the level from the Notifications tab (50% by default) and not charging |
| Fridge or freezer door open | The fridge door is open for 3 min, or the freezer door for 1 min. Works without Arm mode |
| Window open while heating | `automations/windows.yaml`: a window is open for 1 min while a radiator valve of its room is in heat mode and `sensor.outside_temperature` is under the room's temperature. Once per opening |
| Room temperature changed, window open | `automations/windows.yaml`: a window is open for 10 min or more and the room is over 2 °C warmer or colder than when it opened. Once per opening. Rooms use the living room screen, `sensor.bedroom_temperature` and the office valve's own sensor |
| Water leak | A leak sensor finds water: kitchen under the sink (`binary_sensor.leak_sensor_kitchen_water_leak`) or master bathroom by the washing machine (`binary_sensor.leak_sensor_master_bathroom_water_leak`). Rings on the `alarm_stream` channel, so it sounds like an alarm even in Do Not Disturb. Works without Arm mode |
| Fridge filter | `sensor.fridge_filter_capacity` drops below 5%. Sent once, about 18 days before the year ends |
| Coffee machine care | Descaling, cleaning or Calc'n'Clean is due, overdue, or blocks the machine. Not the countdown (in 20 cups…), beans, water or the drip tray, the machine shows those itself. Once per request: a confirm on the machine doesn't send it again |
| Coffee machine water tank | Home Connect Local reports a nearly empty tank, and again an empty one (while Local is unavailable only empty, from the official sensor). Not for not inserted |
| Coffee machine drip tray | `counter.coffee_drip_tray` (rinses at power on, power off and of the milk system since the tray was out for 5 s or its card was tapped; drinks and skipped rinses don't count) reaches `input_number.coffee_drip_tray_limit`, 3 by default. Once per tray. An estimate: the machine itself reports only a full tray. One full tray was measured at 4 rinses and 6 cups (2026-12-01) |
| Robot vacuum error | The robot or its dock reports a new error (stuck, brush jammed, dock water empty, dirty tank full…). |
| Robot vacuum part | A part drops below 10% of a new one's hours: main brush, side brush, filter, sensors (clean them) or dock strainer. Once per drop; tap its card on the Maintenance tab after the change |
| Car part due | A car service row drops below 2000 km left, or reaches 29 days left (checked at 10:00). Each is sent once. A part that's already past a limit stays silent until it's reset; only its card shows it |
| AdBlue low | The car's AdBlue range drops below 2000 km |
| Car fuel low | The reported fuel level drops below 10%. The car reports hours late, so the real level can be lower |

## Schedule

Daily timings live in `config/packages/schedule.yaml` as `input_datetime` helpers, and automations use them in time triggers (with an offset when needed). A change in the UI is reset on the next HA restart, so change them in the file.

Workdays come from the **Workday** integration (`binary_sensor.workday_sensor_pl`), so a holiday counts like a weekend day. Wakeup goes by the day itself, bedtime by the next day: before a workday it is the early one, before a weekend day or a holiday the late one. Night automations use `sensor.next_bedtime`, which picks the bedtime by `binary_sensor.day_off_next_day` and keeps it until noon. While **Day off** is on, every check counts as a weekend day, so that morning and that night get the late timings. Turn it off the next day, after the night is over.

| Timing | Value | Used by |
|---|---|---|
| Wakeup | `sensor.first_wakeup`: the first phone alarm of that morning if it rings from 04:00 to before 12:00, otherwise the fallback (workdays 09:30, weekends and holidays 11:00) | floor warming: 3 h from 1 h before. Morning target: 1 h before to 1 h after. Cube night ends. Thermostat screens back to day brightness |
| Bedtime | `sensor.next_bedtime`: before a workday 00:00, before a weekend day or holiday 01:00 | floor warming and master towel heat relay: 3 h from 1 h before. Night target: from 2 h after to the morning target. Cube night starts. Thermostat screens dim 1 h after |

Workday can only be added in the UI (once, it is kept in HA's state dir): **Settings → Devices & services → Add integration → Workday**. Country Poland (the entity becomes `binary_sensor.workday_sensor_pl`), workdays Monday–Friday, excludes Saturday, Sunday and Holidays, offset 0. Without it the wakeup isn't set, so there is no morning floor warming, the desk doesn't run, and every night counts as one before a workday unless Day off is on (Vacation still works).

## Modes

Switches in `config/packages/modes.yaml`. Automations check them in their conditions, so modes can be on together.

**Calendar.** Day off and Vacation also turn on from all-day events in the Google calendar `Home Assistant Events`, titled `Vacation` or `Day off` (`day-off` and `dayoff` work too, case doesn't matter). The switch always shows the mode, and the calendar sets it. Vacation starts at midnight on its first day. Bedtime and wakeup know about a day off the evening before. During an event, a switch turned off comes back within 15 minutes, so delete the event to cancel it. When an event ends, its switch turns off, unless days set by hand (below) keep it on longer. An event that ends while HA is down leaves its switch on. Day off also follows an all-day `Out of Office` in the work calendar (same title rules), and every day the Workday integration says isn't a workday, so the switch is on during weekends and holidays and turned off by hand comes back within 15 minutes. Automations read the switch, and the Schedule tab's calendar shows these events.

HA reads the calendar through **Remote Calendar**, added in the UI with the calendar's secret iCal link, so the link is not in this repo. It refreshes every hour, so a new event can take over an hour to count. If the link leaks, reset it in Google Calendar and add the integration again.

**Days.** Day off, Vacation and both Guests modes turned on by hand end by themselves at 12:00: 1 day (the default) is until tomorrow, 2 days until the day after tomorrow. The − / + on the card (`input_number.mode_days_<mode>`, 1–30) set the days before the start, or move the end while the mode is on. The card shows the end (`input_datetime.mode_end_<mode>`). A tap on a mode that is on ends it at once, and the days go back to 1. A mode turned on by the calendar has no end of its own. The + gives it one, counted from today, for a mode that should last longer than its event, and − back to 1 removes it. If an event is on at that 12:00, the mode stays on until the event ends.

| Mode | Stops |
|---|---|
| Day off | desk schedule. Also counts the day as a weekend day for the schedule (late wakeup and bedtime) |
| Vacation | desk, floor warming, blinds, curtains. Turns the coffee machine off, after a drink or rinse that is running (like nobody home). Also turns off both floor thermostats (the real off mode), guest towel heat and the master towel heat relay, and puts the cube in quiet mode. Their screens go off too. When Vacation ends the floor thermostats come back in manual mode at 18 °C, which is floor warming off, and the screens come back at day brightness. Screen levels are set on the Light & media tab. Nothing else turns on again, everything waits for its next scheduled time (the cube comes back at once, unless it is night) |
| Guests in the living room | blinds opening in the morning, the nobody-home state (TV, PS5 and coffee machine off, cube quiet) |
| Guests in the office | the nobody-home state, like the living room one |
| Nobody home automations paused (`input_boolean.location_paused`) | the nobody-home quiet mode and the count to the Vacation suggestion, which need both people's locations. Turning it on also ends a running away state |
| Desk location rule paused (`input_boolean.desk_location_paused`) | stops the rule below, so desk automations run while Aleksander is away |

**Desk.** Automations ask for a lease (`script.desk_lease`, 30 min by default): the desk goes up, and down when the timer ends. A new lease can extend a running one, never shorten it. While Aleksander is away nothing moves, whatever Natallia's location is: no new lease starts, and one that ended then sends the desk down when Aleksander is back. Desk up and Desk down in HA end the lease, so the desk stays there until it is moved again. HA can't read the desk's height, so the pad on the desk isn't seen, and a lease can lower a desk raised by hand.

**Work meetings.** The `work-calendar` service (`modules/services/work-calendar`) reads the work calendar every 5 minutes and passes on only start, end and title. A meeting counts if Aleksander accepted it, it shows as busy, it isn't cancelled or all-day, and at least one other person is invited. All-day `Out of Office` events are passed on too, and meetings on those days are dropped. Meetings keep their real times, at any hour. HA reads it through **Remote Calendar**, added in the UI: name `Work meetings`, URL `http://127.0.0.1:8129/work-meetings.ics`, then restart HA once so the automations find the calendar. A meeting asks for a desk lease until it ends, 1 hour at most, and a meeting over midnight raises nothing, and the cube shows the blinking calendar page (`meeting` sign) for 30 s, 10 minutes before. Day off, Vacation, being away and the **Work meetings** button on the Schedule tab stop both. The cube sign also stops during quiet mode. New meetings reach HA within about 10 minutes. The service reads Google only when HA asks, and HA doesn't ask during a day off, apart from Remote Calendar's own read once a day, so changes made then can count late. So a late or early meeting raises the desk too, but the cube sign stays off while the cube is quiet. Desk down during a meeting stays down until the next meeting, but an HA restart raises it again.

**Nutrition.** Claude (the claude.ai project, instructions in `modules/services/nutrition/claude-project-instructions.md`) writes each food item to the Notion database "Nutrition log". The `nutrition-sync` service (`modules/services/nutrition`) reads it every 5 minutes (its Notion token can also insert and update rows, only for logging by voice). It writes `/api/frogswamp/nutrition/daily.csv` (one row per day) and `/api/frogswamp/nutrition/meals.csv` (today's meals with their times, for the live Day view) for the Wellness charts, serves today's totals at `http://127.0.0.1:8131/status`, and sends each meal to Google Health; a changed meal is deleted there and sent again. If Notion can't be read, nothing in Google changes. The Google login is made once on the laptop with `just nutrition-google-auth`. The daily goals are `input_number.nutrition_goal_*` on the Wellness tab (Google Health has no API for its goals). HA sends them to nutrition-sync (`automations/nutrition_goals.yaml`), which keeps the goals each day had and marks a finished day full when its calories are 75–200 % of that day's goal: only full days are drawn and counted, today always; the `sensor.nutrition_*_of_goal` sensors give today in % of each goal for the bars and the over-goal alert. The voice assistant can log food and water too (`packages/voice_food.yaml`). Setup from scratch, the Claude project and fixes: [nutrition README](../nutrition/README.md).

**Wellness charts** (`www/daily-chart.js`). The range buttons pick Day, Week (Monday to Sunday), Month, 3 months or Year, all calendar periods; the ◀ ▶ and Today buttons under them go back and forward (kept in the browser, so each device has its own). Hovering or touching a chart draws the same moment on every chart. Day is a day live: meals add up at their times (by the 04:00 rule), body values step when a new one arrives, sleep hours rise through each sleep interval, exercise hours while the watch is in that state, steps and burned calories come from 5-minute statistics (hourly for days more than 10 days ago). Heart rate on Day is Google Health's average per minute, some minutes late. The other ranges show one value per day, as bars for totals (calories eaten and burned side by side, macros stacked, steps, exercise, sleep) and as lines for body values and heart rate; a line joins days without a value. Body values are the average of that day's measurements (counted by `sensor.health_*_measured_sum` and `_count`, older days are the day's mean). Sleep per calendar day comes from the first source that has some: Google Health (with Deep, REM and Light stages, only for nights with the watch on), the watch state, then the Health Connect sleep segments, which are the phone's sleep detection (raw states, so the last 31 days; older days are the Health Connect night on the day it ended). Workouts, active zone minutes, minutes per heart rate zone, resting heart rate, HRV and Google's burned total come from the files nutrition-sync writes to `/api/frogswamp/nutrition/health/`. The Activity timeline (`custom:frog-activity-timeline`) draws the sleep stages and the workouts on one line (hover a workout for its details), also only for the last 31 days. Water is logged in Notion with the meals (`sensor.nutrition_today_water`, goal `input_number.nutrition_goal_water`).

**In bed** (`script.in_bed`, a button on the Remote, Schedule and Bedroom tabs, and the voice assistant on "Мы спим", "Спокойной ночи" and similar). The floors' leases end and those floors turn off; the room target may turn a floor on again if the bathroom is cold. A floor on by hand or for the target is left alone. A running towel heat lease (master or guest) is cut to 1 h if more is left, a shorter one stays; a towel heater without a lease is left alone. The TV turns off and the PS5 goes to rest mode. Cube night turns on, so the cube goes to the green dot until the wakeup. The curtains close if they aren't closed.

**Movie mode** (`script.tv_mode`) turns the TV on, **Movie mode off** (`script.tv_mode_off`) turns it off. `config/automations/movie_mode.yaml` runs them whenever the TV turns on or off in any way (its remote, voice, In bed, leaving home), so things added to them follow the TV. **Game mode** (`script.game_mode`) turns on the TV and the PS5, and fails if the PS5 is fully off or not reachable. When the last person leaves, the TV turns off and the PS5 goes to rest mode.

**Coffee machine** (Siemens EQ, the **Home Connect** integration, added in the UI: search *Siemens* or *Bosch*, not *Home Connect*. Its Client ID and secret are the app `home-assistant` on developer.home-connect.com, they are kept in HA's Application credentials). The Living room tab picks the drink (`input_select.coffee_beverage`, the list in `packages/coffee_machine.yaml`) and **Make** runs `script.coffee_make` after it asks whether the cup is under the spout. While the machine is on and ready, a pick also selects the drink on the machine (`automations/coffee_machine.yaml`), so the card shows the machine's **Amount** and **Milk** for it: only the options that drink has, in its own range, reset by the next pick. **Strength** and **Aroma** come from Home Connect Local (below).

**Keep start-up rinsing off in the Home Connect app** (the machine's settings there; Home Connect Alt has a *Skip rinse on* switch for it, unavailable on 2026-12-02). Otherwise a remote start rinses into the cup that is already under the spout. With it off, the machine still rinses when it turns off and when it's turned on by hand, so don't leave a cup under the spout then. Check it again after a factory reset or a new pairing.

**Home Connect Local** (Marketplace, `chris-mc1/homeconnect_local_hass`) talks to the machine over the LAN and is used for the water tank and drip tray on the Maintenance tab (nearly empty, not inserted; the official sensors when Local is down), for starting the cleaning programs (`script.coffee_calc_n_clean`, `script.coffee_rinse_milk`: select, then the start button; the cloud refuses them), and for strength and aroma (`select.living_room_coffee_machine_local_coffee_strength`, `select.living_room_coffee_machine_local_aroma_select`), which the cloud API refuses to set. The official integration still selects and starts drinks: selecting drinks through Local fails with 400 on similar EQ500 models. Setup: a DHCP reservation for the machine, the profile ZIP from [Home Connect Profile Downloader](https://github.com/bruestel/homeconnect-profile-downloader) (target openHAB), uploaded in the integration. The ZIP holds the machine's key: never in git, delete it after the upload. HA keeps the key in `.storage`, so it is in the backups too. After a factory reset or a new pairing, make a new profile. `script.coffee_order` takes `strength` (1–5) and `aroma`; an order without them works with Local down.

The official integration loads a drink's options (amount, milk, two cups) only when the selected drink changes or at its own start with the machine on. After an HA restart with the machine off they were missing for the drink already selected, so `script.coffee_reload_options` reloads the integration when the machine is ready and Local has an amount but the official one doesn't (`automations/coffee_machine.yaml`, at most every 30 min, and at the start of an order).

**Home Connect Alt** (Marketplace, its own developer app `home-connect-alt`) runs next to the official integration only for what that one lacks: the read-only strength and aroma sensors (`sensor.living_room_coffee_machine_strength_alt`, `_aroma_alt`, read only), the process phase and the Calc'n'Clean countdown, **Start / pause** of the drink selected on the machine (`button.living_room_coffee_machine_start_pause_alt`). Its entities end in `_alt` and have the `home-connect-alt` label; the ones that copy the official integration are disabled. Alt loads every program's options at startup, so it can hit the Home Connect limit (about 50 calls a minute, 1000 a day): `sensor.home_connect_status_alt` is then `BLOCKED` until Home Connect lets it in again. The drink names and their programs are in `custom_templates/coffee_machine.jinja`. **Make** and the voice assistant both go through `script.coffee_order` (drink, and optionally `amount_ml`, `milk` 90/80/70, `two_cups`, `strength`, `aroma`): it checks the request and answers at once, then `script.coffee_order_run` turns the machine on if needed, selects the drink, sets the options and starts it. When it can't (the machine isn't ready, an amount out of the drink's range), nothing is made and the `coffee_order` notification says why. The machine reports a drink's amount range and milk choices only while that drink is selected, so `sensor.coffee_drink_options` keeps what it saw for each drink; `script.coffee_options` reads it for the voice assistant, and a drink never selected yet has no known range until then. A machine that is off is turned on first and gets 3 min to rinse and be ready; a running drink is never replaced. When the last person leaves (`input_boolean.nobody_home`) or Vacation starts, the machine turns off; a drink or rinse that is running is let finish, plus 1 min, and someone back in that time keeps it on. The Maintenance tab shows Calc'n'Clean (the most urgent of its sensors, `custom_templates/coffee_machine.jinja`), beans, water and the drip tray. This machine has no separate descaling and cleaning programs; their alerts stay on.

**Robot vacuum** (Roborock Qrevo 5AE, the **Roborock** integration, added in the UI with the Roborock app's email and a code; Matter isn't used). The Hall tab has its status, start / pause, stop, dock and locate, the suction (`select.robot_vacuum_suction`), the cleaning mode, mop route and mop water, a button per room, also at the top of each room tab (`script.robot_clean_room`, finds the room by its name in the Roborock app, so a room renamed there needs its button changed too), and the map. `binary_sensor.robot_vacuum_in_the_living_room` is on while the robot is there. While it cleans the living room the blinds go up a bit (`config/automations/robot_blinds.yaml`): HA position 20, which is 80% in the Tuya app, by day with a slats reset. 15 min after it left or stopped, or at once when the job is done and it is docked, they do a Full close (2 h after sunset to 2 h after sunrise) or a Reset (the rest of the day). A fully open door blind is left alone, a blind that is already higher isn't lowered, and the scheduled blind moves are skipped meanwhile. Works on Vacation too. The map card shows `image.roborock_qrevo_5ae_map` (the map "Home" in the app). A new or renamed map makes a new entity: rename it to that ID in the UI.

## Arm mode

`input_boolean.arm_mode`, the button on the Security tab. A `Vacation` all-day event in `Home Assistant Events` turns it on when the event starts and off when it ends. The Vacation switch, Day off and the work calendar don't change it. Turned off by hand during a vacation, it stays off. Turned on by hand, it stays on until it is turned off, or until a Vacation event ends.

While it is on, `config/automations/security.yaml` sends a phone alert with the `🚨 ARM MODE:` title when the fridge or freezer door opens, or when a listed device changes: the TV, thermostats, towel heat, blinds, curtains, the coffee machine's power and the robot vacuum (any new state: cleaning, returning, docked…). The cube and the car aren't listed. Going unavailable and temperatures don't count. **Add new devices to its list.** It starts 2 minutes after Arm mode turns on, and again 2 minutes after an HA restart, so what Vacation itself turns off doesn't alert. Schedules still count: with Arm mode on by hand and no Vacation, a blind opening by its schedule sends an alert too.

## Maintenance

The Maintenance tab shows battery levels: phones and watches under Charge, devices with a battery to replace (Zigbee sensors) under Batteries, **add new battery devices there**, the fridge filter, the coffee machine's care and supplies, the robot vacuum's parts, errors and tanks (a tap on a part resets its count on the robot), and the car's fuel and odometer. The filter card counts 365 days from `input_datetime.fridge_filter_changed` (`config/packages/maintenance.yaml`), from 100% to 0%: green, yellow below 40%, red below 10%. The alert comes below 5%. Tap it and confirm after changing the filter. To enter an older date, use the Service data page (the Edit button in the Car column). The Samsung sensor next to it counts for a Samsung filter, so it's there only for comparison.

Car service rows count km and time from the last change and show the lower percentage, with the same colours. Tap one and confirm after a change: it saves today and the current odometer. Each card also shows the km and date of the last service. The odometer comes hours or days late, so correct the km on the Service data page if needed. The rules (km, days) are in `config/packages/maintenance.yaml`, and the `?` hints on the Maintenance tab repeat them, so change both, the formula in `config/custom_templates/car_parts.jinja`. Pads and discs are changed by condition, so they only show the km since the change. AdBlue shows the car's own range as a share of a full tank (15 000 km), and a tap saves its last service like the others. The data started as a copy of the Notion page `History and service`; they don't sync.

The Links tab holds links to outside pages. The Maintenance and Links tabs share the card, so a new link is a few lines in `config/dashboards/main.yaml`.

## Room temperatures

The bathroom thermostats' air sensors hang outside, by the doors, so they measure the bedroom (master) and the hall (guest). Tuya gives this only as the `current_temperature` attribute of the thermostat, so `config/packages/room_temperature.yaml` makes `sensor.bedroom_temperature` and `sensor.hall_temperature` from it. The thermostats stay in the bathrooms. A template sensor's area can only be set in the UI (it is kept in HA's state dir): **Settings → Entities → the sensor → ⚙ → Area**.

## Radiator valves

Four Sonoff TRV-ZBT valves over Zigbee2MQTT: two in the living room (`climate.living_room_balcony_trv`, `climate.living_room_kitchen_trv`), one in the bedroom and one in the office. They have the `trv` label. A valve sits on the radiator, so its own sensor reads warmer than the room. `config/automations/radiator_valves.yaml` sends the living room screen's temperature to both living room valves (`number.<valve>_external_temperature_input`). It sends on each change, every 15 min and when a valve is back online. A valve uses it only while its **Temperature sensor** select is `remote_temperature`. When the values stop coming it shows `remote_source_offline` and uses its own sensor until they come again. The bedroom valve uses the average of its own sensor and `sensor.bedroom_temperature` (the master thermostat's air sensor, whole degrees only). With `remote_temperature` a valve reports the sent value instead of its own, so the bedroom valve stays on `local_temperature` and HA sets its calibration to half the gap between the two. The office has no room sensor, so its valve uses its own.

HA keeps the valves in `heat` mode at the room's target (Room targets below). `auto` follows the schedule saved on the valve (`text.<valve>_weekly_schedule_<day>`) instead. The valves are on the Monitor tab and their batteries on the Maintenance tab. **Valve pin exercise** (`repo_radiator_valves_summer_exercise`, a switch on the Schedule and Climate tabs): on the last day of each month from May to September, at noon, every valve runs its calibration one after another, so a pin that stays closed all summer doesn't stick. **Radiator valve problem** tells when a valve reports a fault or a failed calibration for 15 min. **Device offline** covers them (about 26 h, they are battery devices), and **Radiator valve battery low** tells when one drops below 20 %.

## Room targets

Each room has a target temperature (`input_number.room_target_<room>`: `living_room`, `bedroom`, `office`, `master_bathroom`, `guest_bathroom`), on the Climate tab and on the room's tab. The Balcony and the Hall have none. They start at 22 °C. `config/automations/room_targets.yaml` does the rest:

- **Valves.** Every valve in the room gets the target as its setpoint in `heat` mode (manual), also when a valve comes back online. A valve that changes mode by itself (its button puts it in `auto`, its own schedule; the knob wakes it from off) goes straight back to `heat` at the target, or `off` in a paused room. Turning a valve's knob sets the room's target, so the other living room valve follows. It waits 5 s first: a valve that goes to `auto` reports its schedule's setpoint a second before the mode, and that is not the knob. For 2 min after HA sent a new setpoint (a target, the warm-up, the end of a Boost) a setpoint report counts as the sleepy valve taking it, not as the knob.
- **Bathrooms.** The floor warms when the room is more than 1 °C under the target, the floor and the towel heat when it is more than 2 °C under. They turn off when the room reaches the target. The guest bathroom reads the towel heater's sensor, which is warmer while the towel heats. A heater in a lease (the morning and evening schedules, the button) is left to the lease, and a schedule lease also takes a heater the target turned on. The target only turns off heaters it turned on itself (`input_boolean.room_target_on_<device>`), a heater turned on by hand runs until it is turned off by hand.
- **Night and morning targets** (Climate tab, General: `input_number.room_target_change_night` / `_morning`, −5 to +5 °C). They are added to every room's target, bathrooms too. Morning runs from 1 h before the wakeup (`sensor.first_wakeup`, a second alarm of the same morning doesn't move it) to 1 h after it (`binary_sensor.morning_warmup`). Night runs from 2 h after bedtime to the start of the morning (`binary_sensor.night_heating`). The heating works to `sensor.room_target_now_<room>` (5 to 30 °C), the inputs and the cards keep the set targets. Each has an off switch on the Climate and Schedule tabs (`input_boolean.room_target_change_night_paused` / `_morning_paused`); the hours of the other one stay the same. Not on Vacation. Every 15 min a valve whose setpoint differs gets it again.
- **Boost** (`script.room_boost`, next to each target), 2 h by default. Valve rooms: the valves' Timer mode at 30 °C, so fully open, then back to the target (their own Boost mode stops at 3 h); `timer.room_boost_<room>` keeps the end. Bathrooms: floor and towel heat in a lease. A tap while it runs ends it.
- **Boost, towel heat and floor warming length** (`input_number.boost_hours_<room>`, `input_number.heat_hours_towel_<bathroom>`, `input_number.heat_hours_floor_<bathroom>`, 1–6 h). The − / + on the card set the length before a start, or move the end of a run, so it lasts the new length from its start. After a run it goes back to 2 h. The schedules keep their own lengths (3 h).
- **Heating on/off** (Climate tab, `input_boolean.room_target_paused_<room>`). Paused, the room's valves are off and the bathroom target doesn't heat (a heater it turned on turns off). Leases and Boost still work. May 1st pauses every room, October 1st starts them all again.
- **Vacation.** The targets are saved (`input_text.room_targets_saved`) and all set to 18 °C. They come back when Vacation ends; for a calendar vacation already at the start of its last day, so the home is warm on return (not when days set by hand keep Vacation on longer). A target changed during Vacation is kept.

## Energy costs

The Energy tab shows the cost of each device, Climate (floors + towel heaters), all devices and the fixed charge, from the 1st of the month. It's an estimate: only the devices in HA's Energy list, most of them calculated by Powercalc, not measured. The fridge reports its own kWh, the washing machine and the dryer are measured by their SONOFF S60 plugs in the master bathroom (`sensor.washing_machine_energy` and `sensor.dryer_energy` copy the plugs' totals). The months stay in long-term statistics, the graphs under Compare devices read them.

The Energy tab has the same range buttons as the Wellness tab (`input_select.energy_range`, its own period, kept apart from Wellness). They also move HA's own energy graphs (`energy: true` on the nav card sets the period of the dashboard's energy collection). Power sensors shows the fridge and the two plugs: Day is the highest power of each 5 minutes, the longer ranges the highest of each day; the select picks one device or all. Compare devices draws daily kWh and cost bars for the picked range.

**Washing machine reminder** (`packages/laundry.yaml`, `automations/laundry.yaml`). `binary_sensor.washing_machine_running` is on while the plug reads more than 10 W (after 30 s) and goes off after 10 min at low power. A run of at least 15 min sets `sensor.washing_machine_finished` to the time the power went low, and the reminder goes to whoever is picked for it on the Notifications tab (by default a push to the Pixel and Natallia's iPhone and Telegram to both). It comes once more after 1 h, unless a new wash has started. A HA restart in that hour drops the second one. The Master bathroom and Maintenance tabs show Running or the last finish.

The Per kWh and Fixed fields on that tab are the prices. Enter gross prices, from the invoice. HA restores them after a restart, and they are in the backup with the rest of `/var/lib/home-assistant`. A new Per kWh price counts from that moment on, a new Fixed amount from the next month, and neither changes what was already counted. The whole Fixed amount is added on the 1st. It works only with one flat price (G11), not with day/night tariffs. A new device goes to `packages/energy_cost.yaml`, `dashboards/main.yaml`, the device list in `packages/voice_info.yaml` and HA's Energy list (Settings → Dashboards → Energy → Individual devices).

## Bluetooth recovery

If the Bluetooth chip hangs, the kernel resets it and it comes back under a new name (`hci0` → `hci1`). HA would keep scanning on the old one. A udev rule then reloads **only HA's Bluetooth integration** through the HA API (`home-assistant-bluetooth-recover.service`), so the rest of HA keeps running. HA finds the adapter again by its MAC address. It does nothing during boot or in HA's first 2 minutes. Check it with `just ssh journalctl -u home-assistant-bluetooth-recover`.

## Yeelight Cube Matrix

The integration lives in its own repo, [yeelight-cubematrix-ha](https://github.com/ARtoriouSs/yeelight-cubematrix-ha), and is installed and updated by HA's Marketplace (search "Yeelight Cube Matrix"), so it lands in the writable `/config/custom_components/cubematrix`; its tests run in that repo. Repo presets are in `config/cubematrix/*.yaml`, mounted at `/config/cubematrix`. The integration draws over the lamp's UDP session (outgoing to port 55444, replies on the same socket), so the firewall needs no extra rule.

**Quiet mode.** From bedtime to wakeup (`input_boolean.cube_night`, set by the schedule) and during Vacation, the cube shows only the `dot` preset (one green pixel) at 0%, which is in fact off. Frogs (hourly and button tap) and problem signs stop. Event animations (desk arrows, blinds, modes, TV play) still play through `script.cube_event` at 100%, and the brightness goes down to 0% again after them while the cube is still quiet. When quiet mode ends, a random frog comes at 100%. The steps are scripts: `script.cube_brightness_off` / `script.cube_brightness_on` (0% / 100%, also `switch.cube_bright`, the **Bright** toggle next to the cube's brightness on Overview), `script.cube_sleep` (the dot) and `script.cube_wake` (frogs). 0% is the raw brightness 1 of 255: HA shows it as 0%, and a real 0 would turn the light off. A wakeup missed while HA was down is not caught up: the cube stays dimmed until the next wakeup, or turn **Cube night** off by hand (Settings → Helpers).

## Update Home Assistant

`just ha-bump` (latest stable) or `just ha-bump 2026.11.0` → `just check` → `just deploy`. Roll back with `just rollback`.

## Debug

`ssh root@192.168.101.10 podman logs -f home-assistant`
