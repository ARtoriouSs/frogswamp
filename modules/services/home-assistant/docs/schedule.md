# Schedule and times

Part of the [Home Assistant README](../README.md).

## Schedule

Daily timings live in `config/packages/schedule.yaml` as `input_datetime` helpers, and automations use them in time triggers (with an offset when needed). A change in the UI is reset on the next HA restart, so change them in the file.

Workdays come from the **Workday** integration (`binary_sensor.workday_sensor_pl`), so a holiday counts like a weekend day. Wakeup goes by the day itself, bedtime by the next day: before a workday it is the early one, before a weekend day or a holiday the late one. Night automations use `sensor.next_bedtime`, which picks the bedtime by `binary_sensor.day_off_next_day` and keeps it until noon. While **Day off** is on, every check counts as a weekend day, so that morning and that night get the late timings. Turn it off the next day, after the night is over.

| Timing | Value | Used by |
|---|---|---|
| Wakeup | `sensor.first_wakeup`: the first phone alarm of that morning if it rings from 04:00 to before 13:00, otherwise the fallback (workdays 09:30, weekends and holidays 11:00) | the default anchor of the morning times under *Times* |
| Bedtime | `sensor.next_bedtime`: before a workday 00:00, before a weekend day or holiday 01:00 | the default anchor of the night times under *Times* |
| Actual bedtime | `sensor.actual_bedtime`: the planned bedtime, moved later while screens are on (below) | night floors, towel heat, night target start, thermostat screens dim, cube night on and tree off, when their anchor is Bedtime |

**Actual bedtime** (`sensor.actual_bedtime`, `packages/schedule.yaml`). It starts at the planned bedtime. 1 min before it, while the TV, the PS5 (not in rest mode), the PC or the laptop is on (`binary_sensor.bedtime_devices_on`), it moves 30 min later and is checked again, up to the end of the late evening; then it stays. Once a check finds them all off it is final. It also comes sooner: when they have all been off for 10 min in the late evening, bedtime is now (`early` when that is before the planned one). Only while someone is home, and the 10 min count from when someone came back (`input_boolean.nobody_home`), so an empty home doesn't start the night. Then `config/automations/bedtime.yaml` starts the night floors and the towel heat at once (the guest towel only with Guests, nothing on Vacation or with In bed on, and only the ones with their schedule on). Cube night and the screens dim come at once too when their time is the bedtime itself. On Vacation none of this happens: the actual bedtime stays at the planned one, becomes final there and goes to the history like that. **In bed** turned on in the late evening sets it to the time it turned on. A shower in the master bathroom in the late evening sets it to 30 min after the start (`automation.bedtime_by_shower`, *Before bed by shower* under Bedtime on the Schedule tab; attribute `shower`), sooner or later than it was, and the screens don't move it any more; the last shower counts, and none on Vacation, while In bed is on or more than 5 h after the bedtime (a morning shower). It also starts the night floors and the towel heat at once, again if they ran before, and closes the curtains and the blinds: the blinds not with guests in the living room, the balcony door's one not while the coals heat, the lease runs or the hot plate is out. Whenever the bedtime moves later, also by the screens, a floor or towel heat in progress lasts until its end by the new bedtime (`custom_templates/night_heat.jinja`); In bed starts and extends nothing. It is only for that night: at noon it starts again from the next planned bedtime, and so does a change of the plan. A check missed while HA was down is done at the start. `sensor.sleep_history` keeps the last 90 nights (planned and actual bedtime, wakeup) for the chart under Bedtime on the Schedule tab (`custom:frog-sleep-times`, its range in `input_select.sleep_range`).

**Times** (Schedule tab, `custom:frog-time-pickers`, `config/packages/timings.yaml`). Each scheduled automation picks when it runs: a set time, or wakeup, bedtime, sunset or sunrise with an adjustment of −10 h to +10 h (5 min steps; a set time has none). The floors and the towel heat also pick their length. `sensor.time_<key>` is the next time and the automations trigger on it; a time that has just passed stays for 1 min so the trigger still fires. The helpers have no initial, so a change in the UI stays; the first start sets the defaults (`config/automations/timings.yaml`). An adjusted time after wakeup or bedtime also works after those move on to the next day (wakeup at 14:00, bedtime at noon), from `sensor.previous_wakeup` / `sensor.previous_bedtime` (`sensor.previous_actual_bedtime` for the actual one). Sunset and sunrise use the time of the next one for today and tomorrow, a few minutes off at most.

| Time | Default | Used by |
|---|---|---|
| Blinds evening close / morning open | sunset +2 h / sunrise +1 h | `binary_sensor.blinds_night` (on between them): the blinds' close and open, the robot vacuum's move, "жалюзи" by voice |
| Curtains close | sunset | the curtains |
| Master floor and guest floor, morning / night | wakeup −1 h / actual bedtime −1 h, 3 h each | floor warming |
| Towel heat | actual bedtime −1 h, 3 h | master towel heat; the guest one too while Guests is on |
| Morning target start / end | wakeup −1 h / wakeup +1 h | the morning target change |
| Late evening start / end | bedtime −2 h (the planned one) / wakeup | `custom_templates/late_evening.jinja`: when the Satellite1's button turns In bed on, and In bed, screens off and a shower set the actual bedtime. Screens that stay on move it up to the end. The blinds and the robot's night clean don't use it |
| Night target start | actual bedtime +2 h | the night target change, until the morning target start |
| Thermostat screens dim / bright | actual bedtime +1 h / wakeup | the thermostat screens |
| Cube night on / off | actual bedtime / wakeup | Cube night |
| Cube quiet / back, guests in the office | 22:00 / 12:00 | the cube's quiet mode while guests sleep in the office |
| Meeting sign | 10 min before a meeting (up to 3 h) | the meeting sign on the cube, found every minute in the local calendar copy |
| Blinds night close | 02:00 | the blinds' close at night, not while guests sleep in the living room |
| Robot night clean | 04:00 | the robot's night clean |
| Night clean report | wakeup | the robot's morning report |
| Weekly report | Sunday 19:00 (a weekday and a time, `input_select.time_weekday_weekly_report`) | Claude's weekly report (`automations/weekly_report.yaml`, see `voice/README.md`) |
| Assistant new session | Wakeup − 2 h | Each speaker starts a new conversation with Claude for the day (`automations/assistant_session.yaml`, see `voice/README.md`) |
| Fridge ice maker quiet start / end | 23:00 / 08:00 | the fridge's own night quiet mode for the ice maker; HA writes the times to the fridge (`automations/fridge.yaml`) |
| Robot do not disturb start / end | 23:00 / 11:00 | the robot's own Do not disturb; HA writes the times to the robot (`automations/robot_vacuum.yaml`), its switch is under Robot vacuum |
| Phone battery check | 16:00 | Charge the phone (set time also on the Notifications tab; setting it there makes the picker a set time) |
| Car part due check | 18:00 | Car part due in a month (same) |
| Balcony lights on / off | sunset +2 h / sunrise −2 h | the balcony string lights, see [Lights](lights.md); 25 % from the night dim time (its own picker, 00:00 by default) to 06:00 |
| My birthday / Partner's birthday | none in the repo: set on the Times table (a day and month), kept in HA's storage and the backups. Empty means no Birthday day | the Birthday scene of the balcony lights |

**Curtains at the alarm** (`input_boolean.curtains_open_at_alarm`, off by default; under Automations in the Curtains fold on the Light & media tab and under Curtains and blinds on the Schedules tab; `packages/curtains_alarm.yaml`, `automations/blinds.yaml`). Three levels around the day's first alarm of the Pixel between 06:00 and 14:00 (`sensor.first_alarm_today`). Each has an on/off, the minutes before or after the alarm (−120 to 120) and how far the bedroom curtains open (`input_boolean.curtains_alarm_level_<n>`, `input_number.curtains_alarm_level_<n>_minutes`, `_position`). The first start sets 10 % at the alarm, 100 % 10 min later, and the third level off. The day's first level runs only if the curtains are fully closed, else nothing happens that day; the next ones only open further, and not if someone closed the curtains again. Later alarms of the day do nothing. A level before the alarm needs the phone to report that alarm by then: it reports only its next one, so an earlier alarm outside 06:00-14:00 hides it until it rings. Not on Vacation or while Alexander is away.

**Blinds at the Satellite1 alarm** (`automation.blinds_open_at_the_satellite1_alarm`, under Curtains and blinds; `automations/blinds.yaml`). Only the [Satellite1's alarm](../../voice/README.md#alarm-clock), not the phone's. When it rings between 05:00 and 12:00, each living room blind that is down with its slats shut opens them by 2 presses, and 10 minutes later to the default position. It never goes up, and a blind moved in between is left alone. Also with guests in the living room.

The curtains also open at the Curtains open time (a picker in Times, 15:00 by default; `automations/blinds.yaml`, its own toggle under Curtains and blinds), only on days the close above comes after it. While the robot cleans the bedroom both moves wait for it: the curtains open or close when it is done, in place of going back where they were.

Workday can only be added in the UI (once, it is kept in HA's state dir): **Settings → Devices & services → Add integration → Workday**. Country Poland (the entity becomes `binary_sensor.workday_sensor_pl`), workdays Monday–Friday, excludes Saturday, Sunday and Holidays, offset 0. Without it the wakeup isn't set, so there is no morning floor warming, the desk doesn't run, and every night counts as one before a workday unless Day off is on (Vacation still works).
