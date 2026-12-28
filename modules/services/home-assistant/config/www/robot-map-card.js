// The robot vacuum's map: a tap on a room or a zone adds it to the areas of the Start button or of a scheduled plan, or
// drops it (script.robot_plan_toggle_area). The picked ones keep their colour and show their place in the cleaning order.
// A tap away from the rooms opens the map's details. Loaded by frontend.extra_module_url in configuration.yaml
//   type: custom:frog-robot-map
//   entity: image.roborock_qrevo_5ae_map
//   vacuum: vacuum.roborock_qrevo_5ae
//   areas: input_text.robot_plan_start_areas
//   zones: sensor.robot_vacuum_zones      (its corners attribute: {kitchen: [x1, y1, x2, y2]} in the robot's mm)
//   plan: start                           (or night, out, vacation)
//   color: green                          (optional, a theme colour name for the picked, blue by default)
//   rooms: [living_room, bedroom]         (the area keys the script knows, a key is the room's name in the Roborock app)
// The integration gives no room outlines, but it paints each room in the flat colour of its number, so the colour under
// the tap tells the room. This also works after the map grows or is cropped.
// It doesn't give the picture's place in the robot's coordinates either. The docked robot does: roborock.get_vacuum_current_position
// has it in mm and the picture has its circle. The result is kept in the browser for when the robot is away

// ROOM_COLORS of vacuum-map-parser-base, the library that draws the map. After 16 they repeat
const PALETTE = [
  [240, 178, 122], [133, 193, 233], [217, 136, 128], [52, 152, 219], [205, 97, 85], [243, 156, 18], [88, 214, 141], [245, 176, 65],
  [252, 212, 81], [72, 201, 176], [84, 153, 199], [133, 193, 233], [245, 176, 65], [82, 190, 128], [72, 201, 176], [165, 105, 189],
];
// Beds, sofas and the robot's path aren't in the room's colour, so the nearest room counts, up to this share of the width
const REACH = 0.07;
const DIMMED = 70;
// The integration draws 4 pixels for each 50 mm
const PIXELS_PER_MM = 4 / 50;
// The robot's circle and, for a docked robot, how far from its middle the dock's circle can reach
const ROBOT_SIZE = [40, 60];
const DOCK_REACH = 42;
// A room's number stays this far from the zones, which have their own
const ZONE_MARGIN = 30;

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

// The middle of the docked robot on the picture: only its outline is pure black, only the dock's circle is see-through.
// null when the robot isn't on the dock there, as the picture can be older than the robot's state
const dockedRobot = ({ data, width, height }) => {
  let [left, right, top, bottom] = [Infinity, -Infinity, Infinity, -Infinity];
  const dock = [];
  for (let i = 0; i < width * height; i++) {
    const alpha = data[i * 4 + 3];
    if (!alpha) continue;
    const x = i % width;
    const y = Math.floor(i / width);
    if (alpha === 255 && !data[i * 4] && !data[i * 4 + 1] && !data[i * 4 + 2]) {
      left = Math.min(left, x);
      right = Math.max(right, x);
      top = Math.min(top, y);
      bottom = Math.max(bottom, y);
    } else if (alpha > 100 && alpha < 155) dock.push([x, y]);
  }
  const fits = (size) => size >= ROBOT_SIZE[0] && size <= ROBOT_SIZE[1];
  if (!fits(right - left) || !fits(bottom - top)) return null;
  const robot = { x: (left + right) / 2, y: (top + bottom) / 2 };
  return dock.length && dock.every(([x, y]) => Math.hypot(x - robot.x, y - robot.y) <= DOCK_REACH) ? robot : null;
};

// The picture's pixel of the robot's 0, 0. Its y goes up, the picture's goes down
const originOf = (robot, position) => ({ x: robot.x - position.x * PIXELS_PER_MM, y: robot.y + position.y * PIXELS_PER_MM });

const zoneBoxes = (corners, origin) =>
  Object.entries(corners || {}).map(([key, [x1, y1, x2, y2]]) => ({
    key,
    left: origin.x + Math.min(x1, x2) * PIXELS_PER_MM,
    right: origin.x + Math.max(x1, x2) * PIXELS_PER_MM,
    top: origin.y - Math.max(y1, y2) * PIXELS_PER_MM,
    bottom: origin.y - Math.min(y1, y2) * PIXELS_PER_MM,
  }));

const inside = ({ left, right, top, bottom }, x, y, margin = 0) => x >= left - margin && x <= right + margin && y >= top - margin && y <= bottom + margin;
const middleOf = ({ left, right, top, bottom }) => ({ x: (left + right) / 2, y: (top + bottom) / 2 });

// Zones can overlap, the one with the closer middle wins
const zoneAt = (zones, x, y) => {
  const distance = (zone) => Math.hypot(middleOf(zone).x - x, middleOf(zone).y - y);
  return zones.filter((zone) => inside(zone, x, y)).sort((one, other) => distance(one) - distance(other))[0]?.key;
};

// Without the pixels in and near the zones. A room that is all zones keeps its whole self
const outsideZones = (map, zones) => {
  const pixels = map.pixels.map((room, index) => (room && zones.some((zone) => inside(zone, index % map.width, Math.floor(index / map.width), ZONE_MARGIN)) ? 0 : room));
  const left = new Set(pixels);
  return { ...map, pixels: map.pixels.map((room, index) => (left.has(room) ? pixels[index] : room)) };
};

const pickedAreas = (state) => (!state || ["", "unknown", "unavailable"].includes(state.state) ? [] : state.state.split(","));

class FrogRobotMap extends HTMLElement {
  setConfig(config) {
    for (const name of ["entity", "vacuum", "areas", "zones", "plan", "rooms"]) if (!config[name]) throw new Error(`${name} is required`);
    this.config = config;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    const color = `var(--${config.color || "blue"}-color)`;
    this.shadowRoot.innerHTML = `<style>
      ha-card { overflow: hidden; }
      .map { position: relative; cursor: pointer; -webkit-tap-highlight-color: transparent; }
      canvas { display: block; width: 100%; }
      .number { position: absolute; transform: translate(-50%, -50%); width: 26px; height: 26px; border-radius: 50%; display: flex; align-items: center;
        justify-content: center; font-size: 14px; font-weight: 700; color: #fff; background: ${color}; border: 2px solid #fff; box-sizing: border-box;
        pointer-events: none; }
      .zone { position: absolute; box-sizing: border-box; border: 2px dashed rgba(0, 0, 0, 0.6); border-radius: 6px; pointer-events: none; }
      .zone.picked { border: 2px solid ${color}; background: color-mix(in srgb, ${color} 25%, transparent); }
    </style><ha-card><div class="map"><canvas role="img" aria-label="Robot vacuum map, tap a room or a zone to pick it"></canvas><div class="marks"></div></div></ha-card>`;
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
    const docked = hass.states[this.config.vacuum]?.state === "docked";
    if (docked && !this.docked) this.align();
    this.docked = docked;
    if (this.drawnKey !== this.drawKey()) this.draw();
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: "full" };
  }

  async ask(service) {
    const { vacuum } = this.config;
    const result = await this._hass.callWS({ type: "call_service", domain: "roborock", service, target: { entity_id: vacuum }, return_response: true });
    return result.response[vacuum];
  }

  async colors() {
    this.roomColors ||= roomColors((await this.ask("get_maps")).maps[0].rooms, this.config.rooms);
    return this.roomColors;
  }

  get storageKey() {
    return `frog-robot-map:${this.config.entity}`;
  }

  // The kept place of the picture, only for a picture of the same size
  keptPlace() {
    try {
      const place = JSON.parse(localStorage.getItem(this.storageKey));
      return place?.width === this.map.width && place.height === this.map.height ? place : null;
    } catch {
      return null;
    }
  }

  async align() {
    if (!this.map) return;
    const { map } = this;
    let place = this.keptPlace();
    const robot = this._hass.states[this.config.vacuum]?.state === "docked" ? dockedRobot(this.picture) : null;
    if (robot && (place?.robot.x !== robot.x || place.robot.y !== robot.y)) {
      const position = await this.ask("get_vacuum_current_position").catch(() => null);
      // A newer picture aligns itself
      if (this.map !== map) return;
      if (position) {
        place = { width: map.width, height: map.height, robot, origin: originOf(robot, position) };
        try {
          localStorage.setItem(this.storageKey, JSON.stringify(place));
        } catch {
          // Private windows can refuse it, then it is asked for again next time
        }
      }
    }
    this.origin = place?.origin;
    this.middles = null;
    this.draw();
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
    this.origin = this.keptPlace()?.origin;
    this.middles = null;
    this.draw();
    this.align();
  }

  get corners() {
    return this._hass.states[this.config.zones]?.attributes.corners;
  }

  drawKey() {
    return JSON.stringify([this._hass.states[this.config.areas]?.state, this.corners]);
  }

  draw() {
    if (!this.map) return;
    const key = this.drawKey();
    if (key !== this.drawnKey) this.middles = null;
    this.drawnKey = key;
    this.zones = this.origin ? zoneBoxes(this.corners, this.origin) : [];
    this.middles ||= roomMiddles(outsideZones(this.map, this.zones));
    const areas = pickedAreas(this._hass.states[this.config.areas]);
    const { keys, pixels, width, height } = this.map;
    const pickedZones = this.zones.filter((zone) => areas.includes(zone.key));
    const dimmed = keys.map((room) => !areas.includes(room));
    const picture = new ImageData(new Uint8ClampedArray(this.picture.data), width, height);
    if (pickedZones.length || dimmed.includes(false)) {
      pixels.forEach((room, index) => {
        if (room && dimmed[room - 1] && !pickedZones.some((zone) => inside(zone, index % width, Math.floor(index / width)))) picture.data[index * 4 + 3] = DIMMED;
      });
    }
    this.context.putImageData(picture, 0, 0);
    const across = (x) => `${(x / width) * 100}%`;
    const down = (y) => `${(y / height) * 100}%`;
    const outlines = this.zones.map(({ key: zone, left, right, top, bottom }) =>
      `<div class="zone${areas.includes(zone) ? " picked" : ""}" style="left:${across(left)};top:${down(top)};width:${across(right - left)};height:${down(bottom - top)}"></div>`);
    const middles = { ...this.middles, ...Object.fromEntries(this.zones.map((zone) => [zone.key, middleOf(zone)])) };
    const numbers = areas.map((area, index) =>
      middles[area] ? `<div class="number" style="left:${across(middles[area].x)};top:${down(middles[area].y)}">${index + 1}</div>` : "");
    this.shadowRoot.querySelector(".marks").innerHTML = [...outlines, ...numbers].join("");
  }

  tap(event) {
    const box = this.canvas.getBoundingClientRect();
    const scale = this.canvas.width / box.width;
    const [x, y] = [(event.clientX - box.left) * scale, (event.clientY - box.top) * scale];
    const key = this.map && (zoneAt(this.zones, x, y) || roomAt(this.map, x, y));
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
