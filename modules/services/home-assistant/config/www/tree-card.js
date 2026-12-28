// The Christmas tree's LEDs at their scanned places, in the colours they have now. A drag turns the tree, a tap opens the
// effects, the brush draws on the tree. Loaded by frontend.extra_module_url in configuration.yaml.
//   type: custom:frog-tree-card
//   entity: light.tree            on, off and brightness
//   effect: input_select.effect   shown while our service draws, and opened by a tap
//   mode: select.tree_mode        the string's own mode, shown while it plays by itself
//   stream: sensor.twinkly_stream its drawing_until is the time a drawing ends
// The brush opens an editor over the whole screen. A drawing is always sent whole, so a lost stroke comes with the next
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
// A brush paints LEDs from this depth on, 0 is the trunk
const REACH = -0.05;
const BRUSHES = { Small: 0.07, Medium: 0.13, Large: 0.26 };
const COLORS = {
  White: "#ffffff", Warm: "#ff9a3c", Red: "#ff0000", Orange: "#ff5a00", Yellow: "#ffc800", Green: "#00ff00",
  Cyan: "#00ffd0", Blue: "#0000ff", Purple: "#8c00ff", Pink: "#ff0078",
};
// Between two sends of a drawing
const SEND_EVERY = 100;
const MOST_STEPS = 100;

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

// The canvas's context in CSS pixels, sharp on any screen. Nothing while the canvas isn't shown
function fit(canvas) {
  const { clientWidth: width, clientHeight: height } = canvas;
  if (!width || !height) return null;
  const ratio = window.devicePixelRatio || 1;
  if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
  }
  const context = canvas.getContext("2d");
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  return context;
}

// Where the tree stands on a canvas, with room for the label below and for the nearest LEDs, which come out a bit wider
function place(width, height) {
  const scale = Math.min((width - 24) / 2.3, (height - 44) / (2 * HEIGHT * 1.08));
  return { scale, left: width / 2, middle: (height - 20) / 2 };
}

// editing: the LEDs a brush can't reach are faint, so the drawing on the back doesn't mix with the front
function drawTree(context, width, height, leds, turn, mode, frame, power, editing = false) {
  const { scale, left, middle } = place(width, height);
  const dot = Math.max(1.1, scale * 0.016);
  context.clearRect(0, 0, width, height);
  context.fillStyle = "#3a2c20";
  context.fillRect(left - scale * 0.05, middle + scale * HEIGHT * 0.75, scale * 0.1, scale * HEIGHT * 0.33);

  const lit = mode === "live" || mode === "white";
  const drawn = leds.map((led, index) => ({ ...project(led, turn), index })).sort((a, b) => a.near - b.near);
  for (const { x, y, near, size, index } of drawn) {
    let color = { white: WHITE, off: OFF, lost: LOST }[mode];
    if (mode === "live") color = [frame[index * 3], frame[index * 3 + 1], frame[index * 3 + 2]];
    const level = Math.max(...color);
    const dark = lit && level < 8;
    if (dark) color = OFF;
    // LEDs at the back are partly behind the branches
    let front = 0.72 + 0.28 * near;
    if (editing) front = near >= REACH ? 1 : 0.2;
    const alpha = lit && !dark ? front * power : front * 0.75;
    const px = left + x * scale;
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

// The LEDs on the near side that a brush touches on its way from one point to the next. radius: against the tree's width
function touched(leds, turn, width, height, from, to, radius) {
  const { scale, left, middle } = place(width, height);
  const [dx, dy] = [to.x - from.x, to.y - from.y];
  const length = dx * dx + dy * dy;
  const found = [];
  leds.forEach((led, index) => {
    const { x, y, near } = project(led, turn);
    if (near < REACH) return;
    const [px, py] = [left + x * scale, middle + y * scale];
    const along = length ? Math.max(0, Math.min(1, ((px - from.x) * dx + (py - from.y) * dy) / length)) : 0;
    if (Math.hypot(px - from.x - along * dx, py - from.y - along * dy) <= radius * scale) found.push(index);
  });
  return found;
}

// Steps of a drawing, back and forth. A new step after going back drops the ones ahead
class Steps {
  constructor(now) {
    this.now = now;
    this.past = [];
    this.ahead = [];
  }

  add(step) {
    this.past = [...this.past, this.now].slice(-MOST_STEPS);
    this.now = step;
    this.ahead = [];
  }

  move(back) {
    const [from, to] = back ? [this.past, this.ahead] : [this.ahead, this.past];
    if (!from.length) return false;
    to.push(this.now);
    this.now = from.pop();
    return true;
  }
}

const toHex = (bytes) => Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
const fromHex = (text) => new Uint8Array((text.match(/../g) || []).map((byte) => parseInt(byte, 16)));
const minutesLeft = (until, now) => (until && until * 1000 > now ? Math.ceil((until * 1000 - now) / 60000) : 0);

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
    const { entity, effect, mode, stream } = this.config;
    if (!before || [entity, effect, mode, stream].some((id) => before.states[id] !== hass.states[id])) this.update();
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
      button { font: inherit; color: #e6ece8; background: #1d2824; border: 1px solid #3a4a43; border-radius: 10px; min-height: 40px; padding: 0 10px; cursor: pointer; }
      button[aria-disabled="true"] { color: #6b7570; cursor: default; }
      .step { width: 40px; padding: 0; display: grid; place-items: center; }
      button:focus-visible, input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
      button[aria-pressed="true"] { border-color: #ffc107; color: #ffc107; }
      .brush { position: absolute; top: 6px; right: 6px; width: 40px; padding: 0; display: grid; place-items: center; color: #ffc107; }
      .brush:disabled { color: #6b7570; cursor: default; }
      dialog { box-sizing: border-box; width: 100vw; height: 100dvh; max-width: none; max-height: none; margin: 0; border: 0; background: #0c1210; color: #e6ece8;
        padding: max(8px, env(safe-area-inset-top)) 12px max(8px, env(safe-area-inset-bottom)); }
      dialog[open] { display: flex; flex-direction: column; gap: 8px; }
      .paper { position: relative; flex: 1; min-height: 0; }
      .paper canvas { cursor: crosshair; touch-action: none; }
      .turning canvas { cursor: grab; }
      .row { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; align-items: center; }
      .color { width: 40px; padding: 0; background: var(--ink); }
      .color[aria-pressed="true"] { outline: 3px solid #fff; outline-offset: 2px; }
      input[type="color"] { width: 48px; height: 40px; padding: 2px; border: 1px solid #3a4a43; border-radius: 10px; background: #1d2824; cursor: pointer; }
      .note { min-height: 18px; text-align: center; font-size: 13px; color: #aeb8b2; }
      .lost { outline: 2px solid var(--red-color, #db4437); outline-offset: -2px; }
    </style><ha-card><canvas tabindex="0" role="img"></canvas><div class="state"></div>
      <button class="brush" aria-label="Draw on the tree" title="Draw on the tree"><ha-icon icon="mdi:brush"></ha-icon></button></ha-card>
    <dialog aria-label="Draw on the tree">
      <div class="row"><button data-tool="paint">Paint</button><button data-tool="turn">Turn</button><button class="step" data-do="back" aria-label="Undo" title="Undo"><ha-icon icon="mdi:undo"></ha-icon></button><button class="step" data-do="forth" aria-label="Redo" title="Redo"><ha-icon icon="mdi:redo"></ha-icon></button><button data-do="clear">Clear</button><button data-do="done">Done</button></div>
      <div class="paper"><canvas tabindex="0" aria-label="Christmas tree to draw on"></canvas></div>
      <div class="note" role="status"></div>
      <div class="row colors">${Object.entries(COLORS).map(([name, ink]) => `<button class="color" data-ink="${ink}" style="--ink:${ink}" aria-label="${name}" title="${name}"></button>`).join("")}<input type="color" value="#ff9a3c" aria-label="Other color" title="Other color"></div>
      <div class="row">${Object.keys(BRUSHES).map((name) => `<button data-brush="${name}">${name}</button>`).join("")}<button data-ink="#000000">Eraser</button></div>
    </dialog>`;
    this.card = this.shadowRoot.querySelector("ha-card");
    this.canvas = this.shadowRoot.querySelector("canvas");
    this.brushButton = this.shadowRoot.querySelector(".brush");
    this.brushButton.addEventListener("click", () => this.edit());
    this.buildEditor();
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
    this.sizes = new ResizeObserver(() => {
      this.redraw();
      this.redrawPaper();
    });
    this.sight = new IntersectionObserver(([entry]) => {
      this.seen = entry.isIntersecting;
      this.follow();
    });
    this.onVisibility = () => this.follow();
  }

  connectedCallback() {
    if (!this.canvas) return;
    this.sizes.observe(this.canvas);
    this.sizes.observe(this.paper);
    this.sight.observe(this);
    document.addEventListener("visibilitychange", this.onVisibility);
  }

  disconnectedCallback() {
    if (!this.canvas) return;
    this.sizes.disconnect();
    this.sight.disconnect();
    document.removeEventListener("visibilitychange", this.onVisibility);
    this.dialog.close();
    this.seen = false;
    this.follow();
  }

  buildEditor() {
    this.dialog = this.shadowRoot.querySelector("dialog");
    this.paper = this.dialog.querySelector("canvas");
    this.note = this.dialog.querySelector(".note");
    this.tool = { hand: "paint", ink: COLORS.Red, brush: "Medium" };
    this.dialog.addEventListener("click", (event) => {
      const { tool, ink, brush, do: action } = event.target.closest("button")?.dataset ?? {};
      if (tool) this.pick({ hand: tool });
      if (ink) this.pick({ ink, hand: "paint" });
      if (brush) this.pick({ brush, hand: "paint" });
      if (action === "back" || action === "forth") this.step(action === "back");
      if (action === "clear") this.wipe();
      if (action === "done") this.dialog.close();
    });
    this.dialog.querySelector("input").addEventListener("input", (event) => this.pick({ ink: event.target.value, hand: "paint" }));
    this.dialog.addEventListener("close", () => {
      this.endStroke();
      this.redraw();
    });
    // The arrows turn the tree here too, a held brush goes on from its last point
    this.dialog.addEventListener("keydown", (event) => {
      const key = event.key.toLowerCase();
      if ((event.ctrlKey || event.metaKey) && (key === "z" || key === "y")) {
        this.step(key === "z" && !event.shiftKey);
        event.preventDefault();
        return;
      }
      const step = { ArrowLeft: -0.2, ArrowRight: 0.2 }[event.key];
      if (!step || event.target.matches("input")) return;
      this.rotate(this.turn + step);
      event.preventDefault();
    });
    this.paper.addEventListener("pointerdown", (event) => {
      if (!event.isPrimary || !this.drawing) return;
      this.paper.setPointerCapture(event.pointerId);
      this.stroke = { x: event.offsetX, y: event.offsetY, turn: this.turn, from: event.offsetX };
      if (this.tool.hand === "paint") this.paint(this.stroke);
    });
    this.paper.addEventListener("pointermove", (event) => {
      if (!this.stroke || !event.isPrimary) return;
      const point = { x: event.offsetX, y: event.offsetY };
      if (this.tool.hand === "paint") this.paint(point);
      else this.rotate(this.stroke.turn + ((point.x - this.stroke.from) / this.paper.clientWidth) * Math.PI);
    });
    for (const end of ["pointerup", "pointercancel"]) {
      this.paper.addEventListener(end, (event) => {
        if (event.isPrimary) this.endStroke();
      });
    }
    this.pick({});
    this.showSteps();
  }

  // What is drawn now as one step. shown: it is on the tree, else the tree plays its effect
  endStroke() {
    if (this.stroke?.changed) this.steps.add({ leds: this.drawing.slice(), shown: true });
    this.stroke = null;
    this.showSteps();
  }

  step(back) {
    if (!this.drawing) return;
    this.endStroke();
    if (!this.steps.move(back)) return;
    this.drawing = this.steps.now.leds.slice();
    this.showSteps();
    this.redrawPaper();
    this.sendDrawing(this.steps.now.shown);
  }

  showSteps() {
    const steps = this.drawing && this.steps;
    this.dialog.querySelector('[data-do="back"]').setAttribute("aria-disabled", String(!steps?.past.length));
    this.dialog.querySelector('[data-do="forth"]').setAttribute("aria-disabled", String(!steps?.ahead.length));
  }

  sendDrawing(shown) {
    this.send(shown ? { method: "POST", body: JSON.stringify({ leds: toHex(this.drawing) }) } : { method: "DELETE" });
  }

  pick(change) {
    Object.assign(this.tool, change);
    const { hand, ink, brush } = this.tool;
    for (const button of this.dialog.querySelectorAll("button")) {
      const { tool, ink: color, brush: size } = button.dataset;
      if (tool || color || size) button.setAttribute("aria-pressed", String(tool === hand || color === ink || size === brush));
    }
    this.dialog.querySelector(".paper").classList.toggle("turning", hand === "turn");
  }

  // The drawing on the tree now is the start, or a dark tree. The tree itself changes with the first stroke
  async edit() {
    if (!this.leds) return;
    this.drawing = null;
    this.showSteps();
    this.dialog.showModal();
    this.note.textContent = "Loading…";
    this.redrawPaper();
    try {
      const response = await this._hass.fetchWithAuth(`${API}drawing`);
      if (!response.ok) throw new Error(response.status);
      const { leds } = await response.json();
      const size = this.leds.length * 3;
      const shown = leds?.length === size * 2;
      this.drawing = shown ? fromHex(leds) : new Uint8Array(size);
      // The steps stay after Done, unless the tree shows something else by now
      const last = this.steps?.now;
      if (!last || last.shown !== shown || toHex(last.leds) !== toHex(this.drawing)) this.steps = new Steps({ leds: this.drawing.slice(), shown });
      this.showSteps();
      this.note.textContent = "Stays 20 min after the last stroke";
    } catch (error) {
      console.debug("tree card:", error);
      this.note.textContent = "The tree can't be reached, close and try again";
    }
    this.redrawPaper();
  }

  paint(point) {
    const { clientWidth: width, clientHeight: height } = this.paper;
    const found = touched(this.leds, this.turn, width, height, this.stroke, point, BRUSHES[this.tool.brush]);
    Object.assign(this.stroke, point);
    const color = fromHex(this.tool.ink.slice(1));
    const changed = found.filter((led) => color.some((value, part) => this.drawing[led * 3 + part] !== value));
    if (!changed.length) return;
    for (const led of changed) this.drawing.set(color, led * 3);
    this.stroke.changed = true;
    this.redrawPaper();
    this.sendDrawing(true);
  }

  wipe() {
    if (!this.drawing) return;
    this.endStroke();
    this.drawing.fill(0);
    if (this.steps.now.shown) this.steps.add({ leds: this.drawing.slice(), shown: false });
    this.showSteps();
    this.redrawPaper();
    this.sendDrawing(false);
  }

  // One request at a time and only the newest, so an old one can't arrive last
  async send(request) {
    this.unsent = request;
    if (this.sending) return;
    this.sending = true;
    while (this.unsent) {
      const next = this.unsent;
      this.unsent = null;
      try {
        const response = await this._hass.fetchWithAuth(`${API}drawing`, next);
        if (!response.ok) throw new Error(response.status);
        this.note.textContent = next.method === "DELETE" ? "Cleared, the tree goes on as before" : "Stays 20 min after the last stroke";
      } catch (error) {
        console.debug("tree card:", error);
        this.note.textContent = "Not sent, the tree can't be reached. The next stroke tries again";
      }
      await new Promise((resolve) => setTimeout(resolve, SEND_EVERY));
    }
    this.sending = false;
    // The sensor is read every 10 s, the label shouldn't wait for it
    if (this.config.stream) this._hass.callService("homeassistant", "update_entity", { entity_id: this.config.stream }).catch(() => {});
  }

  redrawPaper() {
    if (!this.dialog.open || this.paperWaiting) return;
    this.paperWaiting = requestAnimationFrame(() => {
      this.paperWaiting = null;
      const context = fit(this.paper);
      if (!context || !this.leds) return;
      const { clientWidth: width, clientHeight: height } = this.paper;
      drawTree(context, width, height, this.leds, this.turn, this.drawing ? "live" : "off", this.drawing, 1, true);
    });
  }

  open() {
    const detail = { entityId: this.config.effect || this.config.entity };
    this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail }));
  }

  rotate(turn) {
    this.turn = turn;
    this.redraw();
    this.redrawPaper();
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
    // The minutes of a drawing go on without any change in HA
    if (changed || this.minutes !== this.drawingMinutes()) this.update();
    else if (frame) this.redraw();
  }

  drawingMinutes() {
    return minutesLeft(this._hass?.states[this.config.stream]?.attributes.drawing_until, Date.now());
  }

  update() {
    const { states } = this._hass;
    this.light = states[this.config.entity];
    this.mode = modeOf(this.light, this.frame);
    const effect = states[this.config.effect]?.state;
    const own = states[this.config.mode]?.state ?? "";
    this.minutes = this.drawingMinutes();
    this.brushButton.disabled = this.light?.state !== "on";
    if (this.light?.state === "off" && this.dialog.open) {
      this.unsent = null;
      this.dialog.close();
    }
    this.label.textContent = {
      lost: "Unavailable",
      off: "Off",
      live: this.minutes ? `Drawing · ${this.minutes} min left` : effect && effect !== "Off" ? effect : "Animation",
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
    const context = this.leds && fit(this.canvas);
    if (!context) return;
    const { clientWidth: width, clientHeight: height } = this.canvas;
    drawTree(context, width, height, this.leds, this.turn, this.mode, this.frame, shine(this.light));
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
