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
vm.runInContext(`${source}\nglobalThis.t = { roomColors, roomPixels, roomAt, roomMiddles, pickedAreas, colorKey, FrogRobotMap };`, context);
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
  card.canvas = { width: 200, getBoundingClientRect: () => ({ left: 10, top: 20, width: 100 }) };
  card._hass = { callService: (...args) => (calls.push(args), Promise.resolve()) };
  card.tap({ clientX: 45, clientY: 22 });
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [["script", "robot_plan_toggle_area", { plan: "start", key: "office" }]]);
  card.tap({ clientX: 109, clientY: 22 });
  assert.equal(calls.length, 1);
  assert.equal(card.events[0].detail.entityId, "image.map");
});

test("no picks are an empty list", () => {
  assert.equal(t.pickedAreas({ state: "unknown" }).length, 0);
  assert.equal(t.pickedAreas({ state: "" }).length, 0);
  assert.equal(t.pickedAreas({ state: "office,hall" })[1], "hall");
});
