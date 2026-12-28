// The robot vacuum's map: a tap on a room adds it to the areas of the Start button or drops it, like the area buttons
// (script.robot_plan_toggle_area). The picked rooms keep their colour and show their place in the cleaning order.
// A tap away from the rooms opens the map's details. Loaded by frontend.extra_module_url in configuration.yaml
//   type: custom:frog-robot-map
//   entity: image.roborock_qrevo_5ae_map
//   vacuum: vacuum.roborock_qrevo_5ae
//   areas: input_text.robot_plan_start_areas
//   plan: start
//   rooms: [living_room, bedroom]         (the area keys the script knows, a key is the room's name in the Roborock app)
// The integration gives no room outlines, but it paints each room in the flat colour of its number, so the colour under
// the tap tells the room. This also works after the map grows or is cropped

// ROOM_COLORS of vacuum-map-parser-base, the library that draws the map. After 16 they repeat
const PALETTE = [
  [240, 178, 122], [133, 193, 233], [217, 136, 128], [52, 152, 219], [205, 97, 85], [243, 156, 18], [88, 214, 141], [245, 176, 65],
  [252, 212, 81], [72, 201, 176], [84, 153, 199], [133, 193, 233], [245, 176, 65], [82, 190, 128], [72, 201, 176], [165, 105, 189],
];
// Beds, sofas and the robot's path aren't in the room's colour, so the nearest room counts, up to this share of the width
const REACH = 0.07;
const DIMMED = 70;

const colorKey = (red, green, blue) => (red << 16) | (green << 8) | blue;

// {colour: area key} of the map's rooms. Two rooms in the same colour can't be told apart, so neither is there
const roomColors = (rooms, allowed) => {
  const colors = new Map();
  for (const [id, name] of Object.entries(rooms)) {
    const color = colorKey(...PALETTE[(Number(id) - 1) % PALETTE.length]);
    const key = name.trim().toLowerCase().replace(/\s+/g, "_");
    colors.set(color, colors.has(color) || !allowed.includes(key) ? null : key);
  }
  return new Map([...colors].filter(([, key]) => key));
};

// The room of each pixel, as its place in keys + 1, 0 is no room
const roomPixels = ({ data, width, height }, colors) => {
  const keys = [...colors.values()];
  const numbers = new Map([...colors.keys()].map((color, index) => [color, index + 1]));
  const pixels = new Uint8Array(width * height);
  for (let i = 0; i < pixels.length; i++) {
    if (data[i * 4 + 3] === 255) pixels[i] = numbers.get(colorKey(data[i * 4], data[i * 4 + 1], data[i * 4 + 2])) || 0;
  }
  return { pixels, keys, width, height };
};

const nearest = ({ pixels, width, height }, x, y, reach, matches) => {
  let best = null;
  let bestDistance = reach * reach;
  for (let row = Math.max(0, Math.ceil(y - reach)); row <= Math.min(height - 1, y + reach); row++) {
    for (let column = Math.max(0, Math.ceil(x - reach)); column <= Math.min(width - 1, x + reach); column++) {
      const distance = (column - x) ** 2 + (row - y) ** 2;
      if (distance <= bestDistance && matches(pixels[row * width + column])) {
        best = { x: column, y: row, room: pixels[row * width + column] };
        bestDistance = distance;
      }
    }
  }
  return best;
};

const roomAt = (map, x, y) => map.keys[nearest(map, Math.floor(x), Math.floor(y), map.width * REACH, (room) => room > 0)?.room - 1];

// Where the room's number goes: its own pixel closest to its middle, as an L-shaped room's middle can be outside it
const roomMiddles = (map) => {
  const sums = map.keys.map(() => ({ x: 0, y: 0, count: 0 }));
  map.pixels.forEach((room, index) => {
    if (!room) return;
    const sum = sums[room - 1];
    sum.x += index % map.width;
    sum.y += Math.floor(index / map.width);
    sum.count += 1;
  });
  const middles = {};
  sums.forEach(({ x, y, count }, index) => {
    if (count) middles[map.keys[index]] = nearest(map, Math.round(x / count), Math.round(y / count), map.width, (room) => room === index + 1);
  });
  return middles;
};

const pickedAreas = (state) => (!state || ["", "unknown", "unavailable"].includes(state.state) ? [] : state.state.split(","));

class FrogRobotMap extends HTMLElement {
  setConfig(config) {
    for (const name of ["entity", "vacuum", "areas", "plan", "rooms"]) if (!config[name]) throw new Error(`${name} is required`);
    this.config = config;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>
      ha-card { overflow: hidden; }
      .map { position: relative; cursor: pointer; -webkit-tap-highlight-color: transparent; }
      canvas { display: block; width: 100%; }
      .number { position: absolute; transform: translate(-50%, -50%); width: 26px; height: 26px; border-radius: 50%; display: flex; align-items: center;
        justify-content: center; font-size: 14px; font-weight: 700; color: #fff; background: var(--blue-color, #2196f3); border: 2px solid #fff; box-sizing: border-box;
        pointer-events: none; }
    </style><ha-card><div class="map"><canvas role="img" aria-label="Robot vacuum map, tap a room to pick it"></canvas><div class="numbers"></div></div></ha-card>`;
    this.canvas = this.shadowRoot.querySelector("canvas");
    this.canvas.addEventListener("click", (event) => this.tap(event));
  }

  set hass(hass) {
    this._hass = hass;
    const image = hass.states[this.config.entity];
    // The state is the time of the picture, the access token in its URL changes on its own
    if (image?.attributes.entity_picture && image.state !== this.shown) {
      this.shown = image.state;
      this.load(image);
    }
    const areas = hass.states[this.config.areas]?.state;
    if (areas !== this.drawnAreas) this.draw();
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: "full" };
  }

  async colors() {
    if (!this.roomColors) {
      const { config } = this;
      const result = await this._hass.callWS({
        type: "call_service", domain: "roborock", service: "get_maps", target: { entity_id: config.vacuum }, return_response: true,
      });
      this.roomColors = roomColors(result.response[config.vacuum].maps[0].rooms, config.rooms);
    }
    return this.roomColors;
  }

  async load({ state, attributes }) {
    const picture = new Image();
    const url = attributes.entity_picture;
    picture.src = this._hass.hassUrl(`${url}${url.includes("?") ? "&" : "?"}state=${encodeURIComponent(state)}`);
    try {
      await picture.decode();
    } catch {
      // The next state of the entity loads it again
      if (this.shown === state) this.shown = null;
      return;
    }
    // Without the rooms (the robot is offline) it is still a map
    const colors = await this.colors().catch(() => new Map());
    if (this.shown !== state) return;
    this.canvas.width = picture.naturalWidth;
    this.canvas.height = picture.naturalHeight;
    this.context = this.canvas.getContext("2d", { willReadFrequently: true });
    this.context.drawImage(picture, 0, 0);
    this.picture = this.context.getImageData(0, 0, this.canvas.width, this.canvas.height);
    this.map = roomPixels(this.picture, colors);
    this.middles = roomMiddles(this.map);
    this.draw();
  }

  draw() {
    if (!this.map) return;
    const state = this._hass.states[this.config.areas];
    this.drawnAreas = state?.state;
    const areas = pickedAreas(state);
    const { keys, pixels, width, height } = this.map;
    const dimmed = keys.map((key) => !areas.includes(key));
    const picture = new ImageData(new Uint8ClampedArray(this.picture.data), width, height);
    if (dimmed.includes(false)) {
      pixels.forEach((room, index) => {
        if (room && dimmed[room - 1]) picture.data[index * 4 + 3] = DIMMED;
      });
    }
    this.context.putImageData(picture, 0, 0);
    this.shadowRoot.querySelector(".numbers").innerHTML = areas
      .map((key, index) => ({ middle: this.middles[key], number: index + 1 }))
      .filter(({ middle }) => middle)
      .map(({ middle, number }) => `<div class="number" style="left:${(middle.x / width) * 100}%;top:${(middle.y / height) * 100}%">${number}</div>`)
      .join("");
  }

  tap(event) {
    const box = this.canvas.getBoundingClientRect();
    const scale = this.canvas.width / box.width;
    const key = this.map && roomAt(this.map, (event.clientX - box.left) * scale, (event.clientY - box.top) * scale);
    if (key) {
      // HA shows the error itself
      this._hass.callService("script", "robot_plan_toggle_area", { plan: this.config.plan, key }).catch(() => {});
    } else {
      this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: this.config.entity } }));
    }
  }
}

// Once HA has started, like in notification-settings.js: an element defined earlier isn't found until a reload
Promise.race([customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(
  () => window.customElements.get("frog-robot-map") || window.customElements.define("frog-robot-map", FrogRobotMap)
);
