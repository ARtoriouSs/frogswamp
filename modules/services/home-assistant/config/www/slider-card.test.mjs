// Tests for slider-card.js: node --test slider-card.test.mjs. The browser file runs in a vm with small stubs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync(new URL("./slider-card.js", import.meta.url), "utf8");
const element = () => ({ style: { setProperty() {} }, handlers: {}, addEventListener(name, run) { this.handlers[name] = run; }, setAttribute() {} });
class HTMLElement {
  attachShadow() {
    const nodes = { input: element(), ".row": element(), ".value": element() };
    this.shadowRoot = { nodes, querySelector: (name) => nodes[name] };
  }
}
const context = { HTMLElement, Promise, setTimeout: () => 1, clearTimeout() {}, customElements: { whenDefined: () => new Promise(() => {}) } };
context.window = context;
vm.createContext(context);
vm.runInContext(`${source}\nglobalThis.t = { sliderOf, serviceCall, share, FrogSliderCard };`, context);
const { t } = context;
const plain = (value) => JSON.parse(JSON.stringify(value));

const MILK = "select.milk";
const milk = (state) => ({ state, attributes: { options: ["50", "60", "70"] } });
const card = (entity, state) => {
  const calls = [];
  const item = new t.FrogSliderCard();
  item.setConfig({ entity, name: "Test" });
  const hass = (next) => ({ states: { [entity]: next }, callService: (...args) => (calls.push(args), Promise.resolve()) });
  item.hass = hass(state);
  return { item, calls, hass, input: item.shadowRoot.nodes.input, value: () => item.shadowRoot.nodes[".value"].textContent };
};

test("a list slides over its options, a number over its range", () => {
  assert.deepEqual(plain(t.sliderOf(MILK, milk("60"))), { min: 0, max: 2, step: 1, value: 1 });
  assert.deepEqual(plain(t.sliderOf("number.amount", { state: "140", attributes: { min: 60, max: 300, step: 20 } })), { min: 60, max: 300, step: 20, value: 140 });
  assert.equal(t.sliderOf(MILK, { state: "unavailable", attributes: {} }), null);
  assert.equal(t.share({ min: 0, max: 2, value: 1 }), 50);
});

test("the right service for each domain", () => {
  assert.deepEqual(plain(t.serviceCall(MILK, "70")), ["select", "select_option", { entity_id: MILK, option: "70" }]);
  assert.deepEqual(plain(t.serviceCall("number.amount", 180)), ["number", "set_value", { entity_id: "number.amount", value: 180 }]);
});

test("dragging only previews, letting go sends once, and the old state doesn't move it back", () => {
  const { item, calls, hass, input, value } = card(MILK, milk("50"));
  input.value = "2";
  input.handlers.input();
  item.hass = hass(milk("50"));
  assert.equal(value(), "70");
  assert.equal(calls.length, 0);
  input.handlers.change();
  assert.equal(calls.length, 1);
  item.hass = hass(milk("50"));
  assert.equal(value(), "70");
  item.hass = hass(milk("70"));
  assert.equal(item.pending, null);
  item.hass = hass(milk("60"));
  assert.equal(value(), "60");
});

test("an unavailable entity disables the slider", () => {
  const { input, value } = card(MILK, { state: "unavailable", attributes: {} });
  assert.equal(input.disabled, true);
  assert.equal(value(), "Unavailable");
});

test("a number that comes back with a decimal is the one that was sent", () => {
  const amount = (state) => ({ state, attributes: { min: 60, max: 300, step: 20 } });
  const { item, hass, input } = card("number.amount", amount("140.0"));
  input.value = "180";
  input.handlers.input();
  input.handlers.change();
  item.hass = hass(amount("180.0"));
  assert.equal(item.pending, null);
});
