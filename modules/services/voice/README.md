# Voice assistant

Talk to the home in Russian (English names inside Russian speech work too). Speech-to-text and text-to-speech run on the server. Simple home commands are handled by Home Assistant itself in about a second. Everything else (questions, chat, games, music, anything HA doesn't know) goes as **text** to Claude, which runs headless on the Claude subscription.

| Part | Where | What it does |
|---|---|---|
| Whisper (STT) | `127.0.0.1:10300` | Speech → text. `auto` model: GigaAM for Russian. The Telegram bot uses it too, for voice messages |
| `voice-recorder` | `127.0.0.1:10301`, HTTP `10302` | Saves voice samples in recording mode only, see *Voice samples* |
| Silero (TTS) | `127.0.0.1:10202`, `wyoming-silero` | Text → speech, voice aidar. Model `v5_6_ru` (CC BY-NC, home use only) |
| Local phrases | `home-assistant/config/custom_sentences/{ru,en}/voice.yaml` | Blinds, curtains, heating, room temperature without Claude (English ones only for typed Assist) |
| `claude_bridge` | HA custom integration (conversation entity *Claude*) | Hands the text and the turns HA handled itself to the bridge |
| `voice-bridge` | Unix socket `/run/voice-agent/bridge.sock` (0660, group `voice-bridge`, so the Telegram bot can use it), systemd, static user `voice-agent` | Runs `claude -p` with HA's MCP server, keeps the session |
| Music Assistant | http://192.168.101.10:8095 | Spotify (librespot) on `media_player.tv_music` |

```
phone / Voice PE ─ wake word ─▶ HA pipeline ─▶ Whisper ─▶ local phrase? ── yes ─▶ HA does it
                                                              │ no
                                                              ▼
                                   claude_bridge ─▶ voice-bridge ─▶ claude -p ─▶ HA MCP (exposed entities only)
                                                                           └──▶ web search / pages from results
                                   answer text ─▶ Silero ─▶ speaker
```

## What leaves the house

- Only the **text** of a request after the wake word, and only when HA can't handle it locally. No audio, nothing without the wake word.
- Claude's web searches, and pages it opens from its own search results.
- Nothing about the home is meant to go to the web, see the rules below. The one exception is the home location, which Claude may put in searches that need a place (weather, routes, shops nearby).

## Safety rules and how they are kept

| Rule | How |
|---|---|
| Only exposed entities | HA MCP uses the non-admin, local-only user `voice-agent`; Assist sees exposed entities only, "expose new entities" is off |
| No automations, scripts or scenes edited | No such tools in the Assist API; the prompt says it can't |
| Voice jobs stay one-shot and small | Claude only fills in a job form; fixed code in `claude_bridge/jobs.py` refuses unknown types, entities that aren't exposed, heaters outside the lease scripts, locks, the alarm, blinds, scripts and automations. At most 50 jobs, leases up to 6 h, expiry up to 30 days |
| No device changes the owner didn't ask for | Prompt: only the newest request, never repeat earlier actions |
| Read only: Zigbee bridge, car, qBittorrent, phone | Only sensors of these are exposed (Zigbee bridge: connection state and version). Integrations can add tools to the Assist API past exposure (VW Group Connect adds Škoda ones), so the hook `web_guard.py home` allows HA tools of known integrations only (`HA_INTEGRATIONS`); add a new one there on purpose |
| Never "Tuya mode" / "Home Assistant mode" | Not exposed, and named in the prompt |
| No home data or credentials on the web | `WebFetch` only for URLs from the session's own `WebSearch` results (hook `web_guard.py fetch`). No http/ftp/rtsp links in any HA tool call, so Music Assistant can't be made to fetch one (`play_music` checks it too). The prompt forbids home or owner data in search text. Both hooks block on any error |
| Web pages can't steer the home | After Claude read the web in a request, HA control tools are blocked until the owner's next request; reading the home stays allowed. After *YouTube search* only *Play YouTube video* is allowed |
| Files can't steer the home | In a request with a photo or PDF, HA control tools are blocked until the next request (`VOICE_ATTACHMENT` from the bridge, checked by `web_guard.py home`). Reading the home and *Log food* stay allowed |
| Tokens stay secret | sops → `LoadCredential`, passed to Claude by env only; no token in the Nix store, a command line or the log. HA's state and `/run/secrets` are hidden from the service |
| Nothing else on the server can ask Claude | The bridge has no TCP port: its socket folder is `0750` and the socket `0660`, so only the service user, group `voice-bridge` (the Telegram bot) and root (HA's container mounts it as `/run/voice-bridge`) can open it |
| No local tools | `Bash`, `Edit`, `Write`, `NotebookEdit`, `Read`, `Glob`, `Grep`, `Task`, `Agent` are denied; the unit has the usual systemd hardening (`ProtectProc`, no capabilities, private devices) |
| HA gets an answer in time | The bridge's 40 s budget includes waiting for a busy session; a failed or timed-out request is never run again, only a lost session is retried |
| An error says what really happened | `ERROR_SPEECH` in `bridge.py`, by `BackendError.kind`: Claude unavailable, usage limit, out of time, busy, empty answer, or a fault of the assistant itself. The log line has `kind=`. HA speaks its own sentence only when the bridge doesn't answer (`claude_bridge/const.py`), Telegram sends the bridge's sentence |

The journal has metadata only (language, ok, time). `frogswamp.voice.debugLog = true` also logs the text.

## Exposure and aliases

Exposed: all devices and scenes, except "Tuya mode", "Home Assistant mode", automations, schedules, the desk "(copy)" scenes and service entities; read-only sensors as above. Since 2026-12-15 also, read only unless named:

- both people and `sensor.natallia_distance_from_home`
- the scripts *Room targets: set a target*, *Boost* and *start a Boost*; guests can't use them

Read through the tools below instead of exposed sensors, so `GetLiveContext` stays small (about 20k characters on 2026-12-16, 74k before): the device monitors and batteries, the room targets and heating hours, the car, the robot vacuum, car parts and other maintenance, power and energy. What the tools read needn't be exposed.

The wellness sensors are not exposed: *Wellness data* gives the owner the same, and it is blocked for the partner and guests. An exposed sensor can't be blocked per speaker, `GetLiveContext` shows it to everyone. The bulk sensors above have no aliases. Left out to save tokens: the car's door, window, oil copies and integration-status sensors, the robot vacuum's totals and dock switches, most Pixel 7 sensors, the fridge's energy details, qBittorrent's counters, each blind's power and the router speeds.

Every exposed entity has Russian aliases, often also English ones (*Settings → Voice assistants → Expose*, or the entity's *Voice assistants* tab). Areas have Russian aliases too (Гостиная, Спальня, Прихожая, …).

- In HA 2026.10 an alias list must keep its empty (`null`) entry: it stands for the entity's own name. Setting aliases through the API without it makes the name stop matching.
- The TV music player and `script.play_music` have no "Музыка" / "включить музыку" alias on purpose: "включи музыку" should go to Claude, which picks something to play, not turn on an empty player.
- HA's system language is English (entity names come from it); the Russian pipeline has its own language.

## Local phrases

| Russian | English | Does |
|---|---|---|
| открой / подними / сбрось жалюзи | open / raise / reset the blinds | script *Blinds: full close + open* |
| закрой / опусти жалюзи [полностью] | close / lower the blinds [all the way] | script *Blinds: full close* |
| открой дверь / проход на балкон | open the balcony door | script *Blinds: open door* |
| закрой дверь / проход на балкон | close the balcony door | script *Blinds: close door, slats open* |
| балкон / дверь | balcony / door | script *Blinds: toggle balcony*, like the button |
| жалюзи | blinds | script *Blinds: full close at night, Reset by day*: Full close at night (`binary_sensor.blinds_night`: 2 h after sunset to 1 h after sunrise), Reset (full close + open) the rest of the day |
| открой / закрой шторы | open / close the curtains | scenes *Curtains - open / close* |
| включи / выключи тёплый пол в гостевом санузле … | turn on / off the floor heating in the guest bathroom … | on: `script.heat_by_voice`, off: the guest or master thermostat |
| [сделай] [сильно / намного / очень] тише (громче) | make it [much] quieter (louder) | script *TV volume steps* on the living room TV, 0.5 s apart: 7 steps, with сильно / намного / очень 15; one step is too little to hear |
| включи / выключи полотенцесушитель в … | turn on / off the towel heater in the … | on: `script.heat_by_voice`, off: guest towel heat or master relay |
| стиралка / сушилка разгружена, я разгрузил стиралку, достала бельё | the washing machine is unloaded, I unloaded the dryer | script *Laundry: unloaded*: both machines, no second reminder |
| прочитай / проверь сообщения, есть новые сообщения; прочитай последнее сообщение; очисти сообщения | read my messages; read the last message; clear the messages | the Satellite1's inbox: all unread, the last one, or all marked as read in silence |
| какая температура в спальне / прихожей | what's the temperature in the bedroom / hall | answers from `sensor.room_temperature_bedroom` / `sensor.room_temperature_hall` |

Heat turns on for 2 h. "на час", "на полтора часа", "на 3 часа" ("for 3 hours") set the length, "без ограничения по времени", "без таймера", "пока не выключу" ("without a time limit") turn it on without a lease. A length that isn't in the `heat_minutes` list goes to Claude, which makes a voice job. Without a length a longer lease that is running stays; a length that is said is exact.

One named blind ("открой левые жалюзи", "open the left blind") stays with HA's built-in phrases. The actions are in `config/packages/voice_intents.yaml`; each phrase file sets a `lang` slot so the reply comes in the same language. `nix build .#checks.x86_64-linux.test-ha-custom-sentences` checks every phrase and reply.

## Silero

- Livelier Russian than Piper (used before 2026-11-12): automatic stress, questions and emphasis. First audio after about 0.6 s, a 13 s answer is ready in 1.3 s on the N100, about 600 MB of memory.
- Silero reads only Cyrillic words. The prompt asks Claude to write foreign names in Cyrillic as a Russian says them (Имэджин Драгонс). `silero/ru_text.py` writes numbers, decimals, times, units (°C, %, km, zł, kWh) and Latin words (Polish street names) out in Russian first, drops markdown, links and emoji, and splits the text into sentences, which are spoken one by one.
- The model file is a torch package with Silero's own Python code, pinned by hash. The service has no network except localhost, no writable paths except its cache, no access to `/var/lib` or secrets, and a 3 GB memory limit.
- Voices: aidar, eugene (male), baya, kseniya, xenia (female). The pipeline sets the voice; `frogswamp.voice.silero.voice` is the default. Piper was removed to save memory; to bring it back, re-add `services.wyoming.piper.servers.ru` and pick it in the pipeline.

## Speaking while Claude writes

- `sentences.py` cuts Claude's text into cleaned sentences (no links, markdown or sources list, 600 characters at most), the bridge sends each one at once, HA passes it on and Silero speaks it. HA starts early only after 60 characters, a shorter answer is spoken when it is complete.
- When Claude fails after the first sentence, the speaker hears «Ответ оборвался, что-то сломалось». When HA hangs up (the speaker was interrupted), the bridge stops Claude.
- The bridge logs the times from the start of `claude`: `spawn` (first event), `first_text`, then the whole answer.

### Claude waits for the question

- After each streamed answer the bridge starts the next `claude` process for that session (`warm.py`). It has read the session and connected to HA's tools before the question comes.
- It serves one question, and only with exactly the same speaker, rules and session. A message to the same session from Telegram drops it, as it hasn't read that message.
- At most 2 wait (about 250 MB each), each is started anew after 10 minutes, and the morning's session reset ends them. The first question after that or after a restart starts Claude as before.
- One that lost HA's tools or died is dropped, and the question goes to a new process. Once a process has begun, nothing is asked twice.
- `ENABLE_TOOL_SEARCH=false`: Claude gets HA's tools with the prompt, else it spends its first step on searching for them.

## Listening after an answer

- After every answer a satellite listens again without the wake word: 5 seconds, or 10 when the answer ends with a question. Who starts to speak in time can finish; a pause of 2 seconds ends the reply. After 10 such rounds in a row the wake word is needed, so a TV can't talk to Claude forever.
- HA has no setting for this. `claude_bridge/listening_ha.py` wraps its voice pipeline; `just ha-check` tests it against the pinned HA image, so run it after `just ha-bump`.
- The end of speech is found twice: by HA's speech detector (0.7 s after the wake word, 2 s in a reply) and by loudness (2 s of quiet), because the detector once missed the end and listened for 15 s.
- «Через час напомни …» goes to Claude's voice jobs. HA's own phrase would run «напомни …» as a command an hour later, with nobody to hear the answer.
- Each listening leaves one line of numbers in HA's log (`listened=… speech=… peak=… clipped=…`), no sound and no words. Gain doesn't help recognition: speech 44 dB quieter was recognised as well (tested 2026-12-29).

## Music

- *Play music* (`script.play_music`) searches Music Assistant for the given type (playlist, artist, album or track), takes the exact name or else the first result, and returns what it started. Without a type Music Assistant takes the closest match of any kind: "New Year playlist" was one ABBA song.
- *Like the song* (`script.like_song`) presses Music Assistant's favorite button of the player with music. Music Assistant then saves the song to Liked Songs of its one Spotify account, whoever asks. Blocked for guests.

## The action button

The right button (O) of the Satellite1. One press belongs to the firmware: turn off a ringing timer, stop the assistant or an announcement, pause the music, else listen. The rest is in `home-assistant/config/automations/voice_button.yaml`:

| Press | Music plays on the Satellite1 | No music |
|---|---|---|
| Double | next track | In bed on or off |
| Triple | previous track | find a phone |
| Long (1 s) | Music time on or off | TV mode on or off (off leaves the TV on) |

- **Find a phone** (`config/packages/voice_button.yaml`): rings Alexander's Pixel through its alarm sound for a minute at most (it also says «Я здесь!» twice at full volume), until «Нашёлся» on it or another triple press. A second triple press within 10 s rings Natallia's iPhone instead, as a critical alert, which the HA app on it has to be allowed to send.
- **In bed**: outside the late evening (Times on the Schedules tab, from 2 h before the planned bedtime to the wakeup) it says «Ещё рано» and does nothing, in it «Спокойной ночи», and «Доброе утро» when it was on.
- Held for 10 s it warns about a factory reset, at 22 s it does one.
- In recording mode only the single press works.

## Voice samples

For telling voices apart, noticing a whisper and the wake word "Клод Саныч" (stage 2, not built yet): **Record voice samples** in the Assistant fold of the Light & media tab.

- `voice-recorder` (`recorder/recorder.py`): a speech-to-text server on `127.0.0.1:10301` that recognises nothing. It saves the sound and answers with an empty text, so no command runs. HTTP on `127.0.0.1:10302`: `/status`, `/start`, `/stop`, `/undo`.
- It saves only in recording mode, which ends after 15 minutes without a sample and after a restart of HA or the service.
- Recording mode puts the Satellite1 on the **Recording** pipeline (made in the UI: speech-to-text `voice-recorder`, no speech) and back (`home-assistant/config/packages/voice_recording.yaml`, `automations/voice_recording.yaml`). Off, the recorder isn't in the assistant's way at all.
- 57 samples per person (`recorder/phrases.json`): 30 normal phrases, 15 whispered, 12 with the wake word 5 times. Too short, too quiet or clipped ones are asked again.
- They are in `/var/lib/private/voice-samples/<owner|partner>/`, readable by root and the service only, never in the repo, a cloud or the backup. Delete them with `rm` there.

## Jobs, timers and reminders

One-shot "do X when Y" by voice: "когда я вернусь, включи тёплые полы на 2 часа", "включи полотенцесушитель на час", "поставь таймер на 10 минут", "напомни через час…". Design: `docs/superpowers/specs/2026-11-19-voice-jobs-design.md`.

- A job is JSON from Claude: `arm_when` (optional), `run_when`, `do`, `expires_in_min` (24 h by default, at most 30 days). Conditions: person, state, changed, numeric, time, time_window, room_presence. Actions: heat, turn_on (with `minutes` = a lease that turns it off), turn_off, set_temperature, notify, announce, alarm, coffee (one per job, through `script.coffee_order`). A new type is one parser and one checker in `claude_bridge/jobs.py`, plus a line in the prompt
- `entity_id` in a job may be an entity's name or alias: Claude's tools show it names without IDs. Only a full name counts; otherwise the error lists close names with their IDs
- "Когда вернусь" first waits for the person to be away for 10 min, so the current presence and the door opening on the way out don't count
- The engine (`claude_bridge/scheduler.py`) keeps jobs and leases in HA's `.storage/claude_bridge.jobs`. After a restart, leases that ended meanwhile are turned off at once and old jobs expire. A job is marked done before its actions run, so it never runs twice
- Heater runs go through `script.heat_lease` with `force` (like the button), so their end, retries and pushes are the timed-heat ones. 2 h if no time is said; `minutes: 0` is a run without an end (`script.heat_no_end`), only when the speaker asks for it
- Every run sends a notification with the details; an expired job and a lease that won't turn off do too. Timers and reminders are only that notification. It goes through `script.send_notification`, row *Voice job* on the Notifications tab, or *Voice job (partner)* when the partner asked (Claude sets `asked_by: partner` from the Speaking line)
- `announce` is said by the Satellite1 (without an area, by every satellite). `room_presence` works in the living room, with the Satellite1's radar
- At night the Satellite1 goes to 25 % volume (`automations/voice_satellite.yaml`) and says no notifications but a water leak; it still answers, and still says timers and reminders. In the morning it gets its volume back
- "Поставь таймер на 10 минут" said to the Satellite1 is not a job but HA's own timer: it rings there until "stop" or a button, and is lost when HA restarts. The same goes for "выключи телевизор через 30 минут". Other timers and reminders said there are jobs that push and are said aloud. On the phone and the dashboard timers are still jobs
- Claude uses three scripts in `home-assistant/config/packages/voice_jobs.yaml`: *Add voice job*, *Voice jobs* (read only), *Cancel voice job*. They have to be exposed to Assist once, with aliases (Добавить задание, Задания, Отменить задание)
- `sensor.voice_jobs`: active job count; attributes `jobs`, `recent`, `leases`, `alarms`. The Schedule tab shows them, with a tap to cancel
- The **Announce** card (Assistant fold, Light & media tab, not on the Guest view) says a text on the Satellite1: now, at a time or after a delay up to 24 h (`script.announce` in `home-assistant/config/packages/voice_satellite.yaml`, dialog in `www/announce-dialog.js`). Later ones are voice jobs, so they are listed here and count toward the 10

## Inbox

Notifications that wait on the Satellite1 until someone asks (`home-assistant/config/packages/satellite_inbox.yaml`). Nothing reminds of them but a green LED on its ring for each unread one (12 at most, between the yellow ones of the waiting jobs).

- What gets there: rows with **Inbox** on the Notifications tab, rows with **Say** that aren't spoken because nobody is home or because guest mode is on and the row has no **Guests**, and spoken timers and reminders of Claude while nobody is home (they are said too). The mute of the voice notifications doesn't stop the Inbox boxes, Mute all does
- "Прочитай сообщения" reads all unread ones with their time, the oldest first, and marks them as read. "Прочитай последнее сообщение" reads the newest one, or repeats the last one when all are read. "Очисти сообщения" marks all as read in silence. Claude has the same three as tools for freer phrases; guests can't use them
- The **Inbox** card (Assistant fold, Light & media tab, not on the Guest view) opens the unread messages, each with a button to mark it as read, and the read ones as the history (`www/inbox-dialog.js`)
- `sensor.satellite_inbox`: how many are unread; `items` has them with the last 50 read ones. A message with the tag of an older one replaces it, like on the phone

## Alarm clock

"Поставь будильник на 7:30", "разбуди меня через час". An alarm is a voice job with the action `alarm`: one time and nothing else. When HA was down at that time, it still rings up to 15 minutes late. Between midnight and 05:00 "завтра" is the morning that comes: the engine refuses an alarm for the next calendar day until Claude confirms that day.

- `script.satellite_alarm` (`home-assistant/config/packages/voice_alarm.yaml`): a push with **Выключить** and **Ещё 10 минут**, then the Satellite1 says «Пора просыпаться!» (05:00 to 12:00) or «Будильник!» and plays a melody of 57 s, which gets louder for the first 25 s. With the Satellite1 offline, or when it fails to play, the phone rings through its alarm sound instead
- It stops with "stop", the wake word, the Satellite1's button or the push. HA's own stop doesn't reach an announcement, so `script.satellite_alarm_stop` plays 0.3 s of silence, which replaces it
- **Snooze**: within 15 minutes after it rang, "ещё 10 минут", "отложи на 20 минут", "дай поспать" (1 to 60 minutes, 10 when not said). `conversation.py` answers that without Claude, who doesn't know that it rang; anything longer or less clear goes to Claude. A second snooze replaces the first
- It has its own volume (70 % until set) and puts the old one back, also after a restart in the middle. The mute switches of the Notifications tab don't silence it
- The melodies are made at build time by `home-assistant/alarm_melodies.py`. A new one is a function there and an option of `input_select.satellite_alarm_melody`
- Melody, volume, the next alarm and a test are in the Assistant fold of the Light & media tab. The living room blinds open at it, see [Schedule](../home-assistant/docs/schedule.md)

## Coffee

"Сделай флэт уайт", "большой капучино, поменьше молока", "в 7:30 сделай эспрессо". Claude uses two scripts from `home-assistant/config/scripts/coffee_machine.yaml`, exposed to Assist: *Make coffee* (`script.coffee_order`: drink, optional amount, milk 90/80/70 %, two cups, strength 1–5, aroma) and the read-only *Coffee options* (a drink's amount range and milk choices, learned by `sensor.coffee_drink_options` when the drink was last selected on the machine). It names the choices when it asks, doesn't ask about the cup, and leaves out settings nobody asked for. *Make coffee* answers at once and the machine makes the drink in the background; a failure comes as the `coffee_order` notification. Strength and aroma of the drink selected on the machine: the two Home Connect Local selects are exposed for reading, *Coffee drink settings* (`script.coffee_taste`) sets them, the amount, the milk and two cups without making a drink. Voice jobs take them too. Guests may order drinks, not cleaning.

When the owner orders a coffee (HA app, Telegram, later a recognised voice: all come as `Speaking: … (owner)`), Claude starts it first and then asks whether to log it. After a yes it reads the machine's real amount and milk from *Coffee options* (`set_now`) and calls *Log food*. The partner, guests and unknown voices aren't asked, coffees in voice jobs neither.

Also exposed: `switch.living_room_coffee_machine_power`, `button.living_room_coffee_machine_start_pause_alt` and `button.living_room_coffee_machine_stop_program` (act on the drink selected on the machine), *Select coffee drink* (`script.coffee_select`, sets the picker, the machine gets it once on and ready), *Coffee machine milk system rinse* and *Coffee machine Calc'n'Clean* (all three in the guest `deny` of `scopes.nix`). The rinse at a remote power on is skipped by a setting in the Home Connect app (see the home-assistant README). Later or conditional coffee is a voice job with the `coffee` action.

## Robot vacuum

"Пропылесось офис", "убери квартиру", "робот, на базу", "поставь больше воды", "где пылесос?". Three scripts from `home-assistant/config/scripts/robot_vacuum.yaml`, exposed to Assist: *Robot vacuum: clean a room*, *Robot vacuum: control* (start, pause, stop, return_to_base, locate) and *Robot vacuum: settings* (suction, cleaning mode, mop water, mop route). All three are in the guest `deny` of `scopes.nix`. The info sensors (status, room, battery, progress, errors, tanks, parts, totals, Do Not Disturb hours) and the four selects are exposed for reading. The Do Not Disturb switch and the dock's dust emptying, mop washing and mop drying switches can also be switched (for guests only the prompt rules guard these). `vacuum.roborock_qrevo_5ae` itself isn't: it would add HA's own vacuum tools, which `web_guard.py` blocks.

## YouTube on the TV

"Включи на ютубе <что-то>": Claude calls *YouTube search* (`script.youtube_search`, read only), picks a video and calls *Play YouTube video* (`script.youtube_play`). Both are in `home-assistant/config/packages/voice_youtube.yaml`.

- Search: YouTube Data API v3 `search.list` through `rest_command.youtube_search`, 5 results, key in the `X-Goog-Api-Key` header. Only the search text leaves the house. One search costs 100 of the 10 000 free units a day, so about 100 searches a day
- Play: turns the TV on with `remote.living_room_philips_tv` if it's off (a cast to a TV that is off failed once with HTTP 500), then casts with `media_player.play_media` (`cast`, `{"app_name": "youtube", "media_id": …}`) to `media_player.philips_tv_google_cast`, waits up to 15 s for the TV to report the video and tries once more
- The video plays under whichever YouTube profile is open on the TV. A Cast session has no Google account and nothing can switch the profile, so the history and recommendations go to that profile
- Web guard: titles in search results are web text, so after *YouTube search* the only control in that request is *Play YouTube video*. After a web search it's blocked like any control

Setup, once:
1. Google Cloud project `frogswamp` (the one nutrition-sync uses): enable **YouTube Data API v3**, https://console.cloud.google.com/apis/library/youtube.googleapis.com
2. https://console.cloud.google.com/apis/credentials → **Create credentials → API key**. Name it e.g. `ha-youtube`. Under **API restrictions** pick *Restrict key* → *YouTube Data API v3* only. No OAuth scope or login is needed, the key only searches public videos
3. `just secrets`, add the line `youtube_api_key: <key>` inside the `home_assistant/secrets_yaml` block. **Do this before the deploy**: HA doesn't start its config with a missing `!secret`
4. `just deploy`, then expose *YouTube search* and *Play YouTube video* to Assist (*Settings → Voice assistants → Expose*) with aliases (Поиск на ютубе, Включить видео на ютубе)

## Movies and shows on the TV

"Включи «Один дома»", "включи «Шерлок»", "включи «Шерлок», четвёртый сезон, вторая серия": Claude calls *TV library search* (`script.tv_library_search`, read only), then *Play on TV* (`script.tv_library_play`). Both are in `home-assistant/config/packages/voice_tv_library.yaml`, the result shaping in `custom_templates/tv_library.jinja`.

- Search: Jellyfin's `/Items` on localhost, nothing leaves the house. A movie that is there twice right after an import comes back once, as the library copy; an unmatched download (torrent name) with the same title and year as a library title is left out too. Titles are in English or Russian, so Claude tries the other language once
- A show without an episode (with or without a season): the last watched or started episode by the owner's Jellyfin last played date decides. Watched, or at 70 % or more: the next one. Under 70 %: that one again. Nothing watched: the first. Specials, extras and episodes Jellyfin only knows of (not on disk) are never picked
- Play: *Play on TV* answers at once (the voice request has 40 s in all) and starts *Play on TV (background)* (`script.tv_library_play_run`). That one wakes the TV (`remote.living_room_philips_tv`), opens Kodi through ADB (`media_player.living_room_philips_tv_adb`, `am start` with Kodi's launcher intent, also when Kodi runs, so it comes to the front; once more after 10 s), stops what Kodi plays, waits for `media_player.hall_kodi` and plays through the Kodi Jellyfin add-on (`plugin://plugin.video.jellyfin/…`), so watched status and resume stay in Jellyfin. Without ADB it plays when Kodi is already open. With the TV on and Kodi closed and no ADB it answers "Open Kodi and ask again" at once; anything that fails later comes as the *Library title didn't play* notification (Notifications tab, Light & media). It waits 2 min for playback, because the add-on may first ask "Resume / Start from the beginning" on the TV
- Web guard: unmatched downloads keep their torrent file names, so after *TV library search* the only control in that request is *Play on TV*
- Guests may use it

Setup, once: the HA secret `jellyfin_authorization` (`MediaBrowser Token="<jellyfin/api_key>"` in the `home_assistant/secrets_yaml` block), the Kodi and Android Debug Bridge integrations (README [4. TV set up](../../../README.md#4-tv-set-up)), then expose *TV library search* and *Play on TV* to Assist with aliases (Поиск фильмов, Включить на телевизоре).

## Downloads by voice

"Скачай «Дюна»", "закачай второй сезон «Шерлока»": Claude calls *Seerr search* (`script.seerr_search`, read only), then *Request download* (`script.seerr_request`). Both are in `home-assistant/config/packages/voice_seerr.yaml`, the result shaping in `custom_templates/seerr.jinja`.

- Search: Seerr's `/api/v1/search` on localhost (Seerr asks TMDB). People are left out, at most 5 hits with their status (in library, downloading, requested…). `best` is the first released hit with the asked title, else the first released one, so an unreleased sequel Seerr ranks first isn't picked
- Request: `POST /api/v1/request` with Seerr's API key (the admin, so it's approved at once), Seerr sends it to Radarr or Sonarr. A show gets the named season or season 1. A title requested before answers ok with already
- Claude never asks which one; guests may use it
- Web guard: titles come from TMDB, so after *Seerr search* the only control in that request is *Request download*

Setup, once: the HA secret `seerr_api_key` (the value of `arr/seer_api_key`) in the `home_assistant/secrets_yaml` block, then expose *Seerr search* and *Request download* to Assist with aliases.

## Who is speaking

The bridge runs as the static user `voice-agent` (group `voice-bridge`). The socket is `/run/voice-agent/bridge.sock` on the host and `/run/voice-bridge/bridge.sock` inside HA's container. `voice-agent-state.service` runs before every start of the bridge and gives the state folder to `voice-agent` (`chown -R`), so it still works after the move off `DynamicUser`.

The bridge knows who sent a request. The request (`POST /converse`) can carry:

| Field | Meaning |
|---|---|
| `speaker` | `{"person": "person.x"}` from HA, or `{"role", "id", "name"}` from the Telegram bot. Missing or unknown means `home` |
| `channel` | Where it came from: `telegram`, or the satellite's name. Default `assist` |
| `reply` | `speech` (default, short, for TTS) or `text` (chat) |
| `attachments` | One image or PDF (jpg, png, webp, pdf) as base64 |
| `stream` | `true` (HA): the answer comes sentence by sentence as JSON lines, see *Speaking while Claude writes*. Only for `speech` without attachments |

- Memory is per person, not per HA conversation: `person:owner`, `person:partner`, `guest:<id>`, and `guest:voice` for an unknown speaker (a guest). Each speaker keeps one session for the day: HA starts new ones every morning at the *Assistant new session* time (Wakeup − 2 h by default, Times table), through `claude_bridge.new_session` and the bridge's `POST /sessions/reset`. One that isn't reset ends after 30 hours of silence.
- The last line of the system prompt is like `Speaking: <name> (<role>), via <channel>`. The role and the name are cleaned to one line.
- HA sends the person who is speaking. The Satellite1 can't tell voices apart: with guest mode off it sends the role `home` (session `home:voice`), with guest mode on it is a guest.
- The `Speaking:` line is in the system prompt, built for each request, so a user's own text can't fake it. The user prompt has only `[language: …]`, `[reply: text]` and the text.

## Scopes

Each request gets the scope of its speaker: owner → admin, partner → partner, the Satellite1 with guest mode off → home, a Telegram guest or an unknown speaker → guest. The data is in `scopes.nix`.

- Admin: everything, no limits.
- Partner: everything except food logging and the wellness and nutrition data.
- Home: like Partner, for whoever speaks to the Satellite1. A visitor gets it too when guest mode was forgotten.
- Guest: guest mode, the living room blinds, the TV and movie mode, the PS5, temperature and humidity sensors, air quality and weather, music, YouTube, the lights in the office, living room, hall, balcony and guest bathroom, the guest bathroom heaters, web search, and timers and reminders up to 24 hours ahead.

How: the scope's rules go into the system prompt as `Rules for this speaker:`, just above the `Speaking:` line, and Claude Code starts with `--disallowedTools` for the scope's blocked tools. Both are set for every request, so a resumed session gets them too.

- This is soft. Named tools (scripts, the repo's phrases, the car) are blocked for real. HA's generic tools (turn on, set position, GetLiveContext) take a device name, so for those only the prompt rules guard.
- A script newly exposed in HA is open to guests until it is added to `guest.deny` in `scopes.nix`.
- The car tools are blocked with the pattern `mcp__homeassistant__vag_connect__*`. Check in a guest's session log that Claude Code honours it.
- HA's own pipeline tries its local phrases before it calls Claude, and those know no scopes. So with guest mode on `automations/voice_satellite.yaml` moves the Satellite1 to the *Assistant* pipeline, which has no local phrases, and back to the preferred one after it.
- The *Assistant* button on the Guest tab opens the *Assistant* pipeline with the agent `conversation.claude_guest`. It sends `speaker: {role: guest, id: dashboard}` for everyone, the owner too, so the guest scope always applies. Its memory is `guest:dashboard`. The pipeline has *Prefer handling commands locally* off, so no local phrase runs past the scope.
- Voice ID later: a recognised voice makes HA send the person, and the person picks the scope.
- Guests get the home's address and town in the prompt like everyone else, on purpose.

## Token use

Every `claude` run ends with a result that has its tokens (input, cache write, cache read, output), turns and `total_cost_usd`, what it would cost at API prices; the subscription doesn't charge it, but it compares requests. The bridge (`usage.py`) adds each one to running totals in `/var/lib/voice-agent/usage.json`: in total, per source (`assist`: typed in HA, `voice`: a satellite, `telegram`, `report`: the weekly report), per person (`owner`, `partner`, `guest`; the report has none) and per person with source (`cell`, e.g. `owner_voice`, since 2026-12-18; voice counted as `assist` before that day). A failed run counts too. Each run also logs one line, `usage source=… person=… in=… cache_write=… cache_read=… out=… turns=… cost=…`, without the text.

- `GET /usage` on the bridge's socket returns the totals.
- `claude_bridge` reads it every minute into `sensor.assistant_tokens` and `sensor.assistant_cost`, and the same with `_assist`, `_telegram`, `_report`, `_owner`, `_partner`, `_guest`. Tokens are all four kinds together; the parts are attributes of the token sensors. HA's statistics give them per hour, day and month.
- The Assistant fold on the Light & media tab has a chart of tokens per day (or through the day) as bars and the price on the right scale and in the hover, with its range picker above it. Two rows of chips pick the people (Alexander, Partner, Guests) and the sources (TG bot, Assistant, Voice) it adds up, from the `sensor.assistant_tokens_<person>_<source>` sensors; at least one of each stays picked. Grafana's Home dashboard has *Assistant tokens per day* per source with the price.
- The subscription's own 5-hour and weekly limits aren't in the result; they are at claude.ai → Settings → Usage.

## Weekly report

Once a week, at the day and time of *Weekly report* on the Schedule tab's Times table, `automation.weekly_report` calls `claude_bridge.weekly_report`. The integration reads the week from HA's recorder inside HA (`claude_bridge/report.py`): long-term statistics of the heating, window, energy and cost totals and the room temperatures for the last 5 weeks, the week's battery jumps, maintenance dates, the capacity left of every part, offline devices (a device counts only while all its entities are unavailable, leftovers in the registry are skipped), automation runs, repeated manual actions, and `system_log`. `claude_bridge/report_digest.py` makes a compact digest of it and posts it to the bridge's `/report`. The bridge (`report.py`) runs Claude with `report-prompt.md`, no tools and no MCP, with the digest and the 4 newest snapshots, and keeps the week in `/var/lib/voice-agent/reports/<ISO week>.json` (the last 12). The short Russian text goes out as the `weekly_report` notification (Notifications tab, `telegram_admin` by default); when something fails, the same notification says what. One report at a time, a second request gets 409. The model is `frogswamp.voice.reportModel`, the voice `model` by default. To run it by hand: Developer tools → Actions → `claude_bridge.weekly_report`.

## Claude's behaviour

- Prompt and skills: `system-prompt.md` keeps what every request needs (how to answer, tone, the home, secrets, memory, the web). The rules of single topics are skills in `skills/` (coffee, robot vacuum, maintenance and energy, wellness, food and water, jobs and timers, YouTube, TV library, downloads), linked into Claude's workdir as `.claude/skills`. Only their one-line descriptions are in every request; Claude loads a skill with the `Skill` tool (allowed in the settings) when a request needs it. This cut the prompt from about 27k to 9k characters. A new topic rule goes into a skill, its description says when to load it.
- Tone: casual everyday language; it may swear now and then, more if you do. It never insults you first, but may answer an insult in kind.
- Home location: the bridge reads HA's `/api/config` (home name, country, coordinates rounded to ~100 m, time zone) with the `voice-agent` token, every hour, and adds it to the end of the system prompt. Change it in *Settings → System → General*. The street address is the UI template helper `sensor.home_address` (exposed, aliases "Домашний адрес", "Адрес дома"); the bridge reads it too. Nothing of it is in the repo, which is public.
- Wellness: the read-only script *Wellness data* (`script.wellness_data`, field `days` up to 90) returns nutrition-sync's `/wellness` summary per day (food, water, sleep, workouts, heart values, burned calories), today's live values and the goals, through `rest_command.wellness_data`. It has to be exposed to Assist once (*Settings → Voice assistants → Expose*).
- Food and water: *Log food*, *Correct food*, *Remove food* and the read-only *Recent food entries* (`home-assistant/config/packages/voice_food.yaml`) write to the Notion Nutrition log through nutrition-sync, which checks every value and refuses mass removals. The web guard counts *Recent food entries* and *Wellness data* as reads; the three writes are blocked after a web read in the same request, like any control.
- Read-only tools: scripts in `home-assistant/config/packages/voice_info.yaml` that return one answer for a whole topic. The web guard counts them as reads (`HA_READ_TOOLS`), so they work after a web search too.

| Script | Gives | Guests |
|---|---|---|
| *Wellness data* (`wellness_data`) | Food, water, sleep, workouts, heart values per day, today's live values and the goals | No, nor the partner |
| *Maintenance status* (`maintenance_status`) | Car parts (km, days and % left, last change), AdBlue, the car's own service dates, the fridge filter, printer ink | No |
| *Energy history* (`energy_history`) | Cost (zł) or kWh per device per day, week, month or year, and the prices | No |
| *Device status* (`device_status`, field `device`) | The Monitor tab's devices: online now, since when, % offline in 24 h / 7 / 30 days, battery %; also the phones and the watch. `battery` lists only batteries, lowest first | No |
| *Car status* (`car_status`) | Fuel, range, AdBlue range, km, oil, next service, locks and closures, parking brake, outside temperature, data age | No |
| *Heating status* (`heating_status`) | Per room: temperature, target and target now, paused, Boost and its end, valves or bathroom heaters, open windows, heating hours today | Yes |
| *Robot vacuum status* (`robot_status`) | State, battery, room, progress, errors, tanks, the last clean, modes, do-not-disturb, parts left | No |
| *Schedule status* (`schedule_status`) | Each `sensor.time_*` with its next run and whether its automation is on, and the modes | No |
| *Assistant usage* (`assistant_usage`, fields `period`, `count`) | Its own tokens and API-price cost per day, week, month or year: total, per source and per person, from `sensor.assistant_usage_data` (read hourly like the energy one) | No |
| *Downloads status* (`downloads_status`, field `everything`) | qBittorrent's torrents (name, % done, status, ETA), the Radarr and Sonarr queues and the download speed | Yes |
| *TV library list* (`tv_library_list`, fields `kind`, `unwatched_only`) | The movies and shows on Jellyfin, newest first, with the owner's watch state | Yes |
| *History lookup* (`history_lookup`, fields `entity`, `hours` up to 744) | One entity's changes, minutes per state (or min / max / mean for a number) and its state now, through `claude_bridge.history` | No |

- `recorder.get_statistics` is admin-only and Assist runs as `voice-agent`, so the trigger sensor `sensor.energy_history_data` reads the statistics every hour without a user and *Energy history* reads its attribute (the recorder skips it).
- *Device status*: after an HA restart every last change is the restart; `sensor.ha_started` lets it say "at least that long".
- *History lookup*: `claude_bridge.history` (`claude_bridge/lookup.py`, `lookup_ha.py`) reads the recorder inside HA, which needs no admin. It finds the entity by id, name, alias or the words of its name, only among entities exposed to Assist and the Monitor tab's online sensors, so it can't read past what the assistant may see. Several matches come back as a list to ask from.
- *Schedule status* maps each time to its automation by hand: a new timing needs its line there.

- System prompt: `system-prompt.md` (home rules, scenes first, room temperatures, secrets, memory, web).
- **Memory:** one session per speaker (see *Who is speaking*), new every morning (or after 30 hours of silence) or when `voice-bridge` restarts. The state folder moved off `DynamicUser` to the static user; `voice-agent-state.service` runs `chown -R` on it before every bridge start. Transcripts are kept by Claude Code for 30 days in `/var/lib/voice-agent/claude/projects/` (0700, only `voice-agent` reads it).
- Model: `frogswamp.voice.model` (default `haiku`). Bridge timeout 40 s, HA waits 45 s.

## Numbers (2026-11-01, N100)

| What | Time |
|---|---|
| STT after the phrase ends, Russian 3–4 s phrase | 1.5–2.3 s |
| TTS, one sentence | 0.5–2 s |
| Local phrase (intent stage) | < 0.1 s |
| Free-form question via Claude | 2–3 s |
| Home question via Claude (MCP tools) | 4–12 s |
| Follow-up after a local turn ("а в прихожей?") | 9 s |
| Web search answer | 11–18 s |

## Using it

- Phone: HA Companion app as the default digital assistant, *Russian* pipeline preferred.
- From the PC: `just voice-ask "Сколько будет 2+2?"` (the same request HA sends; Claude only, no local phrases).
- Logs: `just ssh journalctl -u voice-bridge`, HA *Settings → Voice assistants → pipeline → Debug*.

## One-time setup

1. `claude setup-token` on the PC → sops `voice/claude_oauth_token`.
2. HA user `voice-agent`: not an admin, local access only; its long-lived token → sops `voice/ha_token`. Then `just deploy`.
3. HA integrations: *Model Context Protocol Server* (Assist API; "Require an administrator account" off), Wyoming ×4 on `localhost` with the ports above (renamed per language), *Claude bridge* (default URL `unix:/run/voice-bridge/bridge.sock`, the container path of the host's `/run/voice-agent`; older entries with `http://127.0.0.1:8099` are switched to it automatically).
4. Pipeline *Russian* (preferred): STT Whisper ru, agent *Claude* with "Prefer handling commands locally", TTS Silero aidar (Wyoming `127.0.0.1:10202`, entry *Silero ru*).
   Pipeline *Assistant* (the Guest tab): the same, but agent *Claude guest* and "Prefer handling commands locally" off. Its ID is `pipeline_id` of the Assistant card in `dashboards/main.yaml`.
5. Music Assistant: add Spotify (librespot engine), then HA's Music Assistant integration.

## Switching to the API or another model

- Another Claude model: set `frogswamp.voice.model` (e.g. `sonnet`: better at multi-step tool use, a few seconds slower).
- Another backend: `bridge.py` has a backend layer (`BACKENDS`, `ask(prompt, system_prompt, session_id, timeout)`). Add a class and set `backend` in the bridge config.
- Or skip the bridge: add HA's Anthropic integration with an API key and pick it as the agent in both pipelines. The web guard, memory and skills of this setup don't carry over.

## Not done yet

- Satellite1 in the living room: the wake word "Клод Саныч" needs a custom microWakeWord model and ESPHome firmware; until then "Hey Jarvis". If it stops hearing the wake word, press its Restart button in HA.
- Not tested: local phrases with the server's internet cut.

## English

Removed on 2026-11-13 to save about 2 GB of memory (Whisper en, Piper en and ru, the *English* pipeline). English names inside Russian speech still work: speech recognition writes them in Cyrillic and Claude turns them back for searches. Whole English sentences are not understood well.
