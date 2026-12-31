// The log of the notifications HA sent, newest first, in the History pop-up of the Notifications tab. Loaded by
// frontend.extra_module_url in configuration.yaml. script.send_notification writes it to sensor.notification_history
// (packages/notifications.yaml), the names come from the catalogue. A tap on a row shows its parameters
//   type: custom:frog-notification-history
//   entity: sensor.notification_history
//   catalog: sensor.notification_catalog
const RECIPIENTS = {
  push_admin: "Push · Admin",
  push_partner: "Push · Partner",
  push_guest: "Push · Guest",
  telegram_admin: "Telegram · Admin",
  telegram_partner: "Telegram · Partner",
  telegram_guest: "Telegram · Guest",
  satellite: "Satellite1",
  satellite_inbox: "Satellite1 inbox",
};
const SIGNS = { satellite_light: "Satellite light", cube: "Cube", tree: "Tree", balcony: "Balcony lights" };

const escape = (text) =>
  String(text ?? "").replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char]);

const two = (value) => String(value).padStart(2, "0");
const timeText = (date) => `${two(date.getHours())}:${two(date.getMinutes())}:${two(date.getSeconds())}`;
const dayText = (date) => `${two(date.getDate())}.${two(date.getMonth() + 1)}.${date.getFullYear()}`;

// "Device offline: Fridge", or the id when the catalogue doesn't know it
const nameOf = (entry, catalog) => {
  const item = catalog.find((row) => row.id === entry.id);
  const child = entry.key ? item?.children?.find((row) => row.key === entry.key)?.title || entry.key : "";
  return `${item?.title || entry.id}${child ? `: ${child}` : ""}`;
};

const signText = (kind, sign) =>
  `${SIGNS[kind]}: ${String(sign.preset).replace(/_/g, " ")}, ${sign.duration === "while" ? "while the event runs" : `${sign.duration} s`}`;

const signsOf = (entry) => Object.keys(SIGNS).filter((kind) => entry[kind]?.preset);

const isEmpty = (value) =>
  value === null || value === undefined || value === "" || value === false || (typeof value === "object" && !Object.keys(value).length);

// [name, value] of everything that was passed or set, without the empty ones
const parametersOf = (entry) =>
  [
    ["ID", entry.id],
    ["Key", entry.key],
    ...signsOf(entry).map((kind) => ["Sign", signText(kind, entry[kind])]),
    ["Push options", entry.push],
    ["Reply runs", entry.reply_script],
    ["Only who is home", entry.home_only],
    ["Skipped, away", (entry.away || []).join(", ")],
    ["Event", entry.ongoing],
  ]
    .filter(([, value]) => !isEmpty(value))
    .map(([name, value]) => [name, value === true ? "yes" : typeof value === "object" ? JSON.stringify(value) : String(value)]);

const matches = (entry, name, query) =>
  !query || [name, entry.title, entry.message, entry.id, entry.key].some((text) => String(text ?? "").toLowerCase().includes(query.toLowerCase()));

const rowHtml = (entry, name, open) => {
  const chips = [...(entry.recipients || []).map((token) => RECIPIENTS[token] || token), ...signsOf(entry).map((kind) => SIGNS[kind])];
  const parameters = parametersOf(entry).map(([key, value]) => `<dt>${escape(key)}</dt><dd>${escape(value)}</dd>`).join("");
  return `<details data-time="${escape(entry.time)}"${open ? " open" : ""}><summary>
    <span class="time">${timeText(new Date(entry.time))}</span>
    <span class="body"><span class="name">${escape(name)}</span><span class="title">${escape(entry.title)}</span>
      <span class="message">${escape(entry.message)}</span>
      <span class="chips">${chips.map((chip) => `<i>${escape(chip)}</i>`).join("")}</span></span>
  </summary><dl>${parameters}</dl></details>`;
};

const listHtml = (items, catalog, query, open) => {
  let day = "";
  let html = "";
  for (const entry of items) {
    const name = nameOf(entry, catalog);
    if (!matches(entry, name, query)) continue;
    const date = dayText(new Date(entry.time));
    if (date !== day) html += `<h3>${(day = date)}</h3>`;
    html += rowHtml(entry, name, open.has(entry.time));
  }
  return html || `<p>${items.length ? "Nothing found" : "Nothing sent since the log was added"}</p>`;
};

class FrogNotificationHistory extends HTMLElement {
  setConfig(config) {
    if (!config.entity || !config.catalog) throw new Error("entity and catalog are required");
    this.config = config;
    this.query = "";
    this.open = new Set();
    if (this.shadowRoot) return;
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `<style>
      ha-card { padding: 12px 16px; }
      input { width: 100%; box-sizing: border-box; padding: 8px 12px; border-radius: 10px; border: 1px solid var(--divider-color);
        background: var(--card-background-color); color: var(--primary-text-color); font: inherit; }
      h3 { margin: 16px 0 4px; font-size: 13px; font-weight: 500; color: var(--secondary-text-color); }
      p { color: var(--secondary-text-color); }
      details { border-top: 1px solid var(--divider-color); }
      summary { display: flex; gap: 12px; padding: 8px 0; cursor: pointer; list-style: none; }
      summary::-webkit-details-marker { display: none; }
      .time { flex: none; font-variant-numeric: tabular-nums; color: var(--secondary-text-color); font-size: 13px; line-height: 20px; }
      .body { min-width: 0; display: flex; flex-direction: column; gap: 2px; overflow-wrap: anywhere; }
      .name { font-size: 12px; color: var(--secondary-text-color); line-height: 20px; }
      .title { font-weight: 500; }
      .message { font-size: 14px; white-space: pre-line; }
      .chips { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }
      .chips i { font-style: normal; font-size: 11px; padding: 1px 8px; border-radius: 10px; background: var(--divider-color); }
      dl { display: grid; grid-template-columns: max-content 1fr; gap: 2px 12px; margin: 0 0 12px; font-size: 12px; }
      dt { color: var(--secondary-text-color); }
      dd { margin: 0; overflow-wrap: anywhere; }
    </style><ha-card><input type="search" placeholder="Search" aria-label="Search"><div class="list"></div></ha-card>`;
    root.querySelector("input").addEventListener("input", (event) => {
      this.query = event.target.value.trim();
      this.render();
    });
    // toggle doesn't bubble
    root.querySelector(".list").addEventListener(
      "toggle",
      (event) => this.open[event.target.open ? "add" : "delete"](event.target.dataset.time),
      true
    );
  }

  set hass(hass) {
    const changed = [this.config.entity, this.config.catalog].some((id) => hass.states[id] !== this._hass?.states[id]);
    this._hass = hass;
    if (changed || !this.drawn) this.render();
  }

  getCardSize() {
    return 10;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  render() {
    if (!this._hass) return;
    const items = (id) => this._hass.states[id]?.attributes.items || [];
    this.shadowRoot.querySelector(".list").innerHTML = listHtml(items(this.config.entity), items(this.config.catalog), this.query, this.open);
    this.drawn = true;
  }
}

// Once HA has started, like in notification-settings.js: an element defined earlier isn't found until a reload
Promise.race([customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(
  () =>
    window.customElements.get("frog-notification-history") || window.customElements.define("frog-notification-history", FrogNotificationHistory)
);
