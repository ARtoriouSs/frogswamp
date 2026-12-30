// The full screen drawing editor of the tree and cube cards (tree-card.js, cube-card.js). Not loaded by itself: the cards
// import it with a ?v=, bump it there after a change here, and the cards' own ?v= in configuration.yaml.
// The kit is what a card gives:
//   title, thing       "Draw on the tree", "tree"
//   brushes            { name: size } or nothing
//   turn()             the angle now, rotate(angle) sets it, or neither
//   draw(context, width, height, pixels)   pixels: RGB bytes, null while loading
//   hit(from, to, width, height, brush)    the pixels a brush touches between two points
//   load()             { pixels, count }, pixels: null when no drawing is shown now
//   save(pixels, minutes)   without minutes a drawing stays 20 min or as long as it already has
//   clear(), sent()    sent: everything went out
//   every              ms between two sends
//   stays              instead of a time: the note for a drawing that has no end, Done only closes then
const COLORS = {
  White: "#ffffff", Warm: "#ff9a3c", Red: "#ff0000", Orange: "#ff5a00", Yellow: "#ffc800", Green: "#00ff00",
  Cyan: "#00ffd0", Blue: "#0000ff", Purple: "#8c00ff", Pink: "#ff0078",
};
const ERASER = "#000000";
const TIMES = { "5 min": 5, "20 min": 20, "1 h": 60, "3 h": 180 };
const DEFAULT_TIME = 20;
const MOST_TIME = 1440;
const MOST_STEPS = 100;

const BUTTONS = `
  button { font: inherit; color: #e6ece8; background: #1d2824; border: 1px solid #3a4a43; border-radius: 10px; min-height: 40px; padding: 0 10px; cursor: pointer; }
  button:focus-visible, input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .brush { width: 40px; padding: 0; display: grid; place-items: center; color: #ffc107; }
  .brush:disabled { color: #6b7570; cursor: default; }`;

const STYLE = `${BUTTONS}
  button[aria-disabled="true"] { color: #6b7570; cursor: default; }
  button[aria-pressed="true"] { border-color: #ffc107; color: #ffc107; }
  .step { width: 40px; padding: 0; display: grid; place-items: center; }
  dialog { box-sizing: border-box; width: 100vw; height: 100dvh; max-width: none; max-height: none; margin: 0; border: 0; background: #0c1210; color: #e6ece8;
    padding: max(8px, env(safe-area-inset-top)) 12px max(8px, env(safe-area-inset-bottom)); }
  dialog[open] { display: flex; flex-direction: column; gap: 8px; }
  .paper { position: relative; flex: 1; min-height: 0; }
  canvas { position: absolute; inset: 0; width: 100%; height: 100%; cursor: crosshair; touch-action: none; }
  canvas:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; border-radius: 12px; }
  .turning canvas { cursor: grab; }
  .asking canvas { pointer-events: none; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; align-items: center; }
  .asking .drawing, dialog:not(.asking) .ask { display: none; }
  .color { width: 40px; padding: 0; background: var(--ink); }
  .color[aria-pressed="true"] { outline: 3px solid #fff; outline-offset: 2px; }
  input { font: inherit; color: #e6ece8; border: 1px solid #3a4a43; border-radius: 10px; background: #1d2824; height: 40px; box-sizing: border-box; }
  input[type="color"] { width: 48px; padding: 2px; cursor: pointer; }
  input[type="number"] { width: 84px; padding: 0 8px; }
  .save { border-color: #ffc107; color: #ffc107; }
  .note { min-height: 18px; text-align: center; font-size: 13px; color: #aeb8b2; }`;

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
// until: seconds, now: ms
const minutesLeft = (until, now) => (until && until * 1000 > now ? Math.ceil((until * 1000 - now) / 60000) : 0);

function leftText(minutes) {
  if (minutes < 60) return `Drawing · ${minutes} min left`;
  return `Drawing · ${Math.floor(minutes / 60)} h${minutes % 60 ? ` ${minutes % 60} min` : ""} left`;
}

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

class DrawingEditor {
  constructor(parent, kit) {
    this.kit = kit;
    const host = document.createElement("div");
    const root = host.attachShadow({ mode: "open" });
    const button = (data, name) => `<button ${data}>${name}</button>`;
    const icon = (action, name) => `<button class="step" data-do="${action}" aria-label="${name}" title="${name}"><ha-icon icon="mdi:${name.toLowerCase()}"></ha-icon></button>`;
    root.innerHTML = `<style>${STYLE}</style><dialog aria-label="${kit.title}">
      <div class="row drawing">${kit.rotate ? button('data-hand="paint"', "Paint") + button('data-hand="turn"', "Turn") : ""}${icon("back", "Undo")}${icon("forth", "Redo")}${button('data-do="clear"', "Clear")}${button('data-do="done"', "Done")}</div>
      <div class="paper"><canvas tabindex="0" aria-label="${kit.title}"></canvas></div>
      <div class="note" role="status"></div>
      <div class="row drawing">${Object.entries(COLORS).map(([name, ink]) => `<button class="color" data-ink="${ink}" style="--ink:${ink}" aria-label="${name}" title="${name}"></button>`).join("")}<input type="color" value="#ff9a3c" aria-label="Other color" title="Other color"></div>
      <div class="row drawing">${Object.keys(kit.brushes ?? {}).map((name) => button(`data-brush="${name}"`, name)).join("")}${button(`data-ink="${ERASER}"`, "Eraser")}</div>
      <div class="row ask">${Object.entries(TIMES).map(([name, minutes]) => button(`data-minutes="${minutes}"`, name)).join("")}</div>
      <div class="row ask"><label>Minutes <input type="number" min="1" max="${MOST_TIME}" step="1" required></label>${button('data-do="return"', "Back")}<button class="save" data-do="save">Save</button></div>
    </dialog>`;
    parent.append(host);
    this.dialog = root.querySelector("dialog");
    this.paper = root.querySelector("canvas");
    this.note = root.querySelector(".note");
    this.minutes = root.querySelector('input[type="number"]');
    this.tool = { hand: "paint", ink: COLORS.Red, brush: "Medium" };
    this.sizes = new ResizeObserver(() => this.redraw());
    this.sizes.observe(this.paper);
    this.listen();
    this.pick({});
    this.showSteps();
  }

  get hint() {
    return this.kit.stays ?? "Done asks how long it stays";
  }

  listen() {
    const actions = {
      back: () => this.step(true),
      forth: () => this.step(false),
      clear: () => this.wipe(),
      done: () => this.done(),
      return: () => this.ask(false),
      save: () => this.save(),
    };
    this.dialog.addEventListener("click", (event) => {
      const { hand, ink, brush, minutes, do: action } = event.target.closest("button")?.dataset ?? {};
      if (hand) this.pick({ hand });
      if (ink) this.pick({ ink, hand: "paint" });
      if (brush) this.pick({ brush, hand: "paint" });
      if (minutes) this.setTime(minutes);
      actions[action]?.();
    });
    this.dialog.querySelector('input[type="color"]').addEventListener("input", (event) => this.pick({ ink: event.target.value, hand: "paint" }));
    this.minutes.addEventListener("input", () => this.setTime(this.minutes.value));
    this.dialog.addEventListener("close", () => this.endStroke());
    // Escape goes back from the time to the drawing first
    this.dialog.addEventListener("cancel", (event) => {
      if (!this.asking) return;
      event.preventDefault();
      this.ask(false);
    });
    this.dialog.addEventListener("keydown", (event) => this.press(event));
    this.paper.addEventListener("pointerdown", (event) => {
      if (!event.isPrimary || !this.pixels) return;
      this.paper.setPointerCapture(event.pointerId);
      this.stroke = { x: event.offsetX, y: event.offsetY, from: event.offsetX, turn: this.kit.turn?.() };
      if (this.tool.hand === "paint") this.paint(this.stroke);
    });
    this.paper.addEventListener("pointermove", (event) => {
      if (!this.stroke || !event.isPrimary) return;
      const point = { x: event.offsetX, y: event.offsetY };
      if (this.tool.hand === "paint") this.paint(point);
      else this.kit.rotate(this.stroke.turn + ((point.x - this.stroke.from) / this.paper.clientWidth) * Math.PI);
    });
    for (const end of ["pointerup", "pointercancel"]) {
      this.paper.addEventListener(end, (event) => {
        if (event.isPrimary) this.endStroke();
      });
    }
  }

  press(event) {
    if (this.asking) {
      if (event.key !== "Enter" || event.target !== this.minutes) return;
      this.save();
    } else if ((event.ctrlKey || event.metaKey) && ["z", "y"].includes(event.key.toLowerCase())) {
      this.step(event.key.toLowerCase() === "z" && !event.shiftKey);
    } else {
      const step = { ArrowLeft: -0.2, ArrowRight: 0.2 }[event.key];
      if (!step || !this.kit.rotate || event.target.matches("input")) return;
      this.kit.rotate(this.kit.turn() + step);
    }
    event.preventDefault();
  }

  pick(change) {
    Object.assign(this.tool, change);
    const { hand, ink, brush } = this.tool;
    for (const button of this.dialog.querySelectorAll("[data-hand], [data-ink], [data-brush]")) {
      const data = button.dataset;
      button.setAttribute("aria-pressed", String(data.hand === hand || data.ink === ink || data.brush === brush));
    }
    this.dialog.querySelector(".paper").classList.toggle("turning", hand === "turn");
  }

  // The drawing shown now is the start, or a dark picture. The device itself changes with the first stroke
  async open() {
    this.pixels = null;
    this.ask(false);
    this.showSteps();
    this.dialog.showModal();
    this.note.textContent = "Loading…";
    this.redraw();
    try {
      const { pixels, count } = await this.kit.load();
      const shown = Boolean(pixels);
      this.pixels = pixels ?? new Uint8Array(count * 3);
      // The steps stay after Save, unless something else is shown by now
      const last = this.steps?.now;
      if (!last || last.shown !== shown || toHex(last.pixels) !== toHex(this.pixels)) this.steps = new Steps({ pixels: this.pixels.slice(), shown });
      this.showSteps();
      this.note.textContent = this.hint;
    } catch (error) {
      console.debug("drawing editor:", error);
      this.note.textContent = `The ${this.kit.thing} can't be reached, close and try again`;
    }
    this.redraw();
  }

  // The device went off: nothing more goes to it
  drop() {
    if (!this.dialog.open) return;
    this.unsent = null;
    this.dialog.close();
  }

  close() {
    this.dialog.close();
  }

  paint(point) {
    const { clientWidth: width, clientHeight: height } = this.paper;
    const found = this.kit.hit(this.stroke, point, width, height, this.kit.brushes?.[this.tool.brush]);
    Object.assign(this.stroke, point);
    const color = fromHex(this.tool.ink.slice(1));
    const changed = found.filter((pixel) => color.some((value, part) => this.pixels[pixel * 3 + part] !== value));
    if (!changed.length) return;
    for (const pixel of changed) this.pixels.set(color, pixel * 3);
    this.stroke.changed = true;
    this.redraw();
    this.send({ pixels: this.pixels.slice() });
  }

  // What is drawn now as one step. shown: it is on the device, else the device plays as usual
  endStroke() {
    if (this.stroke?.changed) this.steps.add({ pixels: this.pixels.slice(), shown: true });
    this.stroke = null;
    this.showSteps();
  }

  step(back) {
    if (!this.pixels) return;
    this.endStroke();
    if (!this.steps.move(back)) return;
    this.pixels = this.steps.now.pixels.slice();
    this.showSteps();
    this.redraw();
    this.send({ pixels: this.steps.now.shown ? this.pixels.slice() : null });
  }

  showSteps() {
    const steps = this.pixels && this.steps;
    this.dialog.querySelector('[data-do="back"]').setAttribute("aria-disabled", String(!steps?.past.length));
    this.dialog.querySelector('[data-do="forth"]').setAttribute("aria-disabled", String(!steps?.ahead.length));
  }

  wipe() {
    if (!this.pixels) return;
    this.endStroke();
    this.pixels.fill(0);
    if (this.steps.now.shown) this.steps.add({ pixels: this.pixels.slice(), shown: false });
    this.showSteps();
    this.redraw();
    this.send({ pixels: null });
  }

  done() {
    this.endStroke();
    if (this.pixels && this.steps.now.shown && !this.kit.stays) this.ask(true);
    else this.dialog.close();
  }

  ask(asking) {
    this.asking = asking;
    this.dialog.classList.toggle("asking", asking);
    if (asking) {
      this.setTime(DEFAULT_TIME);
      this.note.textContent = "How long should it stay?";
      this.dialog.querySelector(".save").focus();
    } else if (this.pixels) this.note.textContent = this.hint;
  }

  setTime(minutes) {
    if (this.minutes.value !== String(minutes)) this.minutes.value = minutes;
    for (const button of this.dialog.querySelectorAll("[data-minutes]")) {
      button.setAttribute("aria-pressed", String(button.dataset.minutes === String(minutes)));
    }
  }

  async save() {
    if (!this.minutes.reportValidity()) return;
    this.note.textContent = "Saving…";
    if (await this.send({ pixels: this.pixels.slice(), minutes: Number(this.minutes.value) })) this.dialog.close();
  }

  // One request at a time and only the newest, so an old one can't arrive last. True when the last one got there
  send(request) {
    this.unsent = request;
    this.running ??= this.drain();
    return this.running;
  }

  async drain() {
    let arrived = false;
    while (this.unsent) {
      const { pixels, minutes } = this.unsent;
      this.unsent = null;
      try {
        await (pixels ? this.kit.save(pixels, minutes) : this.kit.clear());
        arrived = true;
        if (!this.asking) this.note.textContent = pixels ? this.hint : `Cleared, the ${this.kit.thing} goes on as before`;
      } catch (error) {
        console.debug("drawing editor:", error);
        arrived = false;
        this.note.textContent = `Not sent, the ${this.kit.thing} can't be reached. Try again`;
      }
      await new Promise((resolve) => setTimeout(resolve, this.kit.every));
    }
    this.running = null;
    this.kit.sent?.();
    return arrived;
  }

  redraw() {
    if (!this.dialog.open || this.waiting) return;
    this.waiting = requestAnimationFrame(() => {
      this.waiting = null;
      const context = fit(this.paper);
      if (context) this.kit.draw(context, this.paper.clientWidth, this.paper.clientHeight, this.pixels);
    });
  }
}

// HA swaps window.customElements at startup, an element defined before that is lost
const defineWhenReady = (name, element) =>
  Promise.race([window.customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(() => {
    if (!window.customElements.get(name)) window.customElements.define(name, element);
  });

export { BUTTONS, DrawingEditor, Steps, defineWhenReady, fit, fromHex, leftText, minutesLeft, toHex };
