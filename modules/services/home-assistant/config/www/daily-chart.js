// The Wellness, Energy and Climate charts. Loaded by frontend.extra_module_url in configuration.yaml. The cards with the same
// `range` entity share one view: the range from that input_select and a back/forward offset kept in this browser.
// All cards share the hover time, so hovering one chart draws the same moment on all of them.
//
// Periods are calendar ones: Day is a day from midnight, Week is Monday to Sunday, Month a calendar month,
// 3 months three calendar months, Year a calendar year. Back goes one period further.
//
//   type: custom:frog-wellness-nav        the range buttons, ◀ period ▶ and Today. Pinned under the top bar, or to
//   range: input_select.wellness_range    the top of its pop-up, once it scrolls away
//   energy: true                          (optional, HA's own energy cards on this dashboard show the same period)
//   ranges: [Week, Month]                 (optional, only these range buttons)
//
//   type: custom:frog-nutrition-total     a day's total against its goal, or the period's total against the sum of
//   range: input_select.wellness_range    the full days' goals (today and not full days left out)
//   sheet: {source: sensor.calories_sheet, updated: sensor.nutrition_last_read}
//   column: 1                             (the daily CSV column; keep_column 5 is the Full flag: nutrition-sync sets it
//                                         when a day's kcal are 75–200 % of that day's goal, today always)
//   goal_column: 7                        (the day's own goal in the CSV, the goal entity when it is empty)
//   label: Calories
//   unit: kcal
//   icon: mdi:food-apple
//   goal: input_number.nutrition_goal_kcal
//   today: sensor.nutrition_today_kcal    (today's Day is live from this sensor)
//   steps: {0: green, 100: amber, 115: red}
//   skip_zero: true                       (optional, a day with 0 is not logged, e.g. water before it was tracked)
//
//   type: custom:frog-standing-total      standing hours against 8 h per working day: the day, or the period up to
//   range: input_select.wellness_range    today (today included)
//   entity: sensor.desk_standing_today    (hours today; its daily max is a past day's value)
//   goal: sensor.desk_standing_goal       (8 on a working day, else 0; a day counts when its daily mean is 4 or more)
//   hours: 8
//
//   type: custom:frog-period-totals       each entity's total change over the period, one bar per entity, the
//   title: Cost by device                 largest first (statistics, so total_increasing sensors)
//   range: input_select.energy_range
//   unit: zł
//   decimals: 2                           (optional, 2 by default)
//   toggle: true, energy_colors: true     (optional, as for frog-daily-chart)
//   series:
//     - entity: sensor.tv_cost_total
//       name: TV
//       color: "#8b5cf6"
//
//   type: custom:frog-daily-chart         one value per day, or a live line for Day
//   title: Calories
//   info: text                            (optional, an ⓘ next to the title shows it)
//   range: input_select.wellness_range
//   day_note: text                        (optional, Day shows only this text)
//   stack: true                           (optional, the bar series are stacked)
//   toggle: true                          (optional, a tap on a name in the legend hides or shows its series, kept in
//                                         this browser; the hover then shows only the values above 0)
//   energy_colors: true                   (optional, each <device>_cost_total or <device>_power series takes the colour
//                                         and order its <device>_energy has in HA's energy graphs; a series' `energy`
//                                         names another energy sensor)
//   filters:                              (optional, a row of chips per filter above the chart, at least one picked in
//     - name: person                      each row, kept in this browser; a matrix series sums the picked ones)
//       options: [{key: owner, label: Alexander}, {key: partner, label: Partner}]
//   series:
//     - matrix: sensor.assistant_tokens_{person}_{source}   (instead of entity: one entity per combination)
//   sheet:                                (only for column series)
//     source: sensor.calories_sheet       (its url attribute is the daily CSV, meals_url the CSV of every meal with its
//                                         time and day: Day adds up the day's meals at their times)
//     date_column: 0
//     keep_column: 5                      (optional, only rows where it is TRUE are drawn)
//     updated: sensor.nutrition_last_read (optional, today's Day reads the meals again when it changes)
//   health_note: text                     (optional, shown when the Google data from nutrition-sync is missing)
//   updated: sensor.nutrition_last_read   (optional, today's Day reads the Google file again when it changes)
//   activity:                             (needed for a sleep series)
//     watch: sensor.watch_activity        (its asleep and exercise states)
//     sleep: sensor.pixel_7_sleep_segment (Health Connect segments, start and end attributes in ms)
//     health: true                        (optional, Google sleep stages first and Google workouts as exercise)
//   day_timeline:                         (optional, Day shows when an entity was in a state instead of the chart)
//     entity: binary_sensor.desk_standing
//     state: "on"
//     name: Desk up
//     color: "#10b981"
//   series:
//     - column: 1                         (a sheet column)
//       name: Eaten
//       unit: kcal
//       color: "#f59e0b"
//       bar: true                         (optional, bars instead of a line, not in Day)
//     - column: 7                         (e.g. the day's own kcal goal)
//       all_days: true                    (optional, also on days that keep_column leaves out)
//       dashed: true                      (optional, a dashed line)
//       width: 1                          (optional, the line width, 2 by default)
//       day:
//         daily: true                     (Day draws a flat line at that day's value of the daily CSV)
//         fallback: input_number.goal     (optional, today's value when the CSV has no row for it yet)
//     - entity: sensor.pixel_7_total_calories_burned
//       stat: change                      (change for daily totals, or mean / min / max)
//       axis: right                       (optional, a second scale on the right)
//       hidden: true                      (optional, not drawn: only its scale, from 0, and its value in the hover)
//       decimals: 2                       (optional, digits after the point in the hover and on its scale)
//       skip_today: true                  (optional, today is not over yet)
//     - entity: [sensor.phone_steps, sensor.watch_steps]
//       stat: change                      (a list of entities draws the highest value of each day)
//     - entity: sensor.health_weight
//       measured:                         (optional, a day is the average of the measurements taken on it: the day's
//         sum: sensor.weight_sum          change of sum / the day's change of count. Days from before these sensors
//         count: sensor.weight_count      use stat)
//       max_jump: 0.1                     (optional, a value more than 10 % off the last kept one is dropped)
//       day:                              (optional, how Day draws it. By default 5-minute statistics, hourly for days
//                                         more than 10 days ago, and change series add up through the day)
//         history: sensor.health_weight   (the raw states, each held until the next one)
//         time_in: sensor.watch_state     (or hours spent in a state since midnight, rising only while in it)
//         state: exercise
//                                         (day: false leaves the series out of Day)
//     - sleep: true                       (hours asleep per calendar day from the activity, Day rises while asleep.
//       entity: sensor.health_sleep       Days older than the 31 days of raw history use this entity's stat)
//       stat: max
//       unstaged: true                    (optional, only nights without Google sleep stages)
//     - health: sleep.deep_min            (a value of days.json from nutrition-sync, e.g. resting_hr, azm.total)
//       day:
//         health: heart_rate              (or burned, a running total, or exercise, minutes rising through workouts)
//
//   type: custom:frog-activity-timeline   sleep stages and workouts on one line, from the activity config above
//   title, info, range, activity
const DAY_MS = 24 * 60 * 60 * 1000;
const HOUR_MS = 60 * 60 * 1000;
const FIVE_MINUTES_MS = 5 * 60 * 1000;
const CACHE_MS = 10 * 60 * 1000;
// Today reads again when a watched entity changes, but not more often than this
const LIVE_RELOAD_MS = 20 * 1000;
// HA keeps raw states (recorder purge_keep_days) and 5-minute statistics this long
const RAW_DAYS = 31;
const FIVE_MINUTE_DAYS = 10;
const HEIGHT = 200;
const PAD = { left: 44, right: 12, top: 12, bottom: 24 };
const RIGHT_AXIS_WIDTH = 36;
const SLEEP_COLOR = "#8b5cf6";
const STAGES = [
  ["deep", "Deep", "#4c1d95"],
  ["rem", "REM", "#7c3aed"],
  ["light", "Light", "#a78bfa"],
  ["asleep", "Asleep", SLEEP_COLOR],
  ["awake", "Awake", "#ddd6fe"],
];
const STAGE_COLOR = Object.fromEntries(STAGES.map(([stage, , color]) => [stage, color]));
const STAGE_NAME = Object.fromEntries(STAGES.map(([stage, name]) => [stage, name]));
const HEALTH_URL = "/api/frogswamp/nutrition/health/";
const EXERCISE_COLOR = "#f97316";

const VIEW_EVENT = "frog-wellness-view";
const HOVER_EVENT = "frog-wellness-hover";
// One view per range entity, so each tab keeps its own period
const views = {};
const viewOf = (entity) => (views[entity || ""] ??= { range: null, offset: 0 });
let hover = null;
const notify = (name) => window.dispatchEvent(new CustomEvent(name));

// A new range starts again at the current period
const setRange = (view, range) => {
  if (!range || range === view.range) return;
  view.range = range;
  view.offset = 0;
  notify(VIEW_EVENT);
};

const setHover = (time) => {
  hover = time;
  notify(HOVER_EVENT);
};

const startOfDay = (time) => {
  const date = new Date(time);
  return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
};

// By the calendar, so a day with a clock change still ends at midnight
const addDays = (time, days) => {
  const date = new Date(time);
  date.setDate(date.getDate() + days);
  return date.getTime();
};

const monthStart = (year, month) => new Date(year, month, 1).getTime();

const period = (range, offset) => {
  const today = startOfDay(Date.now());
  const date = new Date(today);
  const year = date.getFullYear();
  const month = date.getMonth();
  let start;
  let end;
  if (range === "Day") (start = addDays(today, -offset)), (end = addDays(start, 1));
  else if (range === "Week") {
    start = addDays(today, -((date.getDay() + 6) % 7) - 7 * offset);
    end = addDays(start, 7);
  } else if (range === "3 months") (start = monthStart(year, month - 2 - 3 * offset)), (end = monthStart(year, month + 1 - 3 * offset));
  else if (range === "Year") (start = monthStart(year - offset, 0)), (end = monthStart(year - offset + 1, 0));
  else (start = monthStart(year, month - offset)), (end = monthStart(year, month - offset + 1));
  return { range: range || "Month", start, end, isDay: range === "Day", key: `${range}|${start}` };
};

const days = (p) => {
  const list = [];
  for (let day = p.start; day < p.end; day = addDays(day, 1)) list.push(day);
  return list;
};

const pad = (number) => String(number).padStart(2, "0");
const formatDay = (time) => `${pad(new Date(time).getDate())}.${pad(new Date(time).getMonth() + 1)}`;
const formatDate = (time) => `${formatDay(time)}.${new Date(time).getFullYear()}`;
const formatTime = (time) => new Date(time).toTimeString().slice(0, 5);
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const formatMonth = (time, style = "short") => {
  const name = MONTHS[new Date(time).getMonth()];
  return style === "long" ? name : name.slice(0, 3);
};
const formatValue = (value) => (Math.abs(value) >= 100 ? Math.round(value) : Math.round(value * 10) / 10);
const isoDate = (time) => {
  const date = new Date(time);
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
};

const periodLabel = (p) => {
  const today = startOfDay(Date.now());
  if (p.range === "Day") {
    if (p.start === today) return "Today";
    if (p.start === addDays(today, -1)) return "Yesterday";
    return `${new Date(p.start).toLocaleDateString("en-GB", { weekday: "short" })} ${formatDate(p.start)}`;
  }
  const last = addDays(p.end, -1);
  if (p.range === "Week") return `${formatDay(p.start)} – ${formatDate(last)}`;
  if (p.range === "Year") return String(new Date(p.start).getFullYear());
  if (p.range === "3 months") return `${formatMonth(p.start)} – ${formatMonth(last)} ${new Date(last).getFullYear()}`;
  return `${formatMonth(p.start, "long")} ${new Date(p.start).getFullYear()}`;
};

// Shared by all cards, so a tab with several charts reads a file once
const fileCache = new Map();

const fetchFile = (url, maxAge, parse) => {
  const hit = fileCache.get(url);
  if (hit && Date.now() - hit.time < maxAge) return hit.promise;
  // These files need HA's login
  const hass = globalThis.document?.querySelector("home-assistant")?.hass;
  const options = { cache: "no-store" };
  const promise = (hass ? hass.fetchWithAuth(url, options) : fetch(url, options)).then((response) => {
    if (!response.ok) throw new Error(`${url} answered ${response.status}`);
    return response.text().then(parse);
  });
  promise.catch(() => fileCache.delete(url));
  fileCache.set(url, { promise, time: Date.now() });
  return promise;
};

const fetchCsv = (url, maxAge = CACHE_MS) => fetchFile(url, maxAge, (text) => parseCsv(text));

// The Google data from nutrition-sync: days.json has a summary per day, day/<date>.json the details of the last 31 days.
// A missing file gives null
const loadHealthDays = (maxAge = CACHE_MS) => fetchFile(`${HEALTH_URL}days.json`, maxAge, JSON.parse).then((file) => file.days, () => null);

const loadHealthDay = (time) =>
  fetchFile(`${HEALTH_URL}day/${isoDate(time)}.json`, time >= startOfDay(Date.now()) ? 0 : CACHE_MS, JSON.parse).catch(() => null);

// {date: day file} for the days of the period that have one
const loadHealthDetails = (p) => {
  const first = Math.max(p.start, addDays(startOfDay(Date.now()), -(RAW_DAYS - 1)));
  const list = days({ start: first, end: Math.min(p.end, addDays(startOfDay(Date.now()), 1)) });
  return Promise.all(list.map(loadHealthDay)).then((files) => Object.fromEntries(list.map((day, i) => [isoDate(day), files[i]]).filter(([, file]) => file)));
};

// A value of a days.json day by its path, e.g. "sleep.deep_min"
const healthValue = (healthDays, date, path) => {
  let value = healthDays?.[date];
  for (const key of path.split(".")) value = value?.[key];
  return typeof value === "number" ? value : null;
};

const heartLine = (detail) => (detail?.heart_rate || []).map(([time, value]) => ({ time, value }));

// Hourly kcal from Google as a running total, each hour counted at its end
const burnedLine = (detail, start, until) => {
  const points = [{ time: start, value: 0 }];
  let total = 0;
  for (const [time, kcal] of detail?.burned || []) {
    if (time < start || time >= until) continue;
    points.push({ time: Math.min(time + HOUR_MS, until), value: (total += kcal), mark: true });
  }
  return points;
};

// Minutes in workouts since midnight: rises during a workout, flat otherwise
const exerciseLine = (detail, start, until) => {
  const points = [{ time: start, value: 0 }];
  let total = 0;
  for (const workout of [...(detail?.workouts || [])].sort((a, b) => a.start - b.start)) {
    const from = Math.max(workout.start, start);
    const to = Math.min(workout.end, until);
    if (to <= from) continue;
    points.push({ time: from, value: total });
    points.push({ time: to, value: (total += (to - from) / 60000), mark: true });
  }
  points.push({ time: until, value: total });
  return points;
};

const parseCsv = (text) => {
  const rows = [];
  let row = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const char = text[i];
    if (quoted) {
      if (char === '"' && text[i + 1] === '"') cell += text[++i];
      else if (char === '"') quoted = false;
      else cell += char;
    } else if (char === '"') quoted = true;
    else if (char === ",") (row.push(cell), (cell = ""));
    else if (char === "\n") (row.push(cell), rows.push(row), (row = []), (cell = ""));
    else if (char !== "\r") cell += char;
  }
  if (cell || row.length) (row.push(cell), rows.push(row));
  return rows;
};

// 2026-11-13, 13.11.2026 or 13/11/2026. A header row gives null and is skipped
const parseDate = (value) => {
  const text = (value || "").trim();
  let match = text.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/);
  if (match) return new Date(+match[1], match[2] - 1, +match[3]);
  match = text.match(/^(\d{1,2})[./](\d{1,2})[./](\d{4})/);
  if (match) return new Date(+match[3], match[2] - 1, +match[1]);
  return null;
};

// A decimal comma and spaces between thousands are fine
const parseNumber = (value) => {
  const text = (value || "").replace(/[\s ]/g, "").replace(",", ".");
  if (!text) return null;
  const number = Number(text);
  return Number.isFinite(number) ? number : null;
};

// Points in time order without the ones more than maxJump (a share) off the last kept value, e.g. a wrong weighing.
// The first one is compared with the median, so a wrong first value doesn't throw out the right ones
const dropJumps = (points, maxJump) => {
  if (!maxJump || points.length < 2) return points;
  const sorted = points.map((point) => point.value).sort((a, b) => a - b);
  let last = sorted[Math.floor(sorted.length / 2)];
  return points.filter((point) => {
    if (last && Math.abs(point.value - last) > Math.abs(last) * maxJump) return false;
    last = point.value;
    return true;
  });
};

const statTime = (stat) => (typeof stat.start === "number" ? stat.start : Date.parse(stat.start));

// One stat type of an entity per day
const byDay = (stats, type) => {
  const result = new Map();
  for (const stat of stats || []) {
    const value = stat[type];
    if (value !== null && value !== undefined) result.set(startOfDay(statTime(stat)), value);
  }
  return result;
};

// History entries: {s: state, a: attributes, lu: seconds}
const historyTime = (entry) => (entry.lu ?? entry.lc) * 1000;

// A line that holds each value until the next one. initial is the value at start, or null when there is none
const steps = (initial, events, start, until) => {
  const points = initial === null ? [] : [{ time: start, value: initial }];
  for (const { time, value } of events) {
    const at = Math.min(Math.max(time, start), until);
    if (points.length) points.push({ time: at, value: points[points.length - 1].value });
    points.push({ time: at, value, mark: true });
  }
  if (points.length) points.push({ time: until, value: points[points.length - 1].value });
  return points;
};

// The value of a Day line at a time: the last point before it
const valueAt = (line, time) => {
  let value = null;
  for (const point of line) {
    if (point.time > time) break;
    value = point.value;
  }
  return line.length && time <= line[line.length - 1].time ? value : null;
};

const clip = (intervals, from, to) =>
  intervals
    .filter((interval) => interval.to > from && interval.from < to)
    .map((interval) => ({ ...interval, from: Math.max(interval.from, from), to: Math.min(interval.to, to) }));

// Raw history from start to end. Sleep segments come in after the night, so it reads two more days
const loadActivity = (hass, activity, p) => {
  const rawStart = startOfDay(Date.now()) - RAW_DAYS * DAY_MS;
  const from = Math.max(p.start, rawStart);
  if (from >= p.end) return Promise.resolve({ sleep: [], exercise: [] });
  const google = activity.health ? loadHealthDetails({ start: addDays(from, -1), end: p.end }) : Promise.resolve({});
  const history = historyRequest(hass, [activity.watch, activity.sleep], from, Math.min(Date.now(), addDays(p.end, 2)), { attributes: true });
  return Promise.all([history, google]).then(([history, google]) => activityIntervals(history, activity, google));
};

// Sleep and exercise as time intervals. A calendar day takes its sleep from the first source that has some on it:
// Google (with stages, needs the watch worn at night), the watch state, then the Health Connect segments.
// Exercise is the Google workouts with activity.health, otherwise the watch state
const activityIntervals = (history, activity, google = {}) => {
  const now = Date.now();
  const watch = { sleep: [], exercise: [] };
  const states = history[activity.watch] || [];
  states.forEach((entry, i) => {
    const kind = { asleep: "sleep", exercise: "exercise" }[entry.s];
    const from = historyTime(entry);
    const to = i + 1 < states.length ? historyTime(states[i + 1]) : now;
    if (kind && to > from) watch[kind].push({ from, to, source: "watch", stage: "asleep" });
  });
  const seen = new Set();
  const health = [];
  for (const entry of history[activity.sleep] || []) {
    const { start, end } = entry.a || {};
    if (!(start < end) || seen.has(`${start}-${end}`)) continue;
    seen.add(`${start}-${end}`);
    health.push({ from: start, to: Math.min(end, now), source: "Health Connect", stage: "asleep" });
  }
  const files = Object.values(google);
  const stages = files.flatMap((file) => file.sleep || []).map((stage) => ({ ...stage, source: "Google" }));
  const sleep = [];
  const all = [...stages, ...watch.sleep, ...health];
  if (all.length) {
    for (let day = startOfDay(Math.min(...all.map((interval) => interval.from))); day <= now; day = addDays(day, 1)) {
      const next = addDays(day, 1);
      const first = [stages, watch.sleep, health].map((list) => clip(list, day, next)).find((list) => list.length);
      sleep.push(...(first || []));
    }
  }
  const workouts = files.flatMap((file) => file.workouts || []).map((workout) => ({ from: workout.start, to: workout.end, workout }));
  return { sleep, exercise: activity.health ? workouts : watch.exercise };
};

const asleep = (intervals) => intervals.filter((interval) => interval.stage !== "awake");

// Time blocks in which a history (entries {s, lu}) was in a state, cut to start..until
const stateIntervals = (entries, state, start, until) => {
  const blocks = [];
  entries.forEach((entry, i) => {
    const from = Math.max(historyTime(entry), start);
    const to = Math.min(i + 1 < entries.length ? historyTime(entries[i + 1]) : until, until);
    if (entry.s === state && to > from) blocks.push({ from, to });
  });
  return blocks;
};

const xAxis = (p, left, width) => (time) => left + ((time - p.start) / (p.end - p.start)) * width;

// Labels under the plot: hours for Day, months for the long ranges, days otherwise
const ticks = (p, plotWidth) => {
  if (p.isDay) return [0, 4, 8, 12, 16, 20].map((hour) => ({ time: p.start + hour * HOUR_MS, label: `${pad(hour)}:00` }));
  if (p.range === "3 months" || p.range === "Year") {
    const list = [];
    for (let month = p.start; month < p.end; month = new Date(new Date(month).setMonth(new Date(month).getMonth() + 1)).getTime())
      list.push({ time: month, label: formatMonth(month), left: true });
    return list;
  }
  const all = days(p);
  const every = Math.ceil(all.length / Math.max(1, Math.floor(plotWidth / 48)));
  return all.filter((_, i) => i % every === 0).map((day) => ({ time: day + DAY_MS / 2, label: formatDay(day) }));
};

// The WebSocket reads every card makes. Entities may be lists and may repeat; nothing to read gives {}
const historyRequest = (hass, entities, start, end, { attributes = false } = {}) => {
  const ids = [...new Set(entities.flat().filter(Boolean))];
  return ids.length && start < end
    ? hass.callWS({
        type: "history/history_during_period",
        start_time: new Date(start).toISOString(),
        end_time: new Date(end).toISOString(),
        entity_ids: ids,
        minimal_response: !attributes,
        no_attributes: !attributes,
        significant_changes_only: false,
      })
    : Promise.resolve({});
};

const statisticsRequest = (hass, entities, start, end, period, types) => {
  const ids = [...new Set(entities.flat().filter(Boolean))];
  return ids.length
    ? hass.callWS({
        type: "recorder/statistics_during_period",
        start_time: new Date(start).toISOString(),
        end_time: new Date(end).toISOString(),
        statistic_ids: ids,
        period,
        types: [...new Set(types)],
      })
    : Promise.resolve({});
};

// The labels under a plot, at height y
const tickLabels = (p, x, plotWidth, y) =>
  ticks(p, plotWidth)
    .map((tick) => `<text x="${x(tick.time)}" y="${y}" text-anchor="${tick.left ? "start" : "middle"}">${tick.label}</text>`)
    .join("");

// A grey track with blocks {from, to, color} on it, cut to the track
const trackSvg = (blocks, x, { left, width, top = 0, height }) => {
  let svg = `<rect class="track" x="${left}" y="${top}" width="${width}" height="${height}" rx="3"/>`;
  for (const { from, to, color } of blocks) {
    const start = Math.max(x(from), left);
    const end = Math.min(x(to), left + width);
    if (end > start - 1) svg += `<rect x="${start}" y="${top}" width="${Math.max(end - start, 1)}" height="${height}" fill="${color}"/>`;
  }
  return svg;
};

const STYLE = `
  :host { display: block; }
  ha-card { padding: 12px 16px; position: relative; }
  .title { font-size: 16px; font-weight: 500; margin-bottom: 8px; display: flex; align-items: center; gap: 6px; }
  .info { cursor: pointer; color: var(--secondary-text-color); font-size: 14px; }
  .info-text { font-size: 12px; color: var(--secondary-text-color); margin: -4px 0 8px; display: none; }
  .info-text.open, .title:hover + .info-text { display: block; }
  .legend, .hint { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 12px; color: var(--secondary-text-color); margin-bottom: 4px; }
  .legend i, .tip i { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 4px; }
  .note { height: ${HEIGHT}px; display: flex; align-items: center; justify-content: center; text-align: center; color: var(--secondary-text-color); }
  .plot { position: relative; }
  svg { display: block; overflow: visible; touch-action: pan-y; }
  text { fill: var(--secondary-text-color); font-size: 11px; }
  .grid { stroke: var(--divider-color); }
  .track { fill: var(--divider-color); opacity: 0.4; }
  .cursor { stroke: var(--primary-text-color); stroke-width: 1; stroke-dasharray: 3 3; opacity: 0.7; }
  .tip { position: absolute; top: 0; pointer-events: none; background: var(--card-background-color); color: var(--primary-text-color);
    border: 1px solid var(--divider-color); border-radius: 6px; padding: 4px 8px; font-size: 12px; white-space: nowrap;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.2); display: none; z-index: 1; }
  .tip b { display: block; margin-bottom: 2px; }
`;

// HA's energy preferences, read once: the order of the devices gives their colours
let energyPrefs = null;
const energyDevices = (hass) =>
  (energyPrefs ??= hass.callWS({ type: "energy/get_prefs" }).then(
    (prefs) => (prefs.device_consumption || []).map((device) => device.stat_consumption),
    () => ((energyPrefs = null), [])
  ));

// The colour HA's energy graphs give the device at this index: --graph-color-N, else the theme's --color-N
const energyColor = (element, index) => {
  const style = getComputedStyle(element);
  return style.getPropertyValue(`--graph-color-${index + 1}`).trim() || style.getPropertyValue(`--color-${(index % 54) + 1}`).trim() || "#888";
};

// Series of <device>_cost_total in the order and colours of their <device>_energy in HA's energy graphs
const withEnergyColors = (element, series, devices) => {
  // Its energy sensor: `energy` when set, else from a <device>_cost_total or <device>_power id
  const indexOf = (line) => devices.indexOf(line.energy || String(line.entity).replace(/_cost_total$/, "_energy").replace(/_power$/, "_energy"));
  const order = (line) => (indexOf(line) < 0 ? 1e9 : indexOf(line));
  return [...series]
    .sort((a, b) => order(a) - order(b))
    .map((line) => (indexOf(line) < 0 ? line : { ...line, color: energyColor(element, indexOf(line)) }));
};

// The parts every card shares: the view, hover, the ⓘ and the title
class WellnessCard extends HTMLElement {
  setConfig(config) {
    this.config = config;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.data = null;
    this.error = null;
    this.loaded = 0;
    this.period = null;
    this.watchKey = null;
  }

  get view() {
    return viewOf(this.config.range);
  }

  set hass(hass) {
    this._hass = hass;
    if (this.config.range) setRange(this.view, hass.states[this.config.range]?.state);
    this.sync();
  }

  connectedCallback() {
    this.onView = () => this.sync();
    this.onHover = () => this.showHover(hover);
    window.addEventListener(VIEW_EVENT, this.onView);
    window.addEventListener(HOVER_EVENT, this.onHover);
    this.resize = new ResizeObserver(() => this.render());
    this.resize.observe(this);
    // Today's lines end at now
    this.timer = setInterval(() => this.view.offset === 0 && this.render(), 60 * 1000);
  }

  disconnectedCallback() {
    window.removeEventListener(VIEW_EVENT, this.onView);
    window.removeEventListener(HOVER_EVENT, this.onHover);
    this.resize?.disconnect();
    clearInterval(this.timer);
  }

  getCardSize() {
    return 5;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  // A new period loads at once. The current one reads again now and then, and today also when a watched entity changes
  sync() {
    if (!this._hass || !this.config || !this.ready()) return;
    const p = period(this.view.range, this.view.offset);
    if (p.key !== this.period?.key) {
      this.period = p;
      this.data = null;
      this.render();
      this.load(p);
      return;
    }
    if (this.view.offset !== 0 || this.idle(p)) return;
    const age = Date.now() - this.loaded;
    const key = this.watched(p).map((id) => this._hass.states[id]?.last_updated).join();
    if (age > (p.isDay ? FIVE_MINUTES_MS : CACHE_MS) || (key !== this.watchKey && age > LIVE_RELOAD_MS)) this.load(p);
  }

  idle() {
    return false;
  }

  ready() {
    return true;
  }

  load(p) {
    this.loaded = Date.now();
    this.watchKey = this.watched(p).map((id) => this._hass.states[id]?.last_updated).join();
    this.fetch(p).then(
      (data) => p.key === this.period.key && ((this.data = data), (this.error = null), this.render()),
      (error) => p.key === this.period.key && ((this.error = error.message || String(error)), this.render())
    );
  }

  header() {
    const { title, info } = this.config;
    if (!title) return "";
    // Open on hover, or on a tap that stays open over the re-renders
    const icon = info ? `<span class="info">ⓘ</span>` : "";
    const text = info ? `<div class="info-text${this.infoOpen ? " open" : ""}">${info}</div>` : "";
    return `<div class="title">${title}${icon}</div>${text}`;
  }

  // Mouse hover clears on leave, a touch stays until the next one
  wire() {
    const root = this.shadowRoot;
    root.querySelector(".info")?.addEventListener("click", () => {
      this.infoOpen = !this.infoOpen;
      root.querySelector(".info-text").classList.toggle("open", this.infoOpen);
    });
    const svg = root.querySelector("svg.chart");
    if (!svg || !this.plot) return;
    const move = (event) => {
      const { left, width, p } = this.plot;
      const x = event.clientX - svg.getBoundingClientRect().left;
      const time = p.start + ((x - left) / width) * (p.end - p.start);
      setHover(time >= p.start && time < p.end ? time : null);
    };
    svg.addEventListener("pointermove", move);
    svg.addEventListener("pointerdown", move);
    svg.addEventListener("pointerleave", (event) => event.pointerType === "mouse" && setHover(null));
    this.showHover(hover);
  }

  // The dashed line and a box with the values at that time
  showHover(time) {
    const root = this.shadowRoot;
    const cursor = root?.querySelector("line.cursor");
    const tip = root?.querySelector(".tip");
    if (!cursor || !tip || !this.plot) return;
    const { p, top, bottom } = this.plot;
    const hit = time === null || time < p.start || time >= p.end ? null : this.hoverAt(time);
    if (!hit) {
      cursor.style.display = tip.style.display = "none";
      return;
    }
    cursor.setAttribute("x1", hit.x);
    cursor.setAttribute("x2", hit.x);
    cursor.setAttribute("y1", top);
    cursor.setAttribute("y2", bottom);
    cursor.style.display = "";
    tip.innerHTML = hit.html;
    tip.style.display = "block";
    const width = this.plot.svgWidth;
    const tipWidth = tip.offsetWidth;
    tip.style.left = `${hit.x + 10 + tipWidth > width ? Math.max(0, hit.x - 10 - tipWidth) : hit.x + 10}px`;
  }
}

class FrogDailyChart extends WellnessCard {
  setConfig(config) {
    if (!Array.isArray(config.series)) throw new Error("series is required");
    if (config.series.some((line) => line.column !== undefined) && !config.sheet?.source)
      throw new Error("sheet.source is required for column series");
    if (config.series.some((line) => line.sleep) && !(config.activity?.watch && config.activity?.sleep))
      throw new Error("activity.watch and activity.sleep are required for a sleep series");
    super.setConfig({ ...config, series: config.series.map((line) => ({ ...line })) });
    // A matrix series reads every combination of the filters' options, the picked ones are summed
    const filters = config.filters || [];
    for (const line of this.config.series) {
      if (!line.matrix) continue;
      line.cells = filters.reduce(
        (cells, filter) => cells.flatMap((cell) => filter.options.map((option) => ({
          entity: cell.entity.replaceAll(`{${filter.name}}`, option.key),
          tags: { ...cell.tags, [filter.name]: option.key },
        }))),
        [{ entity: line.matrix, tags: {} }]
      );
      line.entity = line.cells.map((cell) => cell.entity);
    }
    const saved = new Map(loadHidden(`filter:${this.key}`));
    this.picked = Object.fromEntries(
      filters.map((filter) => {
        const keys = filter.options.map((option) => option.key);
        const kept = (saved.get(filter.name) || []).filter((key) => keys.includes(key));
        return [filter.name, new Set(kept.length ? kept : keys)];
      })
    );
    if (config.toggle) {
      this.hiddenNames = new Set(loadHidden(this.key));
      for (const line of this.config.series) line.hidden = this.hiddenNames.has(line.name);
    }
    this.colored = !config.energy_colors;
  }

  get key() {
    return this.config.key || this.config.title || "";
  }

  // The entities a series draws: of a matrix series only the picked combinations
  entitiesOf(line) {
    if (!line.cells) return [line.entity].flat();
    return line.cells.filter((cell) => Object.entries(cell.tags).every(([name, key]) => this.picked[name].has(key))).map((cell) => cell.entity);
  }

  // The chips of the filters: a tap picks or drops one, the last one of a row stays
  filtersHtml() {
    return (this.config.filters || [])
      .map((filter) => `<div class="filters">${filter.options
        .map((option) => `<span class="chip${this.picked[filter.name].has(option.key) ? " on" : ""}" data-filter="${escape(filter.name)}" data-key="${escape(option.key)}">${escape(option.label || option.key)}</span>`)
        .join("")}</div>`)
      .join("");
  }

  // The energy colours and order, once HA's energy preferences are read
  colorSeries() {
    if (this.colored || !this._hass) return;
    this.colored = true;
    energyDevices(this._hass).then((devices) => {
      const series = withEnergyColors(this, this.config.series, devices);
      // The lines follow the series' order
      if (this.data) this.lines = null;
      this.config = { ...this.config, series };
      this.render();
    });
  }

  get hasSleep() {
    return this.config.series.some((line) => line.sleep);
  }

  // Series that read days.json in the daily ranges
  get hasHealth() {
    return this.config.series.some((line) => line.health || line.unstaged);
  }

  idle(p) {
    return p.isDay && this.config.day_note;
  }

  // Right after an HA restart the CSV sensor isn't there yet, and loading without it would cache an empty chart
  ready() {
    const { sheet } = this.config;
    return !sheet || Boolean(this._hass.states[sheet.source]?.attributes.url);
  }

  watched(p) {
    if (!p.isDay) return [];
    const { sheet = {}, series, activity = {} } = this.config;
    const sleep = this.hasSleep ? [activity.watch, activity.sleep] : [];
    return [sheet.updated, this.config.updated, this.config.day_timeline?.entity, ...sleep, ...series.flatMap((line) => [line.day?.history, line.day?.time_in])].filter(Boolean);
  }

  loadSleep(p) {
    return this.hasSleep ? loadActivity(this._hass, this.config.activity, p) : Promise.resolve({ sleep: [], exercise: [] });
  }

  fetch(p) {
    if (this.idle(p)) return Promise.resolve({});
    return p.isDay ? this.fetchDay(p) : this.fetchDays(p);
  }

  // Daily statistics of the period, the daily CSV and the sleep intervals
  fetchDays(p) {
    const { sheet, series } = this.config;
    const url = sheet ? this._hass.states[sheet.source]?.attributes.url : null;
    const entities = series.filter((line) => line.entity);
    const ids = entities.flatMap((line) => [line.entity, line.measured?.sum, line.measured?.count].flat().filter(Boolean));
    const types = entities.flatMap((line) => [line.stat || "mean", ...(line.measured ? ["change"] : [])]);
    const stats = statisticsRequest(this._hass, ids, p.start, p.end, "day", types);
    const rows = url ? fetchCsv(url) : Promise.resolve([]);
    const health = this.hasHealth ? loadHealthDays() : Promise.resolve(undefined);
    return Promise.all([rows, stats, this.loadSleep(p), health]).then(([rows, stats, activity, health]) => ({ rows, stats, activity, health }));
  }

  // 5-minute statistics (hourly after 10 days), raw states, the meals and the sleep intervals of one day
  fetchDay(p) {
    const { sheet, series } = this.config;
    const statLines = series.filter((line) => line.entity && !line.day && !line.sleep && !line.health);
    const historyIds = [this.config.day_timeline?.entity, ...series.flatMap((line) => [line.day?.history, line.day?.time_in])];
    const fine = p.start >= addDays(startOfDay(Date.now()), -(FIVE_MINUTE_DAYS - 1));
    const mealsUrl =
      sheet && series.some((line) => line.column !== undefined && line.day !== false && !line.day?.daily)
        ? this._hass.states[sheet.source]?.attributes.meals_url
        : null;
    const rowsUrl = sheet && series.some((line) => line.day?.daily) ? this._hass.states[sheet.source]?.attributes.url : null;
    const stats = statisticsRequest(this._hass, statLines.map((line) => line.entity), p.start, p.end, fine ? "5minute" : "hour", statLines.map((line) => line.stat || "mean"));
    const history = historyRequest(this._hass, historyIds, p.start, p.end);
    // Today's meals change all the time, older ones come from the shared cache
    const meals = mealsUrl ? fetchCsv(mealsUrl, this.view.offset === 0 ? 0 : CACHE_MS) : Promise.resolve(null);
    const detail = series.some((line) => line.day?.health) ? loadHealthDay(p.start) : Promise.resolve(null);
    const rows = rowsUrl ? fetchCsv(rowsUrl, this.view.offset === 0 ? LIVE_RELOAD_MS : CACHE_MS) : Promise.resolve([]);
    return Promise.all([stats, history, meals, this.loadSleep(p), detail, rows]).then(([stats, history, meals, activity, detail, rows]) => ({
      stats,
      history,
      meals,
      rows,
      activity,
      detail,
      step: fine ? FIVE_MINUTES_MS : HOUR_MS,
    }));
  }

  dayLines(p) {
    const until = Math.min(Date.now(), p.end);
    return this.config.series.map((line) => {
      if (line.day === false) return [];
      if (line.day?.daily) return this.flatLine(line, p);
      if (line.column !== undefined) return this.mealLine(line, p, until);
      if (line.sleep) return this.sleepLine(p.start, until);
      if (line.day?.health === "heart_rate") return heartLine(this.data.detail);
      if (line.day?.health === "burned") return burnedLine(this.data.detail, p.start, until);
      if (line.day?.health === "exercise") return exerciseLine(this.data.detail, p.start, until);
      if (line.health) return [];
      if (line.day?.history) return dropJumps(this.historyLine(line, p.start, until), line.max_jump);
      if (line.day?.time_in) return this.timeInLine(line, p.start, until);
      return this.statLine(line);
    });
  }

  // The day's value of the daily CSV across the whole day, e.g. its goal
  flatLine(line, p) {
    const row = (this.data.rows || []).find((r) => r[this.config.sheet.date_column ?? 0] === isoDate(p.start));
    let value = row ? parseNumber(row[line.column]) : null;
    if (value === null && line.day.fallback && p.start === startOfDay(Date.now())) value = parseNumber(this._hass.states[line.day.fallback]?.state);
    if (value === null) return [];
    value *= line.scale ?? 1;
    return [{ time: p.start, value }, { time: p.end, value }];
  }

  // The running total of the day's meals (by the 04:00 rule), a step at each meal
  mealLine(line, p, until) {
    if (!this.data.meals) return [];
    const scale = line.scale ?? 1;
    const day = isoDate(p.start);
    let total = 0;
    const events = this.data.meals
      .filter((row) => row[5] === day)
      .map((row) => ({ time: Date.parse(row[0]), value: parseNumber(row[line.column]) }))
      .filter((meal) => Number.isFinite(meal.time) && meal.value !== null)
      .sort((a, b) => a.time - b.time)
      .map((meal) => ({ time: meal.time, value: (total += meal.value) * scale }));
    return steps(0, events, p.start, until);
  }

  historyLine(line, start, until) {
    const scale = line.scale ?? 1;
    const values = (this.data.history[line.day.history] || [])
      .map((entry) => ({ time: historyTime(entry), value: parseFloat(entry.s) * scale }))
      .filter((entry) => Number.isFinite(entry.value));
    const initial = values.length && values[0].time <= start ? values.shift().value : null;
    return steps(initial, values, start, until);
  }

  // Hours in a state since midnight: rises while in it, flat otherwise
  timeInLine(line, start, until) {
    const entries = this.data.history[line.day.time_in] || [];
    const points = [{ time: start, value: 0 }];
    let total = 0;
    entries.forEach((entry, i) => {
      const from = Math.max(historyTime(entry), start);
      const to = i + 1 < entries.length ? Math.min(historyTime(entries[i + 1]), until) : until;
      if (to <= from) return;
      if (entry.s === line.day.state) total += (to - from) / HOUR_MS;
      points.push({ time: to, value: total });
    });
    return points;
  }

  sleepLine(start, until) {
    const points = [{ time: start, value: 0 }];
    let total = 0;
    for (const interval of asleep(clip(this.data.activity.sleep, start, until)).sort((a, b) => a.from - b.from)) {
      points.push({ time: interval.from, value: total });
      total += (interval.to - interval.from) / HOUR_MS;
      points.push({ time: interval.to, value: total, mark: true });
    }
    points.push({ time: until, value: total });
    return points;
  }

  // A change series is a running total from midnight, a list of entities takes the highest total at each time
  statLine(line) {
    const scale = line.scale ?? 1;
    const highest = new Map();
    for (const entity of this.entitiesOf(line)) {
      let total = 0;
      for (const stat of this.data.stats[entity] || []) {
        const value = stat[line.stat || "mean"];
        if (value === null || value === undefined) continue;
        const time = statTime(stat) + this.data.step;
        const point = line.stat === "change" ? (total += value) : value;
        // A matrix series adds its entities up, other lists keep the highest
        if (line.cells) highest.set(time, (highest.get(time) ?? 0) + point * scale);
        else highest.set(time, Math.max(highest.get(time) ?? -Infinity, point * scale));
      }
    }
    return [...highest].map(([time, value]) => ({ time, value })).sort((a, b) => a.time - b.time);
  }

  // One point per day: {time: midnight, value}
  dailyLines(p) {
    const { sheet = {}, series } = this.config;
    const today = startOfDay(Date.now());
    return series.map((line) => {
      const points = [];
      const add = (time, value) => {
        if (value === null || value === undefined || time < p.start || time >= p.end) return;
        if (line.skip_today && time === today) return;
        points.push({ time, value: value * (line.scale ?? 1) });
      };
      if (line.column !== undefined) {
        for (const row of this.data.rows) {
          const date = parseDate(row[sheet.date_column ?? 0]);
          if (!date) continue;
          if (sheet.keep_column !== undefined && !line.all_days && (row[sheet.keep_column] || "").trim().toUpperCase() !== "TRUE") continue;
          add(date.getTime(), parseNumber(row[line.column]));
        }
      } else if (line.health) {
        for (const day of days(p)) add(day, healthValue(this.data.health, isoDate(day), line.health));
      } else if (line.sleep) {
        // Raw history covers the last 31 days, older days use the entity's daily stat
        const rawStart = today - RAW_DAYS * DAY_MS;
        const hours = new Map();
        const staged = (time) => line.unstaged && this.data.health?.[isoDate(time)]?.sleep?.staged;
        for (const interval of asleep(this.data.activity.sleep)) {
          if (staged(interval.from)) continue;
          const day = startOfDay(interval.from);
          hours.set(day, (hours.get(day) ?? 0) + (interval.to - interval.from) / HOUR_MS);
        }
        byDay(this.data.stats[line.entity], line.stat || "max").forEach((value, time) => time < rawStart && add(time, value));
        hours.forEach((value, time) => time >= rawStart && add(time, value));
      } else if (line.measured) {
        // A day with the counter but no new measurement gets no point
        const means = byDay(this.data.stats[line.entity], line.stat || "mean");
        const sums = byDay(this.data.stats[line.measured.sum], "change");
        const counts = byDay(this.data.stats[line.measured.count], "change");
        for (const time of new Set([...means.keys(), ...counts.keys()])) {
          if (!counts.has(time)) add(time, means.get(time));
          else if (counts.get(time) > 0) add(time, (sums.get(time) ?? 0) / counts.get(time));
        }
      } else {
        const highest = new Map();
        for (const entity of this.entitiesOf(line)) {
          byDay(this.data.stats[entity], line.stat || "mean").forEach((value, time) =>
            highest.set(time, line.cells ? (highest.get(time) ?? 0) + value : Math.max(highest.get(time) ?? -Infinity, value))
          );
        }
        highest.forEach((value, time) => add(time, value));
      }
      return dropJumps(points.sort((a, b) => a.time - b.time), line.max_jump);
    });
  }

  // Series drawn as bars: only in the daily ranges
  isBar(index) {
    return !this.period.isDay && Boolean(this.config.series[index].bar);
  }

  shown(p) {
    return this.config.series.filter((line) => !(p.isDay && line.day === false));
  }

  render() {
    const root = this.shadowRoot;
    if (!root || !this.config || !this.period) return;
    this.colorSeries();
    const p = this.period;
    const width = Math.max(this.clientWidth - 32, 200);
    this.plot = null;
    this.blocks = null;
    const timeline = p.isDay && this.config.day_timeline;
    let body;
    if (p.isDay && this.config.day_note) body = `<div class="note">${this.config.day_note}</div>`;
    else if (timeline && this.data && !this.error) body = this.timeline(width, p);
    else if (this.error) body = `<div class="note">${this.error}</div>`;
    else if (!this.data) body = `<div class="note">Loading…</div>`;
    // Only when Google is all the chart has, a chart with other sources draws those
    else if (!p.isDay && this.data.health === null && this.config.series.every((line) => line.health))
      body = `<div class="note">${this.config.health_note || "No Google data yet"}</div>`;
    else {
      this.lines = p.isDay ? this.dayLines(p) : this.dailyLines(p);
      body = this.lines.some((line) => line.length)
        ? this.chart(width, p, this.lines)
        : `<div class="note">No data for this period</div>`;
    }
    const shown = timeline ? [{ name: timeline.name || "On", color: timeline.color || EXERCISE_COLOR }] : p.isDay && this.config.day_note ? [] : this.shown(p);
    const toggle = this.config.toggle && !timeline;
    const legend =
      shown.length > 1 || timeline
        ? `<div class="legend">${shown
            .map((line) => {
              const attrs = toggle ? ` class="toggle${line.hidden ? " off" : ""}" data-name="${escape(line.name)}"` : "";
              return `<span${attrs}><i style="background:${line.color}"></i>${line.name}${line.unit && !toggle ? `, ${line.unit}` : ""}</span>`;
            })
            .join("")}</div>`
        : "";
    root.innerHTML = `<style>${STYLE}
      .toggle { cursor: pointer; user-select: none; }
      .toggle.off { opacity: 0.4; text-decoration: line-through; }
      .filters { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 6px; }
      .chip { cursor: pointer; user-select: none; font-size: 12px; padding: 2px 10px; border-radius: 12px;
        border: 1px solid var(--divider-color); color: var(--secondary-text-color); }
      .chip.on { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
    </style><ha-card>${this.header()}${this.filtersHtml()}${legend}${body}</ha-card>`;
    this.wire();
    if (this.config.filters)
      root.querySelectorAll(".chip").forEach((node) =>
        node.addEventListener("click", () => {
          const picked = this.picked[node.dataset.filter];
          if (picked.has(node.dataset.key)) {
            if (picked.size > 1) picked.delete(node.dataset.key);
          } else picked.add(node.dataset.key);
          saveHidden(`filter:${this.key}`, Object.entries(this.picked).map(([name, keys]) => [name, [...keys]]));
          this.render();
        })
      );
    if (!toggle) return;
    root.querySelectorAll(".toggle").forEach((node) =>
      node.addEventListener("click", () => {
        const name = node.dataset.name;
        if (this.hiddenNames.has(name)) this.hiddenNames.delete(name);
        else this.hiddenNames.add(name);
        saveHidden(this.key, this.hiddenNames);
        for (const line of this.config.series) line.hidden = this.hiddenNames.has(line.name);
        this.render();
      })
    );
  }

  // Day as blocks on one line, from the day_timeline entity's history
  timeline(width, p) {
    const { entity, state = "on", color = EXERCISE_COLOR } = this.config.day_timeline;
    const height = 28;
    const until = Math.min(Date.now(), p.end);
    const blocks = stateIntervals(this.data.history[entity] || [], state, p.start, until);
    const plotWidth = width - PAD.left - PAD.right;
    const x = xAxis(p, PAD.left, plotWidth);
    this.blocks = blocks;
    this.plot = { p, left: PAD.left, width: plotWidth, top: 0, bottom: height, svgWidth: width, x, at: x };
    let svg = trackSvg(blocks.map((block) => ({ ...block, color })), x, { left: PAD.left, width: plotWidth, height });
    svg += tickLabels(p, x, plotWidth, height + 16);
    svg += `<line class="cursor" style="display:none"/>`;
    const total = blocks.reduce((sum, block) => sum + (block.to - block.from), 0) / HOUR_MS;
    return `<div class="hint">${total ? `In total ${formatHours(total)}` : "Not up on this day"}</div>
      <div class="plot"><svg class="chart" width="${width}" height="${height + 20}" viewBox="0 0 ${width} ${height + 20}">${svg}</svg><div class="tip"></div></div>`;
  }

  scale(lines, axis) {
    const { series, stack } = this.config;
    const onAxis = (index) => (series[index].axis || "left") === axis;
    const values = [];
    const stacked = new Map();
    lines.forEach((line, index) => {
      if (!onAxis(index)) return;
      for (const point of line) {
        if (stack && this.isBar(index)) {
          if (!series[index].hidden) stacked.set(point.time, (stacked.get(point.time) ?? 0) + point.value);
        } else values.push(point.value);
      }
    });
    values.push(...stacked.values());
    if (!values.length) return null;
    const low = Math.min(...values);
    const high = Math.max(...values);
    const margin = (high - low) * 0.1 || Math.abs(high) * 0.1 || 1;
    const fromZero = lines.some((_, index) => onAxis(index) && (this.isBar(index) || series[index].hidden));
    return { low: fromZero ? 0 : Math.max(0, low - margin), high: high + margin };
  }

  chart(width, p, lines) {
    const { series, stack } = this.config;
    const scales = { left: this.scale(lines, "left"), right: this.scale(lines, "right") };
    const right = scales.right ? RIGHT_AXIS_WIDTH : PAD.right;
    const plotWidth = width - PAD.left - right;
    const plotHeight = HEIGHT - PAD.top - PAD.bottom;
    const x = xAxis(p, PAD.left, plotWidth);
    // A daily value sits in the middle of its day
    const at = (time) => (p.isDay ? x(time) : x(time + DAY_MS / 2));
    const y = (value, axis) => {
      const { low, high } = scales[axis] || scales.left || scales.right;
      return PAD.top + (1 - (value - low) / (high - low)) * plotHeight;
    };
    this.plot = { p, left: PAD.left, width: plotWidth, top: PAD.top, bottom: PAD.top + plotHeight, svgWidth: width, x, at };

    let svg = "";
    for (let i = 0; i <= 4; i++) {
      const top = PAD.top + (plotHeight * (4 - i)) / 4;
      svg += `<line class="grid" x1="${PAD.left}" x2="${width - right}" y1="${top}" y2="${top}"/>`;
      for (const [axis, anchor, position] of [["left", "end", PAD.left - 6], ["right", "start", width - right + 6]]) {
        const scale = scales[axis];
        if (!scale) continue;
        const value = scale.low + ((scale.high - scale.low) * i) / 4;
        const decimals = series.find((line) => (line.axis || "left") === axis && line.decimals !== undefined)?.decimals;
        svg += `<text x="${position}" y="${top + 4}" text-anchor="${anchor}">${decimals === undefined ? formatValue(value) : value.toFixed(decimals)}</text>`;
      }
    }
    svg += tickLabels(p, x, plotWidth, HEIGHT - 6);

    // Bars side by side in each day, or one stacked column
    const bars = series.map((_, index) => index).filter((index) => this.isBar(index) && !series[index].hidden);
    if (bars.length) {
      const slot = x(p.start + DAY_MS) - x(p.start);
      const columns = stack ? 1 : bars.length;
      const barWidth = Math.max(1, (slot * (stack ? 0.7 : 0.8)) / columns - (columns > 1 && slot > 12 ? 1 : 0));
      const base = new Map();
      bars.forEach((index, column) => {
        const { color, axis = "left" } = series[index];
        for (const point of lines[index]) {
          const left = x(point.time) + (slot - barWidth * columns) / 2 + (stack ? 0 : column * barWidth);
          const below = stack ? base.get(point.time) ?? 0 : 0;
          const top = y(below + point.value, axis);
          svg += `<rect x="${left}" y="${top}" width="${barWidth}" height="${Math.max(0, y(below, axis) - top)}" fill="${color}"/>`;
          if (stack) base.set(point.time, below + point.value);
        }
      });
    }

    // Lines join every point, also over days without a value. Dots for daily lines with few points, on Day where a value came in
    lines.forEach((line, index) => {
      if (this.isBar(index) || !line.length || series[index].hidden) return;
      const { color, axis = "left", dashed, width: lineWidth = 2 } = series[index];
      const path = line.map((point, i) => `${i ? "L" : "M"}${at(point.time)},${y(point.value, axis)}`).join("");
      svg += `<path d="${path}" fill="none" stroke="${color}" stroke-width="${lineWidth}" stroke-linejoin="round"${dashed ? ' stroke-dasharray="6 4"' : ""}/>`;
      const dots = dashed ? [] : p.isDay ? line.filter((point) => point.mark) : line.length > 60 ? [] : line;
      for (const point of dots) svg += `<circle cx="${at(point.time)}" cy="${y(point.value, axis)}" r="3" fill="${color}"/>`;
    });
    svg += `<line class="cursor" style="display:none"/>`;
    return `<div class="plot"><svg class="chart" width="${width}" height="${HEIGHT}" viewBox="0 0 ${width} ${HEIGHT}">${svg}</svg><div class="tip"></div></div>`;
  }

  // The day under the pointer in the daily ranges, the exact time on Day
  hoverAt(time) {
    const { p, at } = this.plot;
    if (this.blocks) {
      const block = this.blocks.find((b) => b.from <= time && time < b.to);
      const { name = "On", color = EXERCISE_COLOR } = this.config.day_timeline;
      const row = block ? `<div><i style="background:${color}"></i>${name} ${formatTime(block.from)}–${formatTime(block.to)}, ${formatHours((block.to - block.from) / HOUR_MS)}</div>` : "<div>Down</div>";
      return { x: at(time), html: `<b>${formatTime(time)}</b>${row}` };
    }
    const day = startOfDay(time);
    const rows = this.config.series
      .map((line, index) => {
        if (p.isDay && line.day === false) return "";
        if (this.config.toggle && line.hidden) return "";
        const points = this.lines[index];
        const value = p.isDay ? valueAt(points, time) : points.find((point) => point.time === day)?.value;
        if (this.config.toggle && !value) return "";
        const shown = line.decimals === undefined ? formatValue(value) : Number(value).toFixed(line.decimals);
        const text = value === null || value === undefined ? "–" : `${shown}${line.unit ? ` ${line.unit}` : ""}`;
        return `<div><i style="background:${line.color}"></i>${line.name}: ${text}</div>`;
      })
      .join("");
    return { x: p.isDay ? at(time) : at(day), html: `<b>${p.isDay ? formatTime(time) : formatDay(day)}</b>${rows}` };
  }
}

const escape = (text) => String(text).replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char]);

// The hover rows of a workout
const workoutText = (workout) => {
  const parts = [`${workout.active_min} min`];
  if (workout.kcal !== null && workout.kcal !== undefined) parts.push(`${Math.round(workout.kcal)} kcal`);
  if (workout.distance_m) parts.push(`${(workout.distance_m / 1000).toFixed(2)} km`);
  if (workout.avg_hr) parts.push(`${Math.round(workout.avg_hr)} bpm`);
  const zones = Object.entries(workout.zone_min || {})
    .filter(([, minutes]) => minutes > 0)
    .map(([zone, minutes]) => `${zone} ${Math.round(minutes)}`)
    .join(", ");
  return `${escape(workout.name || workout.type)}: ${parts.join(", ")}${zones ? `<br>Heart rate zones, min: ${zones}` : ""}`;
};

// Sleep stages and exercise as blocks on one line
class FrogActivityTimeline extends WellnessCard {
  setConfig(config) {
    if (!config.activity?.watch || !config.activity?.sleep) throw new Error("activity.watch and activity.sleep are required");
    super.setConfig(config);
  }

  getCardSize() {
    return 2;
  }

  watched() {
    return [this.config.activity.watch, this.config.activity.sleep, this.config.updated].filter(Boolean);
  }

  fetch(p) {
    return loadActivity(this._hass, this.config.activity, p);
  }

  render() {
    const root = this.shadowRoot;
    if (!root || !this.config || !this.period) return;
    const p = this.period;
    const width = Math.max(this.clientWidth - 32, 200);
    const height = 28;
    const until = Math.min(Date.now(), p.end);
    const rawStart = startOfDay(Date.now()) - RAW_DAYS * DAY_MS;
    this.plot = null;
    let body;
    if (this.error) body = `<div class="note">${this.error}</div>`;
    else if (!this.data) body = `<div class="note" style="height:${height + 20}px">Loading…</div>`;
    else if (p.end <= rawStart)
      body = `<div class="note" style="height:${height + 20}px">HA keeps raw states for ${RAW_DAYS} days, there is nothing for this period</div>`;
    else {
      const plotWidth = width - PAD.left - PAD.right;
      const x = xAxis(p, PAD.left, plotWidth);
      this.plot = { p, left: PAD.left, width: plotWidth, top: 0, bottom: height, svgWidth: width, x };
      const blocks = [
        ...this.data.sleep.map((interval) => ({ ...interval, color: STAGE_COLOR[interval.stage] || SLEEP_COLOR })),
        ...this.data.exercise.map((interval) => ({ ...interval, color: EXERCISE_COLOR })),
      ];
      let svg = trackSvg(clip(blocks, p.start, until), x, { left: PAD.left, width: plotWidth, height });
      svg += tickLabels(p, x, plotWidth, height + 16);
      svg += `<line class="cursor" style="display:none"/>`;
      body = `<div class="plot"><svg class="chart" width="${width}" height="${height + 20}" viewBox="0 0 ${width} ${height + 20}">${svg}</svg><div class="tip"></div></div>`;
    }
    const hint = p.start < rawStart && p.end > rawStart ? `<div class="hint">Only the last ${RAW_DAYS} days: HA keeps raw states that long</div>` : "";
    root.innerHTML = `<style>${STYLE}</style><ha-card>${this.header()}
      <div class="legend">${this.legend()}</div>
      ${body}${hint}</ha-card>`;
    this.wire();
  }

  // Only the sleep stages that are in the data, so a night without the watch shows just Sleep
  legend() {
    const seen = new Set((this.data?.sleep || []).map((interval) => interval.stage));
    const stages = STAGES.filter(([stage]) => seen.has(stage) && stage !== "asleep");
    const sleep = stages.length ? stages.map(([, name, color]) => [name, color]) : [];
    if (!stages.length || seen.has("asleep")) sleep.push([stages.length ? "Asleep" : "Sleep", SLEEP_COLOR]);
    return [...sleep, ["Exercise", EXERCISE_COLOR]].map(([name, color]) => `<span><i style="background:${color}"></i>${name}</span>`).join("");
  }

  hoverAt(time) {
    const { x } = this.plot;
    const inside = (interval) => interval.from <= time && time < interval.to;
    const span = (interval) => `${formatTime(interval.from)}–${formatTime(interval.to)}`;
    const rows = [];
    const sleep = this.data.sleep.find(inside);
    if (sleep) {
      const name = sleep.stage === "asleep" ? "Sleep" : `Sleep, ${STAGE_NAME[sleep.stage]}`;
      const color = STAGE_COLOR[sleep.stage] || SLEEP_COLOR;
      rows.push(`<div><i style="background:${color}"></i>${name} ${span(sleep)}, ${formatValue((sleep.to - sleep.from) / HOUR_MS)} h (${sleep.source})</div>`);
    }
    const exercise = this.data.exercise.find(inside);
    if (exercise)
      rows.push(
        `<div><i style="background:${EXERCISE_COLOR}"></i>${exercise.workout ? workoutText(exercise.workout) : "Exercise"} ${span(exercise)}${
          exercise.workout ? "" : `, ${formatValue((exercise.to - exercise.from) / HOUR_MS)} h`
        }</div>`
      );
    if (!rows.length) rows.push("<div>No sleep or exercise</div>");
    return { x: x(time), html: `<b>${this.period.isDay ? formatTime(time) : `${formatDay(time)} ${formatTime(time)}`}</b>${rows.join("")}` };
  }
}

// The total of one CSV column for a day, or for the period's full days, and the goal: {value, days, goal}. Each day
// brings its own goal from goalColumn, or the fallback when it has none. A period leaves out today, which isn't over,
// and the days that are not full. A day shows its own row and says if it is incomplete
const nutritionTotal = (rows, p, { column, goalColumn, fallbackGoal = 0, keepColumn = 5, skipZero = false, today = startOfDay(Date.now()) }) => {
  let value = null;
  let days = 0;
  let goal = 0;
  let incomplete = false;
  for (const row of rows) {
    const date = parseDate(row[0]);
    if (!date) continue;
    const time = date.getTime();
    if (time < p.start || time >= p.end) continue;
    const number = parseNumber(row[column]);
    if (number === null || (skipZero && number === 0)) continue;
    const full = (row[keepColumn] || "").trim().toUpperCase() === "TRUE";
    if (p.isDay) {
      incomplete = !full;
    } else if (!full || time >= today) continue;
    value = (value ?? 0) + number;
    days += 1;
    goal += (goalColumn === undefined ? null : parseNumber(row[goalColumn])) ?? fallbackGoal;
  }
  return incomplete ? { value, days, goal, incomplete } : { value, days, goal };
};

const stepColor = (steps, percent) => {
  let color = null;
  for (const [step, name] of Object.entries(steps || {}).sort((a, b) => a[0] - b[0])) if (percent >= Number(step)) color = name;
  return color;
};

const FULL_DAY_RULE =
  "A day is full when its calories are 75–200 % of that day's calories goal. Only full days count in the totals and on the charts, today always";

const cssColor = (name) => (!name ? "var(--disabled-color)" : name.startsWith("#") ? name : `var(--${name}-color)`);

// A lower progress card with smaller text. Narrow (four in a row on a phone) it drops the icon and wraps the text
const COMPACT_STYLE = `
      ha-card { padding: 4px 10px; gap: 8px; }
      .icon { width: 26px; height: 26px; --mdc-icon-size: 16px; }
      .primary { font-size: 12px; line-height: 15px; }
      .secondary { font-size: 11px; line-height: 14px; }
      .bar { height: 4px; margin-top: 3px; }
      :host { container-type: inline-size; }
      @container (max-width: 130px) {
        ha-card { padding: 4px 6px; }
        .icon { display: none; }
        .secondary { white-space: normal; }
      }`;

// An icon, a line, a text and a bar filled to percent: the Nutrition and Standing totals
const progressCard = ({ color, icon, title, primary, secondary, percent, compact }) => `<style>
      :host { display: block; height: 100%; }
      ha-card { height: 100%; box-sizing: border-box; padding: 8px 12px; display: flex; align-items: center; gap: 10px; }
      .icon { flex: none; width: 36px; height: 36px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
              --mdc-icon-size: 20px; color: ${color}; background: color-mix(in srgb, ${color} 20%, transparent); }
      .info { flex: 1; min-width: 0; }
      .primary { font-size: 14px; font-weight: 500; line-height: 18px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .secondary { font-size: 12px; line-height: 16px; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .bar { height: 6px; margin-top: 4px; border-radius: 3px; background: var(--divider-color); overflow: hidden; }
      .fill { height: 100%; border-radius: 3px; background: ${color}; transition: width 0.4s; }${compact ? COMPACT_STYLE : ""}
    </style><ha-card title="${title}">
      <div class="icon"><ha-icon icon="${icon}"></ha-icon></div>
      <div class="info"><div class="primary">${primary}</div><div class="secondary">${secondary}</div>
        <div class="bar"><div class="fill" style="width:${Math.min(percent ?? 0, 100)}%"></div></div></div>
    </ha-card>`;
const formatAmount = (value) => Math.round(value).toLocaleString("ru-RU");

class FrogNutritionTotal extends WellnessCard {
  setConfig(config) {
    if (config.column === undefined || !config.sheet?.source) throw new Error("column and sheet.source are required");
    super.setConfig(config);
  }

  getCardSize() {
    return 1;
  }

  getGridOptions() {
    return { columns: 6, rows: 1 };
  }

  ready() {
    return Boolean(this._hass.states[this.config.sheet.source]?.attributes.url);
  }

  watched(p) {
    const live = p.isDay && this.view.offset === 0;
    return [this.config.sheet.updated, this.config.goal, live && this.config.today].filter(Boolean);
  }

  fetch() {
    // All the cards share one read; today's totals change, so they are read again after a short while
    return fetchCsv(this._hass.states[this.config.sheet.source].attributes.url, this.view.offset === 0 ? LIVE_RELOAD_MS : CACHE_MS);
  }

  set hass(hass) {
    super.hass = hass;
    // The live sensor and the goal can change without a new read
    const key = [this.config.today, this.config.goal].map((id) => hass.states[id]?.state).join();
    if (key !== this.liveKey) (this.liveKey = key), this.render();
  }

  render() {
    const root = this.shadowRoot;
    if (!root || !this.config || !this.period || !this._hass) return;
    const { label, unit = "", icon, goal: goalId, today, column, goal_column: goalColumn, keep_column: keepColumn = 5, skip_zero: skipZero, steps, compact } =
      this.config;
    const p = this.period;
    // Short, the range bar above says which period
    const where = p.isDay ? (this.view.offset === 0 ? "today" : formatDay(p.start)) : this.view.range;
    const daily = parseFloat(this._hass.states[goalId]?.state) || 0;
    let total = this.data ? nutritionTotal(this.data, p, { column, goalColumn, fallbackGoal: daily, keepColumn, skipZero }) : { value: null, days: 0, goal: 0 };
    const liveToday = p.isDay && this.view.offset === 0 && today && this._hass.states[today];
    if (liveToday && !isNaN(parseFloat(liveToday.state))) total = { value: parseFloat(liveToday.state), days: 1, goal: daily };
    const goal = total.goal;
    let text;
    let percent = null;
    if (this.error) text = this.error;
    else if (!this.data && !liveToday) text = "Loading…";
    else if (total.value === null) text = p.isDay ? "Nothing logged" : "No finished days logged";
    else {
      percent = goal > 0 ? Math.round((total.value / goal) * 100) : null;
      text = goal > 0 ? `${formatAmount(total.value)} / ${formatAmount(goal)} ${unit} · ${percent} %` : `${formatAmount(total.value)} ${unit} · no goal`;
      if (!p.isDay) text += ` · ⌀ ${formatAmount(total.value / total.days)} · ${total.days} d`;
      if (total.incomplete) text += " · not full";
    }
    const color = cssColor(percent === null ? null : stepColor(steps, percent));
    const title = `${p.isDay ? "Against this day's goal" : `Against the goals of ${total.days} full days`}. ${FULL_DAY_RULE}`;
    root.innerHTML = progressCard({ color, icon: icon || "mdi:food-apple", title, primary: `${label} · ${where}`, secondary: text, percent, compact });
  }
}

// Standing hours of a day, or of the period's days up to today, and the goal: hours × working days
const standingTotal = (standing, goals, p, { hours, today = startOfDay(Date.now()), live, liveGoal }) => {
  const byStart = (stats, key) => new Map((stats || []).map((stat) => [startOfDay(statTime(stat)), stat[key]]));
  const done = byStart(standing, "max");
  const working = byStart(goals, "mean");
  let value = 0;
  let workingDays = 0;
  for (const time of days(p)) {
    if (time > today) break;
    const isToday = time === today;
    value += isToday && live !== undefined ? live : done.get(time) ?? 0;
    if (isToday && liveGoal !== undefined ? liveGoal > 0 : (working.get(time) ?? 0) >= hours / 2) workingDays += 1;
  }
  return { value, goal: workingDays * hours, days: workingDays };
};

// Per 8 h working day: red under 30 min, amber under 2 h, green from 2 h
const standingColor = (percent) => (percent < 6.25 ? "red" : percent < 25 ? "amber" : "green");

const formatHours = (value) => {
  let whole = Math.floor(value);
  let minutes = Math.round((value - whole) * 60);
  if (minutes === 60) (whole += 1), (minutes = 0);
  return [whole ? `${whole} h` : "", minutes || !whole ? `${minutes} min` : ""].filter(Boolean).join(" ");
};

class FrogStandingTotal extends WellnessCard {
  setConfig(config) {
    if (!config.entity || !config.goal) throw new Error("entity and goal are required");
    super.setConfig(config);
  }

  getCardSize() {
    return 1;
  }

  getGridOptions() {
    return { columns: 12, rows: 1 };
  }

  watched() {
    return [];
  }

  fetch(p) {
    return statisticsRequest(this._hass, [this.config.entity, this.config.goal], p.start, p.end, "day", ["max", "mean"]);
  }

  set hass(hass) {
    super.hass = hass;
    const key = [this.config.entity, this.config.goal].map((id) => hass.states[id]?.state).join();
    if (key !== this.liveKey) (this.liveKey = key), this.render();
  }

  render() {
    const root = this.shadowRoot;
    if (!root || !this.config || !this.period || !this._hass) return;
    const { entity, goal: goalId, hours = 8, title = "Standing" } = this.config;
    const p = this.period;
    const today = startOfDay(Date.now());
    const number = (id) => {
      const value = parseFloat(this._hass.states[id]?.state);
      return Number.isFinite(value) ? value : undefined;
    };
    const where = p.isDay ? (this.view.offset === 0 ? "today" : formatDay(p.start)) : this.view.range;
    let text;
    let percent = null;
    if (this.error) text = this.error;
    else if (!this.data) text = "Loading…";
    else {
      const total = standingTotal(this.data[entity], this.data[goalId], p, { hours, today, live: number(entity), liveGoal: number(goalId) });
      percent = total.goal > 0 ? (total.value / total.goal) * 100 : null;
      text = total.goal > 0 ? `${formatHours(total.value)} / ${formatHours(total.goal)} · ${Math.round(percent)} %` : `${formatHours(total.value)} · no working day`;
      if (!p.isDay && total.days) text += ` · ${total.days} working d`;
    }
    const color = cssColor(percent === null ? null : standingColor(percent));
    root.innerHTML = progressCard({
      color,
      icon: "mdi:human-handsup",
      title: `Against ${hours} h per working day: weekends, holidays, Day off and Vacation don't count. Today counts in full`,
      primary: `${title} · ${where}`,
      secondary: text,
      percent,
    });
  }
}

// The statistics period of each bar of a bar chart, and how long a statistic of a line chart lasts
const BUCKETS = { Day: "hour", Week: "day", Month: "day", "3 months": "week", Year: "month" };
const STAT_MS = { "5minute": FIVE_MINUTES_MS, hour: HOUR_MS, day: DAY_MS };

// Lines use 5-minute statistics for a recent Day, hourly ones for Week and Month (and older days), daily ones after that
const linePeriod = (p, now = Date.now()) => {
  if (p.isDay) return p.start >= addDays(startOfDay(now), -(FIVE_MINUTE_DAYS - 1)) ? "5minute" : "hour";
  return p.range === "Week" || p.range === "Month" ? "hour" : "day";
};

const bucketEnd = (time, bucket) => {
  if (bucket === "hour") return time + HOUR_MS;
  if (bucket === "day") return addDays(time, 1);
  if (bucket === "week") return addDays(time, 7);
  const date = new Date(time);
  return new Date(date.getFullYear(), date.getMonth() + 1, 1).getTime();
};

// HA keeps raw states this long: a period that starts after this can be counted from them
const rawFrom = (now = Date.now()) => addDays(startOfDay(now), -(RAW_DAYS - 1));

// Values that hold until the next one, added up into one line: each time takes the last value of every line
const sumLines = (lines) => {
  const times = [...new Set(lines.flat().map((point) => point.time))].sort((a, b) => a - b);
  const last = lines.map(() => 0);
  const index = lines.map(() => 0);
  return times.map((time) => {
    lines.forEach((line, i) => {
      while (index[i] < line.length && line[index[i]].time <= time) last[i] = line[index[i]++].value;
    });
    return { time, value: last.reduce((sum, value) => sum + value, 0) };
  });
};

// One bar per bucket for each series, from the change statistics. A total series adds up all the others
const barLines = (series, stats, p) => {
  const bucket = BUCKETS[p.range] || "day";
  const lines = series.map((line) =>
    line.total
      ? null
      : (stats[line.entity] || [])
          .filter((stat) => stat.change !== null && stat.change !== undefined)
          .map((stat) => ({ time: Math.max(statTime(stat), p.start), end: Math.min(bucketEnd(statTime(stat), bucket), p.end), value: stat.change }))
  );
  return withTotal(lines, (points) => {
    const sums = new Map();
    for (const point of points.flat()) {
      const sum = sums.get(point.time) ?? { ...point, value: 0 };
      sum.value += point.value;
      sums.set(point.time, sum);
    }
    return [...sums.values()].sort((a, b) => a.time - b.time);
  });
};

// The total series (null in lines) made from the others
const withTotal = (lines, add) => {
  const parts = lines.filter(Boolean);
  return lines.map((line) => line ?? add(parts));
};

// Time blocks in which any of the entities was on, merged, cut to start..until
const onIntervals = (history, entities, start, until, state = "on") => {
  const blocks = [entities]
    .flat()
    .flatMap((entity) => stateIntervals(history[entity] || [], state, start, until))
    .sort((a, b) => a.from - b.from);
  const merged = [];
  for (const block of blocks) {
    const last = merged[merged.length - 1];
    if (last && block.from <= last.to) last.to = Math.max(last.to, block.to);
    else merged.push({ ...block });
  }
  return merged;
};

// The history with the number states of a line with above as on and off
const thresholdHistory = (history, { states, above }) =>
  above === undefined
    ? history
    : Object.fromEntries(
        [states].flat().map((id) => [
          id,
          (history[id] || []).map((entry) => {
            const value = parseFloat(entry.s);
            return Number.isFinite(value) ? { ...entry, s: value > above ? "on" : "off" } : entry;
          }),
        ])
      );

// When each run started, from start on. Blocks with a pause of up to gap between them are one run
const runStarts = (blocks, gap, start) =>
  blocks.filter((block, i) => block.from >= start && (!i || block.from - blocks[i - 1].to > gap)).map((block) => block.from);

// Counts per bar of the period: events are {time, value}, bars that end before from have no data
const countBars = (events, p, from = -Infinity) => {
  const bucket = BUCKETS[p.range] || "day";
  const bars = [];
  for (let time = p.start, end; time < p.end; time = end) {
    const first = bucket === "week" ? addDays(time, -((new Date(time).getDay() + 6) % 7)) : time;
    end = Math.min(bucketEnd(first, bucket), p.end);
    const value = events.reduce((sum, event) => (event.time >= time && event.time < end ? sum + event.value : sum), 0);
    if (end > from) bars.push({ time, end, value });
  }
  return bars;
};

const hoursIn = (blocks, from, to) => blocks.reduce((sum, block) => sum + Math.max(0, Math.min(block.to, to) - Math.max(block.from, from)), 0) / HOUR_MS;

// Hours on since start, rising while on: a point at each start and end of a block and at until
const risingLine = (blocks, start, until) => {
  const points = [{ time: start, value: 0 }];
  let total = 0;
  for (const block of blocks) {
    points.push({ time: block.from, value: total });
    total += (block.to - block.from) / HOUR_MS;
    points.push({ time: block.to, value: total });
  }
  points.push({ time: until, value: total });
  return points;
};

// Hours on per day of the period, as bars
const dayBars = (blocks, p) =>
  days(p).map((day) => ({ time: day, end: addDays(day, 1), value: hoursIn(blocks, day, addDays(day, 1)) }));

// A line of raw states (or of an attribute, e.g. a thermostat's current_temperature), each held until the next
const historyPoints = (entries, attribute, start, until) => {
  const values = (entries || [])
    .map((entry) => ({ time: historyTime(entry), value: parseFloat(attribute ? entry.a?.[attribute] : entry.s) }))
    .filter((entry) => Number.isFinite(entry.value));
  const initial = values.length && values[0].time <= start ? values.shift().value : null;
  return steps(initial, values, start, until);
};

const loadHidden = (key) => {
  try {
    return JSON.parse(globalThis.localStorage?.getItem(`frog-chart-hidden:${key}`) || "[]");
  } catch {
    return [];
  }
};

const saveHidden = (key, hidden) => {
  try {
    globalThis.localStorage?.setItem(`frog-chart-hidden:${key}`, JSON.stringify([...hidden]));
  } catch {
    // Private mode, the choice lasts until a reload
  }
};

//   type: custom:frog-climate-chart       lines of statistics or raw states over time, or time totals
//   title: Inside
//   range: input_select.climate_range
//   unit: °C                              (optional, h shows hours and minutes)
//   bars: true                            (optional, totals of the change statistics: Day as lines rising from
//                                         midnight, bars per day (Week, Month), week (3 months) or month (Year))
//   count: true                           (optional, with bars: how many times each series' states turned on, not the
//                                         hours. A run counts on the day it starts. Days older than the raw states take
//                                         the change of entity, a counter that only grows)
//   gap: 10                               (count only, optional: a pause of up to this many minutes doesn't end a run)
//   height: 240                           (optional)
//   series:
//     - entity: sensor.bedroom_temperature   (mean statistics, or change with bars)
//       name: Bedroom
//       color: "#8b5cf6"
//       dashed: true                      (optional)
//       history: true                     (optional, raw states for an entity without statistics: the last 31 days)
//       attribute: current_temperature    (optional, an attribute's raw states, e.g. of a climate entity)
//       group: Rooms                      (optional, the legend shows one line per group, in the order they first come)
//       states: [binary_sensor.a, binary_sensor.b]   (bars only, optional: Day, Week and Month in the last 31 days count
//                                         the hours any of them was on from the raw states, so they also work before
//                                         the statistics have data)
//       above: 500                        (count only, optional: states are numbers, on while above this)
//     - total: true                       (bars only, the sum of the other series)
//       name: Total
//   bands:                                (optional, not with bars: the background is shaded while any of a band's
//     - name: Living room heating          entities is on, from the raw states, so the last 31 days only)
//       states: [binary_sensor.a, binary_sensor.b]
//       color: "#f59e0b"
//       opacity: 0.15                     (optional)
//       group: Heating                    (optional, as for the series)
// A tap on a name in the legend hides or shows its series or band, kept in this browser
class FrogClimateChart extends WellnessCard {
  setConfig(config) {
    if (!Array.isArray(config.series)) throw new Error("series is required");
    super.setConfig(config);
    // Not "hidden": every element has its own hidden flag
    this.hiddenNames = new Set(loadHidden(this.key));
  }

  get key() {
    return this.config.key || this.config.title || "";
  }

  get height() {
    return this.config.height || HEIGHT;
  }

  watched() {
    return [];
  }

  isRaw(line) {
    return Boolean(line.history || line.attribute);
  }

  // Bars except on Day, which shows the hours rising through the day
  isBars(p) {
    return Boolean(this.config.bars) && !p.isDay;
  }

  // Time totals counted from the raw states of the on entities
  fromStates(p) {
    const { bars, series } = this.config;
    return Boolean(bars) && ["Day", "Week", "Month"].includes(p.range) && p.start >= rawFrom() && series.every((line) => line.total || line.states);
  }

  fetch(p) {
    const { series, bars } = this.config;
    const until = Math.min(Date.now(), p.end);
    if (this.config.count) return this.fetchCount(p, until);
    if (this.fromStates(p))
      return historyRequest(this._hass, series.map((line) => line.states), p.start, until).then((history) => ({ history, stats: {} }));
    const statIds = series.filter((line) => line.entity && !line.total && !this.isRaw(line)).map((line) => line.entity);
    const raw = bars ? [] : series.filter((line) => line.entity && this.isRaw(line));
    const statPeriod = bars ? (p.isDay ? linePeriod(p) : BUCKETS[p.range] || "day") : linePeriod(p);
    const stats = statisticsRequest(this._hass, statIds, p.start, p.end, statPeriod, [bars ? "change" : "mean"]);
    // Attributes need the full states
    const attributes = raw.some((line) => line.attribute);
    const history = historyRequest(this._hass, raw.map((line) => line.entity), p.start, until, { attributes });
    const bands = this.bands.length
      ? historyRequest(this._hass, this.bands.map((band) => band.states), Math.max(p.start, rawFrom()), until)
      : Promise.resolve({});
    return Promise.all([stats, history, bands]).then(([stats, history, bandHistory]) => ({ stats, history, statPeriod, bandHistory }));
  }

  // The raw states from a day before the period, so a run over midnight isn't counted twice, and the counters before them
  fetchCount(p, until) {
    const { series } = this.config;
    const raw =
      p.end > rawFrom()
        ? historyRequest(this._hass, series.map((line) => line.states), Math.max(addDays(p.start, -1), rawFrom()), until)
        : Promise.resolve({});
    const stats =
      p.start < rawFrom() ? statisticsRequest(this._hass, series.map((line) => line.entity), p.start, Math.min(p.end, rawFrom()), p.isDay ? "hour" : "day", ["change"]) : Promise.resolve({});
    return Promise.all([raw, stats]).then(([history, stats]) => ({ history, stats }));
  }

  countLines(p) {
    const { series, gap = 0 } = this.config;
    const { history, stats } = this.data;
    const until = Math.min(Date.now(), p.end);
    const from = Math.min(
      ...series.flatMap((line) => [...(stats[line.entity] || []).slice(0, 1).map(statTime), ...[line.states].flat().flatMap((id) => (history[id] || []).slice(0, 1).map(historyTime))])
    );
    return series.map((line) => {
      const blocks = onIntervals(thresholdHistory(history, line), line.states, addDays(p.start, -1), until);
      const events = [
        ...(stats[line.entity] || []).filter((stat) => stat.change > 0).map((stat) => ({ time: statTime(stat), value: stat.change })),
        ...runStarts(blocks, gap * 60 * 1000, p.start).map((time) => ({ time, value: 1 })),
      ];
      if (!p.isDay) return countBars(events, p, from);
      let total = 0;
      return from < p.end ? steps(0, events.map(({ time, value }) => ({ time, value: (total += value) })), p.start, until) : [];
    });
  }

  lines(p) {
    if (this.config.count) return this.countLines(p);
    const { series, bars } = this.config;
    const { stats, history, statPeriod } = this.data;
    const until = Math.min(Date.now(), p.end);
    if (bars && this.fromStates(p)) {
      const lines = series.map((line) => {
        if (line.total) return null;
        const blocks = onIntervals(history, line.states, p.start, until);
        return p.isDay ? risingLine(blocks, p.start, until) : dayBars(blocks, p);
      });
      return p.isDay ? withTotal(lines, sumLines) : withTotal(lines, (parts) => parts[0].map((point, i) => ({ ...point, value: parts.reduce((sum, part) => sum + part[i].value, 0) })));
    }
    if (bars && p.isDay) {
      // Running totals from midnight, each statistic counted at its end
      const step = STAT_MS[statPeriod];
      const lines = series.map((line) => {
        if (line.total) return null;
        let total = 0;
        const points = (stats[line.entity] || [])
          .filter((stat) => stat.change !== null && stat.change !== undefined)
          .map((stat) => ({ time: Math.min(statTime(stat) + step, until), value: (total += stat.change) }));
        return [{ time: p.start, value: 0 }, ...points];
      });
      return withTotal(lines, sumLines);
    }
    if (bars) return barLines(series, stats, p);
    const half = STAT_MS[statPeriod] / 2;
    return series.map((line) => {
      if (this.isRaw(line)) return historyPoints(history[line.entity], line.attribute, p.start, until);
      return (stats[line.entity] || [])
        .filter((stat) => stat.mean !== null && stat.mean !== undefined)
        .map((stat) => ({ time: statTime(stat) + half, value: stat.mean }));
    });
  }

  visible(index) {
    return !this.hiddenNames.has(this.config.series[index].name);
  }

  get bands() {
    return this.config.bars ? [] : this.config.bands || [];
  }

  // Each band's on blocks in the period, empty while hidden
  bandBlocks(p) {
    const until = Math.min(Date.now(), p.end);
    const history = this.data?.bandHistory || {};
    return this.bands.map((band) => (this.hiddenNames.has(band.name) ? [] : onIntervals(history, band.states, p.start, until)));
  }

  render() {
    const root = this.shadowRoot;
    if (!root || !this.config || !this.period) return;
    const p = this.period;
    const width = Math.max(this.clientWidth - 32, 200);
    this.plot = null;
    let body;
    if (this.error) body = `<div class="note">${this.error}</div>`;
    else if (!this.data) body = `<div class="note">Loading…</div>`;
    else {
      this.drawn = this.lines(p);
      body = this.drawn.some((line, index) => line.length && this.visible(index))
        ? this.chart(width, p, this.drawn)
        : `<div class="note">No data for this period</div>`;
    }
    const items = this.config.series
      .map((line, index) => {
        const dot = line.dashed ? `background:transparent;border:2px dashed ${line.color};box-sizing:border-box` : `background:${line.color}`;
        return { group: line.group, html: `<span class="toggle${this.visible(index) ? "" : " off"}" data-index="${index}"><i style="${dot}"></i>${line.name}</span>` };
      })
      .concat(
        this.bands.map((band) => ({
          group: band.group,
          html: `<span class="toggle${this.hiddenNames.has(band.name) ? " off" : ""}" data-band="${band.name}"><i style="background:${band.color};opacity:0.5;border-radius:2px"></i>${band.name}</span>`,
        }))
      );
    // One line per group, in the order the groups first come
    const groups = [...new Set(items.map((item) => item.group))];
    const legend = groups.some(Boolean)
      ? groups
          .map((group) => `<div class="legend">${group ? `<b>${group}</b>` : ""}${items.filter((item) => item.group === group).map((item) => item.html).join("")}</div>`)
          .join("")
      : `<div class="legend">${items.map((item) => item.html).join("")}</div>`;
    const bandHint =
      this.bands.length && p.start < rawFrom() ? `<div class="hint">The shaded periods are only for the last ${RAW_DAYS} days: HA keeps raw states that long</div>` : "";
    root.innerHTML = `<style>${STYLE}
      .note { height: ${this.height}px; }
      .toggle { cursor: pointer; user-select: none; }
      .toggle.off { opacity: 0.4; text-decoration: line-through; }
    </style><ha-card>${this.header()}${legend}${bandHint}${body}</ha-card>`;
    this.wire();
    root.querySelectorAll(".toggle").forEach((node) =>
      node.addEventListener("click", () => {
        const name = node.dataset.band ?? this.config.series[node.dataset.index].name;
        if (this.hiddenNames.has(name)) this.hiddenNames.delete(name);
        else this.hiddenNames.add(name);
        saveHidden(this.key, this.hiddenNames);
        this.render();
      })
    );
  }

  chart(width, p, lines) {
    const { series } = this.config;
    const bars = this.isBars(p);
    const height = this.height;
    const shown = lines.map((_, index) => index).filter((index) => this.visible(index));
    const values = shown.flatMap((index) => lines[index].map((point) => point.value));
    let low = Math.min(...values);
    let high = Math.max(...values);
    const margin = (high - low) * 0.1 || Math.abs(high) * 0.1 || 1;
    // Time totals start at 0, the other lines fit their values (outside can be below 0)
    low = this.config.bars ? 0 : low - margin;
    // Counts get whole numbers on the 4 lines of the scale
    high = this.config.count ? Math.max(4, Math.ceil(high / 4) * 4) : high + margin;
    const plotWidth = width - PAD.left - PAD.right;
    const plotHeight = height - PAD.top - PAD.bottom;
    const x = xAxis(p, PAD.left, plotWidth);
    const y = (value) => PAD.top + (1 - (value - low) / (high - low)) * plotHeight;
    this.plot = { p, left: PAD.left, width: plotWidth, top: PAD.top, bottom: PAD.top + plotHeight, svgWidth: width, x };

    let svg = "";
    // The bands under everything else
    this.drawnBands = this.bandBlocks(p);
    this.drawnBands.forEach((blocks, index) => {
      const { color, opacity = 0.15 } = this.bands[index];
      for (const block of blocks)
        svg += `<rect x="${x(block.from)}" y="${PAD.top}" width="${Math.max(1, x(block.to) - x(block.from))}" height="${plotHeight}" fill="${color}" fill-opacity="${opacity}"/>`;
    });
    for (let i = 0; i <= 4; i++) {
      const top = PAD.top + (plotHeight * (4 - i)) / 4;
      svg += `<line class="grid" x1="${PAD.left}" x2="${width - PAD.right}" y1="${top}" y2="${top}"/>`;
      svg += `<text x="${PAD.left - 6}" y="${top + 4}" text-anchor="end">${formatValue(low + ((high - low) * i) / 4)}</text>`;
    }
    svg += tickLabels(p, x, plotWidth, height - 6);

    if (bars) {
      shown.forEach((index, column) => {
        for (const point of lines[index]) {
          const slot = x(point.end) - x(point.time);
          const barWidth = Math.max(1, (slot * 0.8) / shown.length - (shown.length > 1 && slot > 24 ? 1 : 0));
          const left = x(point.time) + (slot - barWidth * shown.length) / 2 + column * barWidth;
          const top = y(point.value);
          svg += `<rect x="${left}" y="${top}" width="${barWidth}" height="${Math.max(0, y(0) - top)}" fill="${series[index].color}"/>`;
        }
      });
    } else {
      // A statistics line breaks where the sensor sent nothing for a while
      const gap = this.config.bars ? Infinity : 3 * STAT_MS[this.data.statPeriod];
      shown.forEach((index) => {
        const line = lines[index];
        if (!line.length) return;
        const { color, dashed, width: lineWidth = dashed ? 1.5 : 2 } = series[index];
        const raw = this.isRaw(series[index]);
        const path = line.map((point, i) => `${i && (raw || point.time - line[i - 1].time <= gap) ? "L" : "M"}${x(point.time)},${y(point.value)}`).join("");
        svg += `<path d="${path}" fill="none" stroke="${color}" stroke-width="${lineWidth}" stroke-linejoin="round"${dashed ? ' stroke-dasharray="6 4"' : ""}/>`;
      });
    }
    svg += `<line class="cursor" style="display:none"/>`;
    return `<div class="plot"><svg class="chart" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">${svg}</svg><div class="tip"></div></div>`;
  }

  format(value, line) {
    if (value === null || value === undefined) return "–";
    const unit = line.unit ?? this.config.unit;
    if (unit === "h") return formatHours(value);
    return `${formatValue(value)}${unit ? ` ${unit}` : ""}`;
  }

  hoverAt(time) {
    const { x, p } = this.plot;
    const { series } = this.config;
    const bars = this.isBars(p);
    // A rising line between two points: the value at that time, not the last point's
    const between = (points) => {
      const after = points.findIndex((point) => point.time > time);
      if (after <= 0) return after === 0 ? null : points.length && time <= points[points.length - 1].time ? points[points.length - 1].value : null;
      const before = points[after - 1];
      const next = points[after];
      return before.value + ((next.value - before.value) * (time - before.time)) / (next.time - before.time || 1);
    };
    const rows = series
      .map((line, index) => {
        if (!this.visible(index)) return "";
        const points = this.drawn[index];
        let value;
        if (bars) value = points.find((point) => point.time <= time && time < point.end)?.value;
        else if (this.config.bars) value = between(points);
        else value = valueAt(points, time);
        return `<div><i style="background:${line.color}"></i>${line.name}: ${this.format(value, line)}</div>`;
      })
      .join("") +
      (this.drawnBands || [])
        .map((blocks, index) =>
          blocks.some((block) => block.from <= time && time < block.to)
            ? `<div><i style="background:${this.bands[index].color};border-radius:2px"></i>${this.bands[index].name}</div>`
            : ""
        )
        .join("");
    let label;
    if (bars) {
      const bucket = BUCKETS[p.range];
      if (bucket === "day") label = formatDay(startOfDay(time));
      else if (bucket === "month") label = formatMonth(time, "long");
      else {
        const point = this.drawn.flat().find((point) => point.time <= time && time < point.end);
        label = point ? `${formatDay(point.time)} – ${formatDay(addDays(point.end, -1))}` : formatDay(time);
      }
    } else label = p.isDay ? formatTime(time) : p.range === "Week" || p.range === "Month" ? `${formatDay(time)} ${formatTime(time)}` : formatDay(time);
    return { x: x(time), html: `<b>${label}</b>${rows}` };
  }
}

const TIMELINE_ROW = 30;
const TIMELINE_BAR = 14;

//   type: custom:frog-timeline            one line per row with blocks while any of its entities is on, from the raw
//   title: Heating by room                states (the last 31 days), and on the right the hours on in the period
//   range: input_select.climate_range
//   color: "#ef4444"                      (optional, the blocks of every row, a row's own color wins)
//   off_color: "#ef4444"                  (optional, also draw the blocks while off, e.g. offline)
//   on_text: heating                      (optional, the hover text while on, and off_text while off)
//   value: percent                        (optional, the share of the period on instead of the hours, e.g. uptime;
//                                         only the time with a known state counts)
//   rows:
//     - name: Living room
//       states: [binary_sensor.heating_living_room_balcony_trv, binary_sensor.heating_living_room_kitchen_trv]
//       color: "#f59e0b"                  (optional)
//       off_color: ""                     (optional, "" draws nothing while off, e.g. a PC that is turned off)
//       above: 500                        (optional, the states are numbers, on while above this)
//   offline_stat: true                    (optional, with value: percent, for binary_sensor.<device>_online rows: a period
//                                         that starts before the raw states is drawn per day, each day split by its
//                                         share on. Days without raw states take it from the statistics of
//                                         sensor.<device>_offline_day, the offline % of the last 24 h)
const offlineStat = (states) => states.replace(/^binary_sensor\.(.+)_online$/, "sensor.$1_offline_day");

// The share on per day, 0 to 1, from statistics rows of an offline % over the last 24 h. The last hour of a day covers
// that day, one row per day (Year) is its mean, so an outage there spreads over two days
const shareByDay = (stats) => {
  const shares = new Map();
  for (const { start, end, mean } of stats || []) {
    if (!Number.isFinite(mean) || (end - start <= HOUR_MS && new Date(start).getHours() < 18)) continue;
    shares.set(startOfDay(start), Math.max(0, Math.min(1, 1 - mean / 100)));
  }
  return shares;
};

class FrogTimeline extends WellnessCard {
  setConfig(config) {
    // Not "on:", YAML reads that key as true
    if (!Array.isArray(config.rows) || !config.rows.every((row) => row.states)) throw new Error("rows with states are required");
    super.setConfig(config);
  }

  getCardSize() {
    return 1 + this.config.rows.length;
  }

  watched(p) {
    return p.isDay ? this.config.rows.map((row) => row.states).flat() : [];
  }

  fetch(p) {
    const states = this.config.rows.map((row) => row.states);
    const raw = historyRequest(this._hass, states, Math.max(p.start, rawFrom()), Math.min(Date.now(), p.end));
    if (!this.perDay(p)) return raw;
    const stats = statisticsRequest(this._hass, states.map(offlineStat), p.start, Math.min(p.end, rawFrom()), p.range === "Year" ? "day" : "hour", ["mean"]);
    return Promise.all([raw, stats]).then((parts) => Object.assign({}, ...parts));
  }

  perDay(p) {
    return Boolean(this.config.offline_stat) && p.start < rawFrom();
  }

  // {from, to, known hours, share on} per day, without the days nothing is known about
  dayShares(row, p, until) {
    const old = shareByDay(this.data[offlineStat(row.states)]);
    return days(p)
      .filter((day) => day < until)
      .map((from) => {
        const to = Math.min(addDays(from, 1), until);
        if (from < rawFrom()) return { from, to, known: old.has(from) ? (to - from) / HOUR_MS : 0, share: old.get(from) };
        const on = hoursIn(row.on, from, to);
        const known = on + hoursIn(row.off, from, to);
        return { from, to, known, share: known ? on / known : undefined };
      })
      .filter((day) => day.known);
  }

  // The hours on, or the share of the known time on
  total(row, p, until) {
    if (row.days) {
      const known = row.days.reduce((sum, day) => sum + day.known, 0);
      return known ? `${formatValue((row.days.reduce((sum, day) => sum + day.known * day.share, 0) / known) * 100)} %` : "–";
    }
    const on = hoursIn(row.on, p.start, until);
    if (this.config.value !== "percent") return formatHours(on);
    const known = on + hoursIn(row.off, p.start, until);
    return known ? `${formatValue((on / known) * 100)} %` : "–";
  }

  render() {
    const root = this.shadowRoot;
    if (!root || !this.config || !this.period) return;
    const p = this.period;
    const { rows, color, off_color: offColor } = this.config;
    const width = Math.max(this.clientWidth - 32, 200);
    const until = Math.min(Date.now(), p.end);
    const height = rows.length * TIMELINE_ROW;
    const note = (text) => `<div class="note" style="height:${height}px">${text}</div>`;
    this.plot = null;
    let body;
    if (this.error) body = note(this.error);
    else if (!this.data) body = note("Loading…");
    else if (p.end <= rawFrom() && !this.perDay(p)) body = note(`HA keeps raw states for ${RAW_DAYS} days, there is nothing for this period`);
    else {
      const plotWidth = width - PAD.left - PAD.right;
      const x = xAxis(p, PAD.left, plotWidth);
      this.rows = rows.map((row) => ({
        ...row,
        color: row.color || color || EXERCISE_COLOR,
        offColor: row.off_color ?? offColor,
        on: onIntervals(thresholdHistory(this.data, row), row.states, p.start, until),
        off: onIntervals(thresholdHistory(this.data, row), row.states, p.start, until, "off"),
      }));
      if (this.perDay(p)) for (const row of this.rows) row.days = this.dayShares(row, p, until);
      this.plot = { p, left: PAD.left, width: plotWidth, top: 0, bottom: height, svgWidth: width, x };
      let svg = "";
      this.rows.forEach((row, i) => {
        const top = i * TIMELINE_ROW;
        const blocks = [...(row.offColor ? row.off.map((block) => ({ ...block, color: row.offColor })) : []), ...row.on.map((block) => ({ ...block, color: row.color }))];
        svg += `<text x="${PAD.left}" y="${top + 11}">${row.name}</text>`;
        svg += `<text x="${width - PAD.right}" y="${top + 11}" text-anchor="end">${this.total(row, p, until)}</text>`;
        const track = { left: PAD.left, width: plotWidth, top: top + TIMELINE_ROW - TIMELINE_BAR - 2, height: TIMELINE_BAR };
        svg += row.days ? this.daysSvg(row, x, track) : trackSvg(blocks, x, track);
      });
      svg += tickLabels(p, x, plotWidth, height + 14);
      svg += `<line class="cursor" style="display:none"/>`;
      body = `<div class="plot"><svg class="chart" width="${width}" height="${height + 20}" viewBox="0 0 ${width} ${height + 20}">${svg}</svg><div class="tip"></div></div>`;
    }
    const hint = !this.perDay(p) && p.start < rawFrom() && p.end > rawFrom() ? `<div class="hint">Only the last ${RAW_DAYS} days: HA keeps raw states that long</div>` : "";
    root.innerHTML = `<style>${STYLE}</style><ha-card>${this.header()}${body}${hint}</ha-card>`;
    this.wire();
  }

  // The on share of each day from the bottom, the off one above it. Any outage over 0.5 % gets at least 2 px
  daysSvg(row, x, track) {
    const merged = [];
    for (const { from, to, share } of row.days) {
      const off = share > 0.995 ? 0 : Math.max(2, Math.round((1 - share) * track.height));
      const last = merged[merged.length - 1];
      if (last && last.off === off && last.to === from) last.to = to;
      else merged.push({ from, to, off });
    }
    const rect = ({ from, to }, top, height, color) =>
      height > 0 ? `<rect x="${x(from)}" y="${top}" width="${Math.max(x(to) - x(from), 1)}" height="${height}" fill="${color}"/>` : "";
    return (
      trackSvg([], x, track) +
      merged.map((block) => rect(block, track.top + block.off, track.height - block.off, row.color)).join("") +
      (row.offColor ? merged.map((block) => rect(block, track.top, block.off, row.offColor)).join("") : "")
    );
  }

  hoverAt(time) {
    const { x, p } = this.plot;
    const { on_text: onText = "on", off_text: offText = "off" } = this.config;
    if (this.perDay(p)) {
      const rows = this.rows
        .map((row) => {
          const day = row.days.find(({ from, to }) => from <= time && time < to);
          const color = !day ? "var(--divider-color)" : day.share > 0.995 || !row.offColor ? row.color : row.offColor;
          return `<div><i style="background:${color}"></i>${row.name}: ${day ? `${formatValue(day.share * 100)} % ${onText}` : "–"}</div>`;
        })
        .join("");
      return { x: x(time), html: `<b>${formatDay(time)}</b>${rows}` };
    }
    const span = (block, text) => `${text} ${formatTime(block.from)}–${formatTime(block.to)}, ${formatHours((block.to - block.from) / HOUR_MS)}`;
    const inside = (block) => block.from <= time && time < block.to;
    const rows = this.rows
      .map((row) => {
        const on = row.on.find(inside);
        const off = row.off.find(inside);
        const text = on ? span(on, onText) : off ? span(off, offText) : "–";
        return `<div><i style="background:${on ? row.color : off && row.offColor ? row.offColor : "var(--divider-color)"}"></i>${row.name}: ${text}</div>`;
      })
      .join("");
    return { x: x(time), html: `<b>${p.isDay ? formatTime(time) : `${formatDay(time)} ${formatTime(time)}`}</b>${rows}` };
  }
}

//   type: custom:frog-sleep-times         one bar per night from the bedtime to the next wakeup, and a tick at the
//   title: Bedtime and wakeup             planned bedtime. Nights from the nights attribute of the entity
//   info: text                            (optional, like frog-daily-chart)
//   range: input_select.sleep_range
//   entity: sensor.sleep_history          (nights: [{n: evening date, p: planned "HH:MM", b: bedtime, w: wakeup}])
const WAKEUP_COLOR = "#f59e0b";

// Hours after noon of the night's date, so 23:00 is 11 and 01:30 the next day 13.5
const nightHours = (night, time) => {
  const [year, month, day] = night.split("-").map(Number);
  return (time - new Date(year, month - 1, day, 12).getTime()) / HOUR_MS;
};

const clockHours = (clock) => {
  const [hour, minute] = String(clock || "").split(":").map(Number);
  if (!Number.isFinite(hour) || !Number.isFinite(minute)) return null;
  return (hour < 12 ? hour + 12 : hour - 12) + minute / 60;
};

// The nights of the period by the evening's day: planned, bedtime and wakeup as hours after noon (or null)
const sleepNights = (nights, p) => {
  const result = new Map();
  for (const night of nights || []) {
    const date = parseDate(night.n);
    if (!date || date.getTime() < p.start || date.getTime() >= p.end) continue;
    const time = (value) => (value ? Date.parse(value) : NaN);
    const bedtime = time(night.b);
    const wakeup = time(night.w);
    result.set(date.getTime(), {
      planned: clockHours(night.p),
      bedtime: Number.isFinite(bedtime) ? nightHours(night.n, bedtime) : null,
      wakeup: Number.isFinite(wakeup) ? nightHours(night.n, wakeup) : null,
      bedtimeAt: Number.isFinite(bedtime) ? bedtime : null,
      wakeupAt: Number.isFinite(wakeup) ? wakeup : null,
    });
  }
  return result;
};

const hoursClock = (hours) => {
  const minutes = Math.round(hours * 60);
  return `${pad((Math.floor(minutes / 60) + 12) % 24)}:${pad(((minutes % 60) + 60) % 60)}`;
};

class FrogSleepTimes extends WellnessCard {
  setConfig(config) {
    if (!config.entity) throw new Error("entity is required");
    super.setConfig(config);
  }

  ready() {
    return Boolean(this._hass.states[this.config.entity]);
  }

  watched() {
    return [this.config.entity];
  }

  fetch() {
    return Promise.resolve({ nights: this._hass.states[this.config.entity]?.attributes.nights || [] });
  }

  render() {
    const root = this.shadowRoot;
    if (!root || !this.config || !this.period) return;
    const p = this.period;
    const width = Math.max(this.clientWidth - 32, 200);
    const note = (text) => `<div class="note">${text}</div>`;
    this.plot = null;
    let body;
    if (this.error) body = note(this.error);
    else if (!this.data) body = note("Loading…");
    else {
      this.nights = sleepNights(this.data.nights, p);
      const values = [...this.nights.values()].flatMap((night) => [night.planned, night.bedtime, night.wakeup]).filter((value) => value !== null);
      // 22:00 to 10:00 at least, more when a night needs it
      const low = Math.max(0, Math.floor(Math.min(10, ...values)) - (values.some((value) => value < 10) ? 1 : 0));
      const high = Math.min(26, Math.ceil(Math.max(22, ...values)) + (values.some((value) => value > 22) ? 1 : 0));
      const plotWidth = width - PAD.left - PAD.right;
      const bottom = HEIGHT - PAD.bottom;
      const x = xAxis(p, PAD.left, plotWidth);
      const y = (hours) => PAD.top + ((hours - low) / (high - low)) * (bottom - PAD.top);
      const slot = plotWidth / days(p).length;
      const bar = Math.max(2, Math.min(14, slot * 0.6));
      this.plot = { p, left: PAD.left, width: plotWidth, top: PAD.top, bottom, svgWidth: width, x };
      let svg = "";
      const step = high - low > 14 ? 4 : 2;
      for (let hours = Math.ceil(low / step) * step; hours <= high; hours += step)
        svg += `<line class="grid" x1="${PAD.left}" x2="${PAD.left + plotWidth}" y1="${y(hours)}" y2="${y(hours)}"/><text x="${PAD.left - 6}" y="${y(hours) + 4}" text-anchor="end">${hoursClock(hours)}</text>`;
      for (const [day, night] of this.nights) {
        const middle = x(day + DAY_MS / 2);
        const left = middle - bar / 2;
        if (night.bedtime !== null && night.wakeup !== null && night.wakeup > night.bedtime)
          svg += `<rect x="${left}" y="${y(night.bedtime)}" width="${bar}" height="${y(night.wakeup) - y(night.bedtime)}" rx="2" fill="${SLEEP_COLOR}"/>`;
        else {
          if (night.bedtime !== null) svg += `<rect x="${left}" y="${y(night.bedtime) - 1.5}" width="${bar}" height="3" fill="${SLEEP_COLOR}"/>`;
          if (night.wakeup !== null) svg += `<rect x="${left}" y="${y(night.wakeup) - 1.5}" width="${bar}" height="3" fill="${WAKEUP_COLOR}"/>`;
        }
        if (night.planned !== null)
          svg += `<line x1="${left - 2}" x2="${left + bar + 2}" y1="${y(night.planned)}" y2="${y(night.planned)}" stroke="var(--primary-text-color)" stroke-width="2" stroke-dasharray="2 2"/>`;
      }
      svg += tickLabels(p, x, plotWidth, HEIGHT - 6);
      svg += `<line class="cursor" style="display:none"/>`;
      body = this.nights.size
        ? `<div class="plot"><svg class="chart" width="${width}" height="${HEIGHT}" viewBox="0 0 ${width} ${HEIGHT}">${svg}</svg><div class="tip"></div></div>`
        : note("No nights recorded in this period yet");
    }
    const legend = `<div class="legend"><span><i style="background:${SLEEP_COLOR}"></i>Bedtime to wakeup</span><span><i style="background:var(--primary-text-color)"></i>Planned bedtime</span></div>`;
    root.innerHTML = `<style>${STYLE}</style><ha-card>${this.header()}${legend}${body}</ha-card>`;
    this.wire();
  }

  hoverAt(time) {
    const { x } = this.plot;
    const day = startOfDay(time);
    const night = this.nights.get(day);
    if (!night) return null;
    const late = night.bedtime !== null && night.planned !== null ? Math.round((night.bedtime - night.planned) * 60) : 0;
    const rows = [
      night.planned !== null && `Planned bedtime: ${hoursClock(night.planned)}`,
      night.bedtimeAt !== null && `Bedtime: ${formatTime(night.bedtimeAt)}${late ? `, ${formatHours(Math.abs(late) / 60)} ${late > 0 ? "later" : "earlier"}` : ""}`,
      night.wakeupAt !== null && `Wakeup: ${formatTime(night.wakeupAt)}`,
      night.bedtimeAt !== null && night.wakeupAt !== null && `Between: ${formatHours((night.wakeupAt - night.bedtimeAt) / HOUR_MS)}`,
    ]
      .filter(Boolean)
      .map((row) => `<div>${row}</div>`)
      .join("");
    const name = new Date(day).toLocaleDateString("en-GB", { weekday: "short" });
    return { x: x(day + DAY_MS / 2), html: `<b>Night of ${name} ${formatDay(day)}</b>${rows}` };
  }
}

// The temperature sensors of each room (packages/room_temperature.yaml): the picked ones are entity ids with commas
// in input_text.room_sensors_<room>, the adjustment is input_number.room_temperature_adjustment_<room> and the
// result sensor.room_temperature_<room>. A room lists the temperature sensors of its area, and the climate entities
// there whose device has no temperature sensor (a thermostat, a towel heater), then its extra ones
//   type: custom:frog-room-sensors
//   rooms:
//     - room: bedroom
//       name: Bedroom
//       area: spalnia
//       extra: [climate.thermostat_master_local]   (optional)
//       exclude: [sensor.fridge_temperature]        (optional)
const ROOM_TEXT_MAX = 255;

const escapeHtml = (text) => String(text).replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char]);

const pickedSensors = (hass, room) =>
  (hass.states[`input_text.room_sensors_${room}`]?.state || "")
    .split(",")
    .map((id) => id.trim())
    .filter((id) => /^[a-z_]+\./.test(id));

// Like the room temperature: a valve's own sensor without the calibration HA sets
const sensorTemperature = (hass, entityId) => {
  const raw = entityId.endsWith("_trv_local_temperature") && entityId.replace("_local_temperature", "_raw_temperature");
  const state = hass.states[(raw && hass.states[raw] && raw) || entityId];
  if (!state) return null;
  const value = parseFloat(entityId.startsWith("climate.") ? state.attributes.current_temperature : state.state);
  return Number.isFinite(value) ? value : null;
};

const roomSensorOptions = (hass, room) => {
  const entries = Object.values(hass.entities || {});
  const areaOf = (entry) => entry.area_id || hass.devices?.[entry.device_id]?.area_id;
  const usable = (entry) => hass.states[entry.entity_id] && !entry.hidden && !entry.entity_category && entry.platform !== "template";
  const sensors = entries.filter(
    (entry) => usable(entry) && entry.entity_id.startsWith("sensor.") && hass.states[entry.entity_id].attributes.device_class === "temperature"
  );
  const withSensor = new Set(sensors.map((entry) => entry.device_id).filter(Boolean));
  const climates = entries.filter(
    (entry) =>
      usable(entry) && entry.entity_id.startsWith("climate.") && "current_temperature" in hass.states[entry.entity_id].attributes && !withSensor.has(entry.device_id)
  );
  const exclude = new Set(room.exclude || []);
  const inArea = [...sensors, ...climates].filter((entry) => areaOf(entry) === room.area).map((entry) => entry.entity_id);
  return [...new Set([...inArea, ...(room.extra || [])])].filter((id) => hass.states[id] && !exclude.has(id));
};

class FrogRoomSensors extends HTMLElement {
  setConfig(config) {
    if (!config.rooms?.length) throw new Error("rooms is required");
    config.rooms.forEach((room) => {
      if (!room.room || !room.area) throw new Error("every room needs room and area");
    });
    this.config = config;
    this.key = null;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.addEventListener("change", (event) => this.changed(event.target));
      this.shadowRoot.addEventListener("click", (event) => {
        const button = event.target.closest?.("[data-remove]");
        if (!button) return;
        this.save(button.dataset.room, pickedSensors(this._hass, button.dataset.room).filter((id) => id !== button.dataset.remove));
        // A focused button would hold back the redraw, like an open list
        button.blur();
      });
    }
    this.rooms = this.config.rooms.map((room) => {
      const picked = pickedSensors(hass, room.room);
      const options = roomSensorOptions(hass, room);
      const item = (id) => ({ id, name: hass.states[id]?.attributes.friendly_name || id, value: sensorTemperature(hass, id) });
      return {
        ...room,
        picked: picked.map(item),
        options: options.filter((id) => !picked.includes(id)).map(item),
        adjustment: hass.states[`input_number.room_temperature_adjustment_${room.room}`]?.state,
        result: hass.states[`sensor.room_temperature_${room.room}`]?.state,
      };
    });
    const key = JSON.stringify(this.rooms);
    // A redraw would close an open list or drop a number being typed, so it waits until they lose focus
    if (key === this.key || this.shadowRoot.activeElement) return;
    this.key = key;
    this.render();
  }

  getCardSize() {
    return 1 + this.config.rooms.length * 2;
  }

  save(room, ids) {
    this._hass.callService("input_text", "set_value", { entity_id: `input_text.room_sensors_${room}`, value: ids.join(",") });
  }

  changed(target) {
    const room = target.dataset?.room;
    if (!room) return;
    if (target.tagName === "SELECT" && target.value) {
      const ids = [...pickedSensors(this._hass, room), target.value];
      if (ids.join(",").length <= ROOM_TEXT_MAX) this.save(room, ids);
    } else if (target.tagName === "INPUT") {
      const value = Math.min(20, Math.max(-20, Number(target.value) || 0));
      this._hass.callService("input_number", "set_value", { entity_id: `input_number.room_temperature_adjustment_${room}`, value });
    }
    target.blur();
  }

  render() {
    const degrees = (value) => (value === null || value === undefined || !Number.isFinite(Number(value)) ? "–" : `${formatValue(Number(value))} °C`);
    const rooms = this.rooms
      .map((room) => {
        const used = room.picked.map((item) => item.id).join(",").length;
        const chips = room.picked
          .map(
            (item) =>
              `<span class="chip">${escapeHtml(item.name)} <b>${degrees(item.value)}</b><button data-room="${room.room}" data-remove="${item.id}" title="Remove">×</button></span>`
          )
          .join("");
        const options = room.options
          .map((item) => `<option value="${item.id}"${used + item.id.length + 1 > ROOM_TEXT_MAX ? " disabled" : ""}>${escapeHtml(item.name)} · ${degrees(item.value)}</option>`)
          .join("");
        const add = room.options.length ? `<select data-room="${room.room}"><option value="">+ Sensor</option>${options}</select>` : "";
        return `<div class="room">
          <div class="head"><span>${escapeHtml(room.name || room.room)}</span><b>${degrees(room.result)}</b></div>
          <div class="chips">${chips || '<span class="empty">No sensor</span>'}${add}</div>
          <label>Adjustment <input type="number" min="-20" max="20" step="0.1" value="${escapeHtml(room.adjustment ?? 0)}" data-room="${room.room}"> °C</label>
        </div>`;
      })
      .join("");
    this.shadowRoot.innerHTML = `<style>${STYLE}${ROOM_STYLE}</style><ha-card>${this.config.title ? `<div class="title">${escapeHtml(this.config.title)}</div>` : ""}${rooms}</ha-card>`;
  }
}

const ROOM_STYLE = `
  .room { padding: 8px 0; border-top: 1px solid var(--divider-color); font-size: 14px; }
  .room:first-of-type { border-top: none; }
  .head { display: flex; justify-content: space-between; font-weight: 500; margin-bottom: 6px; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 6px; }
  .chip { display: inline-flex; align-items: center; gap: 4px; padding: 2px 4px 2px 10px; border-radius: 12px; background: var(--secondary-background-color); font-size: 13px; }
  .chip button { border: none; background: none; color: var(--secondary-text-color); font-size: 16px; cursor: pointer; padding: 0 4px; }
  .empty { color: var(--secondary-text-color); font-size: 13px; }
  select, input { font: inherit; font-size: 13px; color: var(--primary-text-color); background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: 6px; padding: 3px 6px; }
  select { max-width: 100%; }
  input { width: 70px; }
  label { color: var(--secondary-text-color); font-size: 13px; }
`;

// Schedule times (packages/timings.yaml): per picker an anchor (a set time, wakeup, bedtime, sunset or sunrise),
// the set time, an adjustment of -10 h to +10 h and, for a heater, its length. The selects are 24 h on every
// browser. The adjustment is only open with an anchor, a set time has none (an automation sets it to 0).
//   type: custom:frog-time-pickers
//   rows:
//     - key: blinds_close
//       name: Blinds close
//       duration: true          (optional, input_number.time_duration_<key> in hours)
//     - key: meeting_sign
//       name: Meeting sign
//       before: 180             (only minutes before something, up to this many)
//     - key: birthday_mine
//       name: My birthday
//       date: true              (a day and month every year, input_datetime.date_<key>, the year is ignored)
//     - key: weekly_report
//       name: Weekly report
//       weekday: true           (once a week, the day is input_select.time_weekday_<key>)
const OFFSET_MAX = 600;

// Minutes as sign, hours and minutes, and back, kept inside -max..max
const offsetParts = (minutes) => {
  const value = Math.round(Number(minutes) || 0);
  return { sign: value < 0 ? -1 : 1, hours: Math.floor(Math.abs(value) / 60), minutes: Math.abs(value) % 60 };
};
const offsetMinutes = (sign, hours, minutes, max = OFFSET_MAX) => Math.max(-max, Math.min(max, sign * (Number(hours) * 60 + Number(minutes))));

const selectHtml = (name, values, current, disabled, label = (value) => value) =>
  `<select data-part="${name}"${disabled ? " disabled" : ""}>${values
    .map((value) => `<option value="${value}"${String(value) === String(current) ? " selected" : ""}>${label(value)}</option>`)
    .join("")}</select>`;

const range = (from, to, step = 1) => Array.from({ length: Math.floor((to - from) / step) + 1 }, (_, i) => from + i * step);

class FrogTimePickers extends HTMLElement {
  setConfig(config) {
    if (!config.rows?.length) throw new Error("rows is required");
    this.config = config;
    this.key = null;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.addEventListener("change", (event) => this.changed(event.target));
    }
    const state = (id) => hass.states[id]?.state;
    this.rows = this.config.rows.map((row) => ({
      ...row,
      anchor: state(`input_select.time_anchor_${row.key}`),
      options: hass.states[`input_select.time_anchor_${row.key}`]?.attributes.options || [],
      at: state(`input_datetime.time_at_${row.key}`),
      offset: state(`input_number.time_offset_${row.key}`),
      length: state(`input_number.time_duration_${row.key}`),
      next: state(`sensor.time_${row.key}`),
      day: row.date ? state(`input_datetime.date_${row.key}`) : undefined,
      weekday: row.weekday ? state(`input_select.time_weekday_${row.key}`) : undefined,
      weekdays: row.weekday ? hass.states[`input_select.time_weekday_${row.key}`]?.attributes.options || [] : undefined,
    }));
    const key = JSON.stringify(this.rows);
    if (key === this.key || this.shadowRoot.activeElement) return;
    this.key = key;
    this.render();
  }

  getCardSize() {
    return 1 + this.config.rows.length * 2;
  }

  call(domain, service, data) {
    this._hass.callService(domain, service, data);
  }

  changed(target) {
    const box = target.closest?.("[data-key]");
    if (!box) return;
    const key = box.dataset.key;
    const part = (name) => box.querySelector(`[data-part="${name}"]`)?.value;
    const name = target.dataset.part;
    if (name === "anchor") this.call("input_select", "select_option", { entity_id: `input_select.time_anchor_${key}`, option: target.value });
    else if (name === "weekday") this.call("input_select", "select_option", { entity_id: `input_select.time_weekday_${key}`, option: target.value });
    else if (name === "day" || name === "month") {
      // A leap year, so 29.02 can be set too
      const date = `2000-${part("month")}-${part("day")}`;
      this.call("input_datetime", "set_datetime", { entity_id: `input_datetime.date_${key}`, date });
    } else if (name === "hour" || name === "minute")
      this.call("input_datetime", "set_datetime", { entity_id: `input_datetime.time_at_${key}`, time: `${part("hour")}:${part("minute")}:00` });
    else if (["sign", "offset_hours", "offset_minutes"].includes(name)) {
      const before = Number(box.dataset.before) || 0;
      const sign = before ? -1 : Number(part("sign"));
      const value = offsetMinutes(sign, part("offset_hours"), part("offset_minutes"), before || OFFSET_MAX);
      this.call("input_number", "set_value", { entity_id: `input_number.time_offset_${key}`, value });
    } else if (name === "length") this.call("input_number", "set_value", { entity_id: `input_number.time_duration_${key}`, value: Number(target.value) });
    target.blur();
  }

  render() {
    const two = (value) => String(value).padStart(2, "0");
    const next = (value) => {
      const time = Date.parse(value);
      if (!Number.isFinite(time)) return "–";
      const label = formatTime(time);
      return startOfDay(time) === startOfDay(Date.now()) ? label : `${new Date(time).toLocaleDateString("en-GB", { weekday: "short" })} ${label}`;
    };
    const rows = this.rows
      .map((row) => {
        if (row.date) {
          // An empty or unknown date shows "–" and the pickers start at 01.01
          const set = /^\d{4}-\d{2}-\d{2}/.test(row.day || "");
          const [, month = "01", day = "01"] = set ? row.day.split("-") : [];
          const months = range(1, 12).map(two);
          const monthName = (m) => new Date(2000, Number(m) - 1, 1).toLocaleDateString("en-GB", { month: "short" });
          const today = new Date(startOfDay(Date.now()));
          let coming = new Date(today.getFullYear(), Number(month) - 1, Number(day));
          if (coming < today) coming = new Date(today.getFullYear() + 1, Number(month) - 1, Number(day));
          const label = set ? coming.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }) : "–";
          return `<div class="row" data-key="${row.key}"><div class="head"><span>${escapeHtml(row.name)}</span><b>${label}</b></div>
            <div class="controls">${selectHtml("day", range(1, 31).map(two), day, false)}${selectHtml("month", months, month, false, monthName)}</div></div>`;
        }
        const parts = offsetParts(row.offset);
        if (row.before) {
          const hours = selectHtml("offset_hours", range(0, Math.floor(row.before / 60)), parts.hours, false, (h) => `${h} h`);
          const minutes = selectHtml("offset_minutes", range(0, 55, 5), parts.minutes - (parts.minutes % 5), false, (m) => `${two(m)} min`);
          return `<div class="row" data-key="${row.key}" data-before="${row.before}"><div class="head"><span>${escapeHtml(row.name)}</span></div>
            <div class="controls">${hours}${minutes}<span class="unit">before</span></div></div>`;
        }
        const fixed = row.anchor === "Time";
        const [hour = "00", minute = "00"] = (row.at || "").split(":");
        const anchor = selectHtml("anchor", row.options, row.anchor, false);
        const weekday = row.weekday === undefined ? "" : selectHtml("weekday", row.weekdays, row.weekday, false);
        const clock = `<span class="group${fixed ? "" : " off"}">${selectHtml("hour", range(0, 23).map(two), hour, !fixed)}:${selectHtml("minute", range(0, 59).map(two), minute, !fixed)}</span>`;
        const offset = `<span class="group${fixed ? " off" : ""}">${selectHtml("sign", [1, -1], fixed ? 1 : parts.sign, fixed, (v) => (v > 0 ? "+" : "−"))}${selectHtml(
          "offset_hours",
          range(0, 10),
          fixed ? 0 : parts.hours,
          fixed,
          (h) => `${h} h`
        )}${selectHtml("offset_minutes", range(0, 55, 5), fixed ? 0 : parts.minutes - (parts.minutes % 5), fixed, (m) => `${two(m)} min`)}</span>`;
        const length = row.duration
          ? `<span class="group"><span class="unit">for</span>${selectHtml("length", range(1, 12).map((v) => v / 2), Number(row.length), false, (v) => `${Math.floor(v)}:${two((v % 1) * 60)} h`)}</span>`
          : "";
        return `<div class="row" data-key="${row.key}"><div class="head"><span>${escapeHtml(row.name)}</span><b>${next(row.next)}</b></div>
          <div class="controls">${weekday}${anchor}${clock}${offset}${length}</div></div>`;
      })
      .join("");
    this.shadowRoot.innerHTML = `<style>${STYLE}${TIME_STYLE}</style><ha-card>${this.config.title ? `<div class="title">${escapeHtml(this.config.title)}</div>` : ""}${rows}</ha-card>`;
  }
}

const TIME_STYLE = `
  .row { padding: 8px 0; border-top: 1px solid var(--divider-color); font-size: 14px; }
  .row:first-of-type { border-top: none; }
  .head { display: flex; justify-content: space-between; margin-bottom: 6px; }
  .head b { font-weight: 500; color: var(--secondary-text-color); }
  .controls { display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; }
  .group { display: inline-flex; gap: 2px; align-items: center; }
  .group.off { opacity: 0.45; }
  .unit { color: var(--secondary-text-color); font-size: 13px; margin: 0 2px; }
  select { font: inherit; font-size: 13px; color: var(--primary-text-color); background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: 6px; padding: 3px 4px; }
  select:disabled { cursor: default; }
`;

const RANGES = [
  ["Day", "Day"],
  ["Week", "Week"],
  ["Month", "Month"],
  ["3 months", "3M"],
  ["Year", "Year"],
];

// The range buttons, ◀ period ▶ and Today, for all the cards. A copy is pinned under the top bar once the card
// scrolls away
// Each series' change over the period as a bar, the largest first, the period's sum in the title
class FrogPeriodTotals extends WellnessCard {
  setConfig(config) {
    if (!Array.isArray(config.series)) throw new Error("series is required");
    super.setConfig(config);
    this.hiddenNames = new Set(config.toggle ? loadHidden(this.key) : []);
    this.colors = null;
  }

  get key() {
    return this.config.key || this.config.title || "";
  }

  watched() {
    return [];
  }

  fetch(p) {
    const end = Math.min(p.end, Date.now());
    return statisticsRequest(this._hass, this.config.series.map((line) => line.entity), p.start, end, p.isDay ? "hour" : "day", ["change"]);
  }

  getCardSize() {
    return 2 + Math.ceil((this.config?.series?.length ?? 0) / 2);
  }

  render() {
    const root = this.shadowRoot;
    if (!root || !this.config || !this.period) return;
    const { unit = "", decimals = 2, toggle } = this.config;
    if (this.config.energy_colors && !this.colors && this._hass) {
      this.colors = new Map();
      energyDevices(this._hass).then((devices) => {
        for (const line of withEnergyColors(this, this.config.series, devices)) this.colors.set(line.entity, line.color);
        this.render();
      });
    }
    const format = (value) => `${value.toFixed(decimals)}${unit ? ` ${unit}` : ""}`;
    let body;
    if (this.error) body = `<div class="note">${this.error}</div>`;
    else if (!this.data) body = `<div class="note">Loading…</div>`;
    else {
      const rows = this.config.series
        .map((line) => ({
          ...line,
          color: this.colors?.get(line.entity) || line.color,
          hidden: this.hiddenNames.has(line.name),
          value: (this.data[line.entity] || []).reduce((sum, point) => sum + (point.change || 0), 0),
        }))
        .filter((row) => row.value > 0)
        .sort((a, b) => b.value - a.value);
      const max = rows.find((row) => !row.hidden)?.value || 1;
      const sum = rows.reduce((total, row) => total + (row.hidden ? 0 : row.value), 0);
      body = rows.length
        ? `<div class="sum">${periodLabel(this.period)} · ${format(sum)}</div>` +
          rows
            .map(
              (row) => `<div class="row${toggle ? " toggle" : ""}${row.hidden ? " off" : ""}" data-name="${escape(row.name)}"><span class="name">${row.name || row.entity}</span>` +
                `<span class="bar"><i style="width:${row.hidden ? 0 : Math.min((row.value / max) * 100, 100)}%;background:${row.color || "var(--primary-color)"}"></i></span>` +
                `<span class="value">${format(row.value)}</span></div>`
            )
            .join("")
        : `<div class="note">Nothing in ${periodLabel(this.period)}</div>`;
    }
    const style = `
      .sum { font-size: 12px; color: var(--secondary-text-color); margin-bottom: 6px; }
      .row { display: grid; grid-template-columns: minmax(90px, 30%) 1fr auto; align-items: center; gap: 8px; font-size: 13px; padding: 2px 0; }
      .bar { height: 10px; background: var(--divider-color); border-radius: 5px; overflow: hidden; }
      .bar i { display: block; height: 100%; border-radius: 5px; }
      .value { color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
      .note { height: auto; padding: 16px 0; }
      .toggle { cursor: pointer; user-select: none; }
      .toggle.off .name, .toggle.off .value { opacity: 0.4; text-decoration: line-through; }`;
    root.innerHTML = `<style>${STYLE}${style}</style><ha-card>${this.header()}${body}</ha-card>`;
    this.wire();
    if (!toggle) return;
    root.querySelectorAll(".row.toggle").forEach((node) =>
      node.addEventListener("click", () => {
        const name = node.dataset.name;
        if (this.hiddenNames.has(name)) this.hiddenNames.delete(name);
        else this.hiddenNames.add(name);
        saveHidden(this.key, this.hiddenNames);
        this.render();
      })
    );
  }
}

class FrogWellnessNav extends HTMLElement {
  setConfig(config) {
    this.config = config;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
  }

  get view() {
    return viewOf(this.config.range);
  }

  set hass(hass) {
    this._hass = hass;
    if (this.config.range) setRange(this.view, hass.states[this.config.range]?.state);
    this.render();
  }

  // HA's energy cards read one period per dashboard, from a collection they make when they load. Set again
  // whenever it differs, so it also catches a collection made after this card or reset by HA
  syncEnergy() {
    if (!this.config.energy || !this._hass || !this.view.range) return;
    const collection = Object.entries(this._hass.connection).find(([key]) => key.startsWith("_energy"))?.[1];
    if (!collection?.setPeriod) return;
    const p = period(this.view.range, this.view.offset);
    if (collection.start?.getTime() === p.start && collection.end?.getTime() === p.end - 1) return;
    collection.setPeriod(new Date(p.start), new Date(p.end - 1));
    collection.refresh();
  }

  connectedCallback() {
    this.onView = () => this.render();
    window.addEventListener(VIEW_EVENT, this.onView);
    this.onPlace = () => this.place();
    window.addEventListener("resize", this.onPlace);
    // Pinned once the card has gone up under HA's top bar
    this.observer = new IntersectionObserver(
      ([entry]) => {
        this.pinned = !entry.isIntersecting && entry.boundingClientRect.top < 0;
        this.place();
      },
      { rootMargin: `-${this.headerHeight()}px 0px 0px 0px` }
    );
    this.scroller = this.popUpScroller();
    if (this.scroller) this.scroller.addEventListener("scroll", this.onPlace, { passive: true });
    else this.observer.observe(this);
  }

  // A Bubble Card pop-up scrolls in a box of its own, there the bar is pinned to the top of that box
  popUpScroller() {
    for (let node = this; node; node = node.assignedSlot || node.parentNode || node.host) {
      if (node.classList?.contains("bubble-pop-up-container")) return node;
    }
    return null;
  }

  disconnectedCallback() {
    window.removeEventListener(VIEW_EVENT, this.onView);
    window.removeEventListener("resize", this.onPlace);
    this.observer?.disconnect();
    this.scroller?.removeEventListener("scroll", this.onPlace);
  }

  headerHeight() {
    return parseFloat(getComputedStyle(this).getPropertyValue("--header-height")) || 56;
  }

  place() {
    const bar = this.shadowRoot?.querySelector(".pinned");
    if (!bar) return;
    const card = this.shadowRoot.querySelector("ha-card").getBoundingClientRect();
    const top = this.scroller ? this.scroller.getBoundingClientRect().top : this.headerHeight();
    // The pop-up fades its content out at the top, over about its own padding. The bar fills that, its buttons are under it
    const fade = this.scroller ? parseFloat(getComputedStyle(this.scroller).paddingTop) || 0 : 0;
    if (this.scroller) this.pinned = card.height > 0 && card.bottom <= top + fade;
    if (!this.pinned) return void (bar.style.display = "none");
    // A pop-up's transform moves the zero point of position: fixed, so measure where it is
    Object.assign(bar.style, { display: "flex", left: "0px", top: "0px", width: `${card.width}px`, paddingTop: `${fade + 4}px` });
    const zero = bar.getBoundingClientRect();
    Object.assign(bar.style, { left: `${card.left - zero.left}px`, top: `${top - zero.top}px` });
  }

  // Some browsers, on touch above all, jump to the top while the cards below redraw. Back to where it was
  keepScroll() {
    const box = this.scroller || document.scrollingElement;
    const y = box.scrollTop;
    const back = () => box.scrollTop < y - 40 && box.scrollTo(0, y);
    for (const ms of [0, 100, 300, 700, 1200]) setTimeout(back, ms);
  }

  pick(range) {
    if (!this._hass || !this.config.range) return;
    this.keepScroll();
    setRange(this.view, range);
    this._hass.callService("input_select", "select_option", { entity_id: this.config.range, option: range });
  }

  getCardSize() {
    return 1;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  move(offset) {
    this.keepScroll();
    this.view.offset = Math.max(0, offset);
    notify(VIEW_EVENT);
  }

  build() {
    const root = this.shadowRoot;
    const shown = this.config.ranges ? RANGES.filter(([range]) => this.config.ranges.includes(range)) : RANGES;
    const ranges = (short) => shown.map(([range, name]) => `<button class="range" data-range="${range}">${short ? name : range}</button>`).join("");
    const moves = `<button data-move="back" title="Back">◀</button><div class="label"></div>
      <button data-move="forward" title="Forward">▶</button><button data-move="today" class="today">Today</button>`;
    root.innerHTML = `<style>
      ha-card { padding: 6px 8px; height: 100%; box-sizing: border-box; display: flex; flex-direction: column; gap: 4px; }
      .row { display: flex; align-items: center; gap: 4px; }
      .ranges { justify-content: space-between; }
      button { background: none; border: none; color: var(--primary-text-color); font-size: 18px; cursor: pointer;
        padding: 4px 12px; border-radius: 8px; font-family: inherit; }
      button:hover:not(:disabled) { background: var(--secondary-background-color); }
      button:disabled { opacity: 0.3; cursor: default; }
      button.range { flex: 1; font-size: 14px; color: var(--secondary-text-color); padding: 6px 4px; }
      button.range.on { color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 15%, transparent); font-weight: 500; }
      .label { flex: 1; text-align: center; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .today { font-size: 14px; color: var(--primary-color); }
      .pinned { position: fixed; z-index: 5; display: none; align-items: center; gap: 2px; box-sizing: border-box; padding: 4px 8px;
        background: var(--primary-background-color); border-bottom: 1px solid var(--divider-color); box-shadow: 0 2px 6px rgba(0, 0, 0, 0.25);
        border-radius: 0 0 12px 12px; }
      .pinned button { font-size: 14px; padding: 4px 8px; }
      .pinned .range { flex: none; }
      .pinned .label { font-size: 14px; }
    </style><ha-card>
      <div class="row ranges">${ranges(false)}</div>
      <div class="row">${moves}</div>
    </ha-card>
    <div class="pinned">${ranges(true)}${moves}</div>`;
    // A tap doesn't move the focus, so the browser has no reason to scroll to the button
    root.addEventListener("mousedown", (event) => event.target.closest("button") && event.preventDefault());
    root.addEventListener("click", (event) => {
      const button = event.target.closest("button");
      if (!button || button.disabled) return;
      if (button.dataset.range) return this.pick(button.dataset.range);
      const move = button.dataset.move;
      this.move(move === "back" ? this.view.offset + 1 : move === "forward" ? this.view.offset - 1 : 0);
    });
  }

  render() {
    const root = this.shadowRoot;
    const view = this.view;
    if (!root || !view.range) return;
    this.syncEnergy();
    const label = periodLabel(period(this.view.range, this.view.offset));
    if (!root.innerHTML) this.build();
    // Only the text and the states change, so the button just tapped stays in place
    root.querySelectorAll(".label").forEach((node) => (node.textContent = label));
    root.querySelectorAll("[data-range]").forEach((button) => button.classList.toggle("on", button.dataset.range === this.view.range));
    root.querySelectorAll('[data-move="forward"], [data-move="today"]').forEach((button) => (button.disabled = this.view.offset === 0));
    this.place();
  }
}

// HA puts its own registry in place of window.customElements while it starts, and it doesn't see an element
// defined in the browser's registry before that: the card stays "Custom element doesn't exist" until a reload.
// So define it once HA has started (5 s at most)
const defineWhenReady = (name, element) =>
  Promise.race([customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(
    () => window.customElements.get(name) || window.customElements.define(name, element)
  );

defineWhenReady("frog-daily-chart", FrogDailyChart);
defineWhenReady("frog-activity-timeline", FrogActivityTimeline);
defineWhenReady("frog-wellness-nav", FrogWellnessNav);
defineWhenReady("frog-nutrition-total", FrogNutritionTotal);
defineWhenReady("frog-standing-total", FrogStandingTotal);
defineWhenReady("frog-climate-chart", FrogClimateChart);
defineWhenReady("frog-timeline", FrogTimeline);
defineWhenReady("frog-sleep-times", FrogSleepTimes);
defineWhenReady("frog-room-sensors", FrogRoomSensors);
defineWhenReady("frog-time-pickers", FrogTimePickers);
defineWhenReady("frog-period-totals", FrogPeriodTotals);
