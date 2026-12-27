// The Christmas tree's LEDs at their scanned places, in the colours they have now. A drag turns the tree, a tap opens the
// effects. Loaded by frontend.extra_module_url in configuration.yaml.
//   type: custom:frog-tree-card
//   entity: light.tree            on, off and brightness
//   effect: input_select.effect   shown while our service draws, and opened by a tap
//   mode: select.tree_mode        the string's own mode, shown while it plays by itself
// The colours are streamed from the twinkly-stream service (modules/services/twinkly) only while the card is visible.
// What the string plays by itself isn't known, then every LED is white
const API = "/api/frogswamp/tree/";
const RETRY = 5000;
const WHITE = [255, 255, 255];
const OFF = [52, 66, 58];
const LOST = [95, 95, 95];
// The scan squeezes the height, this is the tree's height against its width
const HEIGHT = 1.35;
// How much nearer LEDs look bigger
const DEPTH = 0.22;
const TAP_DISTANCE = 6;

// Messages of the frame stream: a byte 1 and RGB for each LED, or a single byte 0 for "not streamed". Only the newest
// message counts, `rest` is the start of the next one
function readFrames(bytes, leds) {
  const size = 1 + leds * 3;
  let at = 0;
  let frame;
  while (at < bytes.length) {
    if (bytes[at] === 0) {
      frame = null;
      at += 1;
    } else if (at + size <= bytes.length) {
      frame = bytes.subarray(at + 1, at + size);
      at += size;
    } else break;
  }
  return { frame, rest: bytes.slice(at) };
}

// The scan with the tree's proportions: x and z up to 1 from the trunk, y from -HEIGHT to HEIGHT, up is positive
function shape(leds) {
  const most = (axis) => Math.max(...leds.map((led) => Math.abs(led[axis]))) || 1;
  const wide = Math.max(most(0), most(2));
  const high = most(1);
  return leds.map(([x, y, z]) => [x / wide, (y / high) * HEIGHT, z / wide]);
}

// Where an LED is on the picture after a turn, and its size against one at the trunk
function project([x, y, z], turn) {
  const side = x * Math.cos(turn) + z * Math.sin(turn);
  const near = z * Math.cos(turn) - x * Math.sin(turn);
  const size = 1 / (1 - near * DEPTH);
  // Half the depth for the height, so the lowest LEDs stay above the label
  return { x: side * size, y: (-y * (1 + size)) / 2, near, size };
}

// live: our service draws. white: the string plays by itself
function modeOf(light, live) {
  if (!light || light.state === "unavailable") return "lost";
  if (live) return "live";
  return light.state === "on" ? "white" : "off";
}

// A screen at 10 % would be black, a tree at 10 % isn't
const shine = (light) => 0.7 + 0.3 * Math.sqrt((light?.attributes?.brightness ?? 255) / 255);

class FrogTreeCard extends HTMLElement {
  setConfig(config) {
    if (!config.entity) throw new Error("entity is missing");
    this.config = config;
    this.turn = this.turn ?? 0;
    if (!this.shadowRoot) this.build();
    if (this._hass) this.update();
  }

  set hass(hass) {
    const before = this._hass;
    this._hass = hass;
    const { entity, effect, mode } = this.config;
    if (!before || [entity, effect, mode].some((id) => before.states[id] !== hass.states[id])) this.update();
    if (!before) this.follow();
  }

  getCardSize() {
    return 5;
  }

  getGridOptions() {
    return { columns: 6, rows: 5 };
  }

  build() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>
      :host { display: block; height: 100%; }
      ha-card { position: relative; height: 100%; min-height: 260px; overflow: hidden; background: #0c1210; }
      canvas { position: absolute; inset: 0; width: 100%; height: 100%; cursor: grab; touch-action: pan-y; }
      canvas:active { cursor: grabbing; }
      canvas:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; border-radius: 12px; }
      .state { position: absolute; left: 0; right: 0; bottom: 6px; text-align: center; font-size: 12px; color: #aeb8b2; pointer-events: none; }
      .lost { outline: 2px solid var(--red-color, #db4437); outline-offset: -2px; }
    </style><ha-card><canvas tabindex="0" role="img"></canvas><div class="state"></div></ha-card>`;
    this.card = this.shadowRoot.querySelector("ha-card");
    this.canvas = this.shadowRoot.querySelector("canvas");
    this.label = this.shadowRoot.querySelector(".state");
    this.canvas.addEventListener("pointerdown", (event) => {
      this.drag = { x: event.clientX, y: event.clientY, turn: this.turn, moved: false };
      this.canvas.setPointerCapture(event.pointerId);
    });
    this.canvas.addEventListener("pointermove", (event) => {
      if (!this.drag) return;
      const across = event.clientX - this.drag.x;
      if (Math.hypot(across, event.clientY - this.drag.y) > TAP_DISTANCE) this.drag.moved = true;
      if (this.drag.moved) this.rotate(this.drag.turn + (across / this.canvas.clientWidth) * Math.PI);
    });
    this.canvas.addEventListener("pointerup", () => {
      if (this.drag && !this.drag.moved) this.open();
      this.drag = null;
    });
    // The page took the touch to scroll
    this.canvas.addEventListener("pointercancel", () => (this.drag = null));
    this.canvas.addEventListener("keydown", (event) => {
      const step = { ArrowLeft: -0.2, ArrowRight: 0.2 }[event.key];
      if (step) this.rotate(this.turn + step);
      else if (event.key === "Enter") this.open();
      else return;
      event.preventDefault();
    });
    this.sizes = new ResizeObserver(() => this.redraw());
    this.sight = new IntersectionObserver(([entry]) => {
      this.seen = entry.isIntersecting;
      this.follow();
    });
    this.onVisibility = () => this.follow();
  }

  connectedCallback() {
    if (!this.canvas) return;
    this.sizes.observe(this.canvas);
    this.sight.observe(this);
    document.addEventListener("visibilitychange", this.onVisibility);
  }

  disconnectedCallback() {
    if (!this.canvas) return;
    this.sizes.disconnect();
    this.sight.disconnect();
    document.removeEventListener("visibilitychange", this.onVisibility);
    this.seen = false;
    this.follow();
  }

  open() {
    const detail = { entityId: this.config.effect || this.config.entity };
    this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail }));
  }

  rotate(turn) {
    this.turn = turn;
    this.redraw();
  }

  // Starts the stream when the card comes on the screen and stops it when it leaves
  follow() {
    const wanted = Boolean(this.seen && this._hass && !document.hidden);
    if (wanted && !this.stream) {
      this.stream = new AbortController();
      this.watch(this.stream.signal);
    } else if (!wanted && this.stream) {
      this.stream.abort();
      this.stream = null;
    }
  }

  async watch(signal) {
    while (!signal.aborted) {
      try {
        await this.receive(signal);
      } catch (error) {
        if (!signal.aborted) console.debug("tree card:", error);
      }
      if (signal.aborted) return;
      this.show(null);
      await new Promise((resolve) => setTimeout(resolve, RETRY));
    }
  }

  async receive(signal) {
    const get = async (path) => {
      const response = await this._hass.fetchWithAuth(API + path, { signal });
      if (!response.ok) throw new Error(`${path}: ${response.status}`);
      return response;
    };
    if (!this.leds) {
      this.leds = shape((await (await get("layout")).json()).leds);
      this.redraw();
    }
    const reader = (await get("frames")).body.getReader();
    let rest = new Uint8Array(0);
    while (true) {
      const { done, value } = await reader.read();
      if (done || signal.aborted) return;
      const bytes = new Uint8Array(rest.length + value.length);
      bytes.set(rest);
      bytes.set(value, rest.length);
      const read = readFrames(bytes, this.leds.length);
      rest = read.rest;
      if (read.frame !== undefined) this.show(read.frame);
    }
  }

  show(frame) {
    const changed = Boolean(frame) !== Boolean(this.frame);
    this.frame = frame;
    if (changed) this.update();
    else if (frame) this.redraw();
  }

  update() {
    const { states } = this._hass;
    this.light = states[this.config.entity];
    this.mode = modeOf(this.light, this.frame);
    const effect = states[this.config.effect]?.state;
    const own = states[this.config.mode]?.state ?? "";
    this.label.textContent = {
      lost: "Unavailable",
      off: "Off",
      live: effect && effect !== "Off" ? effect : "Animation",
      white: own && own !== "rt" ? own[0].toUpperCase() + own.slice(1) : "On",
    }[this.mode];
    this.canvas.setAttribute("aria-label", `Christmas tree: ${this.label.textContent}`);
    this.card.classList.toggle("lost", this.mode === "lost");
    this.redraw();
  }

  redraw() {
    if (this.waiting) return;
    this.waiting = requestAnimationFrame(() => {
      this.waiting = null;
      this.draw();
    });
  }

  draw() {
    const { clientWidth: width, clientHeight: height } = this.canvas;
    if (!width || !height || !this.leds) return;
    const ratio = window.devicePixelRatio || 1;
    if (this.canvas.width !== Math.round(width * ratio) || this.canvas.height !== Math.round(height * ratio)) {
      this.canvas.width = Math.round(width * ratio);
      this.canvas.height = Math.round(height * ratio);
    }
    const context = this.canvas.getContext("2d");
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, width, height);
    // Room for the label below and for the nearest LEDs, which come out a bit wider
    const scale = Math.min((width - 24) / 2.3, (height - 44) / (2 * HEIGHT * 1.08));
    const middle = (height - 20) / 2;
    const dot = Math.max(1.1, scale * 0.016);

    context.fillStyle = "#3a2c20";
    context.fillRect(width / 2 - scale * 0.05, middle + scale * HEIGHT * 0.75, scale * 0.1, scale * HEIGHT * 0.33);

    const lit = this.mode === "live" || this.mode === "white";
    const power = shine(this.light);
    const drawn = this.leds.map((led, index) => ({ ...project(led, this.turn), index })).sort((a, b) => a.near - b.near);
    for (const { x, y, near, size, index } of drawn) {
      let color = { white: WHITE, off: OFF, lost: LOST }[this.mode];
      if (this.mode === "live") color = [this.frame[index * 3], this.frame[index * 3 + 1], this.frame[index * 3 + 2]];
      const level = Math.max(...color);
      const dark = lit && level < 8;
      if (dark) color = OFF;
      // LEDs at the back are partly behind the branches
      const front = 0.72 + 0.28 * near;
      const alpha = lit && !dark ? front * power : front * 0.75;
      const px = width / 2 + x * scale;
      const py = middle + y * scale;
      context.fillStyle = `rgb(${color.join(",")})`;
      if (lit && !dark) {
        context.globalAlpha = alpha * 0.2 * (level / 255);
        context.beginPath();
        context.arc(px, py, dot * size * 3.2, 0, 2 * Math.PI);
        context.fill();
      }
      context.globalAlpha = alpha;
      context.beginPath();
      context.arc(px, py, dot * size, 0, 2 * Math.PI);
      context.fill();
    }
    context.globalAlpha = 1;
  }
}

// HA swaps window.customElements at startup, an element defined before that is lost
const defineWhenReady = (name, element) =>
  Promise.race([window.customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(() => {
    if (!window.customElements.get(name)) window.customElements.define(name, element);
  });

defineWhenReady("frog-tree-card", FrogTreeCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "frog-tree-card", name: "Christmas tree", description: "The tree's LEDs live, a drag turns it" });
