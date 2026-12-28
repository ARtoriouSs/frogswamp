// Tests for tree-card.js: node --test tree-card.test.mjs. The browser files are loaded with small stubs
import { test } from "node:test";
import assert from "node:assert/strict";
import "./browser-stubs.test-helper.mjs";

const t = await import("./tree-card.js");

test("the newest whole frame counts, a cut one waits for its rest", () => {
  const first = [1, 10, 20, 30, 40, 50, 60];
  const second = [1, 1, 2, 3, 4, 5, 6];
  let read = t.readFrames(new Uint8Array([...first, ...second, 1, 9]), 2);
  assert.deepEqual([...read.frame], [1, 2, 3, 4, 5, 6]);
  assert.deepEqual([...read.rest], [1, 9]);
  read = t.readFrames(new Uint8Array([1, 9]), 2);
  assert.equal(read.frame, undefined);
  assert.equal(read.rest.length, 2);
});

test("a zero byte means nothing is streamed, a black LED doesn't", () => {
  assert.equal(t.readFrames(new Uint8Array([1, 5, 5, 5, 0]), 1).frame, null);
  assert.deepEqual([...t.readFrames(new Uint8Array([0, 1, 0, 0, 0]), 1).frame], [0, 0, 0]);
});

test("live, own mode, off and unreachable", () => {
  const light = (state) => ({ state, attributes: {} });
  assert.equal(t.modeOf(light("on"), new Uint8Array(3)), "live");
  assert.equal(t.modeOf(light("on"), null), "white");
  assert.equal(t.modeOf(light("off"), null), "off");
  // A notification's animation plays on a tree that is off too
  assert.equal(t.modeOf(light("off"), new Uint8Array(3)), "live");
  assert.equal(t.modeOf(light("unavailable"), null), "lost");
  assert.equal(t.modeOf(undefined, null), "lost");
});

test("the tree keeps its proportions and turns around the trunk", () => {
  const leds = t.shape([[0.8, -0.4, 0], [0, 0.4, 0], [0, 0, -0.5]]);
  assert.equal(leds[0][0], 1);
  assert.equal(leds[1][1], t.HEIGHT);
  const front = t.project(leds[0], 0);
  const back = t.project(leds[0], Math.PI);
  assert.ok(front.x > 0.99 && back.x < -0.99);
  assert.ok(t.project(leds[1], 0).y < 0);
  // The top stays in place at any turn
  assert.ok(Math.abs(t.project(leds[1], 1.3).x) < 1e-9);
  assert.ok(t.project([0, 0, 1], 0).size > t.project([0, 0, -1], 0).size);
});

test("a dimmed tree is still visible", () => {
  assert.equal(t.shine({ attributes: { brightness: 255 } }), 1);
  assert.ok(t.shine({ attributes: { brightness: 3 } }) > 0.7);
  assert.equal(t.shine({ attributes: {} }), 1);
});

test("a brush paints only the near side, along the whole way between two points", () => {
  const leds = [[0, 0, 0.5], [0, 0, -0.5], [0.5, 0, 0.3], [-0.5, 0, 0.3], [0, 1, 0]];
  const { left, middle } = t.place(400, 600);
  const at = (x) => ({ x: left + x, y: middle });
  assert.deepEqual(t.touched(leds, 0, 400, 600, at(0), at(0), 0.13), [0]);
  assert.deepEqual(t.touched(leds, Math.PI, 400, 600, at(0), at(0), 0.13), [1]);
  assert.deepEqual(t.touched(leds, 0, 400, 600, at(-150), at(150), 0.13), [0, 2, 3]);
});
