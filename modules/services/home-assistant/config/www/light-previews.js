// How a light sign looks, for the effects pop-up of the Notifications tab (notification-settings.js imports it when it opens,
// bump the ?v= there after a change here). The ring is drawn here, the tree's frames come from its service and the cube's from
// its integration (modules/services/twinkly/frogswamp_tree), so they are the real ones
import { fit, fromHex } from "./drawing-editor.js?v=2";
import { drawPixels } from "./cube-card.js?v=2";
import { drawTree, shape } from "./tree-card.js?v=5";
import { frame, paint, ringSvg } from "./ring.js?v=1";

const TREE_FPS = 10;
// The end of an animation stays a moment before it starts again
const REST = 600;
let layout;

const get = async (hass, path) => {
  const response = await hass.fetchWithAuth(`/api/frogswamp/${path}`);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response;
};

// The number of the frame at a time, seconds: how long each one stays
function frameAt(seconds, ms) {
  let left = ms % (seconds.reduce((sum, one) => sum + one * 1000, 0) + REST);
  const found = seconds.findIndex((one) => (left -= one * 1000) < 0);
  return found < 0 ? seconds.length - 1 : found;
}

const canvas = (box) => {
  box.innerHTML = "<canvas></canvas>";
  return box.firstChild;
};

// Each loads a preset and returns draw(ms)
const KINDS = {
  satellite_light: async (hass, preset, box) => {
    box.innerHTML = ringSvg();
    return (ms) => paint(box.firstChild, frame(preset, ms));
  },
  cube: async (hass, preset, box) => {
    const art = await (await get(hass, `cube/preview/${preset}`)).json();
    const frames = art.frames.map(fromHex);
    const paper = canvas(box);
    return (ms) => {
      const context = fit(paper);
      if (context) drawPixels(context, paper.clientWidth, paper.clientHeight, art, frames[frameAt(art.seconds, ms)]);
    };
  },
  tree: async (hass, preset, box) => {
    layout ??= get(hass, "tree/layout").then((response) => response.json()).then(({ leds }) => shape(leds));
    layout.catch(() => (layout = null));
    const [leds, data] = await Promise.all([layout, get(hass, `tree/preview/${preset}`).then((response) => response.arrayBuffer())]);
    const bytes = new Uint8Array(data);
    const size = leds.length * 3;
    const seconds = Array(Math.floor(bytes.length / size)).fill(1 / TREE_FPS);
    const paper = canvas(box);
    return (ms) => {
      const context = fit(paper);
      const at = frameAt(seconds, ms) * size;
      if (context) drawTree(context, paper.clientWidth, paper.clientHeight, leds, 0, "live", bytes.subarray(at, at + size), 1);
    };
  },
};

const hasPreview = (kind) => kind in KINDS;

// Plays presets in a box, play() changes the preset
class Preview {
  constructor(hass, kind, box) {
    Object.assign(this, { hass, kind, box });
  }

  async play(preset) {
    this.preset = preset;
    const inner = document.createElement("div");
    let draw = null;
    try {
      draw = await KINDS[this.kind](this.hass, preset, inner);
    } catch (error) {
      console.debug("light preview:", error);
      inner.textContent = "No preview";
    }
    // Another one was picked while this one loaded
    if (this.preset !== preset) return;
    this.box.replaceChildren(inner);
    this.draw = draw;
    this.started = performance.now();
    this.running ??= this.loop();
  }

  async loop() {
    while (this.box.isConnected) {
      this.draw?.(performance.now() - this.started);
      await new Promise(requestAnimationFrame);
    }
    this.running = null;
  }
}

export { Preview, frameAt, hasPreview };
