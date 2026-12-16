// The living room blinds as a picture: how far each is drawn and the angle of its slats.
// Loaded by frontend.extra_module_url in configuration.yaml.
//   type: custom:frog-blinds-card
//   blinds:
//     - name: Left (door)
//       cover: cover.blinds_left_door_local
//       slats: sensor.blind_slats_left_door
// The slat sensor counts half-steps (packages/blind_slats.yaml): 0 shut with the room-side edge up,
// 9 default open (about level, the room-side edge a little down), 18 shut with the room-side edge down
const SLAT_RANGE = 18;
const DEFAULT_OPEN = 9;
// Degrees per half-step, and how far below level the default open position is
const DEGREES_PER_STEP = 9.5;
const OPEN_TILT = 6;

const FRONT_W = 64;
const FRONT_H = 110;
const SIDE_W = 46;
const SLAT_ROWS = 7;

function slatDegrees(angle) {
  return Math.max(-85, Math.min(85, (angle - DEFAULT_OPEN) * DEGREES_PER_STEP + OPEN_TILT));
}

function slatLabel(angle) {
  if (angle === null) return "Slats unknown";
  if (angle === 0) return "Shut, room side up · 0";
  if (angle === SLAT_RANGE) return `Shut, room side down · ${SLAT_RANGE}`;
  if (angle === DEFAULT_OPEN) return `Open · ${DEFAULT_OPEN}`;
  return angle < DEFAULT_OPEN ? `Room side up · ${angle}` : `Room side down · ${angle}`;
}

class FrogBlindsCard extends HTMLElement {
  setConfig(config) {
    if (!Array.isArray(config.blinds) || !config.blinds.length) throw new Error("blinds: a list of {name, cover, slats}");
    this.config = config;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.key = null;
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
    if (key === this.key) return;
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
    return `<div class="blind" data-entity="${blind.cover}" tabindex="0" role="button" aria-label="${blind.name}">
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
      <div class="info">${slatLabel(angle)}</div>
    </div>`;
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
    </style><ha-card><div class="row">${this.config.blinds.map((blind) => this.blind(blind)).join("")}</div></ha-card>`;
    root.querySelectorAll(".blind").forEach((element) => {
      const open = () =>
        this.dispatchEvent(
          new CustomEvent("hass-more-info", { detail: { entityId: element.dataset.entity }, bubbles: true, composed: true }),
        );
      element.addEventListener("click", open);
      element.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") open();
      });
    });
  }
}

customElements.define("frog-blinds-card", FrogBlindsCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "frog-blinds-card", name: "Blinds", description: "Blind position and slat angle" });
