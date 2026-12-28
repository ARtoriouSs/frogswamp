// Tests for cube-card.js: node --test cube-card.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import "./browser-stubs.test-helper.mjs";

const { crossed, grid, savedPixels } = await import("./cube-card.js");
const size = { width: 5, height: 5 };

test("a tap hits one pixel, counted by rows from the top left", () => {
  const { cell, left, top } = grid(400, 600, size);
  const at = (x, y) => ({ x: left + (x + 0.5) * cell, y: top + (y + 0.5) * cell });
  assert.deepEqual(crossed(at(0, 0), at(0, 0), 400, 600, size), [0]);
  assert.deepEqual(crossed(at(3, 1), at(3, 1), 400, 600, size), [8]);
  assert.deepEqual(crossed(at(4, 4), at(4, 4), 400, 600, size), [24]);
  assert.deepEqual(crossed(at(0, 2), at(4, 2), 400, 600, size), [10, 11, 12, 13, 14]);
  // Beside the pixels
  assert.deepEqual(crossed({ x: 200, y: 5 }, { x: 200, y: 5 }, 400, 600, size), []);
});

test("a saved drawing is used only for a cube of its size", () => {
  assert.equal(savedPixels(`5x5:${"0a".repeat(75)}`, size).length, 75);
  assert.equal(savedPixels(`5x5:${"0a".repeat(75)}`, { width: 10, height: 5 }), null);
  assert.equal(savedPixels("5x5:0a", size), null);
  for (const none of [undefined, "", "unknown"]) assert.equal(savedPixels(none, size), null);
});
