// The robot vacuum's errors: a heat map of where they happened and the log under it, in the Errors pop-up. Loaded by
// frontend.extra_module_url in configuration.yaml. automations/robot_vacuum.yaml writes them to sensor.robot_vacuum_errors
//   type: custom:frog-robot-errors
//   entity: image.roborock_qrevo_5ae_map
//   vacuum: vacuum.roborock_qrevo_5ae
//   log: sensor.robot_vacuum_errors     items: {time, error, room, seconds, x, y, map}, newest first, x and y in the robot's mm
//   error: sensor.roborock_qrevo_5ae_vacuum_error     its states name the errors
//   map: select.roborock_qrevo_5ae_selected_map
// An error at the dock and one from before the positions were saved has no place, it is only in the log
import { PIXELS_PER_MM, RobotMapElement, defineWhenReady } from "./robot-map.js?v=1";

const DAY = 86400000;
const PERIODS = { Month: 30, "3 months": 91, All: Infinity };
// The same error again this soon and this near is one incident
const SAME_TIME = 5 * 60000;
const SAME_PLACE = 500;
// A spot's size, and how near a tap has to be
const SPOT = 450;
const TAP = 500;
// One incident is a clear spot, five in one place are the hottest
const HEAT = 0.4;
const RAMP = [[0, 255, 214, 10], [0.45, 255, 140, 0], [1, 214, 20, 20]];

const escape = (text) => String(text ?? "").replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char]);
const placed = (entry) => Number.isFinite(entry.x) && Number.isFinite(entry.y);
const apart = (one, other) => Math.hypot(one.x - other.x, one.y - other.y);

// The log's entries as incidents, newest first. seconds is from the first error to the end of the last one, empty while it lasts
function incidents(items) {
  const list = [];
  for (const item of [...items].sort((one, other) => Date.parse(one.time) - Date.parse(other.time))) {
    const start = Date.parse(item.time);
    const end = Number.isFinite(item.seconds) ? start + item.seconds * 1000 : null;
    const last = list.findLast((incident) => incident.error === item.error);
    const near = last && (!placed(last) || !placed(item) || apart(last, item) <= SAME_PLACE) && last.room === item.room;
    if (near && start - (last.end ?? last.latest) <= SAME_TIME) {
      Object.assign(last, { latest: start, end, count: last.count + 1 });
      if (!placed(last) && placed(item)) Object.assign(last, { x: item.x, y: item.y, map: item.map });
    } else list.push({ ...item, start, latest: start, end, count: 1 });
  }
  return list.reverse();
}

function lastedText(incident) {
  if (incident.end === null) return "";
  const seconds = Math.max(1, Math.round((incident.end - incident.start) / 1000));
  if (seconds < 60) return `${seconds} s`;
  const minutes = Math.round(seconds / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h${minutes % 60 ? ` ${minutes % 60} min` : ""}`;
}

const two = (value) => String(value).padStart(2, "0");
const timeText = (date) => `${two(date.getDate())}.${two(date.getMonth() + 1)}.${date.getFullYear()} ${two(date.getHours())}:${two(date.getMinutes())}`;

// The colour and the opacity of a pixel for its heat from 0 to 1
function heatColor(heat) {
  const next = RAMP.findIndex(([at]) => at >= heat);
  const [from, to] = [RAMP[Math.max(0, next - 1)], RAMP[next]];
  const share = to[0] === from[0] ? 0 : (heat - from[0]) / (to[0] - from[0]);
  return [1, 2, 3].map((part) => Math.round(from[part] + (to[part] - from[part]) * share)).concat(Math.round(255 * Math.min(0.85, heat * 1.7)));
}

// RGBA of the heat over a picture. Spots add up where they overlap
function heatPixels(spots, width, height, radius) {
  const heat = new Float32Array(width * height);
  for (const { x, y } of spots) {
    for (let row = Math.max(0, Math.ceil(y - radius)); row <= Math.min(height - 1, y + radius); row++) {
      for (let column = Math.max(0, Math.ceil(x - radius)); column <= Math.min(width - 1, x + radius); column++) {
        const share = 1 - ((column - x) ** 2 + (row - y) ** 2) / radius ** 2;
        if (share > 0) heat[row * width + column] += HEAT * share * share;
      }
    }
  }
  const pixels = new Uint8ClampedArray(width * height * 4);
  heat.forEach((value, index) => value && pixels.set(heatColor(Math.min(1, value)), index * 4));
  return pixels;
}

class FrogRobotErrors extends RobotMapElement {
  setConfig(config) {
    for (const name of ["entity", "vacuum", "log", "error", "map"]) if (!config[name]) throw new Error(`${name} is required`);
    this.config = config;
    this.period ??= "Month";
    if (this.shadowRoot) return;
    this.attachShadow({ mode: "open" }).innerHTML = `<style>
      ha-card { padding: 12px; }
      .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
      button { font: inherit; color: var(--primary-text-color); }
      .chips button { font-size: 13px; padding: 6px 12px; border-radius: 16px; border: 1px solid var(--divider-color); background: none; cursor: pointer; }
      .chips button[aria-pressed="true"] { border-color: var(--red-color); background: color-mix(in srgb, var(--red-color) 18%, transparent); }
      .map { position: relative; cursor: pointer; }
      .map[hidden] { display: none; }
      canvas { display: block; width: 100%; }
      .dot { position: absolute; width: 5px; height: 5px; transform: translate(-50%, -50%); border-radius: 50%; box-sizing: border-box;
        background: #5c0a0a; pointer-events: none; }
      .dot.on { width: 22px; height: 22px; background: var(--red-color); border: 3px solid #fff; box-shadow: 0 0 0 3px var(--red-color); z-index: 1; }
      .note { margin: 8px 0; font-size: 13px; color: var(--secondary-text-color); }
      .log { margin: 0; padding: 0; list-style: none; }
      .log button { width: 100%; display: grid; grid-template-columns: 1fr auto; gap: 2px 12px; padding: 10px 4px; text-align: left; border: 0;
        border-top: 1px solid var(--divider-color); background: none; }
      .log button.place { cursor: pointer; }
      .log button.on { background: color-mix(in srgb, var(--red-color) 14%, transparent); }
      .name { font-weight: 500; }
      .detail, .time { font-size: 13px; color: var(--secondary-text-color); }
      .time { font-variant-numeric: tabular-nums; }
      button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
    </style><ha-card><div class="chips periods"></div><div class="chips types"></div>
      <div class="map" hidden><canvas role="img" aria-label="Map of the robot vacuum's errors"></canvas><div class="dots"></div></div>
      <div class="note" role="status"></div><ul class="log"></ul></ha-card>`;
    this.canvas = this.shadowRoot.querySelector("canvas");
    this.canvas.addEventListener("click", (event) => this.tap(event));
    this.shadowRoot.addEventListener("click", (event) => {
      const { period, type, time, all } = event.target.closest?.("button")?.dataset ?? {};
      if (period) Object.assign(this, { period, near: null });
      else if (type !== undefined) Object.assign(this, { type: type || null, near: null });
      else if (all) this.near = null;
      else if (time) this.select(time);
      else return;
      this.draw();
    });
  }

  getCardSize() {
    return 12;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  drawKey() {
    return this._hass.states[this.config.log]?.last_updated ?? "none";
  }

  nameOf(error) {
    const state = this._hass.states[this.config.error];
    const name = state && this._hass.formatEntityState?.(state, error);
    return name && name !== error ? name : error.replace(/_/g, " ").replace(/^./, (letter) => letter.toUpperCase());
  }

  select(time) {
    this.selected = this.selected === time ? null : time;
    if (this.selected && this.spots.some((spot) => spot.incident.time === time)) this.canvas.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  draw() {
    this.drawnKey = this.drawKey();
    const all = incidents(this._hass.states[this.config.log]?.attributes.items ?? []);
    const inPeriod = all.filter((incident) => Date.now() - incident.start <= PERIODS[this.period] * DAY);
    const counts = new Map();
    for (const { error } of inPeriod) counts.set(error, (counts.get(error) ?? 0) + 1);
    if (!counts.has(this.type)) this.type = null;
    const shown = inPeriod.filter((incident) => !this.type || incident.error === this.type);
    const chip = (data, name, on) => `<button ${data} aria-pressed="${on}">${escape(name)}</button>`;
    this.part(".periods").innerHTML = Object.keys(PERIODS).map((name) => chip(`data-period="${name}"`, name, name === this.period)).join("");
    this.part(".types").innerHTML = counts.size < 2 ? "" : chip('data-type=""', `All ${inPeriod.length}`, !this.type)
      + [...counts].sort((one, other) => other[1] - one[1]).map(([error, count]) => chip(`data-type="${escape(error)}"`, `${this.nameOf(error)} ${count}`, error === this.type)).join("");
    this.drawMap(shown);
    const listed = this.near ? shown.filter((incident) => this.near.includes(incident.time)) : shown;
    this.part(".log").innerHTML = listed.map((incident) => this.row(incident)).join("");
    this.part(".note").innerHTML = this.noteText(shown, listed);
  }

  part(selector) {
    return this.shadowRoot.querySelector(selector);
  }

  drawMap(shown) {
    const name = this._hass.states[this.config.map]?.state;
    this.onMap = shown.filter((incident) => placed(incident) && (!incident.map || incident.map === name));
    this.spots = !this.map || !this.origin ? [] : this.onMap.map((incident) => ({
      incident, x: this.origin.x + incident.x * PIXELS_PER_MM, y: this.origin.y - incident.y * PIXELS_PER_MM,
    }));
    this.part(".map").hidden = !this.map;
    if (!this.map) return;
    const { width, height } = this.map;
    // The map a bit paler, so the heat stands out
    const picture = new Uint8ClampedArray(this.picture.data);
    for (let i = 3; i < picture.length; i += 4) picture[i] *= 0.55;
    this.context.putImageData(new ImageData(picture, width, height), 0, 0);
    if (this.spots.length) {
      this.heat ??= document.createElement("canvas");
      Object.assign(this.heat, { width, height });
      this.heat.getContext("2d").putImageData(new ImageData(heatPixels(this.spots, width, height, SPOT * PIXELS_PER_MM), width, height), 0, 0);
      this.context.drawImage(this.heat, 0, 0);
    }
    this.part(".dots").innerHTML = this.spots.map(({ incident, x, y }) =>
      `<div class="dot${incident.time === this.selected ? " on" : ""}" style="left:${(x / width) * 100}%;top:${(y / height) * 100}%"></div>`).join("");
  }

  noteText(shown, listed) {
    if (!shown.length) return "No errors in this time";
    if (this.near) return `${listed.length} at this place <button data-all="1">Show all</button>`;
    if (this.map && this.onMap.length && !this.origin) return "The spots show once the robot is on its dock";
    const without = shown.length - this.onMap.length;
    return without ? `${this.onMap.length} of ${shown.length} on the map. Errors at the dock and ones before 28.12.2026 have no place` : "";
  }

  row(incident) {
    const lasted = lastedText(incident);
    const details = [incident.room, lasted, incident.count > 1 && `${incident.count} times`].filter(Boolean).join(" · ");
    const place = this.spots.some((spot) => spot.incident === incident);
    return `<li><button data-time="${escape(incident.time)}" class="${place ? "place" : ""}${incident.time === this.selected ? " on" : ""}">
      <span class="name">${escape(this.nameOf(incident.error))}</span><span class="time">${timeText(new Date(incident.start))}</span>
      <span class="detail">${escape(details)}</span></button></li>`;
  }

  tap(event) {
    const box = this.canvas.getBoundingClientRect();
    const scale = this.canvas.width / box.width;
    const [x, y] = [(event.clientX - box.left) * scale, (event.clientY - box.top) * scale];
    const near = this.spots.filter((spot) => Math.hypot(spot.x - x, spot.y - y) <= TAP * PIXELS_PER_MM);
    Object.assign(this, { near: near.length ? near.map((spot) => spot.incident.time) : null, selected: null });
    this.draw();
  }
}

defineWhenReady("frog-robot-errors", FrogRobotErrors);

export { heatColor, heatPixels, incidents, lastedText };
