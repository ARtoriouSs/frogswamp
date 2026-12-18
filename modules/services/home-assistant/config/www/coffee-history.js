// The last drinks of the coffee machine with their settings, each with a repeat button that asks first
// (script.coffee_repeat). Loaded by frontend.extra_module_url in configuration.yaml. Reads the recorder's raw states,
// so a drink is listed however it was started (dashboard, voice, the machine itself), for the recorder's 31 days
//   type: custom:frog-coffee-history
//   limit: 50          (optional)
const MACHINE = "living_room_coffee_machine";
const OPERATION = `sensor.${MACHINE}_operation_state`;
const ACTIVE = `select.${MACHINE}_active_program`;
const SETTINGS = {
  amount_ml: `number.${MACHINE}_fill_quantity`,
  milk: `select.${MACHINE}_coffee_milk_ratio`,
  two_cups: `switch.${MACHINE}_multiple_beverages`,
  strength: `select.${MACHINE}_local_coffee_strength`,
  aroma: `select.${MACHINE}_local_aroma_select`,
};
const PROGRAM_PREFIX = "consumer_products_coffee_maker_program_";
const HISTORY_DAYS = 31;
// The machine takes the settings away up to 0.5 s before it reports the drink. Ones gone for longer don't belong to it
const START_GAP_MS = 1000;
const RELOAD_DELAY_MS = 3000;

// The drink names and their programs stay in one place, custom_templates/coffee_machine.jinja
const NAMES_TEMPLATE = `{% from 'coffee_machine.jinja' import program %}
{%- set drinks = namespace(names={}) -%}
{%- for name in state_attr('input_select.coffee_beverage', 'options') or [] -%}
  {%- set drinks.names = dict(drinks.names.items() | list + [(program(name), name)]) -%}
{%- endfor -%}
{{ drinks.names | to_json }}`;

const missing = (state) => !state || ["unavailable", "unknown"].includes(state);
const escape = (text) => String(text ?? "").replace(/[&<>"]/g, (char) => `&#${char.charCodeAt(0)};`);
const changedAt = (row) => (row.lc ?? row.lu) * 1000;

// The state when the drink started, or the one the start itself has just taken away
const stateAtStart = (rows, start) => {
  const index = rows.findLastIndex((row) => changedAt(row) <= start);
  let row = rows[index];
  if (row && missing(row.s) && start - changedAt(row) <= START_GAP_MS) row = rows[index - 1];
  return row && !missing(row.s) ? row.s : null;
};

const parseSetting = {
  amount_ml: (state) => Math.round(Number(state)),
  milk: (state) => state.match(/(\d+)_percent$/)?.[1] ?? null,
  two_cups: (state) => state === "on",
  strength: (state) => state.match(/(\d)$/)?.[1] ?? null,
  aroma: (state) => state,
};

// history: {entity: [{s, lu, lc?}]}, oldest first. Newest drink first in the result
const listDrinks = (history, limit) => {
  const events = [ACTIVE, OPERATION]
    // The first row is the state from before the period, not a change
    .flatMap((entity) => (history[entity] || []).slice(1).map((row) => ({ entity, state: row.s, at: changedAt(row) })))
    .sort((a, b) => a.at - b.at);
  const drinks = [];
  let running = false;
  for (const { entity, state, at } of events) {
    if (entity === OPERATION) {
      if (["ready", "finished", "inactive"].includes(state)) running = false;
      continue;
    }
    // A reconnect in the middle of a drink reports the same drink again
    if (!state.startsWith(PROGRAM_PREFIX) || running) continue;
    running = true;
    const settings = {};
    for (const [key, id] of Object.entries(SETTINGS)) {
      const value = stateAtStart(history[id] || [], at);
      settings[key] = value === null ? null : parseSetting[key](value);
    }
    drinks.push({ at, program: state, settings });
  }
  return drinks.reverse().slice(0, limit);
};

const describe = ({ amount_ml, milk, two_cups, strength, aroma }) =>
  [
    amount_ml && `${amount_ml} mL`,
    milk && `milk ${milk} %`,
    strength && `strength ${strength}`,
    aroma,
    two_cups && "two cups",
  ]
    .filter(Boolean)
    .join(" · ");

const repeatAction = (name, settings) => {
  const details = describe(settings);
  return {
    action: "perform-action",
    perform_action: "script.coffee_repeat",
    data: { drink: name, ...Object.fromEntries(Object.entries(settings).filter(([, value]) => value !== null)) },
    confirmation: { text: `Make ${name}${details ? ` (${details})` : ""}? Is the cup under the spout?` },
  };
};

const formatTime = (at, timeZone) =>
  new Date(at).toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone });

class FrogCoffeeHistory extends HTMLElement {
  setConfig(config) {
    this.config = config;
    if (!this.shadowRoot) this.build();
  }

  set hass(hass) {
    const before = this._hass;
    this._hass = hass;
    if (!before) return this.load();
    const changed = [ACTIVE, OPERATION].some((id) => before.states[id]?.state !== hass.states[id]?.state);
    if (!changed) return;
    // The recorder writes a moment after the change
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.load(true), RELOAD_DELAY_MS);
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: 12, rows: "auto" };
  }

  // The folds and the pop-up are closed most of the time: nothing is read until the list is seen
  connectedCallback() {
    this.observer = new IntersectionObserver((entries) => {
      this.visible = entries.at(-1).isIntersecting;
      this.load();
    });
    this.observer.observe(this);
  }

  disconnectedCallback() {
    this.observer?.disconnect();
    clearTimeout(this.timer);
    this.visible = false;
    this.stale = true;
  }

  build() {
    this.attachShadow({ mode: "open" }).innerHTML = `<style>
      :host { display: block; }
      ha-card { max-height: 420px; overflow-y: auto; padding: 4px 12px; box-sizing: border-box; }
      .drink { display: flex; align-items: center; gap: 10px; padding: 6px 0; min-height: 40px; }
      .drink + .drink { border-top: 1px solid var(--divider-color); }
      .info { flex: 1; min-width: 0; }
      .name { font-size: 14px; font-weight: 500; line-height: 18px; }
      .time { font-weight: 400; color: var(--secondary-text-color); }
      .settings, .message { font-size: 12px; line-height: 16px; color: var(--secondary-text-color); }
      .message { padding: 12px 0; }
      button {
        all: unset; flex: none; width: 36px; height: 36px; border-radius: 50%; display: flex; align-items: center;
        justify-content: center; cursor: pointer; --mdc-icon-size: 20px; color: var(--blue-color);
        background: color-mix(in srgb, var(--blue-color) 20%, transparent);
      }
      button:focus-visible { outline: 2px solid var(--primary-text-color); }
    </style><ha-card><div class="message">Loading…</div></ha-card>`;
    this.shadowRoot.querySelector("ha-card").addEventListener("click", (event) => {
      const button = event.target.closest("button");
      if (button) this.repeat(this.drinks[Number(button.dataset.index)]);
    });
  }

  async load(force = false) {
    if (force) this.stale = true;
    if (!this._hass || !this.visible || this.loading || this.stale === false) return;
    this.loading = true;
    this.stale = false;
    try {
      const end = new Date();
      const [history, names] = await Promise.all([
        this._hass.callWS({
          type: "history/history_during_period",
          start_time: new Date(end - HISTORY_DAYS * 86400000).toISOString(),
          end_time: end.toISOString(),
          entity_ids: [ACTIVE, OPERATION, ...Object.values(SETTINGS)],
          minimal_response: true,
          no_attributes: true,
          significant_changes_only: false,
        }),
        this.names || this.loadNames(),
      ]);
      this.names = names;
      this.drinks = listDrinks(history, this.config.limit ?? 50).map((drink) => ({ ...drink, name: names[drink.program] }));
      this.render();
    } catch (error) {
      this.stale = true;
      this.message(`Can't load the history: ${error?.message ?? error}`);
    } finally {
      this.loading = false;
    }
  }

  loadNames() {
    return new Promise((resolve, reject) => {
      const subscription = this._hass.connection.subscribeMessage(
        (message) => {
          if (message.error) return reject(new Error(message.error));
          resolve(typeof message.result === "string" ? JSON.parse(message.result) : message.result);
          subscription.then((stop) => stop()).catch(() => {});
        },
        { type: "render_template", template: NAMES_TEMPLATE }
      );
      subscription.catch(reject);
    });
  }

  message(text) {
    this.shadowRoot.querySelector("ha-card").innerHTML = `<div class="message">${escape(text)}</div>`;
  }

  render() {
    if (!this.drinks.length) return this.message(`No drinks in the last ${HISTORY_DAYS} days`);
    const timeZone = this._hass.config?.time_zone;
    this.shadowRoot.querySelector("ha-card").innerHTML = this.drinks
      .map(({ at, name, program, settings }, index) => {
        const label = name ?? program.slice(PROGRAM_PREFIX.length).replaceAll("_", " ");
        return `<div class="drink">
          <div class="info">
            <div class="name">${escape(label)} <span class="time">· ${escape(formatTime(at, timeZone))}</span></div>
            <div class="settings">${escape(describe(settings))}</div>
          </div>
          ${name ? `<button data-index="${index}" title="Repeat" aria-label="Repeat ${escape(label)}"><ha-icon icon="mdi:repeat"></ha-icon></button>` : ""}
        </div>`;
      })
      .join("");
  }

  // HA does the action itself, with the confirmation dialog and the script's error
  repeat({ name, settings }) {
    this.dispatchEvent(
      new CustomEvent("hass-action", {
        detail: { config: { tap_action: repeatAction(name, settings) }, action: "tap" },
        bubbles: true,
        composed: true,
      })
    );
  }
}

// HA puts its own registry in place of window.customElements while it starts, and it doesn't see an element
// defined in the browser's registry before that: the card stays "Custom element doesn't exist" until a reload.
// So define it once HA has started (5 s at most)
const defineWhenReady = (name, element) =>
  Promise.race([customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(
    () => window.customElements.get(name) || window.customElements.define(name, element)
  );

defineWhenReady("frog-coffee-history", FrogCoffeeHistory);
