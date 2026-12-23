// The side-by-side fridge as a picture: the freezer on the left, the fridge on the right, each door open or closed, with
// the temperatures. A tap on a side opens its target temperature.
// Loaded by frontend.extra_module_url in configuration.yaml.
//   type: custom:frog-fridge-card
//   name: Fridge    (optional)
//   freezer: {door: binary_sensor.…, temperature: sensor.…, target: number.…}
//   fridge: {door: binary_sensor.…, temperature: sensor.…, target: number.…}
const TOP = 8;
const HEIGHT = 156;
// The hinges are at the outer sides
const SIDES = {
  freezer: { label: "Freezer", x: 72, width: 42, hinge: 72, tilt: -8 },
  fridge: { label: "Fridge", x: 114, width: 54, hinge: 168, tilt: 8 },
};
// An open door is seen from its inner side: mirrored over the hinge and narrow
const OPEN_WIDTH = -0.6;

const escape = (text) =>
  String(text ?? "").replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char]);

const number = (state) => (state && !Number.isNaN(Number(state.state)) ? `${Number(state.state)} °C` : "–");

function interior({ x, width }) {
  const shelves = [0.22, 0.42, 0.62, 0.8].map((share) => {
    const y = TOP + HEIGHT * share;
    return `<line x1="${x + 4}" x2="${x + width - 4}" y1="${y}" y2="${y}" class="shelf" />`;
  });
  return `<rect x="${x + 2}" y="${TOP + 3}" width="${width - 4}" height="${HEIGHT - 6}" rx="1.5" class="inside" />${shelves.join("")}`;
}

function door(name, { x, width }) {
  // The handles are grooves where the doors meet
  const handle = name === "freezer" ? x + width - 5 : x + 2.5;
  return `<g class="door ${name}">
    <rect x="${x + 0.75}" y="${TOP}" width="${width - 1.5}" height="${HEIGHT}" rx="2" class="panel" />
    <rect x="${handle}" y="${TOP + 48}" width="2.5" height="60" rx="1.25" class="handle" />
  </g>`;
}

class FrogFridgeCard extends HTMLElement {
  setConfig(config) {
    for (const name of Object.keys(SIDES)) {
      for (const key of ["door", "temperature", "target"]) if (!config[name]?.[key]) throw new Error(`${name}.${key} is required`);
    }
    this.config = config;
    this.drawn = null;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.build();
    if (this._hass) this.update();
  }

  set hass(hass) {
    this._hass = hass;
    this.update();
  }

  getCardSize() {
    return 4;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  build() {
    const sides = Object.entries(SIDES);
    const doorStyles = sides
      .map(
        ([name, { hinge, tilt }]) => `.door.${name} { transform-origin: ${hinge}px ${TOP}px; }
      .${name}-open .door.${name} { transform: scaleX(${OPEN_WIDTH}) skewY(${tilt}deg); }`
      )
      .join("\n      ");
    this.shadowRoot.innerHTML = `<style>
      ha-card { padding: 12px; }
      .name { font-size: 14px; font-weight: 500; color: var(--primary-text-color); }
      .row { display: grid; grid-template-columns: minmax(84px, 1fr) minmax(0, 240px) minmax(84px, 1fr); align-items: center; margin-top: 4px; }
      svg { display: block; width: 100%; }
      button { font: inherit; color: inherit; background: none; border: none; padding: 8px 0; cursor: pointer; white-space: nowrap; line-height: 18px; }
      button:focus-visible { outline: 2px solid var(--primary-color); border-radius: 8px; }
      .label { display: block; font-size: 13px; font-weight: 500; color: var(--primary-text-color); }
      .temperature { display: block; font-size: 18px; line-height: 26px; color: var(--primary-text-color); }
      .target, .door-state { display: block; font-size: 12px; color: var(--secondary-text-color); }
      .open .door-state { color: var(--red-color); font-weight: 500; }
      .slide .door { transition: transform 0.8s ease-in-out; }
      ${doorStyles}
      .cabinet { fill: var(--secondary-text-color); }
      .inside { fill: #dcebf5; }
      .shelf { stroke: #8fa9ba; stroke-width: 2; }
      .panel { fill: var(--primary-color); }
      .freezer-open .door.freezer .panel, .fridge-open .door.fridge .panel { fill: color-mix(in srgb, var(--primary-color) 65%, #000); }
      .handle { fill: rgba(0, 0, 0, 0.35); }
      .offline .panel { fill: var(--disabled-text-color, #888); }
      .floor { stroke: var(--divider-color); stroke-width: 2; }
    </style><ha-card>
      <div class="name">${escape(this.config.name || "Fridge")}</div>
      <div class="row">
        ${this.sideText("freezer")}
        <svg viewBox="30 0 180 178" aria-hidden="true">
          <line x1="34" x2="206" y1="171" y2="171" class="floor" />
          <rect x="70" y="${TOP - 2}" width="100" height="${HEIGHT + 4}" rx="3" class="cabinet" />
          <rect x="76" y="166" width="8" height="4" class="cabinet" /><rect x="156" y="166" width="8" height="4" class="cabinet" />
          ${sides.map(([, side]) => interior(side)).join("")}
          ${sides.map(([name, side]) => door(name, side)).join("")}
        </svg>
        ${this.sideText("fridge")}
      </div>
    </ha-card>`;
    this.shadowRoot.querySelectorAll("button").forEach((button) =>
      button.addEventListener("click", () =>
        this.dispatchEvent(
          new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: this.config[button.dataset.side].target } })
        )
      )
    );
  }

  sideText(name) {
    return `<button data-side="${name}"><span class="label">${SIDES[name].label}</span><span class="temperature"></span>
      <span class="target"></span><span class="door-state"></span></button>`;
  }

  update() {
    const card = this.shadowRoot.querySelector("ha-card");
    const states = Object.keys(SIDES).map((name) => {
      const entities = this.config[name];
      const doorState = this._hass.states[entities.door]?.state;
      const open = doorState === "on";
      const text = this.shadowRoot.querySelector(`button[data-side="${name}"]`);
      text.classList.toggle("open", open);
      text.querySelector(".temperature").textContent = number(this._hass.states[entities.temperature]);
      text.querySelector(".target").textContent = `Target ${number(this._hass.states[entities.target])}`;
      text.querySelector(".door-state").textContent = open ? "Door open" : doorState === "off" ? "Door closed" : "Door unknown";
      return { name, open, known: open || doorState === "off" };
    });
    const doors = states.map(({ open }) => open).join();
    // The card opens with the doors as they are, only a later change swings them
    if (this.drawn !== null && this.drawn !== doors) card.classList.add("slide");
    this.drawn = doors;
    for (const { name, open } of states) card.classList.toggle(`${name}-open`, open);
    card.classList.toggle("offline", states.every(({ known }) => !known));
  }
}

// HA swaps window.customElements at startup, an element defined before that is lost
const defineWhenReady = (name, element) =>
  Promise.race([window.customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(() => {
    if (!window.customElements.get(name)) window.customElements.define(name, element);
  });

defineWhenReady("frog-fridge-card", FrogFridgeCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "frog-fridge-card", name: "Fridge", description: "Fridge and freezer doors and temperatures" });
