// Tests for robot-map-card.js: node --test robot-map-card.test.mjs. The browser file runs in a vm with small stubs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync(new URL("./robot-map-card.js", import.meta.url), "utf8");
const context = {
  HTMLElement: class { dispatchEvent(event) { (this.events ||= []).push(event); } },
  CustomEvent: class { constructor(name, options) { Object.assign(this, { name, ...options }); } },
  Promise, setTimeout: () => 1, customElements: { whenDefined: () => new Promise(() => {}) },
};
context.window = context;
vm.createContext(context);
vm.runInContext(`${source}\nglobalThis.t = { roomColors, roomPixels, roomAt, roomMiddles, pickedAreas, colorKey, dockedRobot, originOf, zoneBoxes, zoneAt, outsideZones, FrogRobotMap };`, context);
const { t } = context;

const ROOMS = { 1: "Living room", 2: "Office", 5: "Master Bathroom" };
const KEYS = ["living_room", "office", "master_bathroom"];
const COLORS = { L: [240, 178, 122, 255], O: [133, 193, 233, 255], "#": [93, 109, 126, 255], ".": [0, 0, 0, 0] };
// Each letter is a 10x10 block
const picture = (rows) => {
  const width = rows[0].length * 10;
  const height = rows.length * 10;
  const data = new Uint8ClampedArray(width * height * 4);
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) data.set(COLORS[rows[Math.floor(y / 10)][Math.floor(x / 10)]], (y * width + x) * 4);
  return { data, width, height };
};
const mapOf = (rows) => t.roomPixels(picture(rows), t.roomColors(ROOMS, KEYS));

test("a room's colour gives its area key, a room the script doesn't know is left out", () => {
  const colors = t.roomColors({ ...ROOMS, 7: "Storage" }, KEYS);
  assert.deepEqual([...colors.values()], KEYS);
  assert.equal(colors.get(t.colorKey(205, 97, 85)), "master_bathroom");
});

test("two rooms with the same colour can't be picked on the map", () => {
  assert.deepEqual([...t.roomColors({ 1: "Living room", 2: "Office", 18: "Master Bathroom" }, KEYS).values()], ["living_room"]);
});

test("a tap picks the room under it, or the nearest one from furniture, and nothing far away", () => {
  const map = mapOf(["LLLL#OOOO...........", "LLLL#OOOO..........."]);
  assert.equal(t.roomAt(map, 5, 5), "living_room");
  assert.equal(t.roomAt(map, 85, 15), "office");
  assert.equal(t.roomAt(map, 42, 5), "living_room");
  assert.equal(t.roomAt(map, 48, 5), "office");
  assert.equal(t.roomAt(map, 199, 5), undefined);
});

test("the number of an L-shaped room is inside the room", () => {
  const map = mapOf(["L....", "L....", "L....", "LLLLL"]);
  const { x, y } = t.roomMiddles(map).living_room;
  assert.equal(map.pixels[y * map.width + x], 1);
});

test("a tap calls the script, a tap outside opens the details", () => {
  const calls = [];
  const card = new t.FrogRobotMap();
  card.config = { plan: "start", entity: "image.map" };
  card.map = mapOf(["LLLL#OOOO..........."]);
  card.zones = [{ key: "kitchen", left: 0, right: 20, top: 0, bottom: 10 }];
  card.canvas = { width: 200, getBoundingClientRect: () => ({ left: 10, top: 20, width: 100 }) };
  card._hass = { callService: (...args) => (calls.push(args), Promise.resolve()) };
  card.tap({ clientX: 45, clientY: 22 });
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [["script", "robot_plan_toggle_area", { plan: "start", key: "office" }]]);
  card.tap({ clientX: 109, clientY: 22 });
  assert.equal(calls.length, 1);
  card.tap({ clientX: 15, clientY: 22 });
  assert.equal(calls[1][2].key, "kitchen");
  assert.equal(card.events[0].detail.entityId, "image.map");
});

const circles = (robot, dock) => {
  const image = { data: new Uint8ClampedArray(300 * 200 * 4), width: 300, height: 200 };
  for (let y = 0; y < 200; y++) for (let x = 0; x < 300; x++) {
    if (Math.hypot(x - dock[0], y - dock[1]) <= 24) image.data.set([102, 254, 218, 127], (y * 300 + x) * 4);
    const distance = Math.hypot(x - robot[0], y - robot[1]);
    if (distance <= 24) image.data.set(distance > 22 ? [0, 0, 0, 255] : [255, 255, 255, 255], (y * 300 + x) * 4);
  }
  return image;
};

test("the docked robot is found on the picture, one away from the dock isn't used", () => {
  assert.deepEqual({ ...t.dockedRobot(circles([100, 80], [86, 80])) }, { x: 100, y: 80 });
  assert.equal(t.dockedRobot(circles([130, 80], [86, 80])), null);
  assert.equal(t.dockedRobot(picture(["LLLL"])), null);
});

test("the zones land where they are on the real map", () => {
  const origin = t.originOf({ x: 734, y: 116 }, { x: 25133, y: 25591 });
  const [kitchen] = t.zoneBoxes({ kitchen: [22736, 18380, 24423, 22208] }, origin);
  assert.deepEqual([kitchen.left, kitchen.top, kitchen.right, kitchen.bottom].map(Math.round), [542, 387, 677, 693]);
});

test("in the overlap of two zones the closer middle wins", () => {
  const zones = [{ key: "kitchen", left: 90, right: 200, top: 0, bottom: 100 }, { key: "table", left: 0, right: 100, top: 0, bottom: 100 }];
  assert.equal(t.zoneAt(zones, 95, 50), "table");
  assert.equal(t.zoneAt(zones, 150, 50), "kitchen");
  assert.equal(t.zoneAt(zones, 250, 50), undefined);
});

test("a room's number stays out of the zones, unless they cover the whole room", () => {
  const map = mapOf(["LLLLLLLLLLLLLLLL#OO"]);
  const middles = t.roomMiddles(t.outsideZones(map, [{ key: "kitchen", left: 0, right: 50, top: 0, bottom: 10 }, { key: "x", left: 170, right: 190, top: 0, bottom: 10 }]));
  assert.ok(middles.living_room.x > 80);
  assert.ok(middles.office);
});

test("no picks are an empty list", () => {
  assert.equal(t.pickedAreas({ state: "unknown" }).length, 0);
  assert.equal(t.pickedAreas({ state: "" }).length, 0);
  assert.equal(t.pickedAreas({ state: "office,hall" })[1], "hall");
});
