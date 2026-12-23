// Tests for daily-chart.js: node --test daily-chart.test.mjs. The browser file runs in a vm with small DOM stubs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync(new URL("./daily-chart.js", import.meta.url), "utf8");

const load = () => {
  class HTMLElement {
    constructor() {
      this.clientWidth = 600;
    }
    // Like the browser's: hidden is always a boolean
    set hidden(value) {
      this.isHidden = Boolean(value);
    }
    get hidden() {
      return Boolean(this.isHidden);
    }
    attachShadow() {
      const root = { innerHTML: "", querySelector: () => null };
      this.shadowRoot = root;
      return root;
    }
  }
  const context = {
    HTMLElement,
    console,
    Date,
    Math,
    Promise,
    Map,
    Set,
    JSON,
    Number,
    String,
    Array,
    Object,
    Error,
    setTimeout: () => 0,
    setInterval: () => 0,
    clearInterval: () => {},
    CustomEvent: class {},
    ResizeObserver: class {
      observe() {}
      disconnect() {}
    },
    customElements: { whenDefined: () => new Promise(() => {}), get: () => null, define: () => {} },
    fetch: () => Promise.reject(new Error("no fetch in tests")),
  };
  context.window = { ...context, addEventListener() {}, removeEventListener() {}, dispatchEvent() {} };
  vm.createContext(context);
  vm.runInContext(
    `${source}\nglobalThis.t = { dropJumps, activityIntervals, healthValue, heartLine, burnedLine, exerciseLine, period, startOfDay, addDays, FrogDailyChart, FrogActivityTimeline, isoDate, nutritionTotal, stepColor, standingTotal, standingColor, formatHours, stateIntervals, barLines, historyPoints, linePeriod, FrogClimateChart, FrogTimeline, onIntervals, risingLine, sumLines, dayBars, roomSensorOptions, pickedSensors, sensorTemperature, offsetParts, offsetMinutes, sleepNights, FrogSleepTimes, FrogTimePickers, progressCard, COMPACT_STYLE, thresholdHistory, runStarts, countBars };`,
    context
  );
  return context.t;
};

const t = load();
// Values from the vm come from another realm, deepEqual wants plain ones
const plain = (value) => JSON.parse(JSON.stringify(value));
const at = (day, hour, minute = 0) => new Date(2026, 10, day, hour, minute).getTime();
const activity = { watch: "sensor.watch", sleep: "sensor.hc", health: true };
const hc = (from, to) => ({ s: "x", a: { start: from, end: to }, lu: from / 1000 });

test("sleep source order per day", () => {
  const history = {
    "sensor.watch": [
      { s: "asleep", lu: at(15, 1) / 1000 },
      { s: "passive", lu: at(15, 6) / 1000 },
    ],
    "sensor.hc": [hc(at(14, 1), at(14, 7)), hc(at(15, 1), at(15, 8)), hc(at(16, 1), at(16, 9))],
  };
  const google = { "2026-11-16": { sleep: [{ from: at(16, 2), to: at(16, 5), stage: "deep" }], workouts: [] } };
  const { sleep } = t.activityIntervals(history, activity, google);
  const byDay = (day) => sleep.filter((i) => i.from >= at(day, 0) && i.from < at(day + 1, 0));
  assert.equal(byDay(14)[0].source, "Health Connect");
  assert.equal(byDay(15)[0].source, "watch");
  assert.deepEqual(
    plain(byDay(16).map((i) => [i.source, i.stage])),
    [["Google", "deep"]]
  );
});

test("classic night drawn as asleep", () => {
  const google = { "2026-11-16": { sleep: [{ from: at(16, 0), to: at(16, 7), stage: "asleep" }], workouts: [] } };
  const { sleep } = t.activityIntervals({}, activity, google);
  assert.deepEqual(
    plain(sleep.map((i) => i.stage)),
    ["asleep"]
  );
});

test("health series daily value", () => {
  const days = { "2026-11-16": { sleep: { deep_min: 90 }, resting_hr: 62 } };
  assert.equal(t.healthValue(days, "2026-11-16", "sleep.deep_min"), 90);
  assert.equal(t.healthValue(days, "2026-11-16", "resting_hr"), 62);
  assert.equal(t.healthValue(days, "2026-11-16", "azm.total"), null);
  assert.equal(t.healthValue(days, "2026-11-17", "resting_hr"), null);
});

test("heart rate day line", () => {
  const line = t.heartLine({ heart_rate: [[at(16, 10), 70], [at(16, 10, 1), 72]] });
  assert.deepEqual(
    plain(line.map((p) => [p.time, p.value])),
    [[at(16, 10), 70], [at(16, 10, 1), 72]]
  );
});

test("burned day running total", () => {
  const line = t.burnedLine({ burned: [[at(16, 0), 80], [at(16, 1), 90]] }, at(16, 0), at(16, 1, 30));
  assert.deepEqual(
    plain(line.map((p) => [p.time, p.value])),
    [[at(16, 0), 0], [at(16, 1), 80], [at(16, 1, 30), 170]]
  );
});

test("exercise day line from workouts", () => {
  const workout = { start: at(16, 10), end: at(16, 10, 30), type: "WALKING" };
  const line = t.exerciseLine({ workouts: [workout] }, at(16, 0), at(16, 12));
  assert.deepEqual(
    plain(line.map((p) => [p.time, p.value])),
    [[at(16, 0), 0], [at(16, 10), 0], [at(16, 10, 30), 30], [at(16, 12), 30]]
  );
});

test("health_note when days.json missing", () => {
  const card = new t.FrogDailyChart();
  card.setConfig({ series: [{ health: "resting_hr", name: "Resting" }], health_note: "No Google data yet" });
  card.period = t.period("Week", 1);
  card.data = { rows: [], stats: {}, activity: { sleep: [], exercise: [] }, health: null };
  card.render();
  assert.match(card.shadowRoot.innerHTML, /No Google data yet/);
});

test("hover box shows workout details", () => {
  const card = new t.FrogActivityTimeline();
  card.setConfig({ activity });
  card.period = t.period("Day", 0);
  const start = t.startOfDay(Date.now()) + 10 * 3600000;
  const workout = { start, end: start + 1800000, type: "WALKING", name: "Walk", active_min: 28, kcal: 179, distance_m: 1369.2, avg_hr: 109, zone_min: { light: 23, moderate: 2 } };
  card.data = { sleep: [], exercise: [{ from: start, to: start + 1800000, workout }] };
  card.plot = { x: () => 0 };
  const html = card.hoverAt(start + 60000).html;
  for (const part of ["Walk", "28 min", "179 kcal", "1.37 km", "109 bpm", "light 23", "moderate 2"]) assert.ok(html.includes(part), `${part} in ${html}`);
});

const rows = [
  ["date", "calories", "fats", "proteins", "carbohydrates", "full?", "water", "goal_kcal"],
  ["2026-11-16", "2000", "80", "100", "200", "TRUE", "0", "2000"],
  ["2026-11-17", "2500", "90", "120", "250", "TRUE", "1500", "2500"],
  ["2026-11-18", "900", "30", "40", "90", "FALSE", "500", "2500"],
  ["2026-11-19", "1800", "70", "90", "180", "TRUE", "2000", ""],
  ["2026-11-20", "600", "20", "30", "60", "TRUE", "250", "2500"],
];
const day = (d) => new Date(2026, 10, d).getTime();
const week = { start: day(16), end: day(23), isDay: false };

test("week total counts full days before today, each against its own goal", () => {
  const total = t.nutritionTotal(rows, week, { column: 1, goalColumn: 7, fallbackGoal: 2200, keepColumn: 5, today: day(20) });
  assert.deepEqual(plain(total), { value: 6300, days: 3, goal: 6700 });
});

test("water counts only days with water logged", () => {
  const total = t.nutritionTotal(rows, week, { column: 6, keepColumn: 5, skipZero: true, fallbackGoal: 2000, today: day(20) });
  assert.deepEqual(plain(total), { value: 3500, days: 2, goal: 4000 });
});

test("a day shows its own row and goal, full or not", () => {
  const p = { start: day(18), end: day(19), isDay: true };
  assert.deepEqual(plain(t.nutritionTotal(rows, p, { column: 1, goalColumn: 7, keepColumn: 5, today: day(20) })), { value: 900, days: 1, goal: 2500, incomplete: true });
  const empty = { start: day(10), end: day(11), isDay: true };
  assert.deepEqual(plain(t.nutritionTotal(rows, empty, { column: 1, keepColumn: 5, today: day(20) })), { value: null, days: 0, goal: 0 });
});

test("bar colour is the highest step reached", () => {
  const steps = { 0: "green", 100: "amber", 115: "red" };
  assert.equal(t.stepColor(steps, 50), "green");
  assert.equal(t.stepColor(steps, 100), "amber");
  assert.equal(t.stepColor(steps, 130), "red");
});

const stat = (d, value, key) => ({ start: day(d), [key]: value });

test("standing week: hours over 8 h per working day, today included", () => {
  const standing = [stat(16, 1.5, "max"), stat(17, 2, "max"), stat(18, 0, "max")];
  const goal = [stat(16, 8, "mean"), stat(17, 8, "mean"), stat(18, 7.99, "mean"), stat(19, 0.01, "mean"), stat(20, 8, "mean")];
  const total = t.standingTotal(standing, goal, week, { hours: 8, today: day(20), live: 0.5 });
  assert.deepEqual(plain(total), { value: 4, goal: 32, days: 4 });
});

test("standing day: a past day, a day off and today live", () => {
  const p = (d) => ({ start: day(d), end: day(d + 1), isDay: true });
  const standing = [stat(17, 2, "max")];
  const goal = [stat(17, 8, "mean"), stat(19, 0, "mean")];
  assert.deepEqual(plain(t.standingTotal(standing, goal, p(17), { hours: 8, today: day(20) })), { value: 2, goal: 8, days: 1 });
  assert.deepEqual(plain(t.standingTotal(standing, goal, p(19), { hours: 8, today: day(20) })), { value: 0, goal: 0, days: 0 });
  assert.deepEqual(plain(t.standingTotal([], [], p(20), { hours: 8, today: day(20), live: 1.25, liveGoal: 8 })), { value: 1.25, goal: 8, days: 1 });
});

test("standing colours: red under 30 min, amber under 2 h, green from 2 h per 8 h", () => {
  assert.equal(t.standingColor(0), "red");
  assert.equal(t.standingColor(6.2), "red");
  assert.equal(t.standingColor(6.25), "amber");
  assert.equal(t.standingColor(24.9), "amber");
  assert.equal(t.standingColor(25), "green");
});

test("hours read as hours and minutes", () => {
  assert.equal(t.formatHours(2.25), "2 h 15 min");
  assert.equal(t.formatHours(0.5), "30 min");
  assert.equal(t.formatHours(40), "40 h");
});

test("day timeline: blocks while in the state, cut to the day", () => {
  const at = (h, m = 0) => new Date(2026, 10, 20, h, m).getTime();
  const entries = [
    { s: "on", lu: at(7) / 1000 },
    { s: "off", lu: at(9, 30) / 1000 },
    { s: "on", lu: at(14) / 1000 },
    { s: "off", lu: at(14, 30) / 1000 },
    { s: "on", lu: at(17) / 1000 },
  ];
  const blocks = t.stateIntervals(entries, "on", at(8), at(18));
  assert.deepEqual(plain(blocks), [
    { from: at(8), to: at(9, 30) },
    { from: at(14), to: at(14, 30) },
    { from: at(17), to: at(18) },
  ]);
});

test("goal line: every day in a period, flat across a day", () => {
  const card = new t.FrogDailyChart();
  const goal = { column: 7, all_days: true, dashed: true, day: { daily: true, fallback: "input_number.goal" }, name: "Goal" };
  card.setConfig({ sheet: { source: "sensor.sheet", keep_column: 5 }, series: [{ column: 1, name: "Eaten" }, goal] });
  card._hass = { states: { "input_number.goal": { state: "2550.0" } } };
  card.data = { rows };
  const [eaten, goals] = plain(card.dailyLines(week));
  assert.equal(eaten.length, 4);
  assert.deepEqual(goals.map((point) => point.value), [2000, 2500, 2500, 2500]);
  const p = { start: day(17), end: day(18), isDay: true };
  assert.deepEqual(plain(card.flatLine(goal, p)), [{ time: day(17), value: 2500 }, { time: day(18), value: 2500 }]);
  const today = t.startOfDay(Date.now());
  assert.deepEqual(plain(card.flatLine(goal, { start: today, end: today + 86400000, isDay: true }))[0].value, 2550);
});

test("a value more than 10 % off the last kept one is dropped", () => {
  const points = [80, 80.5, 45, 81, 95, 81.2].map((value, i) => ({ time: i, value }));
  assert.deepEqual(plain(t.dropJumps(points, 0.1)).map((point) => point.value), [80, 80.5, 81, 81.2]);
  // A wrong first value is checked against the median, not kept as the start
  const first = [40, 80, 80.4].map((value, i) => ({ time: i, value }));
  assert.deepEqual(plain(t.dropJumps(first, 0.1)).map((point) => point.value), [80, 80.4]);
  assert.equal(t.dropJumps(points, undefined), points);
});

test("climate bars: one per bucket, the total adds up the others", () => {
  const p = t.period("Week", 0);
  const stats = {
    "sensor.a": [{ start: p.start, change: 1.5 }, { start: t.addDays(p.start, 1), change: 2 }],
    "sensor.b": [{ start: p.start, change: 0.5 }],
  };
  const series = [{ entity: "sensor.a" }, { entity: "sensor.b" }, { total: true }];
  const [a, b, total] = plain(t.barLines(series, stats, p));
  assert.deepEqual(a.map((point) => [point.time, point.end, point.value]), [
    [p.start, t.addDays(p.start, 1), 1.5],
    [t.addDays(p.start, 1), t.addDays(p.start, 2), 2],
  ]);
  assert.equal(b.length, 1);
  assert.deepEqual(total.map((point) => point.value), [2, 2]);
});

test("climate bars: a week that starts before the period is cut to it", () => {
  const p = t.period("3 months", 0);
  const before = t.addDays(p.start, -3);
  const [line] = plain(t.barLines([{ entity: "sensor.a" }], { "sensor.a": [{ start: before, change: 4 }] }, p));
  assert.deepEqual([line[0].time, line[0].end], [p.start, t.addDays(before, 7)]);
});

test("climate raw line: an attribute's states held until the next one", () => {
  const entries = [
    { s: "heat", a: { current_temperature: 21 }, lu: at(10, 0) / 1000 },
    { s: "heat", a: { current_temperature: "x" }, lu: at(10, 6) / 1000 },
    { s: "heat", a: { current_temperature: 22.5 }, lu: at(10, 12) / 1000 },
  ];
  const line = plain(t.historyPoints(entries, "current_temperature", at(10, 0), at(10, 18)));
  assert.equal(t.historyPoints(entries, "current_temperature", at(10, 0), at(10, 18))[0].value, 21);
  assert.deepEqual(line.at(-1), { time: at(10, 18), value: 22.5 });
  assert.deepEqual(plain(t.historyPoints([{ s: "19.5", lu: at(10, 0) / 1000 }], undefined, at(10, 0), at(10, 1)))[0].value, 19.5);
});

test("climate lines: 5-minute statistics for recent days, hourly for Week and Month, daily after", () => {
  assert.equal(t.linePeriod(t.period("Day", 0)), "5minute");
  assert.equal(t.linePeriod(t.period("Day", 20)), "hour");
  assert.equal(t.linePeriod(t.period("Week", 0)), "hour");
  assert.equal(t.linePeriod(t.period("Month", 1)), "hour");
  assert.equal(t.linePeriod(t.period("Year", 0)), "day");
});

test("climate chart: a hidden series is not drawn and its values don't set the scale", () => {
  const card = new t.FrogClimateChart();
  card.setConfig({ title: "Test", series: [{ entity: "sensor.a", name: "A", color: "#f00" }, { entity: "sensor.b", name: "B", color: "#00f" }] });
  const p = t.period("Day", 0);
  card.period = p;
  card.data = { statPeriod: "5minute", stats: {}, history: {} };
  card.drawn = [
    [{ time: p.start + 1000, value: 20 }, { time: p.start + 2000, value: 21 }],
    [{ time: p.start + 1000, value: -18 }],
  ];
  card.hiddenNames.add("B");
  const svg = card.chart(600, p, card.drawn);
  assert.ok(svg.includes('stroke="#f00"'));
  assert.ok(!svg.includes('stroke="#00f"'));
  assert.ok(!svg.includes(">-"));
  assert.ok(!card.hoverAt(p.start + 1500).html.includes("B:"));
});

test("climate chart: a band shades the background while on, in the hover, and hides like a series", () => {
  const card = new t.FrogClimateChart();
  card.setConfig({
    title: "Joint",
    series: [{ entity: "sensor.a", name: "A", color: "#f00" }],
    bands: [{ name: "Heat", states: ["binary_sensor.a", "binary_sensor.b"], color: "#0f0" }],
  });
  const p = t.period("Day", 1);
  card.period = p;
  const on = (hour) => (p.start + hour * 3600000) / 1000;
  card.data = {
    statPeriod: "5minute",
    stats: {},
    history: {},
    bandHistory: {
      "binary_sensor.a": [{ s: "on", lu: on(2) }, { s: "off", lu: on(4) }],
      "binary_sensor.b": [{ s: "on", lu: on(3) }, { s: "off", lu: on(5) }],
    },
  };
  card.drawn = [[{ time: p.start + 3600000, value: 20 }, { time: p.start + 6 * 3600000, value: 21 }]];
  let svg = card.chart(600, p, card.drawn);
  assert.equal((svg.match(/fill="#0f0"/g) || []).length, 1);
  assert.ok(card.hoverAt(p.start + 3.5 * 3600000).html.includes("Heat"));
  assert.ok(!card.hoverAt(p.start + 5.5 * 3600000).html.includes("Heat"));
  card.hiddenNames.add("Heat");
  svg = card.chart(600, p, card.drawn);
  assert.ok(!svg.includes('fill="#0f0"'));
  card.setConfig({ title: "Bars", bars: true, series: [{ entity: "sensor.a", name: "A" }], bands: [{ name: "Heat", states: "binary_sensor.a", color: "#0f0" }] });
  assert.equal(card.bands.length, 0);
});

test("climate chart: the legend has one line per group, in the order they first come", () => {
  const card = new t.FrogClimateChart();
  card.setConfig({
    title: "Groups",
    series: [
      { entity: "sensor.a", name: "Room A", color: "#f00", group: "Rooms" },
      { entity: "sensor.b", name: "Sensor B", color: "#0f0", group: "Sensors" },
      { entity: "sensor.c", name: "Room C", color: "#00f", group: "Rooms" },
    ],
    bands: [{ name: "Heat", states: "binary_sensor.a", color: "#ff0", group: "Heating" }],
  });
  card.period = t.period("Day", 1);
  card.data = { statPeriod: "5minute", stats: {}, history: {}, bandHistory: {} };
  card.shadowRoot.querySelectorAll = () => [];
  card.render();
  const html = card.shadowRoot.innerHTML;
  const lines = html.split('<div class="legend">').slice(1).map((line) => line.split("</div>")[0]);
  assert.equal(lines.length, 3);
  assert.ok(lines[0].startsWith("<b>Rooms</b>") && lines[0].includes("Room A") && lines[0].includes("Room C"));
  assert.ok(lines[1].includes("Sensor B") && lines[2].includes("Heat"));
});

test("on time: entities merged into blocks while any is on", () => {
  const history = {
    "binary_sensor.a": [{ s: "off", lu: at(10, 0) / 1000 }, { s: "on", lu: at(10, 8) / 1000 }, { s: "off", lu: at(10, 10) / 1000 }],
    "binary_sensor.b": [{ s: "on", lu: at(10, 9) / 1000 }, { s: "off", lu: at(10, 11) / 1000 }, { s: "on", lu: at(10, 14) / 1000 }],
  };
  const blocks = plain(t.onIntervals(history, ["binary_sensor.a", "binary_sensor.b"], at(10, 0), at(10, 15)));
  assert.deepEqual(blocks, [
    { from: at(10, 8), to: at(10, 11) },
    { from: at(10, 14), to: at(10, 15) },
  ]);
  const line = plain(t.risingLine(blocks, at(10, 0), at(10, 16)));
  assert.deepEqual(line.map((point) => point.value), [0, 0, 3, 3, 4, 4]);
  const p = { start: at(10, 0), end: at(12, 0) };
  assert.deepEqual(plain(t.dayBars(blocks, p)).map((point) => point.value), [4, 0]);
});

test("rising lines add up into a total that holds each line's last value", () => {
  const a = [{ time: 0, value: 0 }, { time: 10, value: 1 }];
  const b = [{ time: 0, value: 0 }, { time: 5, value: 2 }, { time: 20, value: 3 }];
  assert.deepEqual(plain(t.sumLines([a, b])).map((point) => [point.time, point.value]), [[0, 0], [5, 2], [10, 3], [20, 4]]);
});

test("time chart: Day from the raw states is lines rising from midnight, with the total", () => {
  const card = new t.FrogClimateChart();
  card.setConfig({ title: "Heat", bars: true, series: [{ states: "binary_sensor.a", name: "A" }, { states: "binary_sensor.b", name: "B" }, { total: true, name: "Total" }] });
  const p = t.period("Day", 1);
  card.period = p;
  card.data = {
    history: {
      "binary_sensor.a": [{ s: "on", lu: (p.start + 3600000) / 1000 }, { s: "off", lu: (p.start + 7200000) / 1000 }],
      "binary_sensor.b": [{ s: "on", lu: (p.start + 5400000) / 1000 }, { s: "off", lu: (p.start + 9000000) / 1000 }],
    },
    stats: {},
  };
  const [a, b, total] = card.lines(p);
  assert.equal(a.at(-1).value, 1);
  assert.equal(b.at(-1).value, 1);
  assert.equal(total.at(-1).value, 2);
  assert.ok(!card.isBars(p));
  assert.ok(card.isBars(t.period("Week", 0)));
});

test("timeline: uptime as the share of the known time on, offline drawn in its own colour", () => {
  const card = new t.FrogTimeline();
  card.setConfig({ title: "Uptime", value: "percent", color: "#0f0", off_color: "#f00", rows: [{ name: "TV", states: "binary_sensor.tv_online" }] });
  const p = t.period("Day", 1);
  card.period = p;
  card.clientWidth = 600;
  // Unknown for the first 4 h, then 15 h online and 5 h offline: 75 %
  card.data = {
    "binary_sensor.tv_online": [
      { s: "on", lu: (p.start + 4 * 3600000) / 1000 },
      { s: "off", lu: (p.start + 19 * 3600000) / 1000 },
    ],
  };
  card.attachShadow();
  card.render();
  const html = card.shadowRoot.innerHTML;
  assert.ok(html.includes(">75 %<"), html);
  assert.ok(html.includes('fill="#f00"'));
  assert.ok(card.hoverAt(p.start + 20 * 3600000).html.includes("off 19:00–00:00, 5 h"));
});

test("timeline: a long uptime period is drawn per day, old days from the offline statistics", async () => {
  const card = new t.FrogTimeline();
  card.setConfig({ value: "percent", offline_stat: true, color: "#0f0", off_color: "#f00", on_text: "online", rows: [{ name: "TV", states: "binary_sensor.tv_online" }] });
  const p = t.period("3 months", 2);
  const calls = [];
  card._hass = { callWS: (message) => (calls.push(message), Promise.resolve({})) };
  await card.fetch(p);
  assert.deepEqual([calls.at(-1).statistic_ids[0], calls.at(-1).period], ["sensor.tv_offline_day", "hour"]);
  await card.fetch(t.period("Year", 1));
  assert.equal(calls.at(-1).period, "day");
  card.period = p;
  card.clientWidth = 600;
  const hour = (day, clock, mean) => ({ start: t.addDays(p.start, day) + clock * 3600000, end: t.addDays(p.start, day) + (clock + 1) * 3600000, mean });
  // The last hour of a day is that day: 100 % and 50 %. The third day ended at noon, so it isn't known
  card.data = { "sensor.tv_offline_day": [hour(0, 10, 80), hour(0, 23, 0), hour(1, 23, 50), hour(2, 11, 90)] };
  card.attachShadow();
  card.render();
  const html = card.shadowRoot.innerHTML;
  assert.ok(html.includes(">75 %<"), html);
  assert.ok(html.includes('height="7" fill="#f00"'), html);
  assert.ok(card.hoverAt(t.addDays(p.start, 1) + 3600000).html.includes("50 % online"));
  assert.ok(card.hoverAt(t.addDays(p.start, 2) + 3600000).html.includes("TV: –"));
});

test("timeline: without offline_stat an old period still says there is nothing", () => {
  const card = new t.FrogTimeline();
  card.setConfig({ rows: [{ name: "A", states: "binary_sensor.a" }] });
  card.period = t.period("Year", 1);
  card.clientWidth = 600;
  card.data = {};
  card.attachShadow();
  card.render();
  assert.ok(card.shadowRoot.innerHTML.includes("there is nothing for this period"));
});

test("timeline: a row needs states (YAML reads on: as true)", () => {
  assert.throws(() => new t.FrogTimeline().setConfig({ rows: [{ name: "A", true: "binary_sensor.a" }] }));
});

const roomHass = {
  states: {
    "input_text.room_sensors_bedroom": { state: "climate.thermostat_master_local, sensor.bedroom_trv_local_temperature" },
    "input_text.room_sensors_hall": { state: "unknown" },
    "sensor.bedroom_trv_local_temperature": { state: "21.4", attributes: { device_class: "temperature" } },
    "climate.bedroom_trv": { state: "heat", attributes: { current_temperature: 21.4 } },
    "climate.thermostat_master_local": { state: "heat", attributes: { current_temperature: null } },
    "sensor.thermostat_master_local_floor_temperature": { state: "25", attributes: { device_class: "temperature" } },
    "sensor.bedroom_temperature": { state: "22", attributes: { device_class: "temperature" } },
    "sensor.bedroom_trv_battery": { state: "90", attributes: { device_class: "battery" } },
    "sensor.fridge_temperature": { state: "4", attributes: { device_class: "temperature" } },
  },
  entities: {
    "sensor.bedroom_trv_local_temperature": { entity_id: "sensor.bedroom_trv_local_temperature", device_id: "trv" },
    "climate.bedroom_trv": { entity_id: "climate.bedroom_trv", device_id: "trv" },
    "climate.thermostat_master_local": { entity_id: "climate.thermostat_master_local", device_id: "thermostat" },
    "sensor.thermostat_master_local_floor_temperature": { entity_id: "sensor.thermostat_master_local_floor_temperature", device_id: "thermostat", entity_category: "diagnostic" },
    "sensor.bedroom_temperature": { entity_id: "sensor.bedroom_temperature", area_id: "spalnia", platform: "template" },
    "sensor.bedroom_trv_battery": { entity_id: "sensor.bedroom_trv_battery", device_id: "trv" },
    "sensor.fridge_temperature": { entity_id: "sensor.fridge_temperature", area_id: "spalnia" },
  },
  devices: { trv: { area_id: "spalnia" }, thermostat: { area_id: "master_bathroom" } },
};

test("room sensor options: area sensors, climate only without a sensor, extra, exclude", () => {
  const room = { area: "spalnia", extra: ["climate.thermostat_master_local"], exclude: ["sensor.fridge_temperature"] };
  assert.deepEqual(plain(t.roomSensorOptions(roomHass, room)), ["sensor.bedroom_trv_local_temperature", "climate.thermostat_master_local"]);
  assert.deepEqual(plain(t.roomSensorOptions(roomHass, { area: "master_bathroom" })), ["climate.thermostat_master_local"]);
});

test("picked room sensors and their values", () => {
  assert.deepEqual(plain(t.pickedSensors(roomHass, "bedroom")), ["climate.thermostat_master_local", "sensor.bedroom_trv_local_temperature"]);
  assert.deepEqual(plain(t.pickedSensors(roomHass, "hall")), []);
  assert.equal(t.sensorTemperature(roomHass, "sensor.bedroom_trv_local_temperature"), 21.4);
  const withRaw = { states: { ...roomHass.states, "sensor.bedroom_trv_raw_temperature": { state: "20.1", attributes: {} } } };
  assert.equal(t.sensorTemperature(withRaw, "sensor.bedroom_trv_local_temperature"), 20.1);
  assert.equal(t.sensorTemperature(roomHass, "climate.thermostat_master_local"), null);
  assert.equal(t.sensorTemperature(roomHass, "sensor.missing"), null);
});

test("schedule adjustment as sign, hours and minutes, and back within the limits", () => {
  assert.deepEqual(plain(t.offsetParts(-70)), { sign: -1, hours: 1, minutes: 10 });
  assert.deepEqual(plain(t.offsetParts(120)), { sign: 1, hours: 2, minutes: 0 });
  assert.deepEqual(plain(t.offsetParts("unknown")), { sign: 1, hours: 0, minutes: 0 });
  assert.equal(t.offsetMinutes(-1, 1, 10), -70);
  assert.equal(t.offsetMinutes(1, 10, 30), 600);
  assert.equal(t.offsetMinutes(-1, 3, 30, 180), -180);
});

test("sleep nights: hours after noon of the evening, only the period's nights", () => {
  const p = { start: at(1, 0), end: at(8, 0) };
  const nights = t.sleepNights(
    [
      { n: "2026-11-02", p: "00:00", b: new Date(2026, 10, 3, 1, 30).toISOString(), w: new Date(2026, 10, 3, 9, 30).toISOString() },
      { n: "2026-11-03", p: "23:30" },
      { n: "2026-11-09", p: "00:00" },
    ],
    p
  );
  assert.deepEqual(plain([...nights.keys()]), [at(2, 0), at(3, 0)]);
  const first = nights.get(at(2, 0));
  assert.deepEqual(plain([first.planned, first.bedtime, first.wakeup]), [12, 13.5, 21.5]);
  assert.deepEqual(plain([nights.get(at(3, 0)).planned, nights.get(at(3, 0)).bedtime]), [11.5, null]);
});

test("sleep times: a bar per night and the hover tells how much later the bedtime was", () => {
  const card = new t.FrogSleepTimes();
  card.setConfig({ entity: "sensor.sleep_history", range: "input_select.sleep_range" });
  card.period = t.period("Month", 0);
  const evening = new Date(card.period.start);
  const n = `${evening.getFullYear()}-${String(evening.getMonth() + 1).padStart(2, "0")}-01`;
  const next = (hour, minute) => new Date(evening.getFullYear(), evening.getMonth(), 2, hour, minute).toISOString();
  card.data = { nights: [{ n, p: "00:00", b: next(1, 0), w: next(9, 30) }] };
  card.render();
  assert.match(card.shadowRoot.innerHTML, /<rect x="[\d.]+" y="[\d.]+" width="[\d.]+" height="[\d.]+" rx="2"/);
  const hit = card.hoverAt(card.period.start + 12 * 60 * 60 * 1000);
  assert.match(hit.html, /Bedtime: 01:00, 1 h later/);
  assert.match(hit.html, /Between: 8 h 30 min/);
});

const timePickers = (rows, states) => {
  const t = load();
  const card = new t.FrogTimePickers();
  card.shadowRoot = { innerHTML: "", addEventListener() {} };
  const calls = [];
  card.setConfig({ rows });
  card.hass = { states, callService: (...args) => calls.push(args) };
  return { card, calls };
};

const weeklyStates = {
  "input_select.time_anchor_weekly_report": { state: "Time", attributes: { options: ["Time", "Wakeup"] } },
  "input_datetime.time_at_weekly_report": { state: "19:00:00", attributes: {} },
  "input_number.time_offset_weekly_report": { state: "0", attributes: {} },
  "input_select.time_weekday_weekly_report": { state: "Sunday", attributes: { options: ["Monday", "Friday", "Sunday"] } },
  "sensor.time_weekly_report": { state: "unknown", attributes: {} },
};

test("time pickers: a weekday row shows the weekday select with the picked day", () => {
  const { card } = timePickers([{ key: "weekly_report", name: "Weekly report", weekday: true }], weeklyStates);
  const html = card.shadowRoot.innerHTML;
  assert.match(html, /data-part="weekday"/);
  assert.match(html, /<option value="Sunday" selected>/);
  assert.ok(html.indexOf('data-part="weekday"') < html.indexOf('data-part="hour"'));
});

test("time pickers: a row without weekday has no weekday select", () => {
  const { card } = timePickers([{ key: "weekly_report", name: "Weekly report" }], weeklyStates);
  assert.doesNotMatch(card.shadowRoot.innerHTML, /data-part="weekday"/);
});

test("time pickers: changing the weekday sets its helper", () => {
  const { card, calls } = timePickers([{ key: "weekly_report", name: "Weekly report", weekday: true }], weeklyStates);
  const box = { dataset: { key: "weekly_report" }, querySelector: () => null };
  card.changed({ dataset: { part: "weekday" }, value: "Friday", closest: () => box, blur() {} });
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [
    ["input_select", "select_option", { entity_id: "input_select.time_weekday_weekly_report", option: "Friday" }],
  ]);
});

test("daily chart: a hidden series draws nothing but keeps its right axis and its value in the hover", () => {
  const card = new t.FrogDailyChart();
  card.setConfig({ series: [
    { entity: "sensor.tokens", stat: "change", name: "Tokens", color: "#3b82f6", bar: true },
    { entity: "sensor.cost", stat: "change", name: "Price", unit: "USD", color: "#22c55e", axis: "right", hidden: true, decimals: 2 },
  ] });
  const p = t.period("Week", 1);
  card.period = p;
  card.lines = [[{ time: p.start, value: 52000 }], [{ time: p.start, value: 0.137 }]];
  const svg = card.chart(600, p, card.lines);
  assert.ok(svg.includes('fill="#3b82f6"'));
  assert.ok(!svg.includes("#22c55e"));
  // the right axis starts at 0 like the bars, with the price's decimals
  assert.match(svg, /text-anchor="start">0\.00</);
  const html = card.hoverAt(p.start + 3600000).html;
  assert.match(html, /Tokens: 52000/);
  assert.match(html, /Price: 0\.14 USD/);
});

test("filters: a matrix series sums only the picked people and sources, at least one stays picked", () => {
  const card = new t.FrogDailyChart();
  card.setConfig({
    title: "Matrix test",
    filters: [
      { name: "person", options: [{ key: "owner" }, { key: "partner" }] },
      { name: "source", options: [{ key: "voice" }, { key: "telegram" }] },
    ],
    series: [{ matrix: "sensor.tokens_{person}_{source}", stat: "change", name: "Tokens", bar: true }],
  });
  assert.deepEqual(plain(card.config.series[0].entity), [
    "sensor.tokens_owner_voice", "sensor.tokens_owner_telegram", "sensor.tokens_partner_voice", "sensor.tokens_partner_telegram"]);
  const stat = (value) => [{ start: day(17), change: value }];
  card.data = { stats: { "sensor.tokens_owner_voice": stat(1), "sensor.tokens_owner_telegram": stat(10), "sensor.tokens_partner_voice": stat(100), "sensor.tokens_partner_telegram": stat(1000) } };
  assert.equal(plain(card.dailyLines(week))[0][0].value, 1111);
  card.picked.person.delete("partner");
  card.picked.source.delete("telegram");
  assert.equal(plain(card.dailyLines(week))[0][0].value, 1);
});

test("progress card is lower only when compact", () => {
  const card = { color: "red", icon: "mdi:oil", title: "", primary: "Fats", secondary: "10 g", percent: 50 };
  assert.ok(!t.progressCard(card).includes(t.COMPACT_STYLE));
  assert.ok(t.progressCard({ ...card, compact: true }).includes(t.COMPACT_STYLE));
});

test("runs over a limit: a pause up to the gap is the same run", () => {
  const entry = (state, hour, minute) => ({ s: state, lu: at(10, hour, minute) / 1000 });
  const history = {
    "sensor.plug": [entry("3", 0, 0), entry("1200", 8, 0), entry("20", 8, 5), entry("900", 8, 15), entry("unavailable", 8, 20), entry("500", 8, 21), entry("501", 8, 32), entry("0", 8, 40)],
  };
  const line = { states: "sensor.plug", above: 500 };
  const blocks = t.onIntervals(t.thresholdHistory(history, line), line.states, at(10, 0), at(10, 12));
  assert.deepEqual(plain(blocks).map((block) => block.from), [at(10, 8), at(10, 8, 15), at(10, 8, 32)]);
  // 8:05 to 8:15 is exactly 10 min, 8:20 to 8:32 is more
  assert.deepEqual(plain(t.runStarts(blocks, 10 * 60000, at(10, 0))), [at(10, 8), at(10, 8, 32)]);
  // A run that began before the period isn't counted in it
  assert.deepEqual(plain(t.runStarts(blocks, 10 * 60000, at(10, 8, 10))), [at(10, 8, 32)]);
});

test("counts per day, and per week from Monday", () => {
  const events = [{ time: at(10, 23), value: 1 }, { time: at(12, 1), value: 1 }, { time: at(12, 5), value: 2 }];
  const days = t.countBars(events, { range: "Week", start: at(9, 0), end: at(16, 0) }, at(10, 12));
  assert.deepEqual(plain(days).map((bar) => bar.value), [1, 0, 3, 0, 0, 0]);
  const weeks = t.countBars(events, { range: "3 months", start: at(1, 0), end: at(30, 0) });
  assert.deepEqual(plain(weeks).map((bar) => [new Date(bar.time).getDate(), bar.value]), [[1, 0], [2, 0], [9, 4], [16, 0], [23, 0]]);
});

test("a count chart draws whole numbers and the runs of the last days", () => {
  const card = new t.FrogClimateChart();
  card.setConfig({ bars: true, count: true, gap: 10, series: [{ name: "Kalik", entity: "sensor.kalik_sessions", states: "sensor.plug", above: 500, color: "#f97316" }] });
  card.data = { stats: {}, history: { "sensor.plug": [{ s: "0", lu: at(9, 0) / 1000 }, { s: "900", lu: at(10, 9) / 1000 }, { s: "0", lu: at(10, 10) / 1000 }] } };
  const p = { range: "Week", start: at(9, 0), end: at(16, 0) };
  const lines = card.countLines(p);
  assert.deepEqual(plain(lines[0]).map((bar) => bar.value), [0, 1, 0, 0, 0, 0, 0]);
  const svg = card.chart(600, p, lines);
  for (const label of ["0", "1", "2", "3", "4"]) assert.ok(svg.includes(`text-anchor="end">${label}<`), label);
});
