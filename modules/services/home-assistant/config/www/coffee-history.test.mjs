// Tests for coffee-history.js: node --test coffee-history.test.mjs. The browser file runs in a vm with small stubs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync(new URL("./coffee-history.js", import.meta.url), "utf8");
const context = {
  HTMLElement: class {},
  Promise,
  setTimeout: () => 0,
  customElements: { whenDefined: () => new Promise(() => {}) },
};
context.window = context;
vm.createContext(context);
vm.runInContext(`${source}\nglobalThis.t = { listDrinks, describe, repeatAction };`, context);
const { listDrinks, describe, repeatAction } = context.t;
// Values from the vm come from another realm, deepEqual wants plain ones
const plain = (value) => JSON.parse(JSON.stringify(value));

const id = (domain, name) => `${domain}.living_room_coffee_machine_${name}`;
const ACTIVE = id("select", "active_program");
const OPERATION = id("sensor", "operation_state");
const cappuccino = "consumer_products_coffee_maker_program_beverage_cappuccino";
const froth = "consumer_products_coffee_maker_program_beverage_milk_froth";
const rows = (...pairs) => pairs.map(([lu, s]) => ({ lu, s }));

const history = {
  [ACTIVE]: rows([0, "unknown"], [100.2, cappuccino], [200, "unknown"], [304, froth], [400, "unknown"]),
  [OPERATION]: rows([0, "ready"], [100.3, "run"], [190, "finished"], [201, "ready"], [304.1, "run"], [390, "finished"]),
  [id("number", "fill_quantity")]: rows([50, "300.0"], [100.1, "unavailable"], [201, "300"], [301, "100"], [303.9, "unavailable"]),
  [id("select", "coffee_milk_ratio")]: rows([50, "consumer_products_coffee_maker_enum_type_coffee_milk_ratio_60_percent"], [100.1, "unavailable"]),
  [id("switch", "multiple_beverages")]: rows([50, "off"], [99, "on"], [100.1, "unavailable"], [201, "off"], [303.9, "unavailable"]),
  // Milk froth has no strength: it goes away when the drink is selected, 3 s before the start
  [id("select", "local_coffee_strength")]: rows([50, "strength4"], [99.9, "unavailable"], [200, "strength3"], [301, "unavailable"]),
  [id("select", "local_aroma_select")]: rows([50, "unavailable"]),
};

test("drinks come newest first with the settings from just before the start", () => {
  const drinks = plain(listDrinks(history, 50));
  assert.deepEqual(drinks, [
    { at: 304000, program: froth, settings: { amount_ml: 100, milk: null, two_cups: false, strength: null, aroma: null } },
    { at: 100200, program: cappuccino, settings: { amount_ml: 300, milk: "60", two_cups: true, strength: "4", aroma: null } },
  ]);
  assert.equal(listDrinks(history, 1).length, 1);
});

test("a reconnect or a pause in a drink doesn't list it twice, a rinse isn't a drink", () => {
  const reconnect = {
    [ACTIVE]: rows([0, "unknown"], [10, cappuccino], [20, "unavailable"], [30, cappuccino]),
    [OPERATION]: rows([0, "ready"], [10.1, "run"], [15, "pause"], [17, "run"], [20, "unavailable"], [30, "run"], [60, "finished"], [90, "run"]),
  };
  assert.equal(listDrinks(reconnect, 50).length, 1);
  assert.equal(listDrinks({ [ACTIVE]: rows([0, cappuccino]) }, 50).length, 0);
  assert.equal(listDrinks({}, 50).length, 0);
});

test("repeat asks first and sends only the settings the drink had", () => {
  const settings = { amount_ml: 300, milk: "60", two_cups: false, strength: "4", aroma: null };
  assert.equal(describe(settings), "300 mL · milk 60 % · strength 4");
  const action = plain(repeatAction("Cappuccino", settings));
  assert.equal(action.perform_action, "script.coffee_repeat");
  assert.deepEqual(action.data, { drink: "Cappuccino", amount_ml: 300, milk: "60", two_cups: false, strength: "4" });
  assert.match(action.confirmation.text, /^Make Cappuccino \(300 mL · milk 60 % · strength 4\)\?/);
});
