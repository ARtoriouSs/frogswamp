// Tests for ring.js, ring-card.js and light-previews.js. With RING_FRAMES (test_light_signals frames) the previews are compared
// with the firmware's frames
import "./browser-stubs.test-helper.mjs";
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const { LEDS, frame, ringSvg, spot } = await import("./ring.js");
const { crossed, labelOf, liveColors } = await import("./ring-card.js");
const { frameAt, hasPreview } = await import("./light-previews.js");

test("LED 0 is at the top and they go clockwise", () => {
  assert.ok(Math.abs(spot(0).x) < 1e-9 && spot(0).y === -1);
  assert.ok(spot(6).x > 0.99 && spot(18).x < -0.99);
  assert.equal(ringSvg().match(/<circle/g).length, LEDS);
});

test("a finger draws the LED under it, not from the middle", () => {
  const at = (index, far = 1) => ({ x: 150 + spot(index).x * 80 * far, y: 100 + spot(index).y * 80 * far });
  for (let index = 0; index < LEDS; index++) assert.deepEqual(crossed(at(index), at(index), 300, 200), [index]);
  assert.deepEqual(crossed(at(3, 0.5), at(3, 0.5), 300, 200), []);
  assert.deepEqual(crossed(at(23), at(1), 300, 200).sort((a, b) => a - b), [0, 1, 23]);
});

test("the live LEDs get their colours back, junk is dark", () => {
  const colors = liveColors(`ff0000${"0".repeat(138)}`);
  assert.deepEqual([colors[0], colors[1]], [[255, 0, 0], [0, 0, 0]]);
  assert.ok(liveColors("20".repeat(72))[0][0] > 100);
  for (const text of [undefined, "", "unknown", "ff", "x".repeat(144)]) assert.equal(liveColors(text), null);
});

test("the label is the ring's state", () => {
  assert.equal(labelOf("red_blink"), "Red blink");
  assert.equal(labelOf("unavailable"), "Unavailable");
});

test("a preview's frames stay as long as they should, the last one a bit longer", () => {
  assert.deepEqual([0, 499, 500, 900, 1500].map((ms) => frameAt([0.5, 0.25], ms)), [0, 0, 1, 1, 0]);
  assert.ok(hasPreview("cube") && hasPreview("tree") && hasPreview("satellite_light") && !hasPreview("balcony"));
});

test("the previews are the firmware's frames", { skip: !process.env.RING_FRAMES }, () => {
  const lines = readFileSync(process.env.RING_FRAMES, "utf8").trim().split("\n");
  assert.ok(lines.length > 500);
  for (const line of lines) {
    const [name, ms, hex] = line.split(" ");
    const wanted = hex.match(/../g).map((byte) => parseInt(byte, 16));
    // the firmware counts with floats, so a part may be one off
    frame(name, Number(ms)).flat().forEach((part, index) => assert.ok(Math.abs(part - wanted[index]) <= 1, `${name} at ${ms}`));
  }
});
