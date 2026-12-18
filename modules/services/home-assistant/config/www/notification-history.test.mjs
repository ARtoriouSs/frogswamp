// Tests for notification-history.js: node --test notification-history.test.mjs. The browser file runs in a vm with small stubs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync(new URL("./notification-history.js", import.meta.url), "utf8");
const context = {
  HTMLElement: class {},
  Promise,
  Date,
  setTimeout: () => 0,
  customElements: { whenDefined: () => new Promise(() => {}) },
};
context.window = context;
vm.createContext(context);
vm.runInContext(`${source}\nglobalThis.t = { nameOf, parametersOf, matches, listHtml };`, context);
const { t } = context;
const plain = (value) => JSON.parse(JSON.stringify(value));

const catalog = [{ id: "device_offline", title: "Device offline", children: [{ key: "sensor.fridge", title: "Fridge" }] }];
const entry = (extra = {}) => ({
  time: new Date(2026, 11, 18, 9, 5, 7).toISOString(),
  id: "device_offline",
  key: "sensor.fridge",
  title: "Offline: Fridge",
  message: "<b>gone</b>",
  recipients: ["push_admin"],
  ...extra,
});

test("a row is named after the catalogue, or its id and key", () => {
  assert.equal(t.nameOf(entry(), catalog), "Device offline: Fridge");
  assert.equal(t.nameOf(entry({ id: "new", key: "x.y" }), catalog), "new: x.y");
});

test("parameters leave out the empty ones", () => {
  const all = entry({ push: { tag: "a" }, home_only: false, away: [], reply_script: "", ongoing: {}, cube: { preset: "water_leak", duration: "while" }, tree: {} });
  assert.deepEqual(plain(t.parametersOf(all)), [
    ["ID", "device_offline"],
    ["Key", "sensor.fridge"],
    ["Sign", "Cube: water leak, while the event runs"],
    ["Push options", '{"tag":"a"}'],
  ]);
});

test("the list has the exact time, the day, escaped text and who got it", () => {
  const html = t.listHtml([entry()], catalog, "", new Set());
  for (const part of ["09:05:07", "18.12.2026", "&lt;b&gt;gone&lt;/b&gt;", "Push · Admin"]) assert.ok(html.includes(part), part);
  assert.ok(!html.includes("<b>gone"));
});

test("search looks at the name and the text", () => {
  assert.ok(t.matches(entry(), "Device offline: Fridge", "fridge"));
  assert.ok(t.listHtml([entry()], catalog, "laundry", new Set()).includes("Nothing found"));
});
