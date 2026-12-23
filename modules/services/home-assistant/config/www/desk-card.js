// The office desk as a picture: down, up or in the service position, with its buttons and the lease for the next Up.
// Loaded by frontend.extra_module_url in configuration.yaml.
//   type: custom:frog-desk-card
//   name: Desk    (optional)
// The desk can't report its height. The picture follows HA's own commands (buttons, standing breaks, meetings, leases:
// packages/standing.yaml); moves with the pad on the desk aren't seen
const STANDING = "binary_sensor.desk_standing";
const TIMER = "timer.desk_lease";
const MINUTES = "input_number.desk_up_minutes";
// Also tells whether the desk is online, it reports nothing else
const LOCK = "switch.desk_child_lock";
const SCENES = {
  up: "scene.office_desk_up",
  down: "scene.office_desk_down",
  service: "scene.desk_service_position",
};
const LABELS = { up: "Up", down: "Down", service: "Service position" };
// How far the top is raised in the picture. The service position is a bit higher than up
const RAISED = { down: 0, up: 30, service: 40 };

const clock = (date) => date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });

// A scene's state is the time it was last run
const lastRun = (state) => new Date(state?.state ?? "").getTime() || 0;

class FrogDeskCard extends HTMLElement {
  setConfig(config) {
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

  runButton(action, icon, label) {
    return `<button class="run" data-action="${action}"><span class="icon"><ha-icon icon="${icon}"></ha-icon></span><span class="label">${label}</span></button>`;
  }

  build() {
    this.shadowRoot.innerHTML = `<style>
      .card { padding: 12px; }
      .head { display: flex; justify-content: space-between; gap: 8px; font-size: 14px; }
      .name { font-weight: 500; color: var(--primary-text-color); }
      .state { color: var(--secondary-text-color); text-align: right; }
      .lock { display: flex; align-items: center; gap: 4px; margin-top: 4px; font-size: 12px; color: var(--secondary-text-color); --mdc-icon-size: 16px; }
      .lock.on ha-icon { color: var(--green-color); }
      svg { display: block; width: 100%; max-width: 300px; margin: 8px auto; }
      .slide .top, .slide .leg-upper { transition: transform 4s ease-in-out; }
      .board { fill: var(--primary-color); }
      .leg-upper rect { fill: var(--secondary-text-color); }
      .leg-lower { fill: var(--primary-text-color); }
      .floor { stroke: var(--divider-color); stroke-width: 2; }
      .screen { fill: rgba(120, 180, 255, 0.25); stroke: var(--secondary-text-color); stroke-width: 2.5; }
      .stand { fill: var(--secondary-text-color); }
      .offline .board { fill: var(--disabled-text-color, #888); }
      /* Tiles like the dashboard's Mushroom buttons */
      .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 8px; }
      .tile { display: flex; align-items: center; padding-right: 8px; }
      .tile.wide { grid-column: 1 / -1; }
      button { font: inherit; color: inherit; background: none; border: none; padding: 0; cursor: pointer; }
      button:disabled { opacity: 0.4; cursor: default; }
      button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; border-radius: 12px; }
      .run { flex: 1; min-width: 0; display: flex; align-items: center; gap: 10px; padding: 10px 0 10px 10px; text-align: left; }
      .icon { flex: none; width: 36px; height: 36px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
        --mdc-icon-size: 20px; color: var(--blue-color); background: color-mix(in srgb, var(--blue-color) 20%, transparent); }
      .label { min-width: 0; font-size: 14px; font-weight: 500; line-height: 20px; color: var(--primary-text-color); white-space: nowrap; }
      .label small { display: block; font-size: 12px; font-weight: 400; line-height: 16px; }
      .step { flex: none; width: 32px; height: 36px; color: var(--primary-text-color); --mdc-icon-size: 20px; }
      [hidden] { display: none; }
    </style><ha-card class="card">
      <div class="head"><span class="name"></span><span class="state"></span></div>
      <div class="lock"><ha-icon></ha-icon><span></span></div>
      <svg viewBox="0 0 200 140" aria-hidden="true">
        <line x1="10" x2="190" y1="134" y2="134" class="floor" />
        <g class="leg-upper"><rect x="47" y="84" width="6" height="50" /><rect x="147" y="84" width="6" height="50" /></g>
        <g class="leg-lower">
          <rect x="44" y="92" width="12" height="38" rx="1" /><rect x="144" y="92" width="12" height="38" rx="1" />
          <rect x="34" y="129" width="32" height="5" rx="2" /><rect x="134" y="129" width="32" height="5" rx="2" />
        </g>
        <g class="top">
          <rect x="25" y="78" width="150" height="7" rx="2" class="board" />
          <rect x="97" y="66" width="6" height="10" class="stand" /><rect x="86" y="75" width="28" height="3" rx="1" class="stand" />
          <rect x="70" y="47" width="60" height="21" rx="2" class="screen" />
        </g>
      </svg>
      <div class="tiles">
        <ha-card class="tile">
          ${this.runButton("up", "mdi:arrow-up-bold", 'Desk up<small class="minutes"></small>')}
          <button class="step" data-action="less" aria-label="Lease 10 minutes shorter"><ha-icon icon="mdi:minus"></ha-icon></button>
          <button class="step" data-action="more" aria-label="Lease 10 minutes longer"><ha-icon icon="mdi:plus"></ha-icon></button>
        </ha-card>
        <ha-card class="tile">${this.runButton("down", "mdi:arrow-down-bold", "Desk down")}</ha-card>
        <ha-card class="tile service">${this.runButton("service", "mdi:wrench", "Service position")}</ha-card>
        <ha-card class="tile end" hidden>${this.runButton("end", "mdi:timer-off-outline", "End lease<small>Stays up</small>")}</ha-card>
      </div>
    </ha-card>`;
    this.shadowRoot.querySelector(".name").textContent = this.config.name || "Desk";
    this.shadowRoot
      .querySelectorAll("button")
      .forEach((button) => button.addEventListener("click", () => this.press(button.dataset.action)));
  }

  press(action) {
    const run = (script) => this._hass.callService("script", "turn_on", { entity_id: `script.${script}` });
    const actions = {
      less: () => this._hass.callService("input_number", "decrement", { entity_id: MINUTES }),
      more: () => this._hass.callService("input_number", "increment", { entity_id: MINUTES }),
      end: () => run("desk_lease_cancel"),
      up: () => run("desk_up_for"),
      down: () => run("desk_down"),
      service: () => run("desk_service"),
    };
    actions[action]();
  }

  position() {
    const { states } = this._hass;
    if (states[STANDING]?.state === "on") return "up";
    return lastRun(states[SCENES.service]) > Math.max(lastRun(states[SCENES.down]), lastRun(states[SCENES.up])) ? "service" : "down";
  }

  update() {
    const { states } = this._hass;
    const root = this.shadowRoot;
    const position = this.position();
    const timer = states[TIMER];
    const leased = timer?.state === "active";
    const offline = !states[LOCK] || states[LOCK].state === "unavailable";
    const minutes = Math.round(Number(states[MINUTES]?.state) || 0);

    // The card opens at its position, only a later move slides
    if (this.drawn && this.drawn !== position) root.querySelector(".card").classList.add("slide");
    this.drawn = position;
    const shift = `translateY(${-RAISED[position]}px)`;
    root.querySelector(".top").style.transform = shift;
    root.querySelector(".leg-upper").style.transform = shift;
    root.querySelector(".card").classList.toggle("offline", offline);

    const locked = states[LOCK]?.state === "on";
    const lock = root.querySelector(".lock");
    lock.hidden = offline;
    lock.classList.toggle("on", locked);
    lock.querySelector("ha-icon").setAttribute("icon", locked ? "mdi:lock" : "mdi:lock-open-variant");
    lock.querySelector("span").textContent = locked ? "Child lock on" : "Child lock off";

    const parts = [LABELS[position]];
    if (leased) parts.push(`down at ${clock(new Date(timer.attributes.finishes_at))}`);
    if (offline) parts.push("offline");
    root.querySelector(".state").textContent = parts.join(" · ");
    root.querySelector(".minutes").textContent = minutes ? `For ${minutes} min` : "No lease";
    root.querySelector('[data-action="less"]').disabled = minutes <= 0;
    root.querySelector(".end").hidden = !leased;
    root.querySelector(".service").classList.toggle("wide", !leased);
    for (const name of Object.keys(LABELS)) root.querySelector(`[data-action="${name}"]`).disabled = offline;
  }
}

// HA swaps window.customElements at startup, an element defined before that is lost
const defineWhenReady = (name, element) =>
  Promise.race([window.customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(() => {
    if (!window.customElements.get(name)) window.customElements.define(name, element);
  });

defineWhenReady("frog-desk-card", FrogDeskCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "frog-desk-card", name: "Desk", description: "Desk position, buttons and lease" });
