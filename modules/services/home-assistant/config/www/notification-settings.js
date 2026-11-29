// The Notifications tab: who gets each notification, by push and Telegram. Loaded by frontend.extra_module_url in
// configuration.yaml. The rows come from sensor.notification_catalog (custom_templates/notifications.jinja), each
// row writes its own input_text.notification_<id>. script.send_notification reads the same values
//   type: custom:frog-notification-settings
//   catalog: sensor.notification_catalog
const TOKENS = ["push_admin", "push_partner", "push_guest", "telegram_admin", "telegram_partner", "telegram_guest"];
const PEOPLE = [
  ["admin", "Admin", "A"],
  ["partner", "Partner", "P"],
  ["guest", "Guest", "G"],
];
const GAP = 8;
const WIDTH = 320;
const NARROW = 500;

const known = (value) => {
  const picked = String(value ?? "").toLowerCase().split(",").map((token) => token.trim());
  return TOKENS.filter((token) => picked.includes(token));
};

// Same rules as notification_parse in notifications.jinja: none is nobody, a value with no known token
// (empty, unavailable, a typo) is the default, so a broken setting never silences a notification
const usesDefault = (value) => String(value ?? "").trim().toLowerCase() !== "none" && known(value).length === 0;

const parseTokens = (value, fallback) => (usesDefault(value) ? known(fallback) : known(value));

// An empty row is written as none, as an empty value would bring the default back
const writeValue = (tokens) => TOKENS.filter((token) => tokens.includes(token)).join(", ") || "none";

const escape = (text) =>
  String(text).replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char]);

class FrogNotificationSettings extends HTMLElement {
  setConfig(config) {
    if (!config.catalog) throw new Error("catalog is required");
    this.config = config;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.key = null;
  }

  set hass(hass) {
    this._hass = hass;
    // Only a change of the catalogue or of a setting draws again, so an open hint stays open
    const items = this.items();
    const key = JSON.stringify([items, items.map((item) => hass.states[this.helper(item.id)]?.state)]);
    if (key !== this.key) {
      this.key = key;
      this.render(items);
    }
  }

  connectedCallback() {
    this.resize = new ResizeObserver(() => this.classList.toggle("narrow", this.clientWidth < NARROW));
    this.resize.observe(this);
  }

  disconnectedCallback() {
    this.resize?.disconnect();
  }

  getCardSize() {
    return 12;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  items() {
    return this._hass?.states[this.config.catalog]?.attributes.items || [];
  }

  helper(id) {
    return `input_text.notification_${id}`;
  }

  render(items) {
    const root = this.shadowRoot;
    const head = (short) =>
      PEOPLE.map(([, name, letter]) => `<span class="person" title="${name}">${short ? letter : name}</span>`).join("");
    const groups = [...new Set(items.map((item) => item.group))];
    const rows = groups
      .map((group) => {
        const list = items.filter((item) => item.group === group);
        return `<div class="group">${escape(group)}</div>${list.map((item) => this.row(item)).join("")}`;
      })
      .join("");
    root.innerHTML = `<style>
      ha-card { padding: 12px 16px; }
      .grid { display: grid; grid-template-columns: minmax(0, 1fr) repeat(3, 56px) 16px repeat(3, 56px); align-items: center; row-gap: 2px; }
      :host(.narrow) .grid { grid-template-columns: minmax(0, 1fr) repeat(3, 30px) 8px repeat(3, 30px); }
      .channel { grid-column: span 3; text-align: center; font-weight: 500; display: flex; justify-content: center; gap: 4px; }
      .channel ha-icon { --mdc-icon-size: 18px; display: none; }
      :host(.narrow) .channel ha-icon { display: inline-flex; }
      :host(.narrow) .channel .label { display: none; }
      .person { text-align: center; font-size: 12px; color: var(--secondary-text-color); }
      .long { display: contents; }
      .short { display: none; }
      :host(.narrow) .long { display: none; }
      :host(.narrow) .short { display: contents; }
      .group { grid-column: 1 / -1; font-weight: 500; font-size: 15px; margin-top: 14px; padding-bottom: 4px;
        border-bottom: 1px solid var(--divider-color); }
      .title { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; padding: 6px 0; min-width: 0; }
      .default { font-size: 11px; color: var(--secondary-text-color); border: 1px solid var(--divider-color);
        border-radius: 8px; padding: 0 6px; }
      .cell { display: flex; justify-content: center; }
      input { width: 18px; height: 18px; margin: 0; cursor: pointer; accent-color: var(--primary-color); }
      button {
        all: unset; width: 18px; height: 18px; flex: none; border-radius: 50%; text-align: center; font-size: 12px;
        line-height: 18px; cursor: help; color: var(--text-primary-color, #fff); background: var(--primary-color);
      }
      button:focus-visible { outline: 2px solid var(--primary-text-color); }
      .tip {
        display: none; position: fixed; z-index: 1000; box-sizing: border-box; padding: 10px 12px; border-radius: 8px;
        max-width: min(${WIDTH}px, calc(100vw - ${2 * GAP}px)); font-size: 13px; line-height: 1.4;
        color: var(--primary-text-color); background: var(--card-background-color, #222);
        border: 1px solid var(--divider-color); box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4);
      }
    </style><ha-card><div class="grid">
      <span></span>
      <span class="channel"><ha-icon icon="mdi:bell"></ha-icon><span class="label">Push</span></span><span></span>
      <span class="channel"><ha-icon icon="mdi:send"></ha-icon><span class="label">Telegram</span></span>
      <span></span><span class="long">${head(false)}<span></span>${head(false)}</span><span class="short">${head(true)}<span></span>${head(true)}</span>
      ${rows || `<div class="group">No notifications: ${escape(this.config.catalog)} is not loaded</div>`}
    </div></ha-card><div class="tip" role="tooltip"></div>`;
    root.querySelectorAll("button[data-hint]").forEach((button) => this.wireHint(button));
    root.querySelectorAll("input[data-id]").forEach((box) => box.addEventListener("change", () => this.save(box.dataset.id)));
    this.owner = null;
  }

  row(item) {
    const value = this._hass.states[this.helper(item.id)]?.state;
    const tokens = parseTokens(value, item.default);
    const box = (token) =>
      `<span class="cell"><input type="checkbox" data-id="${escape(item.id)}" data-token="${token}"
        aria-label="${escape(item.title)}: ${token.replace("_", " ")}"${tokens.includes(token) ? " checked" : ""}></span>`;
    return `<span class="title">${escape(item.title)}<button data-hint="${escape(item.hint)}" aria-label="About ${escape(item.title)}">?</button>${
      usesDefault(value) ? '<span class="default">default</span>' : ""
    }</span>${TOKENS.slice(0, 3).map(box).join("")}<span></span>${TOKENS.slice(3).map(box).join("")}`;
  }

  save(id) {
    const tokens = [...this.shadowRoot.querySelectorAll(`input[data-id="${id}"]`)].filter((box) => box.checked).map((box) => box.dataset.token);
    this._hass.callService("input_text", "set_value", { entity_id: this.helper(id), value: writeValue(tokens) });
  }

  // Hover with a mouse, a tap on a touch screen (a second tap closes it), or keyboard focus
  wireHint(button) {
    const hint = button.dataset.hint;
    button.addEventListener("pointerenter", (event) => event.pointerType === "mouse" && this.show(button, hint));
    button.addEventListener("pointerleave", (event) => event.pointerType === "mouse" && this.hide());
    button.addEventListener("focus", () => this.show(button, hint));
    button.addEventListener("blur", () => this.hide());
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      if (this.owner === button && event.pointerType !== "mouse") this.hide();
      else this.show(button, hint);
    });
  }

  show(button, hint) {
    const tip = this.shadowRoot.querySelector(".tip");
    tip.textContent = hint;
    tip.style.display = "block";
    this.owner = button;
    const place = button.getBoundingClientRect();
    const size = tip.getBoundingClientRect();
    const left = Math.min(place.left, window.innerWidth - size.width - GAP);
    const below = place.bottom + GAP;
    const top = below + size.height > window.innerHeight ? place.top - size.height - GAP : below;
    tip.style.left = `${Math.max(GAP, left)}px`;
    tip.style.top = `${Math.max(GAP, top)}px`;
  }

  hide() {
    this.shadowRoot.querySelector(".tip").style.display = "none";
    this.owner = null;
  }
}

// HA puts its own registry in place of window.customElements while it starts, and it doesn't see an element
// defined in the browser's registry before that: the card stays "Custom element doesn't exist" until a reload.
// So define it once HA has started (5 s at most)
const defineWhenReady = (name, element) =>
  Promise.race([customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(
    () => window.customElements.get(name) || window.customElements.define(name, element)
  );

defineWhenReady("frog-notification-settings", FrogNotificationSettings);
