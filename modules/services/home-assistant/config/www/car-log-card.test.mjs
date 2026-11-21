// Tests for car-log-card.js: node --test car-log-card.test.mjs. The browser file runs in a vm with small DOM stubs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync(new URL("./car-log-card.js", import.meta.url), "utf8");

const load = (confirmAnswer = true) => {
  class HTMLElement {
    attachShadow() {
      this.shadowRoot = { innerHTML: "", querySelector: () => null, querySelectorAll: () => [] };
      return this.shadowRoot;
    }
  }
  const asked = [];
  const context = {
    HTMLElement,
    console,
    Promise,
    JSON,
    Number,
    String,
    Array,
    Object,
    Error,
    Date,
    Map,
    setTimeout: () => 0,
    customElements: { whenDefined: () => new Promise(() => {}), get: () => null, define: () => {} },
    confirm: (text) => {
      asked.push(text);
      return confirmAnswer;
    },
  };
  context.window = context;
  vm.createContext(context);
  vm.runInContext(`${source}\nglobalThis.t = { FrogCarLogCard };`, context);
  return { Card: context.t.FrogCarLogCard, asked };
};

const records = [
  { id: "c", part: "inspection", label: "Inspection", date: "2026-10-08", km: null, note: "" },
  { id: "b", part: "oil", label: "Oil and Oil filter", date: "2026-05-05", km: 180000, note: "" },
  { id: "a", part: "oil", label: "Oil and Oil filter", date: "2025-04-22", km: 170122, note: "Dealer" },
];
const plain = (value) => JSON.parse(JSON.stringify(value));

test("rows keeps newest first and filters by part", () => {
  const { Card } = load();
  assert.deepEqual(plain(Card.rows(records, "all").map((r) => r.id)), ["c", "b", "a"]);
  assert.deepEqual(plain(Card.rows(records, "oil").map((r) => r.id)), ["b", "a"]);
  assert.deepEqual(plain(Card.rows(undefined, "all")), []);
});

test("formatDate and formatKm", () => {
  const { Card } = load();
  assert.equal(Card.formatDate("2026-05-05"), "05.05.2026");
  assert.equal(Card.formatKm(null), "–");
  assert.equal(Card.formatKm(180000), "180 000");
});

const hassWith = (callService) => ({
  states: { "sensor.car_log": { state: "2026-11-21T12:00:00+01:00", attributes: { records, error: null } } },
  callService,
});

test("delete asks first and calls the script with the id", async () => {
  const { Card, asked } = load(true);
  const calls = [];
  const card = new Card();
  card.setConfig({});
  card.hass = hassWith(async (...args) => calls.push(args));
  await card.remove("b");
  assert.deepEqual(plain(asked), ["Delete Oil and Oil filter 05.05.2026?"]);
  assert.deepEqual(plain(calls), [["script", "car_log_delete", { id: "b" }]]);
  assert.equal(card.failure, null);
});

test("delete does nothing when not confirmed", async () => {
  const { Card } = load(false);
  const calls = [];
  const card = new Card();
  card.setConfig({});
  card.hass = hassWith(async (...args) => calls.push(args));
  await card.remove("b");
  assert.equal(calls.length, 0);
});

test("a failed delete shows the error", async () => {
  const { Card } = load(true);
  const card = new Card();
  card.setConfig({});
  card.hass = hassWith(async () => {
    throw new Error("Car record not deleted, the reason is in the phone notification");
  });
  await card.remove("b");
  assert.equal(card.failure, "Car record not deleted, the reason is in the phone notification");
  assert.match(card.shadowRoot.innerHTML, /Car record not deleted/);
});

test("a failed Notion read shows a warning", () => {
  const { Card } = load();
  const card = new Card();
  card.setConfig({});
  card.hass = { states: { "sensor.car_log": { state: "2026-11-21T12:00:00+01:00", attributes: { records, error: "notion 503" } } } };
  assert.match(card.shadowRoot.innerHTML, /notion 503/);
});

test("an update of another entity does not rebuild the card", () => {
  const { Card } = load();
  const card = new Card();
  card.setConfig({});
  const log = { state: "2026-11-21T12:00:00+01:00", attributes: { records, error: null } };
  card.hass = { states: { "sensor.car_log": log, "light.a": { state: "on" } } };
  card.shadowRoot.innerHTML = "kept";
  card.hass = { states: { "sensor.car_log": log, "light.a": { state: "off" } } };
  assert.equal(card.shadowRoot.innerHTML, "kept");
  card.hass = { states: { "sensor.car_log": { ...log, state: "2026-11-21T12:15:00+01:00" } } };
  assert.notEqual(card.shadowRoot.innerHTML, "kept");
});

test("car-log-sync down shows an error", () => {
  const { Card } = load();
  const down = new Card();
  down.setConfig({});
  down.hass = { states: { "sensor.car_log": { state: "unavailable", attributes: {} } } };
  assert.match(down.shadowRoot.innerHTML, /car-log-sync is down/);
  const missing = new Card();
  missing.setConfig({});
  missing.hass = { states: {} };
  assert.match(missing.shadowRoot.innerHTML, /car-log-sync is down/);
});

test("the last failed save or delete is shown", () => {
  const { Card } = load();
  const card = new Card();
  card.setConfig({});
  const log = { state: "2026-11-21T12:00:00+01:00", attributes: { records, error: null } };
  card.hass = { states: { "sensor.car_log": log, "sensor.car_log_failure": { state: "" } } };
  assert.doesNotMatch(card.shadowRoot.innerHTML, /not deleted/);
  card.hass = { states: { "sensor.car_log": log, "sensor.car_log_failure": { state: "Car record not deleted: notion 503" } } };
  assert.match(card.shadowRoot.innerHTML, /Car record not deleted: notion 503/);
});
