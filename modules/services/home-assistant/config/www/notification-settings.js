// The Notifications tab: who gets each notification, by push, Telegram, aloud on the Satellite1 or in its inbox. Loaded by frontend.extra_module_url in
// configuration.yaml. The rows come from sensor.notification_catalog (custom_templates/notifications.jinja), each
// row writes its own input_text.notification_<id>, a child row (a device or an integration) its
// input_text.notification_<id>_<key>. script.send_notification reads the same values. Test sends a [TEST] copy.
// A battery row also has the % that triggers it (another row its own level_unit, like hours), in input_number.notification_level_<id>[_<key>], 0 is not set
//   type: custom:frog-notification-settings
//   catalog: sensor.notification_catalog
const TOKENS = ["push_admin", "push_partner", "push_guest", "telegram_admin", "telegram_partner", "telegram_guest", "satellite", "satellite_guests", "satellite_inbox"];
// The columns: channel, its icon, and per token the long name, the letter of a narrow card and the tooltip.
const CHANNELS = [
  ["Push", "mdi:bell", [
    ["push_admin", "Admin", "A", "Push · Admin\nThe owner's phone (Pixel)"],
    ["push_partner", "Partner", "P", "Push · Partner\nThe partner's iPhone"],
    ["push_guest", "Guest", "G", "Push · Guest\nOther phones with the Home Assistant app"],
  ]],
  ["Telegram", "mdi:send", [
    ["telegram_admin", "Admin", "A", "Telegram · Admin\nThe bot's owner"],
    ["telegram_partner", "Partner", "P", "Telegram · Partner\nThe bot's partner"],
    ["telegram_guest", "Guest", "G", "Telegram · Guest\nGuests with active access to the bot"],
  ]],
  ["Satellite1", "mdi:speaker-message", [
    ["satellite", "Say", "S", "Satellite1 · Say\nSay it aloud in the living room, only while someone is home. With nobody home it goes to the inbox instead.\nFrom bedtime or In bed to the wakeup only a water leak"],
    ["satellite_guests", "Guests", "+G", "Satellite1 · Guests\nSay it aloud also while guest mode is on. Without it a Say notification goes to the inbox then. Needs Say"],
    ["satellite_inbox", "Inbox", "I", "Satellite1 · Inbox\nLeave it as a message, a green light on the ring, without a sound, at any hour.\nAsk the assistant to read the messages, to read the last one, or to clear them"],
  ]],
];
const HINTS = Object.fromEntries(CHANNELS.flatMap(([, , columns]) => columns.map(([token, , , hint]) => [token, hint])));
// The sign columns: an animation on the Satellite1's ring, the office cube, the Twinkly tree or the balcony lights, in input_text.notification_<kind>_<id>
// as "preset:seconds" or none (off). Empty is the catalogue's. Only a parent row has them, its child rows use them too
const SIGNS = [
  // The signals of our firmware (firmware/satellite1/light_signals.h, a test compares the names)
  {
    kind: "satellite_light",
    name: "Sat. light",
    icon: "mdi:circle-outline",
    letter: "L",
    fallback: "white_pulse:10",
    hint: "Satellite light\nA signal on the light ring of the Satellite1 in the living room.\nIts own lights always win: listening, thinking, its answers, a timer, muted microphones. While it only says a notification, the signal shows.\nMute all stops it too",
    presets: [
      "red_blink", "amber_blink", "green_blink", "blue_blink", "purple_blink", "white_blink", "red_pulse",
      "amber_pulse", "green_pulse", "blue_pulse", "purple_pulse", "white_pulse", "red_spin", "amber_spin",
      "green_spin", "blue_spin", "purple_spin", "white_spin", "police", "water_leak", "fridge_door", "sparkle",
      "rainbow",
    ],
  },
  {
    kind: "cube",
    name: "Cube",
    icon: "mdi:cube-outline",
    letter: "C",
    fallback: "check:5",
    hint: "Cube\nA short animation on the cube in the office, with the animation and how long it plays.\nMute all stops it too",
    presets: [
      "arrow_up", "arrow_down", "arrow_left", "arrow_right", "blinds_open", "blinds_close", "curtains_open", "curtains_close",
      "check", "check_red", "cross_green", "cross_red", "error", "play", "coffee", "laundry", "robot_done", "robot_error", "window",
      "printer", "meeting", "moon", "integration_down", "server_problem", "water_leak", "fridge_door", "frog_jump", "frog_sway", "frog_blink", "frog_croak",
    ],
  },
  {
    kind: "tree",
    name: "Tree",
    icon: "mdi:pine-tree",
    letter: "T",
    fallback: "flash:5",
    hint: "Tree\nA short animation on the Twinkly tree in the living room, over its effect or its own mode, then it goes on.\nBlinds, curtains, error, water leak and fridge door have their own colours, the others are white. Mute all stops it too",
    presets: [
      "blinds_open", "blinds_close", "curtains_open", "curtains_close", "error", "water_leak", "fridge_door", "flash", "pulse", "wipe_up", "wipe_down",
      "rings", "spin", "burst", "sparkle",
    ],
  },
  // The Govee scenes of the balcony lights, as on their Scene card (packages/balcony_lights.yaml) and slugified like
  // HA does. script.balcony_lights_sign plays it and puts the lights back after it
  {
    kind: "balcony",
    name: "Balcony",
    icon: "mdi:string-lights",
    letter: "B",
    fallback: "siren:30",
    hint: "Balcony\nA Govee scene on the balcony string lights for some seconds, then they go back to what they had (off, a scene, music mode or the colour). It also turns them on.\nTakes 3-5 s to start through the Govee cloud, not while their socket is off. Mute all stops it too",
    presets: [
      "rainbow", "sunrise", "sunset", "sunset_glow", "aurora", "glacier", "wave", "cherry_blossoms", "firefly",
      "bonfire", "desert", "forest", "flower_field", "spring", "summer", "fall", "winter", "starry_sky", "meteor",
      "thunderstorm", "sunny", "cloudy", "floating_mist", "sunshine", "breeze", "grassland", "lake", "mountain_forest",
      "cornfield", "rustling_leaves", "karst_cave", "dine_together", "children_s_day", "saint_patrick_s_day",
      "carnival", "funfair", "beer_festival", "father_s_day", "mother_s_day", "halloween", "halloween_b",
      "halloween_c", "halloween_d", "halloween_2", "jack_o_lantern", "ghost", "christmas", "christmas_b",
      "christmas_gift", "christmas_decor", "dashing_sleigh", "christmas_tree", "candy_cane", "thanksgiving",
      "valentine_s_day", "easter", "birthday", "fireworks", "party", "party_b", "dance_party", "white_light", "work",
      "reading", "siren", "leisure", "meditation", "sleep", "neon_city", "dreamland", "sports", "dancing", "candy",
      "colorful", "blossom", "dreamlike", "refreshing", "joyful", "energetic", "quiet", "enthusiastic", "mysterious",
      "tension", "romantic", "healing", "warm", "soothing", "care", "mild", "meditation_2", "light", "crazy",
      "fascination", "excited", "release", "fright", "mercury", "venus", "earth", "mars", "jupiter", "saturn",
      "uranus", "neptune", "milky_way", "nebula", "fight", "game", "the_piano", "swing", "spin", "flash", "gary",
      "judy", "nick", "zdp_duo", "zdp_trio", "halloween_night", "a_m", "polish_flag", "twinkle", "equalizer", "matrix", "new_year", "white_red_white",
    ],
  },
];
const SIGN_DURATIONS = [3, 5, 10, 15, 20, 30, 60];
// The last choice for a notification whose alert says when its event ends ("ongoing" in the catalogue)
const WHILE = "while";
const GAP = 8;
const WIDTH = 320;
// Below this the title gets its own line over the checks
const NARROW = 640;

const known = (value) => {
  const picked = String(value ?? "").toLowerCase().split(",").map((token) => token.trim());
  return TOKENS.filter((token) => picked.includes(token));
};

// Same rules as notification_parse in notifications.jinja: none is nobody, a value with no known token
// (empty, unavailable, a typo) is the default, so a broken setting never silences a notification
const usesDefault = (value) => String(value ?? "").trim().toLowerCase() !== "none" && known(value).length === 0;

const parseTokens = (value, fallback) => (usesDefault(value) ? known(fallback) : known(value));

// An empty row is written as none, as an empty value would bring the default back
const writeValue = (tokens) =>
  TOKENS.filter((token) => tokens.includes(token) && (token !== "satellite_guests" || tokens.includes("satellite"))).join(", ") || "none";

// A child row has its own settings while its value is none or has a known token, otherwise the parent applies
const ownEnabled = (value) => String(value ?? "").trim().toLowerCase() === "none" || known(value).length > 0;

const ownStartValue = (parentTokens) => writeValue(parentTokens);

// What a level field stores: 1 to 100, or 0 (not set) for an empty field or anything that isn't a number
const levelValue = (text) => {
  const level = Math.round(Number(text));
  return level > 0 ? Math.min(level, 100) : 0;
};

// Same rules as notification_sign in notifications.jinja. Off still keeps a preset and a time, to show in the selects.
// base is the column's own fallback, for a row with nothing in the catalogue. The time is seconds or while
const SIGN_VALUE = /^[a-z0-9_]+:([0-9.]+|while)$/;
const signSetting = (value, fallback, base = "check:5") => {
  const own = String(value ?? "").trim().toLowerCase();
  const picked = own === "none" || SIGN_VALUE.test(own) ? own : String(fallback || "none").toLowerCase();
  const [preset, duration] = (picked === "none" ? String(fallback || base) : picked).split(":");
  const [basePreset, baseDuration] = base.split(":");
  return { on: picked !== "none", preset: preset || basePreset, duration: duration === WHILE ? WHILE : Number(duration) || Number(baseDuration) };
};

const signValue = (on, preset, duration) => (on ? `${preset}:${duration}` : "none");

// The service data of a Test tap, or null when nobody would get it. sign: a Cube or Tree check is on
const testCall = (item, child, tokens, sign = false) => {
  if (!sign && !tokens.length) return null;
  const title = child ? `${item.title}: ${child.title}` : item.title;
  return { id: item.id, ...(child ? { key: child.key } : {}), title: `[TEST] ${title}`, message: `[TEST] ${item.hint}` };
};

// The tooltip of a child row: the device's full name for device rows, the sensor's name for battery rows
const childHint = (kind, key, hass) => {
  if (kind === "device") {
    const device = hass.devices?.[hass.entities?.[key]?.device_id];
    return `Device: ${device ? device.name_by_user || device.name : "not found"}\n${key}`;
  }
  if (kind === "battery") return `Battery sensor: ${hass.states[key]?.attributes.friendly_name || "not found"}\n${key}`;
  return "";
};

const slugify = (text) => String(text).toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");

const escape = (text) =>
  String(text).replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char]);

class FrogNotificationSettings extends HTMLElement {
  setConfig(config) {
    if (!config.catalog) throw new Error("catalog is required");
    this.config = config;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.key = null;
    this.open = new Set();
    this.confirming = null;
    this.notice = null;
  }

  set hass(hass) {
    this._hass = hass;
    // Only a change of the catalogue or of a setting draws again, so an open hint stays open
    const items = this.items();
    const helpers = items.flatMap((item) => [this.helper(item.id), ...(item.children || []).map((child) => this.helper(item.id, child.key))]);
    const levels = items.filter((item) => item.level).flatMap((item) => [undefined, ...(item.children || []).map((child) => child.key)].map((child) => this.levelHelper(item.id, child)));
    const times = items.map((item) => item.time).filter(Boolean);
    const signs = items.flatMap((item) => SIGNS.map((sign) => this.signHelper(sign, item.id)));
    const key = JSON.stringify([items, [...helpers, ...levels, ...times, ...signs].map((helper) => hass.states[helper]?.state)]);
    if (key !== this.key) {
      this.key = key;
      this.render(items);
    }
  }

  connectedCallback() {
    this.resize = new ResizeObserver(() => this.classList.toggle("narrow", this.clientWidth < NARROW));
    this.resize.observe(this);
  }

  disconnectedCallback() {
    this.resize?.disconnect();
  }

  getCardSize() {
    return 12;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  items() {
    return this._hass?.states[this.config.catalog]?.attributes.items || [];
  }

  helper(id, key) {
    return `input_text.notification_${id}${key ? `_${slugify(key)}` : ""}`;
  }

  levelHelper(id, key) {
    return this.helper(id, key).replace("input_text.notification_", "input_number.notification_level_");
  }

  signHelper(sign, id) {
    return `input_text.notification_${sign.kind}_${id}`;
  }

  sign(sign, item) {
    return signSetting(this.value(this.signHelper(sign, item.id)), item[sign.kind], sign.fallback);
  }

  // The check in the sign's column
  signCell(sign, item) {
    return `<span class="cell"><input type="checkbox" data-sign="${sign.kind}" data-sign-helper="${escape(this.signHelper(sign, item.id))}" title="${escape(sign.hint)}" aria-label="${escape(item.title)}: ${sign.name.toLowerCase()}"${
      this.sign(sign, item).on ? " checked" : ""
    }></span>`;
  }

  // A line of the effects pop-up: the animation and how long it plays
  signFields(sign, item) {
    const { preset, duration } = this.sign(sign, item);
    const helper = escape(this.signHelper(sign, item.id));
    const presets = sign.presets.includes(preset) ? sign.presets : [preset, ...sign.presets];
    const seconds = duration === WHILE || SIGN_DURATIONS.includes(duration) ? SIGN_DURATIONS : [...SIGN_DURATIONS, duration].sort((a, b) => a - b);
    const durations = item.ongoing || duration === WHILE ? [...seconds, WHILE] : seconds;
    const options = (list, current, text) =>
      list.map((value) => `<option value="${escape(value)}"${value === current ? " selected" : ""}>${escape(text(value))}</option>`).join("");
    const label = `${escape(item.title)}: ${sign.name.toLowerCase()}`;
    const data = `data-sign="${sign.kind}" data-sign-helper="${helper}"`;
    return `<div class="sign"><div class="preview" data-preview="${sign.kind}"><ha-icon icon="${sign.icon}"></ha-icon></div><span>${sign.name}</span><select ${data} data-sign-part="preset" aria-label="${label} animation">${options(
      presets,
      preset,
      (value) => value.replace(/_/g, " ")
    )}</select><select ${data} data-sign-part="duration" aria-label="${label} seconds">${options(
      durations,
      duration,
      (value) => (value === WHILE ? "while event runs" : `${value} s`)
    )}</select></div>`;
  }

  // The lights with their check on, for the pop-up of the effects button
  effects(item) {
    return SIGNS.filter((sign) => this.sign(sign, item).on);
  }

  // On the page itself, as the card draws itself again after each change
  openEffects(item) {
    const dialog = document.createElement("dialog");
    dialog.className = "frog-effects";
    dialog.innerHTML = `<style>
        dialog.frog-effects { border: none; border-radius: 16px; padding: 20px; box-sizing: border-box; width: min(460px, calc(100vw - 24px));
          color: var(--primary-text-color); background: linear-gradient(var(--card-background-color, #222), var(--card-background-color, #222)), var(--primary-background-color, #111); font-family: var(--paper-font-body1_-_font-family, sans-serif); }
        dialog.frog-effects::backdrop { background: rgba(0, 0, 0, 0.5); }
        .frog-effects h2 { margin: 0 0 4px; font-size: 20px; font-weight: 500; }
        .frog-effects p { margin: 0 0 12px; font-size: 14px; color: var(--secondary-text-color); }
        .frog-effects .sign { display: grid; grid-template-columns: 92px minmax(0, 1fr) minmax(0, 1.15fr); align-items: center; gap: 6px 8px; padding: 6px 0; font-size: 14px; }
        .frog-effects .sign > span { grid-column: 2 / -1; align-self: end; }
        .frog-effects .sign > select { align-self: start; }
        .frog-effects .preview { position: relative; grid-row: span 2; height: 92px; border-radius: 10px; background: #0c1210; display: grid; place-items: center; overflow: hidden;
          font-size: 11px; color: #aeb8b2; }
        .frog-effects .preview > div { width: 100%; height: 100%; display: grid; place-items: center; }
        .frog-effects .preview :is(svg, canvas) { width: 100%; height: 100%; display: block; }
        .frog-effects .preview[data-preview="tree"] canvas { position: absolute; left: -25%; top: -20%; width: 150%; height: 150%; }
        .frog-effects .sign ha-icon { color: var(--secondary-text-color); }
        .frog-effects select { min-width: 0; font: inherit; padding: 8px 6px; border-radius: 8px; border: 1px solid var(--divider-color);
          color: var(--primary-text-color); background: var(--secondary-background-color, #333); }
        .frog-effects button { all: unset; display: block; margin: 12px 0 0 auto; cursor: pointer; padding: 8px 14px; border-radius: 18px; font-size: 14px;
          font-weight: 500; color: var(--text-primary-color, #fff); background: var(--primary-color); }
        .frog-effects button:focus-visible { outline: 2px solid var(--primary-text-color); }
      </style><h2>Light effects</h2><p>${escape(item.title)}</p>${this.effects(item).map((sign) => this.signFields(sign, item)).join("")}<button>Done</button>`;
    // Both selects of the line, as the state of the first change may not be back yet
    dialog.addEventListener("change", (event) => {
      const field = event.target;
      const part = (name) => field.parentElement.querySelector(`select[data-sign-part="${name}"]`).value;
      this.saveSign(field.dataset, { preset: part("preset"), duration: part("duration") });
      if (field.dataset.signPart === "preset") previews[field.dataset.sign]?.play(field.value);
    });
    dialog.addEventListener("click", (event) => {
      // A tap on the backdrop lands on the dialog itself
      if (event.target === dialog || event.target.localName === "button") dialog.close();
    });
    // HA's own keyboard shortcuts must not catch the keys
    dialog.addEventListener("keydown", (event) => event.stopPropagation());
    dialog.addEventListener("close", () => dialog.remove());
    document.body.append(dialog);
    dialog.showModal();
    // The balcony's Govee scenes are drawn by the lights themselves, so only their icon shows
    const previews = {};
    import("./light-previews.js?v=1")
      .then(({ Preview, hasPreview }) => {
        for (const box of dialog.querySelectorAll("[data-preview]")) {
          const kind = box.dataset.preview;
          if (!hasPreview(kind)) continue;
          previews[kind] = new Preview(this._hass, kind, box);
          previews[kind].play(box.parentElement.querySelector('select[data-sign-part="preset"]').value);
        }
      })
      .catch((error) => console.debug("light previews:", error));
  }

  // The field shows only a level set for this row, the grey number is the one that applies without it
  levelField(item, child) {
    if (!item.level) return "";
    const helper = this.levelHelper(item.id, child?.key);
    const unit = item.level_unit || "%";
    const parent = child ? levelValue(this.value(this.levelHelper(item.id))) : 0;
    const title = child ? "Empty: the level of the row above" : `Empty: the default, ${item.level} ${unit}`;
    return `<label class="level">${escape(item.level_text)}<input type="number" min="1" max="100" step="1" inputmode="numeric" data-level="${escape(helper)}" value="${
      levelValue(this.value(helper)) || ""
    }" placeholder="${parent || item.level}" title="${escape(title)}" aria-label="${escape((child || item).title)}: ${item.level_unit ? "level" : "battery level"}">${escape(unit)}</label>`;
  }

  // When a scheduled alert runs, an input_datetime that holds "16:00:00"
  timeField(item, child) {
    if (!item.time || child) return "";
    // Selects, so it is 24 h on every browser
    const [hour = "00", minute = "00"] = (this.value(item.time) || "").split(":");
    const two = (value) => String(value).padStart(2, "0");
    const select = (part, count, current) =>
      `<select class="time" data-time="${escape(item.time)}" data-part="${part}" aria-label="${escape(item.title)}: ${part}">${Array.from({ length: count }, (_, i) => two(i))
        .map((value) => `<option${value === current ? " selected" : ""}>${value}</option>`)
        .join("")}</select>`;
    return `<label class="level">at${select("hour", 24, hour)}:${select("minute", 60, minute)}</label>`;
  }

  value(helper) {
    return this._hass.states[helper]?.state;
  }

  render(items = this.items()) {
    const root = this.shadowRoot;
    const channels = CHANNELS.map(
      ([name, icon, columns]) =>
        `<span class="channel" style="grid-column: span ${columns.length}"><ha-icon icon="${icon}"></ha-icon><span class="label">${name}</span></span>`
    ).join("<span></span>") + SIGNS.map((sign) => `<span></span><span class="channel"><ha-icon icon="${sign.icon}"></ha-icon><span class="label">${sign.name}</span></span>`).join("");
    const people =
      CHANNELS.map(([, , columns]) =>
        columns
          .map(
            ([, name, letter, hint]) =>
              `<button class="person" data-hint="${escape(hint)}" aria-label="${escape(hint)}"><span class="long">${name}</span><span class="short">${letter}</span></button>`
          )
          .join("")
      ).join("<span></span>") +
      SIGNS.map(
        (sign) =>
          `<span></span><button class="person" data-hint="${escape(sign.hint)}" aria-label="${escape(sign.hint)}"><span class="long">On</span><span class="short">${sign.letter}</span></button>`
      ).join("");
    const groups = [...new Set(items.map((item) => item.group))];
    const rows = groups
      .map((group) => {
        const list = items.filter((item) => item.group === group);
        return `<div class="group">${escape(group)}</div>${list.map((item) => this.rows(item)).join("")}`;
      })
      .join("");
    root.innerHTML = `<style>
      :host { display: block; }
      ha-card { padding: 12px 16px; }
      .grid, .head { display: grid; grid-template-columns: minmax(0, 1fr) 44px 56px 8px repeat(3, 48px) 12px repeat(3, 48px) 12px repeat(3, 48px) repeat(${SIGNS.length}, 12px 48px); align-items: stretch; }
      :host(.narrow) :is(.grid, .head) { grid-template-columns: minmax(0, 1fr) repeat(2, minmax(18px, 22px)) 4px repeat(3, minmax(18px, 24px)) 4px repeat(3, minmax(18px, 24px)) 4px repeat(3, minmax(18px, 24px)) repeat(${SIGNS.length}, 4px minmax(18px, 24px)); }
      :host(.narrow) ha-card { padding: 12px 10px; }
      /* Stays under HA's top bar while the rows scroll. Solid, as a theme's card can be see-through */
      .head { grid-column: 1 / -1; position: sticky; z-index: 2; top: calc(var(--header-height, 56px) + var(--safe-area-inset-top, 0px)); padding: 8px 0 6px;
        background: linear-gradient(var(--card-background-color, transparent), var(--card-background-color, transparent)), var(--primary-background-color);
        border-bottom: 1px solid var(--divider-color); align-items: end; }
      /* A row's cells sit in the grid, the very thin line runs under all of them */
      .line { display: contents; }
      .line > * { border-bottom: 1px solid color-mix(in srgb, var(--divider-color) 45%, transparent); }
      .line > .cell, .line > span:empty { display: flex; align-items: center; justify-content: center; }
      :host(.narrow) .line > .title { border-bottom: none; }
      :host(.narrow) .title { grid-column: 1 / -1; padding-bottom: 0; }
      :host(.narrow) .first { grid-column: 2; }
      .channel { text-align: center; font-weight: 500; display: flex; justify-content: center; gap: 4px; }
      .channel ha-icon { --mdc-icon-size: 18px; display: none; }
      :host(.narrow) .channel ha-icon { display: inline-flex; }
      :host(.narrow) .channel .label { display: none; }
      .person { all: unset; text-align: center; font-size: 12px; cursor: help; color: var(--secondary-text-color);
        text-decoration: underline dotted; text-underline-offset: 3px; }
      .text { all: unset; display: flex; align-items: center; justify-content: center; cursor: help; color: var(--secondary-text-color); }
      .text ha-icon { --mdc-icon-size: 18px; }
      .effects { cursor: pointer; color: var(--primary-color); }
      .effects:disabled { cursor: default; color: var(--secondary-text-color); opacity: 0.3; }
      .legend { display: none; font-size: 12px; color: var(--secondary-text-color); padding-bottom: 8px; }
      :host(.narrow) .legend { display: block; }
      .long { display: contents; }
      .short { display: none; }
      :host(.narrow) .long { display: none; }
      :host(.narrow) .short { display: contents; }
      .group { grid-column: 1 / -1; font-weight: 500; font-size: 15px; margin-top: 14px; padding-bottom: 4px;
        border-bottom: 1px solid var(--divider-color); }
      .title { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; padding: 6px 0; min-width: 0; }
      .default { font-size: 11px; color: var(--secondary-text-color); border: 1px solid var(--divider-color);
        border-radius: 8px; padding: 0 6px; }
      .cell { display: flex; align-items: center; justify-content: center; }
      .child { padding-left: 22px; font-size: 13px; }
      .own { font-size: 11px; color: var(--secondary-text-color); display: inline-flex; align-items: center; gap: 3px; }
      .own input { width: 14px; height: 14px; }
      input:disabled { cursor: default; opacity: 0.45; }
      .toggle, .test, .answer { all: unset; cursor: pointer; font-size: 11px; padding: 1px 6px; border-radius: 8px;
        border: 1px solid var(--divider-color); color: var(--secondary-text-color); }
      .toggle { border: none; padding: 0 2px; font-size: 13px; }
      .test:hover, .answer:hover, .toggle:hover { color: var(--primary-color); }
      .ask, .note { font-size: 11px; color: var(--primary-color); }
      input { width: 18px; height: 18px; margin: 0; cursor: pointer; accent-color: var(--primary-color); }
      .level { font-size: 12px; color: var(--secondary-text-color); display: inline-flex; align-items: center; gap: 4px; }
      .level input { width: 48px; height: 22px; box-sizing: border-box; padding: 0 4px; cursor: text; font: inherit; text-align: center;
        color: var(--primary-text-color); background: transparent; border: 1px solid var(--divider-color); border-radius: 6px; }
      .level input::placeholder { color: var(--secondary-text-color); opacity: 0.7; }
      .level select.time { font: inherit; color: var(--primary-text-color); background: transparent; border: 1px solid var(--divider-color); border-radius: 6px; padding: 1px 2px; }
      button {
        all: unset; width: 18px; height: 18px; flex: none; border-radius: 50%; text-align: center; font-size: 12px;
        line-height: 18px; cursor: help; color: var(--text-primary-color, #fff); background: var(--primary-color);
      }
      button:focus-visible { outline: 2px solid var(--primary-text-color); }
      .tip {
        display: none; position: fixed; z-index: 1000; box-sizing: border-box; padding: 10px 12px; border-radius: 8px;
        max-width: min(${WIDTH}px, calc(100vw - ${2 * GAP}px)); font-size: 13px; line-height: 1.4; white-space: pre-line;
        color: var(--primary-text-color); background: var(--card-background-color, #222);
        border: 1px solid var(--divider-color); box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4);
      }
    </style><ha-card><div class="legend">A admin · P partner · G guest · S say on the Satellite1 · +G also with guests · I inbox of the Satellite1 · L satellite light · C cube · T tree · B balcony. Tap a letter for more</div><div class="grid">
      <div class="head">
        <span></span><span class="channel"><ha-icon icon="mdi:message-text-outline"></ha-icon><span class="label">Text</span></span><span class="channel"><ha-icon icon="mdi:palette-outline"></ha-icon><span class="label">Effects</span></span><span></span>${channels}
        <span></span><span></span><span></span><span></span>${people}
      </div>
      ${rows || `<div class="group">No notifications: ${escape(this.config.catalog)} is not loaded</div>`}
    </div></ha-card><div class="tip" role="tooltip"></div>`;
    root.querySelectorAll("button[data-hint]").forEach((button) => this.wireHint(button));
    root.querySelectorAll("input[data-token]").forEach((box) => box.addEventListener("change", () => this.save(box.dataset.helper)));
    root.querySelectorAll("input[data-level]").forEach((field) => field.addEventListener("change", () => this.saveLevel(field)));
    root.querySelectorAll("select[data-time]").forEach((field) => field.addEventListener("change", () => this.saveTime(field)));
    root.querySelectorAll("input[data-own]").forEach((box) => box.addEventListener("change", () => this.setOwn(box)));
    root.querySelectorAll("input[data-sign]").forEach((box) => box.addEventListener("change", () => this.saveSign(box.dataset, { on: box.checked })));
    root.querySelectorAll("[data-effects]").forEach((button) =>
      button.addEventListener("click", () => this.openEffects(this.items().find((item) => item.id === button.dataset.effects)))
    );
    root.querySelectorAll("[data-action]").forEach((button) => button.addEventListener("click", () => this.act(button.dataset)));
    this.owner = null;
  }

  // The parent row, then its children while it is open. A locked row always goes to its default
  rows(item) {
    const parentTokens = parseTokens(item.locked ? "" : this.value(this.helper(item.id)), item.default);
    let html = this.row(item, null, parentTokens);
    if (item.children?.length && this.open.has(item.id))
      html += item.children.map((child) => this.row(item, child, parentTokens)).join("");
    return html;
  }

  row(item, child, parentTokens) {
    const helper = this.helper(item.id, child?.key);
    const value = this.value(helper);
    const own = child ? ownEnabled(value) : true;
    const tokens = child ? (own ? known(value) : parentTokens) : parentTokens;
    const title = child ? child.title : item.title;
    const data = `data-helper="${escape(helper)}"`;
    const box = (token) => {
      const off = item.locked || !own || (token === "satellite_guests" && !tokens.includes("satellite"));
      return `<span class="cell"><input type="checkbox" ${data} data-token="${token}" title="${escape(HINTS[token])}" aria-label="${escape(title)}: ${token.replace("_", " ")}"${
        tokens.includes(token) ? " checked" : ""
      }${off ? " disabled" : ""}></span>`;
    };
    const toggle = !child && item.children?.length
      ? `<button class="toggle" data-action="toggle" data-id="${escape(item.id)}" aria-label="Show the rows of ${escape(title)}">${this.open.has(item.id) ? "▾" : "▸"}</button>`
      : "";
    const ownBox = child ? `<label class="own"><input type="checkbox" ${data} data-own data-parent="${escape(writeValue(parentTokens))}"${own ? " checked" : ""}>Own</label>` : "";
    const label = child ? "" : item.locked ? '<span class="default">always</span>' : usesDefault(value) ? '<span class="default">default</span>' : "";
    const hintText = child ? childHint(item.child_hint, child.key, this._hass) : item.hint;
    const hint = hintText ? `<button data-hint="${escape(hintText)}" aria-label="About ${escape(title)}">?</button>` : "";
    const test =
      this.confirming === helper
        ? `<span class="ask">Send a test?</span><button class="answer" data-action="send" ${data} data-id="${escape(item.id)}" data-key="${escape(child?.key || "")}">Yes</button><button class="answer" data-action="cancel">No</button>`
        : this.notice === helper
          ? '<span class="note">Nobody is picked</span>'
          : `<button class="test" data-action="ask" ${data}>Test</button>`;
    const signCells = SIGNS.map((sign) => `<span></span>${child ? "<span></span>" : this.signCell(sign, item)}`).join("");
    // What the notification says, with <placeholders> for what changes. A child row says what its parent says
    const text = !child && item.text
      ? `<button class="text first" data-hint="${escape(item.text)}" aria-label="${escape(title)}: text"><ha-icon icon="mdi:message-text-outline"></ha-icon></button>`
      : '<span class="first"></span>';
    const lights = child ? [] : this.effects(item);
    const effects = child
      ? "<span></span>"
      : `<button class="text effects" data-effects="${escape(item.id)}" title="${lights.length ? "Light effects" : "No light is picked"}" aria-label="${escape(title)}: light effects"${lights.length ? "" : " disabled"}><ha-icon icon="mdi:palette-outline"></ha-icon></button>`;
    return `<div class="line"><span class="title${child ? " child" : ""}">${toggle}${ownBox}${escape(title)}${hint}${this.levelField(item, child)}${this.timeField(item, child)}${label}${test}</span>${text}${effects}<span></span>${CHANNELS.map(([, , columns]) =>
      columns.map(([token]) => box(token)).join("")
    ).join("<span></span>")}${signCells}</div>`;
  }

  // A change of the check or of a select writes the whole value again
  saveSign({ sign: kind, signHelper: helper }, change) {
    const sign = SIGNS.find((entry) => entry.kind === kind);
    const item = this.items().find((entry) => this.signHelper(sign, entry.id) === helper);
    const next = { ...this.sign(sign, item), ...change };
    const duration = next.duration === WHILE ? WHILE : Number(next.duration);
    this._hass.callService("input_text", "set_value", { entity_id: helper, value: signValue(next.on, next.preset, duration) });
  }

  save(helper) {
    const tokens = [...this.shadowRoot.querySelectorAll(`input[data-token][data-helper="${helper}"]`)].filter((box) => box.checked).map((box) => box.dataset.token);
    this._hass.callService("input_text", "set_value", { entity_id: helper, value: writeValue(tokens) });
  }

  saveTime(field) {
    const part = (name) => field.parentElement.querySelector(`select[data-part="${name}"]`).value;
    this._hass.callService("input_datetime", "set_datetime", { entity_id: field.dataset.time, time: `${part("hour")}:${part("minute")}:00` });
    // A Schedule tab picker: a time set here is a set time, not an adjusted wakeup or sunset
    const key = field.dataset.time.match(/^input_datetime\.time_at_(.+)$/)?.[1];
    if (key) this._hass.callService("input_select", "select_option", { entity_id: `input_select.time_anchor_${key}`, option: "Time" });
  }

  saveLevel(field) {
    const value = levelValue(field.value);
    field.value = value || "";
    this._hass.callService("input_number", "set_value", { entity_id: field.dataset.level, value });
  }

  // Own on starts from the parent's ticks, off writes empty so the parent applies again
  setOwn(box) {
    const value = box.checked ? ownStartValue(known(box.dataset.parent)) : "";
    this._hass.callService("input_text", "set_value", { entity_id: box.dataset.helper, value });
  }

  act({ action, id, helper, key }) {
    if (action === "toggle") this.open.has(id) ? this.open.delete(id) : this.open.add(id);
    if (action === "ask") this.confirming = helper;
    if (action === "cancel") this.confirming = null;
    if (action === "send") {
      this.confirming = null;
      const item = this.items().find((entry) => entry.id === id);
      const child = key ? item.children.find((entry) => entry.key === key) : null;
      const parentTokens = parseTokens(this.value(this.helper(item.id)), item.default);
      const own = child && ownEnabled(this.value(helper));
      const call = testCall(item, child, own ? known(this.value(helper)) : parentTokens, SIGNS.some((sign) => this.sign(sign, item).on));
      if (call) this._hass.callService("script", "send_notification", call);
      else {
        this.notice = helper;
        setTimeout(() => {
          this.notice = null;
          this.render();
        }, 3000);
      }
    }
    this.render();
  }

  // Hover with a mouse, a tap on a touch screen (a second tap closes it), or keyboard focus
  wireHint(button) {
    const hint = button.dataset.hint;
    button.addEventListener("pointerenter", (event) => event.pointerType === "mouse" && this.show(button, hint));
    button.addEventListener("pointerleave", (event) => event.pointerType === "mouse" && this.hide());
    button.addEventListener("focus", () => this.show(button, hint));
    button.addEventListener("blur", () => this.hide());
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      if (this.owner === button && event.pointerType !== "mouse") this.hide();
      else this.show(button, hint);
    });
  }

  show(button, hint) {
    const tip = this.shadowRoot.querySelector(".tip");
    tip.textContent = hint;
    tip.style.display = "block";
    this.owner = button;
    const place = button.getBoundingClientRect();
    const size = tip.getBoundingClientRect();
    const left = Math.min(place.left, window.innerWidth - size.width - GAP);
    const below = place.bottom + GAP;
    const top = below + size.height > window.innerHeight ? place.top - size.height - GAP : below;
    tip.style.left = `${Math.max(GAP, left)}px`;
    tip.style.top = `${Math.max(GAP, top)}px`;
  }

  hide() {
    this.shadowRoot.querySelector(".tip").style.display = "none";
    this.owner = null;
  }
}

// HA puts its own registry in place of window.customElements while it starts, and it doesn't see an element
// defined in the browser's registry before that: the card stays "Custom element doesn't exist" until a reload.
// So define it once HA has started (5 s at most)
const defineWhenReady = (name, element) =>
  Promise.race([customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(
    () => window.customElements.get(name) || window.customElements.define(name, element)
  );

defineWhenReady("frog-notification-settings", FrogNotificationSettings);
