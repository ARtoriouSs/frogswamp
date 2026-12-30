// The Satellite1's light ring live, and a brush that opens the drawing editor. Loaded by frontend.extra_module_url in
// configuration.yaml. Our firmware (firmware/satellite1) sends the LEDs only while a card is on the screen.
//   type: custom:frog-ring-card
//   device: satellite1_c0d2d8     the first part of its ESPHome actions
//   state: sensor.x_ring          what the ring shows: off, drawing, listening, a signal ...
//   pixels: sensor.x_ring_pixels  the LEDs now, RGB in hex
//   drawing: sensor.x_ring_drawing   the drawing on it, or none
// A drawing stays until any other light: the assistant, a timer, the buttons, a signal, In bed
import { BUTTONS, DrawingEditor, defineWhenReady, fromHex, toHex } from "./drawing-editor.js?v=2";
import { LEDS, paint, ringSvg, spot } from "./ring.js?v=1";

const SEND_EVERY = 150;
// The firmware stops sending this long after the last request
const WATCH = 30;
const WATCH_EVERY = 20000;
// ESPHome's gamma, taken off again for a screen
const GAMMA = 2.8;
const HIDDEN = { muted: "the microphones or the speaker are muted", timer: "a timer runs", "timer ringing": "a timer rings", countdown: "a countdown runs" };

const screenColor = (raw) => Math.round(255 * (raw / 255) ** (1 / GAMMA));

// The colours on the ring from the sensor's hex, null when it has none
function liveColors(text) {
  if (!/^[0-9a-f]+$/.test(text ?? "") || text.length !== LEDS * 6) return null;
  const bytes = fromHex(text);
  return Array.from({ length: LEDS }, (_, index) => [...bytes.subarray(index * 3, index * 3 + 3)].map(screenColor));
}

const labelOf = (state) =>
  !state || ["unavailable", "unknown"].includes(state) ? "Unavailable" : (state[0].toUpperCase() + state.slice(1)).replace(/_/g, " ");

const place = (width, height) => ({ radius: Math.min(width, height) * 0.4, left: width / 2, top: height / 2 });

function drawRing(context, width, height, pixels) {
  const { radius, left, top } = place(width, height);
  context.clearRect(0, 0, width, height);
  for (let index = 0; index < LEDS; index++) {
    const { x, y } = spot(index);
    const color = pixels ? [...pixels.subarray(index * 3, index * 3 + 3)] : [0, 0, 0];
    context.fillStyle = color.some(Boolean) ? `rgb(${color.join(",")})` : "rgba(127, 127, 127, 0.25)";
    context.beginPath();
    context.arc(left + x * radius, top + y * radius, radius * 0.115, 0, 2 * Math.PI);
    context.fill();
  }
}

// The LEDs under a finger on its way from one point to the next. A bit wider than the dots, not the middle of the ring
function crossed(from, to, width, height) {
  const { radius, left, top } = place(width, height);
  const steps = Math.max(1, Math.ceil(Math.hypot(to.x - from.x, to.y - from.y) / (radius / 12)));
  const found = new Set();
  for (let step = 0; step <= steps; step++) {
    const x = from.x + ((to.x - from.x) * step) / steps - left;
    const y = from.y + ((to.y - from.y) * step) / steps - top;
    const away = Math.hypot(x, y) / radius;
    if (away > 0.75 && away < 1.25) found.add((Math.round((Math.atan2(x, -y) / (2 * Math.PI)) * LEDS) + LEDS) % LEDS);
  }
  return [...found];
}

class FrogRingCard extends HTMLElement {
  setConfig(config) {
    for (const key of ["device", "state", "pixels", "drawing"]) if (!config[key]) throw new Error(`${key} is missing`);
    this.config = config;
    if (!this.shadowRoot) this.build();
    if (this._hass) this.update();
  }

  set hass(hass) {
    const before = this._hass;
    this._hass = hass;
    if (!before || [this.config.state, this.config.pixels].some((id) => before.states[id] !== hass.states[id])) this.update();
    if (!before) this.follow();
  }

  getCardSize() {
    return 4;
  }

  getGridOptions() {
    return { columns: 12, rows: "auto" };
  }

  build() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>
      ha-card { position: relative; background: #0c1210; padding: 10px 0 26px; }
      svg { display: block; width: 100%; height: 190px; }
      .state { position: absolute; left: 0; right: 0; bottom: 6px; text-align: center; font-size: 12px; color: #aeb8b2; }
      ${BUTTONS}
      .brush { position: absolute; top: 6px; right: 6px; }
    </style><ha-card>${ringSvg()}<div class="state"></div>
      <button class="brush" aria-label="Draw on the ring" title="Draw on the ring"><ha-icon icon="mdi:brush"></ha-icon></button></ha-card>`;
    this.svg = this.shadowRoot.querySelector("svg");
    this.label = this.shadowRoot.querySelector(".state");
    this.brushButton = this.shadowRoot.querySelector(".brush");
    this.brushButton.addEventListener("click", () => this.editor.open());
    const send = (action, data = {}) => this._hass.callService("esphome", `${this.config.device}_${action}`, data);
    this.watch = () => send("watch_ring", { seconds: WATCH }).catch((error) => console.debug("ring card:", error));
    this.editor = new DrawingEditor(this.shadowRoot, {
      title: "Draw on the ring",
      thing: "Satellite1",
      every: SEND_EVERY,
      stays: "Stays until another light runs, or In bed",
      draw: drawRing,
      hit: crossed,
      load: async () => {
        const text = this._hass.states[this.config.drawing]?.state;
        return { pixels: text?.length === LEDS * 6 ? fromHex(text) : null, count: LEDS };
      },
      save: (pixels) => send("draw_ring", { pixels: toHex(pixels) }),
      clear: () => send("clear_ring_drawing"),
    });
    this.sight = new IntersectionObserver(([entry]) => {
      this.seen = entry.isIntersecting;
      this.follow();
    });
    this.onVisibility = () => this.follow();
  }

  connectedCallback() {
    if (!this.svg) return;
    this.sight.observe(this);
    document.addEventListener("visibilitychange", this.onVisibility);
  }

  disconnectedCallback() {
    if (!this.svg) return;
    this.sight.disconnect();
    document.removeEventListener("visibilitychange", this.onVisibility);
    this.editor.close();
    this.seen = false;
    this.follow();
  }

  // Asks for the LEDs while the card is on the screen
  follow() {
    const wanted = Boolean(this.seen && this._hass && !document.hidden);
    if (wanted && !this.asking) {
      this.watch();
      this.asking = setInterval(this.watch, WATCH_EVERY);
    } else if (!wanted && this.asking) {
      clearInterval(this.asking);
      this.asking = null;
    }
  }

  update() {
    const { states } = this._hass;
    const state = states[this.config.state]?.state;
    const there = Boolean(state) && !["unavailable", "unknown"].includes(state);
    // These lights win over a drawing for as long as they last
    const hidden = HIDDEN[state];
    this.brushButton.disabled = !there || Boolean(hidden);
    this.brushButton.title = hidden ? `Can't draw while ${hidden}` : "Draw on the ring";
    if (!there) this.editor.drop();
    this.label.textContent = labelOf(state);
    this.svg.setAttribute("aria-label", `The Satellite1's ring: ${this.label.textContent}`);
    paint(this.svg, there ? liveColors(states[this.config.pixels]?.state) : null);
  }
}

defineWhenReady("frog-ring-card", FrogRingCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "frog-ring-card", name: "Satellite1 ring", description: "The Satellite1's LEDs live, the brush draws on them" });

export { crossed, labelOf, liveColors };
