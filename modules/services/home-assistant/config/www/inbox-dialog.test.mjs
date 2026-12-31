// Tests for inbox-dialog.js: node --test inbox-dialog.test.mjs. The browser file runs in a vm with small stubs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const context = { Date, window: { addEventListener: () => {} } };
vm.createContext(context);
vm.runInContext(`${readFileSync(new URL("./inbox-dialog.js", import.meta.url), "utf8")}\nglobalThis.t = { listHtml };`, context);
const { listHtml } = context.t;

const now = new Date(2026, 11, 31, 12, 0);
const item = (day, text, read) => ({ time: new Date(2026, 11, day, 9, 5).toISOString(), text, read, tag: "" });

test("unread ones come first and only they have a button, a day shows only for another day", () => {
  const html = listHtml([item(31, "new", false), item(31, "old", true), item(30, "new too", false)], now);
  const [unread, history] = html.split("<h3>History</h3>");
  assert.equal((unread.match(/data-read=/g) || []).length, 2);
  assert.doesNotMatch(history, /data-read=/);
  assert.match(unread, /<time>09:05<\/time>new</);
  assert.match(unread, /<time>30\.12 09:05<\/time>new too</);
  assert.match(history, /old/);
});

test("empty lists say so, and a message's text is not HTML", () => {
  assert.match(listHtml([], now), /No new messages.*Nothing read yet/);
  assert.match(listHtml([item(31, "<img src=x>", false)], now), /&lt;img src=x&gt;/);
});
