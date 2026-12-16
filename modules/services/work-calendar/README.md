# Work calendar

`work-calendar.service` (`work_calendar.py`) reads the work Google Calendar from its secret iCal link and gives HA only what it needs: the start, end and title of the meetings Aleksander accepted, and the Out of Office days. The link never reaches the logs. HA uses it to raise the desk before a meeting and for the meeting sign on the cube (see [Modes, Arm mode and routines](../home-assistant/docs/modes.md), *Work meetings*).

- **Secrets:** sops `work_calendar/ical_url` (the calendar's *Secret address in iCal format*) and `work_calendar/email` (to find my replies). Changing either restarts the service.
- **API:** HTTP on `127.0.0.1:8129`: `GET /work-meetings.ics` (HA's Remote Calendar *Work meetings*) and `GET /status` (HA's rest sensor in `packages/work_meetings.yaml`).
- **Reads:** only when HA asks, at most every 4 min, so nothing is read while HA doesn't ask (a day off). 35 days back, 90 days ahead.
- **Alert:** *Work calendar is old* when it hasn't read the calendar for 2 h outside a day off (Notifications tab).
- **Tests:** `test_work_calendar.py` and `tests/work-calendar*.nix`, run by `just check`.

**When it doesn't work:** `journalctl -u work-calendar`; `curl -s http://127.0.0.1:8129/status` on the server. A reset secret link in Google Calendar needs the new one in sops (`just secrets`).
