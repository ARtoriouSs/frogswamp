// The bedroom curtains as a picture: a window with two curtains that meet in the middle. Drag a curtain (or the slider)
// to open them that far, or use Open, Stop and Close.
// Loaded by frontend.extra_module_url in configuration.yaml.
//   type: custom:frog-curtains-card
//   cover: cover.bedroom_curtains_local
//   timer: timer.curtains_moving          (runs while HA thinks the motor moves, packages/curtains_local.yaml)
//   target: input_number.curtains_target  (where that run goes)
//   name: Curtains                        (optional)
// The motor reports its position only when it stops, so on the way the picture is an estimate from the timer
const WIDTH = 240;
const HEIGHT = 130;
const LEFT = 12;
const RIGHT = WIDTH - LEFT;
const MIDDLE = WIDTH / 2;
const HALF = MIDDLE - LEFT;
// An open curtain still takes this part of its half, gathered at the side
const GATHERED = 0.16;
const FOLDS = 7;
// The timer runs this much longer than the move should take (script.curtains_run_started)
const TIMER_MARGIN_MS = 2000;
// How long a new position is shown before HA confirms the run
const PENDING_MS = 3000;
// A shorter drag is a tap or a scroll
const DRAG_START_PX = 6;

const clamp = (value, min, max) => Math.max(min, Math.min(max, value));

const curtainWidth = (open) => HALF * (1 - (1 - GATHERED) * (open / 100));

const secondsOf = (duration) => String(duration).split(":").reduce((total, part) => total * 60 + Number(part), 0);

class FrogCurtainsCard extends HTMLElement {
  setConfig(config) {
    for (const key of ["cover", "timer", "target"]) if (!config[key]) throw new Error(`${key} is required`);
    this.config = config;
    this.pending = null;
    this.drag = null;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.build();
    if (this._hass) this.update();
  }

  set hass(hass) {
    this._hass = hass;
    this.update();
  }

  disconnectedCallback() {
    cancelAnimationFrame(this.frame);
    this.frame = null;
  }

  connectedCallback() {
    if (this._hass && this.config) this.update();
  }

  getCardSize() {
    return 4;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  build() {
    const folds = Array.from({ length: FOLDS }, (_, index) => {
      const x = ((index + 0.5) / FOLDS) * HALF;
      return `<line x1="${x}" x2="${x}" y1="14" y2="${HEIGHT - 6}" />`;
    }).join("");
    const curtain = `<rect x="0" y="12" width="${HALF}" height="${HEIGHT - 16}" rx="2" class="cloth" /><g class="folds">${folds}</g>`;
    this.shadowRoot.innerHTML = `<style>
      ha-card { padding: 12px; }
      .head { display: flex; justify-content: space-between; gap: 8px; font-size: 14px; }
      .name { font-weight: 500; color: var(--primary-text-color); }
      .state { color: var(--secondary-text-color); }
      svg { display: block; width: 100%; max-width: 360px; margin: 8px auto; cursor: ew-resize; touch-action: pan-y; user-select: none; -webkit-user-select: none; }
      .glass { fill: rgba(120, 180, 255, 0.18); stroke: var(--divider-color); stroke-width: 2; }
      .pane { stroke: var(--divider-color); stroke-width: 2; }
      .rod { fill: var(--secondary-text-color); }
      .cloth { fill: var(--primary-color); }
      .folds line { stroke: rgba(0, 0, 0, 0.22); stroke-width: 3; }
      .offline svg { cursor: default; }
      .offline .cloth { fill: var(--disabled-text-color, #888); }
      input { display: block; width: 100%; margin: 4px 0 10px; accent-color: var(--primary-color); }
      .buttons { display: flex; gap: 6px; justify-content: center; }
      button {
        font: inherit; font-size: 13px; padding: 6px 16px; border-radius: 16px; cursor: pointer;
        border: 1px solid var(--divider-color); background: var(--secondary-background-color, transparent);
        color: var(--primary-text-color);
      }
      button:disabled { opacity: 0.4; cursor: default; }
      .moving button[data-action="stop"] { background: var(--primary-color); color: var(--text-primary-color, #fff); }
    </style><ha-card>
      <div class="head"><span class="name"></span><span class="state"></span></div>
      <svg viewBox="0 0 ${WIDTH} ${HEIGHT}" aria-hidden="true">
        <rect x="${LEFT + 8}" y="16" width="${WIDTH - 2 * LEFT - 16}" height="${HEIGHT - 28}" rx="2" class="glass" />
        <line x1="${MIDDLE}" x2="${MIDDLE}" y1="16" y2="${HEIGHT - 12}" class="pane" />
        <g class="curtain left">${curtain}</g>
        <g class="curtain right">${curtain}</g>
        <rect x="4" y="7" width="${WIDTH - 8}" height="5" rx="2.5" class="rod" />
      </svg>
      <input type="range" min="0" max="100" step="1" aria-label="How far the curtains are open, percent" />
      <div class="buttons">
        <button data-action="open">Open</button><button data-action="stop">Stop</button><button data-action="close">Close</button>
      </div>
    </ha-card>`;
    const root = this.shadowRoot;
    this.card = root.querySelector("ha-card");
    this.svg = root.querySelector("svg");
    this.slider = root.querySelector("input");
    root.querySelector(".name").textContent = this.config.name || "Curtains";

    this.slider.addEventListener("input", () => {
      this.drag = { open: Number(this.slider.value), started: true };
      this.draw();
    });
    this.slider.addEventListener("change", () => {
      this.drag = null;
      this.moveTo(Number(this.slider.value));
    });
    root.querySelectorAll("button").forEach((button) => button.addEventListener("click", () => this.press(button.dataset.action)));

    this.svg.addEventListener("pointerdown", (event) => {
      if (this.offline) return;
      this.svg.setPointerCapture(event.pointerId);
      this.drag = { x: event.clientX, from: this.shown(), open: this.shown(), started: false };
    });
    this.svg.addEventListener("pointermove", (event) => {
      if (this.drag?.x === undefined) return;
      const moved = event.clientX - this.drag.x;
      if (!this.drag.started && Math.abs(moved) < DRAG_START_PX) return;
      this.drag.started = true;
      const box = this.svg.getBoundingClientRect();
      // Away from the middle opens, on either side
      const outward = this.drag.x < box.left + box.width / 2 ? -moved : moved;
      const travel = (HALF * (1 - GATHERED) * box.width) / WIDTH;
      this.drag.open = Math.round(clamp(this.drag.from + (outward / travel) * 100, 0, 100));
      this.draw();
    });
    this.svg.addEventListener("pointerup", () => {
      const drag = this.drag;
      this.drag = null;
      if (drag?.started) this.moveTo(drag.open);
    });
    this.svg.addEventListener("pointercancel", () => {
      this.drag = null;
      this.draw();
    });
  }

  get offline() {
    return typeof this._hass?.states[this.config.cover]?.attributes.current_position !== "number";
  }

  get moving() {
    return this._hass.states[this.config.timer]?.state === "active";
  }

  // The open and close scripts also play the cube's and the tree's signs
  press(action) {
    if (action === "stop") {
      this.pending = null;
      this._hass.callService("cover", "stop_cover", { entity_id: this.config.cover });
      return;
    }
    this.moveTo(action === "open" ? 100 : 0);
  }

  moveTo(open) {
    this.pending = { open, until: Date.now() + PENDING_MS };
    clearTimeout(this.pendingTimer);
    this.pendingTimer = setTimeout(() => this.update(), PENDING_MS + 50);
    if (open === 100 || open === 0) this._hass.callService("script", open ? "curtains_open" : "curtains_close", {});
    else this._hass.callService("cover", "set_cover_position", { entity_id: this.config.cover, position: open });
    this.draw();
  }

  shown() {
    if (this.drag?.started) return this.drag.open;
    const position = this._hass.states[this.config.cover]?.attributes.current_position ?? 50;
    if (this.moving) {
      const { finishes_at: finishesAt, duration } = this._hass.states[this.config.timer].attributes;
      const length = secondsOf(duration) * 1000;
      const elapsed = Date.now() - (new Date(finishesAt).getTime() - length);
      const target = Number(this._hass.states[this.config.target]?.state);
      return position + (target - position) * clamp(elapsed / (length - TIMER_MARGIN_MS), 0, 1);
    }
    return this.pending && Date.now() < this.pending.until ? this.pending.open : position;
  }

  update() {
    if (this.moving) this.pending = null;
    this.draw();
    if (this.moving && !this.frame && this.isConnected) {
      const step = () => {
        this.draw();
        this.frame = this.moving && this.isConnected ? requestAnimationFrame(step) : null;
      };
      this.frame = requestAnimationFrame(step);
    }
  }

  draw() {
    const { offline } = this;
    const open = offline ? 0 : this.shown();
    const scale = curtainWidth(open) / HALF;
    this.shadowRoot.querySelector(".left").setAttribute("transform", `translate(${LEFT} 0) scale(${scale} 1)`);
    this.shadowRoot.querySelector(".right").setAttribute("transform", `translate(${RIGHT} 0) scale(${-scale} 1)`);
    this.card.classList.toggle("offline", offline);
    this.card.classList.toggle("moving", !offline && this.moving);
    this.slider.disabled = offline;
    this.shadowRoot.querySelectorAll("button").forEach((button) => (button.disabled = offline));
    if (!this.drag?.started || this.drag.x !== undefined) this.slider.value = Math.round(open);
    this.shadowRoot.querySelector(".state").textContent = this.stateText(open);
  }

  stateText(open) {
    if (this.offline) return "Offline";
    const rounded = Math.round(open);
    if (this.drag?.started) return `Move to ${rounded} %`;
    if (this.moving) {
      const target = Math.round(Number(this._hass.states[this.config.target]?.state));
      const from = this._hass.states[this.config.cover].attributes.current_position;
      return `${target >= from ? "Opening" : "Closing"} to ${target} %`;
    }
    return rounded === 0 ? "Closed" : `${rounded} % open`;
  }
}

// HA swaps window.customElements at startup, an element defined before that is lost
const defineWhenReady = (name, element) =>
  Promise.race([window.customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(() => {
    if (!window.customElements.get(name)) window.customElements.define(name, element);
  });

defineWhenReady("frog-curtains-card", FrogCurtainsCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "frog-curtains-card", name: "Curtains", description: "Curtain position, drag to move" });
