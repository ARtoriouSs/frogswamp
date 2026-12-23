// The office desk as a picture: down, up or in the service position, with its buttons and the lease for the next Up.
// Loaded by frontend.extra_module_url in configuration.yaml.
//   type: custom:frog-desk-card
//   name: Desk    (optional)
// The desk can't report its height. The picture follows HA's own commands (buttons, standing breaks, meetings, leases:
// packages/standing.yaml); moves with the pad on the desk aren't seen
const STANDING = "binary_sensor.desk_standing";
const TIMER = "timer.desk_lease";
const MINUTES = "input_number.desk_up_minutes";
const ONLINE = "switch.desk_child_lock";
const SCENES = {
  up: "scene.office_desk_up",
  down: "scene.office_desk_down",
  service: "scene.desk_service_position",
};
const LABELS = { up: "Up", down: "Down", service: "Service position" };
// How far the top is raised in the picture. The real height of the service position isn't known, it is drawn in between
const RAISED = { down: 0, service: 16, up: 32 };

const clock = (date) => date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });

// A scene's state is the time it was last run
const lastRun = (state) => new Date(state?.state ?? "").getTime() || 0;

class FrogDeskCard extends HTMLElement {
  setConfig(config) {
    this.config = config;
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
    this.shadowRoot.innerHTML = `<style>
      ha-card { padding: 12px; }
      .head { display: flex; justify-content: space-between; gap: 8px; font-size: 14px; }
      .name { font-weight: 500; color: var(--primary-text-color); }
      .state { color: var(--secondary-text-color); text-align: right; }
      svg { display: block; width: 100%; max-width: 300px; margin: 8px auto; }
      .top, .leg-upper { transition: transform 4s ease-in-out; }
      .board { fill: var(--primary-color); }
      .leg-upper rect { fill: var(--secondary-text-color); }
      .leg-lower { fill: var(--primary-text-color); }
      .floor { stroke: var(--divider-color); stroke-width: 2; }
      .screen { fill: rgba(120, 180, 255, 0.25); stroke: var(--secondary-text-color); stroke-width: 2.5; }
      .stand { fill: var(--secondary-text-color); }
      .offline .board { fill: var(--disabled-text-color, #888); }
      .buttons, .lease { display: flex; gap: 6px; justify-content: center; align-items: center; flex-wrap: wrap; }
      .lease { margin-bottom: 10px; font-size: 13px; color: var(--primary-text-color); }
      .minutes { min-width: 92px; text-align: center; }
      button {
        font: inherit; font-size: 13px; padding: 6px 16px; border-radius: 16px; cursor: pointer;
        border: 1px solid var(--divider-color); background: var(--secondary-background-color, transparent);
        color: var(--primary-text-color);
      }
      button:disabled { opacity: 0.4; cursor: default; }
      button.current { border-color: var(--primary-color); color: var(--primary-color); }
      [hidden] { display: none; }
    </style><ha-card>
      <div class="head"><span class="name"></span><span class="state"></span></div>
      <svg viewBox="0 0 200 140" aria-hidden="true">
        <line x1="10" x2="190" y1="134" y2="134" class="floor" />
        <g class="leg-upper"><rect x="47" y="84" width="6" height="46" /><rect x="147" y="84" width="6" height="46" /></g>
        <g class="leg-lower">
          <rect x="44" y="94" width="12" height="36" rx="1" /><rect x="144" y="94" width="12" height="36" rx="1" />
          <rect x="34" y="129" width="32" height="5" rx="2" /><rect x="134" y="129" width="32" height="5" rx="2" />
        </g>
        <g class="top">
          <rect x="25" y="78" width="150" height="7" rx="2" class="board" />
          <rect x="97" y="66" width="6" height="10" class="stand" /><rect x="86" y="75" width="28" height="3" rx="1" class="stand" />
          <rect x="70" y="47" width="60" height="21" rx="2" class="screen" />
        </g>
      </svg>
      <div class="lease">
        <button data-action="less" aria-label="10 minutes less">−</button>
        <span class="minutes"></span>
        <button data-action="more" aria-label="10 minutes more">+</button>
        <button data-action="end" title="The desk stays up">End lease</button>
      </div>
      <div class="buttons">
        <button data-action="up">▲ Up</button><button data-action="down">▼ Down</button><button data-action="service">Service</button>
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
    const offline = !states[ONLINE] || states[ONLINE].state === "unavailable";
    const minutes = Math.round(Number(states[MINUTES]?.state) || 0);

    const shift = `translateY(${-RAISED[position]}px)`;
    root.querySelector(".top").style.transform = shift;
    root.querySelector(".leg-upper").style.transform = shift;
    root.querySelector("ha-card").classList.toggle("offline", offline);

    const parts = [LABELS[position]];
    if (leased) parts.push(`down at ${clock(new Date(timer.attributes.finishes_at))}`);
    if (offline) parts.push("offline");
    root.querySelector(".state").textContent = parts.join(" · ");
    root.querySelector(".minutes").textContent = minutes ? `Up for ${minutes} min` : "No lease";
    root.querySelector('[data-action="less"]').disabled = minutes <= 0;
    root.querySelector('[data-action="end"]').hidden = !leased;
    for (const name of Object.keys(LABELS)) {
      const button = root.querySelector(`[data-action="${name}"]`);
      button.classList.toggle("current", name === position);
      button.disabled = offline;
    }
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
