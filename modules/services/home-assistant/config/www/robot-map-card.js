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
// The picture's place in the robot's coordinates is found in robot-map.js
import { RobotMapElement, PIXELS_PER_MM, defineWhenReady } from "./robot-map.js?v=1";

// Beds, sofas and the robot's path aren't in the room's colour, so the nearest room counts, up to this share of the width
const REACH = 0.07;
const DIMMED = 70;
// A room's number stays this far from the zones, which have their own
const ZONE_MARGIN = 30;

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

class FrogRobotMap extends RobotMapElement {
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

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: "full" };
  }

  placed() {
    this.middles = null;
    this.draw();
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

defineWhenReady("frog-robot-map", FrogRobotMap);

export { FrogRobotMap, outsideZones, pickedAreas, roomAt, roomMiddles, zoneAt, zoneBoxes };
