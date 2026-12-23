# Nutrition tracking

You send Claude a photo or a description of what you ate or drank. Claude estimates the calories and macros and writes one Notion row per food item (water too, as ml in `Water`). The `nutrition-sync` service on the NUC reads Notion every 5 minutes and sends the meals on. In the same run it reads sleep, workouts, heart rate and the burned calories from Google Health for the Wellness tab and the voice assistant:

```
phone → Claude project → Notion "Nutrition log" ─┐ read-only, every 5 min
           HA daily goals → POST /goals (hourly) ─┤
                                                  ▼
                                    nutrition-sync (NUC, outbound only)
                                     ├─ /api/frogswamp/nutrition/daily.csv → Wellness charts
                                     ├─ /api/frogswamp/nutrition/meals.csv → Wellness Day charts (every meal with its time)
                                     ├─ 127.0.0.1:8131/status      → HA sensors and alerts
                                     ├─ Google Health nutrition log (meals, not water)
                                     └─ Google Health read:
                                         ├─ /api/frogswamp/nutrition/health/days.json        → Wellness charts (a summary per day, 1 year)
                                         ├─ /api/frogswamp/nutrition/health/day/<date>.json  → Day views and the timeline (last 31 days)
                                         └─ 127.0.0.1:8131/wellness?days=N           → the voice assistant (up to 90 days)
```

Nothing on the NUC is open to the internet. Claude writes to Notion through the free Notion connector, so no paid Sheets integration is needed.

Files:
- `nutrition_core.py`: pure logic (Notion rows → meals → daily totals, CSV, what to change in Google)
- `nutrition_sync.py`: the service (Notion and Google calls, `/status`, state in `/var/lib/nutrition-sync/google.json`). The Notion HTTP calls are in `../notion-api/notion_api.py`, shared with car-log-sync
- `health_core.py`, `health_sync.py`: the Google Health read (sleep with stages, workouts, heart rate per minute, resting heart rate, HRV, active zone minutes, time in heart rate zones, weight, burned calories). The first run reads a year of daily values and 31 days of details; later runs read the last 3 days again, because the watch and sleep data arrive late. A failure only sets `/status.health`, the meals go on
- Voice logging: `POST /log`, `/log/update`, `/log/delete` and `GET /log/recent` on 127.0.0.1:8131, used by the HA scripts in `home-assistant/config/packages/voice_food.yaml`. Every value is checked (kcal 0–3000, protein, fat and carbs 0–300 g, water 0–2000 ml, a time in the last 24 h, at most 40 rows a day). Only rows of the Nutrition log from the last read can be changed or removed, one per call and at most 5 removals an hour (counted in `voice_deletes.json`), so "remove everything" can't happen. After a write the next Notion read starts at once
- `google_auth.py`: the one-time Google login, run on the laptop with `just nutrition-google-auth`
- `health_probe.py`: `just nutrition-google-probe [days]` shows which data types the account has (counts and field names, no values)
- `claude-project-instructions.md`: the text for the Claude project

## Setup from scratch

### 1. Notion

1. Make the database on a page (now Personal → Health → Nutrition Log):
   - **Nutrition log**: `Product` (title), `Eaten` (date with time), `Meal` (select: `Завтрак`, `Обед`, `Ужин`, `Перекус`), `Amount` (text), `Kcal`, `Protein`, `Fat`, `Carbs` (numbers), `Comment` (text), `Water` (number, ml drunk; plain water rows have Kcal 0)
2. Notion → Settings → Connections → Develop or manage integrations → **New integration**: name `frogswamp-nutrition`, type Internal, capabilities **Read content**, **Update content** and **Insert content** (the last two for logging by voice; nutrition-sync writes only to Nutrition log). Copy the token.
3. On the page with the database: ••• → Connections → add `frogswamp-nutrition`. The same integration serves car-log-sync, so it is also connected to the Maintenance log page.
4. Find the database's data source id: open the database → ••• → Manage data sources → ••• → Copy data source ID, or ask Claude with the Notion connector for the `collection://…` id (the part after `collection://`).

### 2. Google Cloud and the Google Health login

1. https://console.cloud.google.com → new project (ours is `frogswamp`).
2. Enable the API: https://console.developers.google.com/apis/library/health.googleapis.com (search in the Library often doesn't find it).
3. Google Auth Platform:
   - **Branding**: app name, support email, homepage `https://artoriouss.github.io/frogswamp/`, privacy policy `https://artoriouss.github.io/frogswamp/privacy.html` (both from `docs/` on master through GitHub Pages), authorized domain `artoriouss.github.io`.
   - **Data access**: add the scopes `https://www.googleapis.com/auth/googlehealth.nutrition.writeonly` (adds, changes and deletes only the entries this app made) and the read-only `googlehealth.nutrition.readonly`, `googlehealth.activity_and_fitness.readonly`, `googlehealth.sleep.readonly`, `googlehealth.health_metrics_and_measurements.readonly`. At the login, tick every box: an unticked one leaves that data unreadable (`/status.health.error` shows e.g. `sleep: 403`).
   - **Audience**: External, then **Publish app**. "Verification required" can be ignored: an unverified app works for up to 100 users, after a "Google hasn't verified this app" screen (Advanced → Go to …). In Testing mode the login would expire every 7 days.
   - **Clients**: create a client of type **Desktop app**, named e.g. `nutrition-sync`. Leave "Use this client for an AI-powered agent" off.
4. On the laptop: `just nutrition-google-auth --test-write`. Enter the client id and secret, log in with the Google account whose food log should get the meals, click through the warning, Allow. It creates a 1 kcal "Spike test" entry, waits while you check the Fitbit / Google Health app, deletes it and prints the refresh token as the last line. Without `--test-write` it only prints the token.

### 3. Secrets

`just secrets`, under `notion:`:

| Key | Value |
|---|---|
| `token` | the Notion integration token (car-log-sync uses it too) |
| `meals_source` | data source id of Nutrition log |

Under `google_cloud:` (the `frogswamp` Google Cloud project, shared with other Google logins):

| Key | Value |
|---|---|
| `client_id` | Desktop client id |
| `client_secret` | Desktop client secret |
| `nutrition_refresh_token` | last line of `just nutrition-google-auth` |

Then `just deploy`. Check on the server: `curl -s 127.0.0.1:8131/status` shows a fresh `last_read`, `google.ok: true`, `pending: 0`. Without Google, set `frogswamp.nutrition.google.enable = false` and leave the Google keys out.

### 4. The Claude project

1. claude.ai → Projects → new project, e.g. "Calories".
2. Turn on the **Notion** connector for it (Settings → Connectors, then allow it in the project).
3. Paste `claude-project-instructions.md` as the project instructions. It names the data source, the exact property values, and how to correct and remove rows.
4. Use it from the phone app. Example prompts:
   - *(photo)* "Обед"
   - "Кофе с молоком, 250 мл, в 9:30"
   - "Пицца была 3 куска, не 2" (Claude updates the same row, never adds a second one)
   - "Удали булочку"

A day runs from 04:00 to 04:00, so a snack at 01:00 counts for the evening before. Today shows on the charts as you log it; there is no "day done" message.

Rows can also be fixed by hand in the Notion app; the NUC picks them up within 5 minutes.

## How Google gets the meals

- Each Notion row becomes one Google nutrition-log entry (name, kcal, fat, carbs, protein, meal type, time with the Warsaw offset). `google.json` keeps which entry belongs to which row.
- A changed row: Google can't edit these entries, so the old one is deleted and a new one sent.
- A deleted row: its entry is deleted.
- If Notion can't be read, or returns nothing while more than 3 meals are synced, nothing in Google is deleted.
- If Google refuses one meal, the others still go and HA alerts with Google's error code.

## Daily goals and alerts

Google Health has no API for its nutrition goals, so the goals live in HA: the "Goals" chips in the Nutrition fold of the Wellness tab (`input_number.nutrition_goal_*`, 0 = no goal). HA sends them to `POST /goals` on a change, after a start and every hour (`automations/nutrition_goals.yaml`). nutrition-sync keeps the goals each day had in `goals.json`: today follows the current goals, a day seen for the first time gets them, older days never change, so a new goal doesn't change how old days look. `daily.csv` has each day's goals in its `goal_*` columns.

A finished day is **full** when its calories are 75–200 % of that day's calories goal; otherwise it is most likely not all logged, or logged wrong, and stays off the charts and the period totals. Today is always full, it isn't over yet. Without a calories goal every day is full. The cards above it show today against each goal with a bar. Over 115 % HA sends "over the goal"; over 150 % it says something is most likely logged wrong. Each fires once when the value crosses the line, and the day starts at 04:00. At 22:00 HA reminds you to log food when today is still under 75 % of the calories goal.

## When something breaks

| HA alert | Cause | Fix |
|---|---|---|
| Nutrition sync is old | Notion not read for 1 h: token removed, integration disconnected from the page, or the service is down | `just ssh journalctl -u nutrition-sync` |
| Google Health sync, "login is gone" | Refresh token revoked or expired | `just nutrition-google-auth`, put the new token in `just secrets`, `just deploy` |
| Google Health sync, "refused a meal" | Google rejected one row (e.g. a strange value) | Find the page id in the journal, fix the row in Notion |
