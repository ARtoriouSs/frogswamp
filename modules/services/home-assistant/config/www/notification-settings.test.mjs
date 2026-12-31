// Tests for notification-settings.js: node --test notification-settings.test.mjs. The browser file runs in a vm with small stubs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync(new URL("./notification-settings.js", import.meta.url), "utf8");

const load = () => {
  class HTMLElement {}
  const context = {
    HTMLElement,
    console,
    Promise,
    setTimeout: () => 0,
    customElements: { whenDefined: () => new Promise(() => {}), get: () => null, define: () => {} },
  };
  context.window = { ...context, innerWidth: 1000, innerHeight: 800 };
  vm.createContext(context);
  vm.runInContext(`${source}\nglobalThis.t = { parseTokens, writeValue, usesDefault, ownEnabled, ownStartValue, testCall, childHint, levelValue, signSetting, signValue, SIGNS, TOKENS, FrogNotificationSettings };`, context);
  return context.t;
};

const t = load();
// Values from the vm come from another realm, deepEqual wants plain ones
const plain = (value) => JSON.parse(JSON.stringify(value));

test("tokens are the six cells in order", () => {
  assert.deepEqual(plain(t.TOKENS), ["push_admin", "push_partner", "push_guest", "telegram_admin", "telegram_partner", "telegram_guest", "satellite", "satellite_guests", "satellite_inbox"]);
});

test("satellite guests is kept only with satellite, and a test needs someone picked", () => {
  assert.equal(t.writeValue(["satellite_guests", "push_admin"]), "push_admin");
  assert.equal(t.writeValue(["satellite_guests"]), "none");
  assert.equal(t.writeValue(["satellite_guests", "satellite"]), "satellite, satellite_guests");
  assert.deepEqual(plain(t.parseTokens("satellite", "push_admin")), ["satellite"]);
  // the inbox doesn't need Say
  assert.equal(t.writeValue(["satellite_inbox"]), "satellite_inbox");
  assert.equal(t.testCall({ id: "x", title: "X", hint: "h" }, null, []), null);
  assert.equal(t.testCall({ id: "x", title: "X", hint: "h" }, null, ["satellite"]).id, "x");
});

test("every box has a tooltip (9 channels, the Satellite1's light, the cube, the tree and the balcony), guests is disabled until Say is on, one first box per row", () => {
  const card = new t.FrogNotificationSettings();
  card.config = { catalog: "sensor.catalog" };
  card.open = new Set();
  card._hass = { states: {} };
  const item = { id: "water_leak", title: "Water leak", hint: "h", default: "push_admin" };
  const off = card.row(item, null, ["push_admin"]);
  assert.equal((off.match(/data-token=/g) || []).length, 9);
  assert.equal((off.match(/ title="/g) || []).length, 14);
  assert.equal((off.match(/class="[^"]*\bfirst"/g) || []).length, 1);
  assert.match(off, /data-token="satellite_guests"[^>]* disabled/);
  assert.doesNotMatch(off, /data-token="satellite_inbox"[^>]* (disabled|checked)/);
  assert.doesNotMatch(card.row(item, null, ["satellite"]), /data-token="satellite_guests"[^>]* disabled/);
});

test("parse keeps known tokens in order, any case and spacing", () => {
  assert.deepEqual(plain(t.parseTokens(" Telegram_Admin,push_admin ,junk", "")), ["push_admin", "telegram_admin"]);
});

test("empty or unavailable uses the default, none is nobody", () => {
  assert.deepEqual(plain(t.parseTokens("", "push_admin, telegram_admin")), ["push_admin", "telegram_admin"]);
  assert.deepEqual(plain(t.parseTokens("unavailable", "push_admin")), ["push_admin"]);
  assert.deepEqual(plain(t.parseTokens(undefined, "push_admin")), ["push_admin"]);
  assert.deepEqual(plain(t.parseTokens("none", "push_admin")), []);
});

test("write orders tokens and writes none for an empty row", () => {
  assert.equal(t.writeValue(["telegram_partner", "push_admin"]), "push_admin, telegram_partner");
  assert.equal(t.writeValue([]), "none");
});

test("a value with no known token is the default, not nobody", () => {
  assert.deepEqual(plain(t.parseTokens("push-admin, all", "push_admin, telegram_admin")), ["push_admin", "telegram_admin"]);
  assert.equal(t.usesDefault("push-admin, all"), true);
  assert.equal(t.usesDefault("Unknown"), true);
  assert.equal(t.usesDefault("none"), false);
  assert.equal(t.usesDefault("push_admin"), false);
});

test("own is on for none or a known token, off for empty or junk", () => {
  assert.equal(t.ownEnabled("none"), true);
  assert.equal(t.ownEnabled("telegram_admin"), true);
  assert.equal(t.ownEnabled(""), false);
  assert.equal(t.ownEnabled("junk"), false);
  assert.equal(t.ownEnabled(undefined), false);
});

test("own starts from the parent, none when the parent has nobody", () => {
  assert.equal(t.ownStartValue(["push_admin"]), "push_admin");
  assert.equal(t.ownStartValue([]), "none");
});

test("test call prefixes [TEST] and carries the key", () => {
  const item = { id: "device_offline", title: "Device offline", hint: "A listed device is unavailable for 1 h" };
  assert.deepEqual(plain(t.testCall(item, null, ["push_admin"])), {
    id: "device_offline",
    title: "[TEST] Device offline",
    message: "[TEST] A listed device is unavailable for 1 h",
  });
  assert.deepEqual(plain(t.testCall(item, { key: "switch.x", title: "Dryer plug" }, ["push_admin"])), {
    id: "device_offline",
    key: "switch.x",
    title: "[TEST] Device offline: Dryer plug",
    message: "[TEST] A listed device is unavailable for 1 h",
  });
  assert.equal(t.testCall(item, null, []), null);
});

test("a test goes out with only a sign on", () => {
  const item = { id: "desk_up", title: "Desk went up", hint: "h" };
  assert.equal(t.testCall(item, null, [], false), null);
  assert.equal(t.testCall(item, null, [], true).id, "desk_up");
});

test("sign: empty is the catalogue's, none is off, a preset and seconds is on, junk is the catalogue's", () => {
  assert.deepEqual(plain(t.signSetting("", "laundry:10")), { on: true, preset: "laundry", duration: 10 });
  assert.deepEqual(plain(t.signSetting("unavailable", "laundry:10")), { on: true, preset: "laundry", duration: 10 });
  assert.deepEqual(plain(t.signSetting("none", "laundry:10")), { on: false, preset: "laundry", duration: 10 });
  assert.deepEqual(plain(t.signSetting("play:30", "laundry:10")), { on: true, preset: "play", duration: 30 });
  assert.deepEqual(plain(t.signSetting("", undefined)), { on: false, preset: "check", duration: 5 });
  assert.deepEqual(plain(t.signSetting("", undefined, "flash:5")), { on: false, preset: "flash", duration: 5 });
  assert.deepEqual(plain(t.signSetting("printer:5", undefined)), { on: true, preset: "printer", duration: 5 });
  assert.equal(t.signValue(true, "window", 5), "window:5");
  assert.equal(t.signValue(false, "window", 5), "none");
});

test("while event runs is offered only to a notification that can say when its event ends", () => {
  assert.deepEqual(plain(t.signSetting("water_leak:while", undefined)), { on: true, preset: "water_leak", duration: "while" });
  assert.equal(t.signValue(true, "water_leak", "while"), "water_leak:while");
  const card = new t.FrogNotificationSettings();
  card.config = { catalog: "sensor.catalog" };
  card.open = new Set();
  card._hass = { states: {} };
  const leak = { id: "water_leak", title: "Water leak", hint: "h", default: "push_admin", ongoing: true, cube: "water_leak:while" };
  const fields = (item) => card.effects(item).map((sign) => card.signFields(sign, item)).join("");
  assert.match(fields(leak), /<option value="while" selected>while event runs<\/option>/);
  assert.doesNotMatch(fields({ id: "x", title: "X", hint: "h", default: "push_admin", cube: "check:5" }), /value="while"/);
});

test("the columns are the Satellite1's light by its speech, the cube, the tree and the balcony, the tree has the service's events", () => {
  assert.deepEqual(plain(t.SIGNS.map((sign) => sign.kind)), ["satellite_light", "cube", "tree", "balcony"]);
  const balcony = t.SIGNS.find((sign) => sign.kind === "balcony");
  for (const name of ["siren", "christmas_decor", "valentine_s_day", "polish_flag", "white_red_white"]) assert.ok(balcony.presets.includes(name));
  const tree = t.SIGNS.find((sign) => sign.kind === "tree");
  for (const name of ["blinds_open", "blinds_close", "curtains_open", "curtains_close", "error"]) assert.ok(tree.presets.includes(name));
});

test("a parent row has the light checks and an effects button for the ones that are on, a child row has none", () => {
  const card = new t.FrogNotificationSettings();
  card.config = { catalog: "sensor.catalog" };
  card.open = new Set();
  const item = { id: "laundry_finished", title: "Washing machine finished", hint: "h", default: "push_admin", cube: "laundry:10" };
  card._hass = { states: {} };
  const on = card.row(item, null, ["push_admin"]);
  assert.match(on, /data-sign="cube" data-sign-helper="input_text.notification_cube_laundry_finished"[^>]* checked/);
  assert.doesNotMatch(on, /data-sign="tree" [^>]*type|type="checkbox" data-sign="tree"[^>]* checked/);
  assert.doesNotMatch(on, /<select/);
  assert.match(on, /data-effects="laundry_finished"(?![^>]* disabled)/);
  const kinds = () => plain(card.effects(item).map((sign) => sign.kind));
  assert.deepEqual(kinds(), ["cube"]);
  const cube = card.signFields(card.effects(item)[0], item);
  assert.match(cube, /<option value="laundry" selected>laundry<\/option>/);
  assert.match(cube, /<option value="10" selected>10 s<\/option>/);
  assert.match(cube, /data-sign="cube"[^>]*data-sign-part="preset"/);
  card._hass = { states: { "input_text.notification_cube_laundry_finished": { state: "none" }, "input_text.notification_tree_laundry_finished": { state: "error:5" } } };
  const off = card.row(item, null, ["push_admin"]);
  assert.doesNotMatch(off, /type="checkbox" data-sign="cube"[^>]* checked/);
  assert.match(off, /type="checkbox" data-sign="tree"[^>]* checked/);
  assert.deepEqual(kinds(), ["tree"]);
  assert.match(card.signFields(card.effects(item)[0], item), /<option value="error" selected>error<\/option>/);
  assert.match(card.row({ ...item, cube: undefined, id: "x" }, null, []), /data-effects="x"[^>]* disabled/);
  card._hass = { states: {}, devices: {}, entities: {} };
  assert.doesNotMatch(card.row({ ...item, child_hint: "device" }, { key: "switch.x", title: "X" }, ["push_admin"]), /data-sign|data-effects/);
});

test("every row is one line, so the thin line runs under all its cells", () => {
  const card = new t.FrogNotificationSettings();
  card.config = { catalog: "sensor.catalog" };
  card.open = new Set();
  card._hass = { states: {} };
  const row = card.row({ id: "x", title: "X", hint: "h", default: "push_admin" }, null, ["push_admin"]);
  assert.match(row, /^<div class="line">/);
  assert.match(row, /<\/div>$/);
});

test("only a parent row has the show-children toggle", () => {
  const card = new t.FrogNotificationSettings();
  card.config = { catalog: "sensor.catalog" };
  card.open = new Set();
  card._hass = { states: {} };
  const item = { id: "device_offline", title: "Device offline", hint: "h", default: "push_admin", children: [{ key: "switch.x", title: "X" }] };
  assert.match(card.row(item, null, ["push_admin"]), /data-action="toggle"/);
  assert.doesNotMatch(card.row(item, item.children[0], ["push_admin"]), /data-action="toggle"/);
});

test("a device row's tooltip names the device, a battery row's names the sensor", () => {
  const hass = {
    states: { "sensor.leak_battery": { attributes: { friendly_name: "Leak sensor kitchen Battery" } } },
    entities: { "switch.plug": { device_id: "d1" }, "sensor.leak_battery": { device_id: "d2" } },
    devices: { d1: { name: "SONOFF S60ZBTPF", name_by_user: "Dryer plug" }, d2: { name: "leak_sensor_kitchen", name_by_user: null } },
  };
  assert.equal(t.childHint("device", "switch.plug", hass), "Device: Dryer plug\nswitch.plug");
  assert.equal(t.childHint("battery", "sensor.leak_battery", hass), "Battery sensor: Leak sensor kitchen Battery\nsensor.leak_battery");
  assert.equal(t.childHint("device", "switch.gone", hass), "Device: not found\nswitch.gone");
  assert.equal(t.childHint(undefined, "tuya", hass), "");
});

test("a child row gets a ? only when its parent names a kind", () => {
  const card = new t.FrogNotificationSettings();
  card.config = { catalog: "sensor.catalog" };
  card.open = new Set();
  card._hass = { states: {}, entities: {}, devices: {} };
  const item = { id: "device_offline", title: "Device offline", hint: "h", default: "push_admin", child_hint: "device", children: [{ key: "switch.x", title: "X" }] };
  assert.match(card.row(item, item.children[0], ["push_admin"]), /data-hint="Device: not found/);
  assert.doesNotMatch(card.row({ ...item, child_hint: undefined }, item.children[0], ["push_admin"]), /data-hint=/);
});

test("a level is 1 to 100, anything else is not set", () => {
  assert.deepEqual(["35", "35.0", "250", "", "0", "-5", "abc", undefined, "unavailable"].map((text) => t.levelValue(text)), [35, 35, 100, 0, 0, 0, 0, 0, 0]);
});

test("a battery row has a level field, a device without its own level shows the parent's as the placeholder", () => {
  const card = new t.FrogNotificationSettings();
  card.config = { catalog: "sensor.catalog" };
  card.open = new Set();
  card._hass = { states: {}, entities: {}, devices: {} };
  const item = { id: "battery_low", title: "Battery low", hint: "h", default: "push_admin", level: 20, level_text: "below", children: [{ key: "sensor.x_battery", title: "X" }] };
  const parent = () => card.row(item, null, ["push_admin"]);
  const child = () => card.row(item, item.children[0], ["push_admin"]);
  assert.match(parent(), /data-level="input_number.notification_level_battery_low" value="" placeholder="20"/);
  card._hass.states["input_number.notification_level_battery_low"] = { state: "30.0" };
  assert.match(parent(), /value="30" placeholder="20"/);
  assert.match(child(), /data-level="input_number.notification_level_battery_low_sensor_x_battery" value="" placeholder="30"/);
  card._hass.states["input_number.notification_level_battery_low_sensor_x_battery"] = { state: "45.0" };
  assert.match(child(), /value="45" placeholder="30"/);
  assert.doesNotMatch(card.row({ ...item, level: undefined }, null, ["push_admin"]), /data-level/);
  assert.match(parent(), /battery level">%</);
  assert.match(card.row({ ...item, level_unit: "h" }, null, ["push_admin"]), /: level">h</);
});

test("a scheduled alert row has a time field with its hours and minutes", () => {
  const card = new t.FrogNotificationSettings();
  card.config = { catalog: "sensor.catalog" };
  card.open = new Set();
  card._hass = { states: { "input_datetime.time_at_phone_battery_check": { state: "16:00:00" } }, entities: {}, devices: {} };
  const item = { id: "phone_battery_evening", title: "Phone", hint: "h", default: "push_admin", time: "input_datetime.time_at_phone_battery_check" };
  const row = card.row(item, null, ["push_admin"]);
  assert.match(row, /data-time="input_datetime.time_at_phone_battery_check" data-part="hour"[^>]*>.*<option selected>16<\/option>/);
  assert.match(row, /data-part="minute"[^>]*>(?:(?!<\/select>).)*<option selected>00<\/option>/);
  assert.doesNotMatch(card.row({ ...item, time: undefined }, null, ["push_admin"]), /data-time/);
});

test("a locked row shows its default, every channel check is off for clicks and the label says always", () => {
  const card = new t.FrogNotificationSettings();
  card.config = { catalog: "sensor.catalog" };
  card.open = new Set();
  card._hass = { states: { "input_text.notification_arm_mode_off": { state: "none" } } };
  const item = { id: "arm_mode_off", title: "Arm mode off", hint: "h", default: "push_admin, telegram_admin", locked: true };
  // The stored none is not read: the default applies
  const row = card.rows(item);
  const boxes = row.match(/<input type="checkbox" [^>]*data-token="[a-z_]+"[^>]*>/g);
  assert.equal(boxes.length, t.TOKENS.length);
  assert.ok(boxes.every((box) => / disabled/.test(box)));
  assert.deepEqual(boxes.filter((box) => / checked/.test(box)).map((box) => box.match(/data-token="([a-z_]+)"/)[1]), ["push_admin", "telegram_admin"]);
  assert.match(row, /<span class="default">always<\/span>/);
});

test("a parent row has its notification text button right after the title, a child row an empty cell", () => {
  const card = new t.FrogNotificationSettings();
  card.config = { catalog: "sensor.catalog" };
  card.open = new Set();
  card._hass = { states: {}, devices: {}, entities: {} };
  const item = { id: "adblue", title: "AdBlue low", hint: "h", default: "push_admin", text: "Мало AdBlue\nОсталось <km> км", child_hint: "device" };
  const parent = card.row(item, null, ["push_admin"]);
  assert.match(parent, /<\/span><button class="text first" data-hint="Мало AdBlue\nОсталось &lt;km&gt; км" aria-label="AdBlue low: text">[^]*<\/button>/);
  assert.doesNotMatch(card.row(item, { key: "x", title: "X" }, ["push_admin"]), /class="text /);
  assert.match(card.row(item, { key: "x", title: "X" }, ["push_admin"]), /<span><\/span><span><\/span><\/div>$/);
});
