# car-log-sync

The car service log for the HA Maintenance tab. The records live in the Notion database **Maintenance log** (Personal → Car → History and service → Maintenance log), one row per part per service:

| Property | Type | |
|---|---|---|
| Name | title | `<Part> dd.mm.yyyy`, only for reading in Notion |
| Part | select | one of the labels in `car_log_core.PARTS`, for example "Oil and Oil filter" |
| Date | date | the day of the service |
| Km | number | the odometer, empty when unknown. Inspection and brake fluid keep it too, their bars count only days |
| Note | text | "HA" for rows added from HA, the dealer order number for old ones |

A row with no Part, an unknown Part or no Date is skipped (counted in `skipped`). Renaming a select option in Notion breaks its rows until `PARTS` is changed too.

```
bar tap / Android Auto button → script.car_part_reset ─┐
Service history delete        → script.car_log_delete ─┤ POST 127.0.0.1:8134
                                                       ▼
                       car-log-sync ⇄ Notion Maintenance log (read every 15 min and after each write)
                                                       │ GET /car/log
                                                       ▼
                       sensor.car_log → part sensors, history card, voice, alerts
```

Nothing on the NUC is open to the internet.

## Files

- `car_log_core.py`: pure logic (Notion rows → records, the newest record per part, request checks, new page properties)
- `car_log_sync.py`: the service. The last good read is kept in `/var/lib/car-log-sync/last.json`, so a restart or a failed Notion read never empties the bars
- `../notion-api/notion_api.py`: Notion HTTP calls, shared with nutrition-sync
- Tests: `test_*.py` (`nix build .#checks.x86_64-linux.test-car-log`), the VM test `tests/car-log-service.nix`

## API (127.0.0.1:8134)

- `GET /car/log`: `{ok, read_at, error, skipped, records: [{id, part, label, date, km, note}], latest: {part: {id, date, km}}}`, newest first. When the last read failed, `ok` is false, `error` has a short reason and the records are the last good ones
- `POST /car/log` `{"part": "oil", "km": 184651}`: adds a row with today's date (Europe/Warsaw). km is optional, a whole number from 0 to 999 999
- `POST /car/log/delete` `{"id": "<page id>"}`: moves one row to the Notion trash. Only ids from the last read are accepted

A write answers 400 for a bad request and 502 with a short reason (`notion 503`, `notion unreachable`) when Notion fails. After a write the service reads Notion again before it answers.

## Setup

1. The Notion integration of nutrition-sync is connected to the Maintenance log page (••• → Connections), with Read, Update and Insert content.
2. `just secrets`: `notion/api_token` (shared with nutrition-sync) and `car_log/notion_source`, the data source id of the database (the part after `collection://`).
3. `frogswamp.carLog.enable = true;` and deploy. Check on the server: `curl -s 127.0.0.1:8134/car/log | jq '.ok, (.records | length)'`.

## Problems

| What you see | Why | Check |
|---|---|---|
| Red line "Notion read failed" on the Service history page | Notion down, token removed or the integration not connected to the page | `just ssh journalctl -u car-log-sync` |
| A part shows "No data" | No row for that part, or its newest row has no km | The part in Notion |
| A Notion row doesn't show in HA | Part label differs from `PARTS`, or no Date | `skipped` in `/car/log` |
