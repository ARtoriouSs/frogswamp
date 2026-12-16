// The living room blinds as a picture: how far each is drawn and the angle of its slats.
// Loaded by frontend.extra_module_url in configuration.yaml.
//   type: custom:frog-blinds-card
//   blinds:
//     - name: Left (door)
//       cover: cover.blinds_left_door_local
//       slats: sensor.blind_slats_left_door
// The slat sensor counts half-steps (packages/blind_slats.yaml): 0 shut with the room-side edge up,
// 9 default open (about level, the room-side edge a little down), 18 shut with the room-side edge down.
// A tap on a blind opens its panel: an angle slider that runs our slat move (script.blind_run_<blind>,
// move slats_target), one slat press up or down, Close, Open, and More for HA's own dialog
const DEFAULT_OPEN = 9;
// Degrees per half-step, and how far below level the default open position is
const DEGREES_PER_STEP = 9.5;
const OPEN_TILT = 6;

const FRONT_W = 64;
const FRONT_H = 110;
const SIDE_W = 46;
const SLAT_ROWS = 7;
const SLAT_RANGE = 18;

function slatDegrees(angle) {
  return Math.max(-85, Math.min(85, (angle - DEFAULT_OPEN) * DEGREES_PER_STEP + OPEN_TILT));
}

// The tilt in degrees, room-side edge down positive
function slatLabel(angle, degrees) {
  if (angle === null) return "Slats unknown";
  const rounded = Math.round(degrees);
  return `${rounded > 0 ? "+" : ""}${rounded}°`;
}

// sensor.blind_slats_left_door → left_door
function blindKey(blind) {
  return blind.slats.replace("sensor.blind_slats_", "");
}

class FrogBlindsCard extends HTMLElement {
  setConfig(config) {
    if (!Array.isArray(config.blinds) || !config.blinds.length) throw new Error("blinds: a list of {name, cover, slats}");
    this.config = config;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.key = null;
    this.selected = null;
    if (this._hass) this.render();
  }

  set hass(hass) {
    this._hass = hass;
    const key = this.config.blinds
      .map((blind) => {
        const cover = hass.states[blind.cover];
        const slats = hass.states[blind.slats];
        return `${cover?.state}|${cover?.attributes.current_position}|${slats?.state}`;
      })
      .join(";");
    // Keep the slider where it is while it is being dragged
    if (key === this.key || this.dragging) return;
    this.key = key;
    this.render();
  }

  getCardSize() {
    return 4;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  blind(blind) {
    const cover = this._hass.states[blind.cover];
    const slatsEntity = this._hass.states[blind.slats];
    const slatsState = slatsEntity?.state;
    // Whole half-steps, or fractions of one with a step setting other than 4
    const angle = /^\d+(\.\d+)?$/.test(slatsState ?? "") ? Number(slatsState) : null;
    const position = cover?.attributes.current_position;
    const offline = !cover || cover.state === "unavailable";
    // 0 = drawn across the window, 100 = gathered at the top
    const drawn = typeof position === "number" ? 1 - position / 100 : null;
    const fabricH = drawn === null ? FRONT_H : Math.max(4, drawn * FRONT_H);
    // The sensor's own degrees (calibrated in blind_slats.jinja), else the estimate here
    const measured = Number(slatsEntity?.attributes.degrees);
    const tilt =
      angle === null ? 0 : Number.isFinite(measured) && slatsEntity?.attributes.degrees !== null ? Math.max(-85, Math.min(85, measured)) : slatDegrees(angle);
    // How much of the window shows between slats seen from the front
    const gap = angle === null ? 0.5 : Math.abs(Math.cos((tilt * Math.PI) / 180));
    const rows = Math.max(1, Math.round((fabricH / FRONT_H) * SLAT_ROWS * 2));
    const rowH = fabricH / rows;
    const slatColor = angle === null || offline ? "var(--disabled-text-color, #888)" : "var(--primary-color)";

    let front = "";
    for (let row = 0; row < rows; row++) {
      const solid = Math.max(1.5, rowH * (1 - gap * 0.85));
      front += `<rect x="4" y="${4 + row * rowH}" width="${FRONT_W - 8}" height="${solid}" rx="0.8" fill="${slatColor}" />`;
    }

    // Side view: the window glass on the left, the room on the right
    const L = 10;
    let side = "";
    if (drawn === null || drawn > 0.04) {
      const count = Math.max(1, Math.round(((drawn ?? 1) * FRONT_H) / 18));
      for (let i = 0; i < count; i++) {
        const cy = 12 + i * 18;
        const rad = (tilt * Math.PI) / 180;
        const dx = L * Math.cos(rad);
        const dy = L * Math.sin(rad);
        const cx = SIDE_W / 2 + 4;
        side += `<line x1="${cx - dx}" y1="${cy - dy}" x2="${cx + dx}" y2="${cy + dy}" stroke="${slatColor}"
          stroke-width="3" stroke-linecap="round" ${angle === null ? 'stroke-dasharray="3 3"' : ""} />`;
      }
    }

    const positionText = offline ? "Offline" : typeof position === "number" ? `${position} % open` : "Position unknown";
    const selected = this.selected === blindKey(blind) ? " selected" : "";
    return `<div class="blind${selected}" data-key="${blindKey(blind)}" tabindex="0" role="button" aria-label="${blind.name}">
      <div class="name">${blind.name}</div>
      <div class="views">
        <svg viewBox="0 0 ${FRONT_W} ${FRONT_H + 8}" class="front" aria-hidden="true">
          <rect x="1" y="1" width="${FRONT_W - 2}" height="${FRONT_H + 6}" rx="3" class="frame" />
          <rect x="4" y="4" width="${FRONT_W - 8}" height="${FRONT_H}" class="glass" />
          ${front}
          <rect x="2" y="1" width="${FRONT_W - 4}" height="4" rx="1" class="rail" />
        </svg>
        <svg viewBox="0 0 ${SIDE_W + 8} ${FRONT_H + 8}" class="side" aria-hidden="true">
          <line x1="3" y1="2" x2="3" y2="${FRONT_H + 6}" class="glass-edge" />
          <text x="${SIDE_W + 6}" y="${FRONT_H + 6}" class="room">room</text>
          ${side}
        </svg>
      </div>
      <div class="info">${positionText}</div>
      <div class="info">${slatLabel(angle, tilt)}</div>
    </div>`;
  }

  panel() {
    const blind = this.config.blinds.find((item) => blindKey(item) === this.selected);
    if (!blind) return "";
    const slats = this._hass.states[blind.slats];
    const angle = /^\d+(\.\d+)?$/.test(slats?.state ?? "") ? Math.round(Number(slats.state)) : DEFAULT_OPEN;
    const table = slats?.attributes.degree_table;
    const degreesOf = (value) => (Array.isArray(table) ? table[value] : slatDegrees(value));
    return `<div class="panel">
      <div class="panel-title">${blind.name} · slats</div>
      <div class="slider-row">
        <span class="end">${slatLabel(0, degreesOf(0))}</span>
        <input type="range" min="0" max="${SLAT_RANGE}" step="1" value="${angle}" aria-label="Slat angle" />
        <span class="end">${slatLabel(SLAT_RANGE, degreesOf(SLAT_RANGE))}</span>
      </div>
      <div class="target">${slatLabel(angle, degreesOf(angle))}</div>
      <div class="buttons">
        <button data-action="press" data-dir="close" title="One slat press, room side up">▼</button>
        <button data-action="press" data-dir="open" title="One slat press, room side down">▲</button>
        <button data-action="move" data-move="full_close">Close</button>
        <button data-action="move" data-move="full_close_open">Open</button>
        <button data-action="more">More</button>
      </div>
    </div>`;
  }

  act(blind, button) {
    const key = blindKey(blind);
    const { action } = button.dataset;
    if (action === "press") {
      this._hass.callService("cover", `${button.dataset.dir}_cover`, { entity_id: blind.cover });
    } else if (action === "move") {
      this._hass.callService("script", "turn_on", {
        entity_id: `script.blind_run_${key}`,
        variables: { move: button.dataset.move },
      });
    } else if (action === "more") {
      this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: blind.cover }, bubbles: true, composed: true }));
    }
  }

  render() {
    const root = this.shadowRoot;
    root.innerHTML = `<style>
      ha-card { padding: 12px; }
      .row { display: flex; justify-content: space-around; gap: 8px; flex-wrap: wrap; }
      .blind { display: flex; flex-direction: column; align-items: center; gap: 4px; cursor: pointer; min-width: 96px; }
      .blind:focus-visible { outline: 2px solid var(--primary-color); border-radius: 8px; }
      .name { font-size: 14px; font-weight: 500; color: var(--primary-text-color); }
      .views { display: flex; gap: 6px; align-items: flex-start; }
      svg.front { width: 64px; height: 118px; }
      svg.side { width: 54px; height: 118px; }
      .frame { fill: none; stroke: var(--divider-color); stroke-width: 2; }
      .glass { fill: rgba(120, 180, 255, 0.18); }
      .rail { fill: var(--secondary-text-color); }
      .glass-edge { stroke: rgba(120, 180, 255, 0.7); stroke-width: 3; }
      .room { font-size: 8px; fill: var(--secondary-text-color); text-anchor: end; }
      .info { font-size: 12px; color: var(--secondary-text-color); text-align: center; }
      .blind.selected .name { color: var(--primary-color); }
      .panel { margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--divider-color); }
      .panel-title { font-size: 14px; font-weight: 500; color: var(--primary-text-color); margin-bottom: 6px; }
      .slider-row { display: flex; align-items: center; gap: 8px; }
      .slider-row input { flex: 1; accent-color: var(--primary-color); }
      .end { font-size: 11px; color: var(--secondary-text-color); min-width: 34px; text-align: center; }
      .target { text-align: center; font-size: 13px; color: var(--primary-text-color); margin: 2px 0 8px; }
      .buttons { display: flex; gap: 6px; flex-wrap: wrap; justify-content: center; }
      .buttons button {
        font: inherit; font-size: 13px; padding: 6px 12px; border-radius: 16px; cursor: pointer;
        border: 1px solid var(--divider-color); background: var(--secondary-background-color, transparent);
        color: var(--primary-text-color);
      }
    </style><ha-card><div class="row">${this.config.blinds.map((blind) => this.blind(blind)).join("")}</div>${this.panel()}</ha-card>`;
    root.querySelectorAll(".blind").forEach((element) => {
      const toggle = () => {
        this.selected = this.selected === element.dataset.key ? null : element.dataset.key;
        this.render();
      };
      element.addEventListener("click", toggle);
      element.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") toggle();
      });
    });
    const blind = this.config.blinds.find((item) => blindKey(item) === this.selected);
    if (!blind) return;
    const slider = root.querySelector(".panel input");
    const target = root.querySelector(".panel .target");
    const table = this._hass.states[blind.slats]?.attributes.degree_table;
    const degreesOf = (value) => (Array.isArray(table) ? table[value] : slatDegrees(value));
    slider.addEventListener("pointerdown", () => (this.dragging = true));
    for (const name of ["pointerup", "pointercancel", "blur"]) slider.addEventListener(name, () => (this.dragging = false));
    slider.addEventListener("input", () => (target.textContent = slatLabel(Number(slider.value), degreesOf(Number(slider.value)))));
    // On release: our slat move, which knows the angle, the slack and when one shut command is quicker
    slider.addEventListener("change", () => {
      this.dragging = false;
      this._hass.callService("script", "turn_on", {
        entity_id: `script.blind_run_${blindKey(blind)}`,
        variables: { move: "slats_target", target: Number(slider.value) },
      });
    });
    root.querySelectorAll(".panel button").forEach((button) => button.addEventListener("click", () => this.act(blind, button)));
  }
}

customElements.define("frog-blinds-card", FrogBlindsCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "frog-blinds-card", name: "Blinds", description: "Blind position and slat angle" });
