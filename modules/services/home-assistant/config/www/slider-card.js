// A slider for a select or a number: an icon, the name, the value and a slider with a step per option. HA has sliders
// only for numbers. Loaded by frontend.extra_module_url in configuration.yaml
//   type: custom:frog-slider-card
//   entity: select.coffee_strength        (or number, input_select, input_number)
//   name: Strength
//   icon: mdi:coffee-maker-outline
//   color: blue                           (optional, a theme colour name)
//   labels: {strength1: "1 of 5"}         (optional, the text of an option, HA's translation by default)
// It sends the value once, when the slider is let go, and keeps showing it until the device reports it
const PENDING_MS = 15000;

const escape = (text) =>
  String(text ?? "").replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char]);

const isList = (entity) => /^(input_)?select\./.test(entity);

// The slider's min, max, step and position. A list counts its options from 0. null: nothing to slide
const sliderOf = (entity, state, value = state?.state) => {
  if (!state || ["unavailable", "unknown"].includes(state.state)) return null;
  if (isList(entity)) {
    const options = state.attributes.options || [];
    return options.length ? { min: 0, max: options.length - 1, step: 1, value: Math.max(0, options.indexOf(value)) } : null;
  }
  const { min = 0, max = 100, step = 1 } = state.attributes;
  return { min, max, step, value: Number(value) };
};

const valueAt = (entity, state, position) => (isList(entity) ? state.attributes.options[position] : position);

const serviceCall = (entity, value) => {
  const domain = entity.split(".")[0];
  return isList(entity) ? [domain, "select_option", { entity_id: entity, option: value }] : [domain, "set_value", { entity_id: entity, value }];
};

// A number can come back as 180.0
const reached = (entity, state, value) => (isList(entity) ? state === value : Number(state) === Number(value));

const share = ({ min, max, value }) => (max > min ? ((value - min) / (max - min)) * 100 : 100);

class FrogSliderCard extends HTMLElement {
  setConfig(config) {
    if (!/^(input_)?(select|number)\./.test(config.entity || "")) throw new Error("entity must be a select or a number");
    this.config = config;
    this.pending = null;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.key = null;
    const color = `var(--${config.color || "blue"}-color)`;
    this.shadowRoot.innerHTML = `<style>
      ha-card { padding: 10px 12px; }
      .row { display: flex; align-items: center; gap: 10px; cursor: pointer; }
      .icon { flex: none; width: 36px; height: 36px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
        --mdc-icon-size: 20px; color: ${color}; background: color-mix(in srgb, ${color} 20%, transparent); }
      .name { flex: 1; min-width: 0; font-size: 14px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .value { font-size: 14px; color: var(--secondary-text-color); white-space: nowrap; }
      input { -webkit-appearance: none; appearance: none; display: block; width: 100%; height: 28px; margin: 8px 0 0; border-radius: 10px; cursor: pointer;
        touch-action: pan-y; background: linear-gradient(to right, ${color} var(--share), color-mix(in srgb, ${color} 18%, transparent) var(--share)); }
      input::-webkit-slider-thumb { -webkit-appearance: none; width: 12px; height: 28px; border-radius: 6px; background: var(--primary-text-color); }
      input::-moz-range-thumb { width: 12px; height: 28px; border: none; border-radius: 6px; background: var(--primary-text-color); }
      input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
      input:disabled { opacity: 0.4; cursor: default; }
    </style><ha-card><div class="row"><div class="icon"><ha-icon icon="${escape(config.icon || "mdi:tune")}"></ha-icon></div>
      <div class="name">${escape(config.name)}</div><div class="value"></div></div>
      <input type="range" aria-label="${escape(config.name)}"></ha-card>`;
    this.input = this.shadowRoot.querySelector("input");
    this.input.addEventListener("input", () => this.preview());
    this.input.addEventListener("change", () => this.send());
    this.shadowRoot.querySelector(".row").addEventListener("click", () =>
      this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: config.entity } }))
    );
  }

  set hass(hass) {
    this._hass = hass;
    if (this.pending && this.state && reached(this.config.entity, this.state.state, this.pending.value)) this.settle();
    // While a finger drags the slider a new state must not move it
    if (!this.dragging) this.draw();
  }

  get state() {
    return this._hass?.states[this.config.entity];
  }

  getCardSize() {
    return 2;
  }

  getGridOptions() {
    return { columns: 12, rows: 2 };
  }

  text(value) {
    const { labels, entity } = this.config;
    if (labels?.[value] !== undefined) return labels[value];
    if (this._hass.formatEntityState) return this._hass.formatEntityState(this.state, String(value));
    const unit = this.state.attributes.unit_of_measurement;
    return isList(entity) ? String(value).replace(/_/g, " ") : `${value}${unit ? ` ${unit}` : ""}`;
  }

  draw() {
    const value = this.pending ? this.pending.value : this.state?.state;
    const slider = sliderOf(this.config.entity, this.state, value);
    const key = JSON.stringify([slider, value]);
    if (key === this.key) return;
    this.key = key;
    this.input.disabled = !slider;
    if (slider) {
      // min and max first, or the browser cuts the value to the old ones
      for (const name of ["min", "max", "step", "value"]) this.input[name] = slider[name];
    }
    this.show(slider, value);
  }

  show(slider, value) {
    this.input.style.setProperty("--share", `${slider ? share(slider) : 0}%`);
    const text = slider ? this.text(value) : "Unavailable";
    this.input.setAttribute("aria-valuetext", text);
    this.shadowRoot.querySelector(".value").textContent = text;
  }

  preview() {
    this.dragging = true;
    const position = Number(this.input.value);
    this.show({ ...sliderOf(this.config.entity, this.state), value: position }, valueAt(this.config.entity, this.state, position));
  }

  send() {
    this.dragging = false;
    const value = valueAt(this.config.entity, this.state, Number(this.input.value));
    this.settle();
    this.pending = { value, timer: setTimeout(() => (this.settle(), this.draw()), PENDING_MS) };
    this.key = null;
    this.draw();
    // HA shows the error itself, the slider goes back to the device's value
    this._hass.callService(...serviceCall(this.config.entity, value)).catch(() => (this.settle(), (this.key = null), this.draw()));
  }

  settle() {
    clearTimeout(this.pending?.timer);
    this.pending = null;
  }
}

// Once HA has started, like in notification-settings.js: an element defined earlier isn't found until a reload
Promise.race([customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(
  () => window.customElements.get("frog-slider-card") || window.customElements.define("frog-slider-card", FrogSliderCard)
);
