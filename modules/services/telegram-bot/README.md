# Telegram bot

A private bot for the two people of the house, plus short guest access. It talks to the same Claude as the voice assistant, sends server and home alerts, and takes files into the media inbox. No inbound port: the bot asks Telegram for updates (long polling) and works in private chats only.

| Part | What it does |
|---|---|
| `telegram-bot.service` | Chat, `/status`, `/file`, `/print`, `/guests`, guest approval. Listens on `127.0.0.1:8132` (not in the firewall) so HA can post alerts |
| `telegram-alert@<unit>` | Failure alert for a service, straight to Telegram. Works when HA and the bot are down |
| `telegram-alert-ok@<unit>` | "Works again" message after a failure |
| `ha-watchdog` (timer, every minute) | Alert when Home Assistant is down |
| `script.telegram_alert` | HA side: critical HA alerts also go to Telegram (`home-assistant/config/packages/telegram.yaml`) |

## Who can do what

Only the numeric Telegram ID counts. Handles and names are never used to decide anything.

| | owner | partner | guest | stranger |
|---|---|---|---|---|
| Chat with the assistant | yes | yes | yes | no |
| Photo or PDF with a question | yes | yes | yes | no |
| `/status` | yes | yes | no | no |
| `/file` (save a file to the inbox) | yes | yes | no | no |
| `/print`, `/print_color` (print a PDF, JPG or PNG) | yes | yes | no | no |
| `/guests` (guests and bans) | yes | no | no | no |

- The assistant gets the speaker's role, so each person has own memory: `person:owner`, `person:partner`, `guest:<id>`. See [voice](../voice/README.md#who-is-speaking).
- A message that HA can handle with a local phrase is answered by HA, without Claude.
- Files for the assistant: jpg, png, webp, pdf, up to 10 MB. Files for `/file`: up to 20 MB. They go to `/srv/media/inbox/<date>/` (group `media`, so the Samba share shows them).
- Voice messages (and audio files) go to the assistant as text, like a typed message. They use the same Whisper as HA's Russian pipeline (`frogswamp.voice.stt.port`), so Russian only. Up to 2 minutes. The bot doesn't show the transcript and answers in text.
- Reply to a notification: HA can name a script for a notification (`reply_script` of `script.send_notification`). A short reply to that message, like *готово*, *разгружено*, *уже всё разгрузила*, *ок* or 👍, runs the script and the bot confirms. Anything longer goes to the assistant as usual. Only the scripts in `replies.py` (`SCRIPTS`) can be named; now `script.laundry_unloaded` for the washing machine and dryer reminders and `script.balcony_hot_plate_taken` for the hot plate on the balcony one (*забрал*, *занесла плитку домой*). The message ids are kept 2 days in `/var/lib/telegram-bot/replies.json`, so a restart doesn't lose them.
- To save a voice message, reply `/file` to it: the Telegram app can't add a caption to a recorded voice. A reply `/file` works for any file message of your own.
- Printing: `/print` prints black and white, `/print_color` prints in color (a typed `/print-color` works too; Telegram allows no `-` in the command menu). Put the command in the caption of a PDF, JPG or PNG, or reply with it to your own message with the file. In an album the caption is on one item only, and the command applies to every item of it. Up to 20 MB. When HA says `sensor.office_printer` is `unavailable`, the bot answers *Принтер не в сети* and prints nothing; when HA doesn't answer, it prints anyway. The job goes to the local CUPS queue `tango` ([printing.nix](../printing.nix)): CUPS listens on localhost only, keeps no documents after printing, and drops a job when the printer doesn't answer for 2 minutes (`contimeout=120` with `printer-error-policy=abort-job`), so nothing prints hours later.
- Bot texts are in Russian, except the `/status` report, which is in English.

## Guests

1. A stranger writes to the bot. The owner gets the name, the first text and the buttons to approve or decline.
2. While Guests is on in HA, *Одобрить до …* opens access until the mode ends. With the mode off, no end set or HA not answering, the owner picks 1, 2, 3 or 7 days (of 24 h). The end is fixed at the tap: changing the mode later doesn't move it. *Отклонить*: the person is banned, the bot ignores them.
3. `/guests` lists guests and bans, with buttons to close access or unban.

Limits: one open request per stranger, a request expires after 3 days, at most 5 new requests per hour in total. The state is in `/var/lib/telegram-bot/access.json`; a broken file is moved to `access.json.bad` and the bot starts with no guests. The owner and the partner can't be guests or banned.

**What a guest can do.** The assistant gives a guest the guest scope (see [voice](../voice/README.md#scopes)): guest mode, the living room blinds, the TV and movie mode, the PS5, all temperature and humidity sensors, air quality and the weather, music and Spotify, YouTube, the lights in the office, living room, hall, balcony and guest bathroom, the guest bathroom's floor warming and towel heater, web search, and timers and reminders up to 24 hours ahead (they push to the owner's phone). Nothing about wellness, food, the car, energy, the calendar or the lists. The home's address and town are in every prompt, guests' too, and that is fine. `/status`, `/file`, `/print` and `/guests` are closed to guests. The partner has everything except food and wellness data. The approval request lists the guest's rights in one line.

These are rules for Claude plus blocked tools, not hard security: a stubborn guest may talk Claude past a rule that only the prompt guards. HA's local phrases are not scoped at all, so a guest can still run them (the balcony door, floor heating in both bathrooms).

## Alerts

- **Services.** A failed unit in `frogswamp.telegram.alertUnits` sends the owner the last journal lines. At most one failure alert per unit per 6 hours, also when the unit keeps crashing and coming back. After an alert that was sent, `telegram-alert-ok@` says once that the unit runs again. State: `/var/lib/telegram-alert/<unit>.alerted` (time of the last alert) and `<unit>.open` (a "works again" message is owed). media-provision retries every 30 s and alerts only when it gives up, after 5 failed tries in 10 min. Default list: media-janitor, media-provision, podman-home-assistant, voice-bridge, voice-agent-state, zigbee2mqtt, mosquitto, telegram-bot, football and the restic jobs that are on. A name that no module defines fails the build.
- **Home Assistant down.** `ha-watchdog` alerts after 10 min of no answer. `/status` then shows since when HA is down, from the watchdog's `ha.down_since`. It stays quiet for 10 min after boot and while the container is starting or stopping.
- **From HA.** `script.telegram_alert` with an `audience`: `admin` (owner), `partner`, `guest` (every guest whose access is active), a list of these (each person gets it once), or the older `home` (owner and partner) and `system` (owner). HA picks the audience from the Notifications tab, through `script.send_notification`. A bot outage never fails the HA automation that called it.

## Setup, once

Do the steps in this order. The deploy needs the secrets, and the bot can't write to anyone first.

1. Telegram, chat with `@BotFather`: `/newbot`, keep the token. Then `/setjoingroups` for this bot → **Disable**, so nobody can add it to a group.
2. Each of the two people sends any message to `@userinfobot` and keeps the numeric ID.
3. `just secrets`, add the block below. **Quote the IDs**: sops-nix rejects numbers (`the value of key 'telegram' is not a string`).
   ```yaml
   telegram:
     bot_token: "<token>"
     owner_id: "<number>"
     partner_id: "<number>"
   ```
4. `just deploy`.
5. Both people open the bot and send `/start`. The owner then tries `/status`, a chat message, a voice message, a photo, `/file`, `/print` and a test alert from HA (*Developer tools → Actions → `script.telegram_alert`*).

The bot's HA token is the existing `voice/ha_token`, so there is no new token. A new token or ID needs `just deploy`: the service restarts when its secrets change.

## Safety

- Tokens and IDs are in sops only. The repo is public.
- The API URL contains the token, so the logs have method names and error classes only. Message text is logged only with `frogswamp.telegram.debugLog = true`.
- The service runs with `DynamicUser`, no capabilities, `ProtectSystem=strict`. HA's state, `/run/secrets` and `/etc/nixos` are hidden from it. It writes only to its state folder and the inbox.
- It reaches the voice bridge as a member of group `voice-bridge`.
- Private chats only. With `/setjoingroups` disabled (setup step 1) nobody can add the bot to a group. A channel admin can still add it to a channel, and a group it was in before stays possible, so the bot leaves any group or channel at once: when it is added (`my_chat_member`), on a channel post, or on the first group message. It never answers there.

## Logs

- Bot: `just ssh journalctl -u telegram-bot`
- Alerts: `just ssh journalctl -u 'telegram-alert*'`
- Watchdog: `just ssh journalctl -u ha-watchdog`

## Tests

`modules/services/telegram-bot/test_*.py` are unit tests; the VM tests in `/tests` run the bot against a fake Telegram. Both run with `just check`.
