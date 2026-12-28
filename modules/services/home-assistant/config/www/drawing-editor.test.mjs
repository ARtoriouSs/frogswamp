// Tests for drawing-editor.js: node --test drawing-editor.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import "./browser-stubs.test-helper.mjs";

const { DrawingEditor, Steps, fromHex, leftText, minutesLeft, toHex } = await import("./drawing-editor.js");

test("a drawing goes out as hex and comes back the same", () => {
  assert.equal(toHex(new Uint8Array([0, 10, 255])), "000aff");
  assert.deepEqual([...fromHex("000aff")], [0, 10, 255]);
});

test("the time a drawing has left", () => {
  assert.equal(minutesLeft(1200, 0), 20);
  assert.equal(minutesLeft(1200, 1_199_000), 1);
  assert.equal(minutesLeft(1200, 1_200_000), 0);
  for (const none of [null, undefined, NaN]) assert.equal(minutesLeft(none, 0), 0);
  assert.equal(leftText(14), "Drawing · 14 min left");
  assert.equal(leftText(60), "Drawing · 1 h left");
  assert.equal(leftText(179), "Drawing · 2 h 59 min left");
});

test("steps go back and forth, a new one drops those ahead", () => {
  const steps = new Steps("start");
  assert.equal(steps.move(true), false);
  steps.add("a");
  steps.add("b");
  assert.ok(steps.move(true) && steps.now === "a");
  assert.ok(steps.move(true) && steps.now === "start");
  assert.equal(steps.move(true), false);
  assert.ok(steps.move(false) && steps.now === "a");
  steps.add("c");
  assert.equal(steps.move(false), false);
  assert.ok(steps.move(true) && steps.now === "a");
  for (let i = 0; i < 300; i++) steps.add(i);
  assert.equal(steps.past.length, 100);
});

test("requests go one at a time, only the newest waits, and a failed save says so", async () => {
  const sent = [];
  let fail = false;
  const editor = Object.assign(Object.create(DrawingEditor.prototype), {
    note: {},
    kit: {
      thing: "cube",
      every: 1,
      save: async (pixels, minutes) => {
        await new Promise((resolve) => setTimeout(resolve, 5));
        if (fail) throw new Error("gone");
        sent.push([pixels, minutes]);
      },
      clear: async () => sent.push("clear"),
    },
  });
  editor.send({ pixels: "a" });
  editor.send({ pixels: "b" });
  assert.equal(await editor.send({ pixels: "c", minutes: 5 }), true);
  assert.deepEqual(sent, [["a", undefined], ["c", 5]]);
  await editor.send({ pixels: null });
  assert.equal(sent.at(-1), "clear");
  fail = true;
  assert.equal(await editor.send({ pixels: "d", minutes: 5 }), false);
  assert.match(editor.note.textContent, /Not sent/);
});
