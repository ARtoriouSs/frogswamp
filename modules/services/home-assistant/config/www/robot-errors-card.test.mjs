// Tests for robot-errors-card.js: node --test robot-errors-card.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import "./browser-stubs.test-helper.mjs";

const { heatColor, heatPixels, incidents, lastedText } = await import("./robot-errors-card.js");
const at = (time, error, more) => ({ time: `2026-12-05T${time}+00:00`, error, room: "Office", ...more });

test("the same error soon after is one incident, with the time to the end of the last one", () => {
  const list = incidents([at("02:00:50", "brush", { seconds: 28 }), at("02:00:02", "brush", { seconds: 22 }), at("02:12:11", "tank", { seconds: 3 })]);
  assert.deepEqual(list.map(({ error, count }) => [error, count]), [["tank", 1], ["brush", 2]]);
  assert.equal(lastedText(list[1]), "1 min");
});

test("another place, another room or a later time is another incident", () => {
  const here = { x: 1000, y: 1000, seconds: 5 };
  assert.equal(incidents([at("02:00:00", "brush", here), at("02:01:00", "brush", { ...here, x: 1300 })]).length, 1);
  assert.equal(incidents([at("02:00:00", "brush", here), at("02:01:00", "brush", { ...here, x: 2000 })]).length, 2);
  assert.equal(incidents([at("02:00:00", "brush", here), at("02:01:00", "brush", { ...here, room: "Hall" })]).length, 2);
  assert.equal(incidents([at("02:00:00", "brush", here), at("02:06:00", "brush", here)]).length, 2);
});

test("an incident takes the place from the entry that has it", () => {
  const [incident] = incidents([at("02:00:00", "brush", { seconds: 1 }), at("02:00:30", "brush", { x: 5, y: 6, map: "Home" })]);
  assert.deepEqual([incident.x, incident.y, incident.map, incident.end], [5, 6, "Home", null]);
  assert.equal(lastedText(incident), "");
});

test("how long it lasted", () => {
  const lasted = (seconds) => lastedText({ start: 0, end: seconds * 1000 });
  assert.deepEqual([0, 22, 85, 7998, 7200].map(lasted), ["1 s", "22 s", "1 min", "2 h 13 min", "2 h"]);
});

test("spots in one place get hotter", () => {
  const middle = (spots) => [...heatPixels(spots, 41, 41, 15).slice((20 * 41 + 20) * 4, (20 * 41 + 20) * 4 + 4)];
  const [once, many] = [middle([{ x: 20, y: 20 }]), middle(Array(5).fill({ x: 20, y: 20 }))];
  assert.ok(once[3] > 100 && many[3] > once[3]);
  assert.ok(many[1] < once[1]);
  assert.deepEqual([...heatPixels([{ x: 0, y: 0 }], 41, 41, 15).slice(-4)], [0, 0, 0, 0]);
  assert.deepEqual(heatColor(1).slice(0, 3), [214, 20, 20]);
});
