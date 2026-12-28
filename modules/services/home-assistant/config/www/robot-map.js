// The robot vacuum's map picture and its place in the robot's coordinates, for robot-map-card.js and robot-errors-card.js.
// They import it with a ?v=, bump it there after a change here, and the cards' own ?v= in configuration.yaml
// The integration doesn't give the picture's place in the robot's coordinates either. The docked robot does: roborock.get_vacuum_current_position
// has it in mm and the picture has its circle. The result is kept in the browser for when the robot is away

// ROOM_COLORS of vacuum-map-parser-base, the library that draws the map. After 16 they repeat
const PALETTE = [
  [240, 178, 122], [133, 193, 233], [217, 136, 128], [52, 152, 219], [205, 97, 85], [243, 156, 18], [88, 214, 141], [245, 176, 65],
  [252, 212, 81], [72, 201, 176], [84, 153, 199], [133, 193, 233], [245, 176, 65], [82, 190, 128], [72, 201, 176], [165, 105, 189],
];
// The integration draws 4 pixels for each 50 mm
const PIXELS_PER_MM = 4 / 50;
// The robot's circle and, for a docked robot, how far from its middle the dock's circle can reach
const ROBOT_SIZE = [40, 60];
const DOCK_REACH = 42;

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

// A card with the map: the subclass has config (entity, vacuum, rooms), this.canvas, draw() and drawKey(), which changes when
// it has to draw again. this.picture is the map's pixels, this.map its rooms, this.origin the robot's 0, 0 on it or nothing
class RobotMapElement extends HTMLElement {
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

  placed() {
    this.draw();
  }

  async ask(service) {
    const { vacuum } = this.config;
    const result = await this._hass.callWS({ type: "call_service", domain: "roborock", service, target: { entity_id: vacuum }, return_response: true });
    return result.response[vacuum];
  }

  async colors() {
    this.roomColors ||= roomColors((await this.ask("get_maps")).maps[0].rooms, this.config.rooms || []);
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
    this.placed();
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
    this.placed();
    this.align();
  }
}

// Once HA has started, like in notification-settings.js: an element defined earlier isn't found until a reload
const defineWhenReady = (name, element) =>
  Promise.race([customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(
    () => window.customElements.get(name) || window.customElements.define(name, element)
  );

export { PIXELS_PER_MM, RobotMapElement, colorKey, defineWhenReady, dockedRobot, originOf, roomColors, roomPixels };
