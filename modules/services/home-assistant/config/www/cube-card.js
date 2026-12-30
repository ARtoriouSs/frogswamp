// The office cube: the live pixels from the integration's own card (custom:cubematrix-card) and a brush that opens the
// drawing editor. Loaded by frontend.extra_module_url in configuration.yaml.
//   type: custom:frog-cube-card
//   entity: light.cube            the brush works while it is on
//   drawing: input_text.cube_drawing   the drawing's pixels, "5x5:" and RGB in hex, row by row from the top left
//   timer: timer.cube_drawing     runs while a drawing is on the cube
// The drawing is kept and shown by script.cube_drawing and script.cube_drawing_clear (scripts/cube.yaml)
import { BUTTONS, DrawingEditor, defineWhenReady, fit, fromHex, leftText, minutesLeft, toHex } from "./drawing-editor.js?v=2";

// Every new picture sets the lamp's direct mode again, and it stops answering when that comes too often
const SEND_EVERY = 500;
const LOAD_TIMEOUT = 5000;

// Where the pixels are on a canvas: square cells in the middle
function grid(width, height, size) {
  const cell = Math.min((width - 8) / size.width, (height - 8) / size.height);
  return { cell, left: (width - cell * size.width) / 2, top: (height - cell * size.height) / 2 };
}

// The pixels under a finger on its way from one point to the next
function crossed(from, to, width, height, size) {
  const { cell, left, top } = grid(width, height, size);
  const steps = Math.max(1, Math.ceil(Math.hypot(to.x - from.x, to.y - from.y) / (cell / 4)));
  const found = new Set();
  for (let step = 0; step <= steps; step++) {
    const x = Math.floor((from.x + ((to.x - from.x) * step) / steps - left) / cell);
    const y = Math.floor((from.y + ((to.y - from.y) * step) / steps - top) / cell);
    if (x >= 0 && y >= 0 && x < size.width && y < size.height) found.add(y * size.width + x);
  }
  return [...found];
}

function drawPixels(context, width, height, size, pixels) {
  const { cell, left, top } = grid(width, height, size);
  context.clearRect(0, 0, width, height);
  for (let index = 0; index < size.width * size.height; index++) {
    const color = pixels ? [...pixels.subarray(index * 3, index * 3 + 3)] : [0, 0, 0];
    context.fillStyle = color.some(Boolean) ? `rgb(${color.join(",")})` : "rgba(127, 127, 127, 0.18)";
    context.beginPath();
    context.roundRect(left + (index % size.width) * cell + cell * 0.05, top + Math.floor(index / size.width) * cell + cell * 0.05, cell * 0.9, cell * 0.9, cell * 0.12);
    context.fill();
  }
}

// The saved drawing when it is for a cube of this size
function savedPixels(text, size) {
  const [saved, hex] = (text ?? "").split(":");
  return saved === `${size.width}x${size.height}` && hex?.length === size.width * size.height * 6 ? fromHex(hex) : null;
}

class FrogCubeCard extends HTMLElement {
  setConfig(config) {
    for (const key of ["entity", "drawing", "timer"]) if (!config[key]) throw new Error(`${key} is missing`);
    this.config = config;
    if (!this.shadowRoot) this.build();
    this.view?.setConfig({ entity: config.entity });
    if (this._hass) this.update();
  }

  set hass(hass) {
    const before = this._hass;
    this._hass = hass;
    if (this.view) this.view.hass = hass;
    if (!before || [this.config.entity, this.config.timer].some((id) => before.states[id] !== hass.states[id])) this.update();
  }

  getCardSize() {
    return 4;
  }

  getGridOptions() {
    return { columns: 6, min_columns: 3 };
  }

  build() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>${BUTTONS}
      .view { --ha-card-background: transparent; --ha-card-border-width: 0; --ha-card-box-shadow: none; }
      .foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 0 12px 10px; font-size: 12px; color: var(--secondary-text-color); }
    </style><ha-card><div class="view"></div><div class="foot"><span></span><button class="brush" aria-label="Draw on the cube" title="Draw on the cube"><ha-icon icon="mdi:brush"></ha-icon></button></div></ha-card>`;
    this.label = this.shadowRoot.querySelector("span");
    this.brushButton = this.shadowRoot.querySelector(".brush");
    this.brushButton.addEventListener("click", () => this.editor.open());
    this.size = { width: 5, height: 5 };
    this.editor = new DrawingEditor(this.shadowRoot, {
      title: "Draw on the cube",
      thing: "cube",
      every: SEND_EVERY,
      draw: (context, width, height, pixels) => drawPixels(context, width, height, this.size, pixels),
      hit: (from, to, width, height) => crossed(from, to, width, height, this.size),
      load: () => this.load(),
      save: (pixels, minutes) => {
        const data = { size: `${this.size.width}x${this.size.height}`, pixels: toHex(pixels) };
        return this._hass.callService("script", "cube_drawing", minutes ? { ...data, minutes } : data);
      },
      clear: () => this._hass.callService("script", "cube_drawing_clear"),
    });
    // The integration loads its card by itself, maybe after this one
    window.customElements.whenDefined("cubematrix-card").then(() => {
      this.view = document.createElement("cubematrix-card");
      this.view.setConfig({ entity: this.config.entity });
      if (this._hass) this.view.hass = this._hass;
      this.shadowRoot.querySelector(".view").append(this.view);
    });
  }

  connectedCallback() {
    // The minutes left go on without any change in HA
    this.ticking = setInterval(() => this._hass && this.update(), 15000);
  }

  disconnectedCallback() {
    clearInterval(this.ticking);
    this.editor?.close();
  }

  // The cube's size comes with its first frame
  async load() {
    const { width, height } = await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error("no frame")), LOAD_TIMEOUT);
      const subscription = this._hass.connection.subscribeMessage(
        (frame) => {
          clearTimeout(timeout);
          subscription.then((unsubscribe) => unsubscribe()).catch(() => {});
          resolve(frame);
        },
        { type: "cubematrix/frames", entity_id: this.config.entity },
      );
      subscription.catch(reject);
    });
    this.size = { width, height };
    const { states } = this._hass;
    const active = states[this.config.timer]?.state === "active";
    return { pixels: active ? savedPixels(states[this.config.drawing]?.state, this.size) : null, count: width * height };
  }

  update() {
    const { states } = this._hass;
    const light = states[this.config.entity]?.state;
    const timer = states[this.config.timer];
    const minutes = timer?.state === "active" ? minutesLeft(Date.parse(timer.attributes.finishes_at) / 1000, Date.now()) : 0;
    this.label.textContent = minutes ? leftText(minutes) : "";
    this.brushButton.disabled = light !== "on";
    if (light === "off") this.editor.drop();
  }
}

defineWhenReady("frog-cube-card", FrogCubeCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "frog-cube-card", name: "Office cube", description: "The cube's pixels live, the brush draws on it" });

export { crossed, drawPixels, grid, savedPixels };
