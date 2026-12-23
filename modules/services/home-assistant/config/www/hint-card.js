// A heading and/or labels with a "?" that shows a hint on hover, keyboard focus or tap.
// Loaded by frontend.extra_module_url in configuration.yaml. HA has no card with a tooltip.
//   type: custom:frog-hint-card
//   heading: Prices        (optional, with icon and hint)
//   items:                 (optional, a row of labels)
//     - label: Per kWh
//       hint: Text of the hint
// Or any other card with a "?" in its top right corner:
//   type: custom:frog-hint-card
//   hint: Text of the hint
//   card: (the card config)
const GAP = 8;
const WIDTH = 320;

class FrogHintCard extends HTMLElement {
  setConfig(config) {
    this.config = config;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.render();
  }

  set hass(hass) {
    this._hass = hass;
    if (this.card) this.card.hass = hass;
  }

  getCardSize() {
    return 1;
  }

  getGridOptions() {
    return this.config.card ? this.config.card.grid_options || { columns: 12, rows: "auto" } : { columns: "full", rows: "auto" };
  }

  render() {
    const { heading, icon, hint, items = [] } = this.config;
    const root = this.shadowRoot;
    root.innerHTML = `<style>
      .row { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 16px; min-height: 28px; }
      .entry { display: inline-flex; align-items: center; gap: 6px; color: var(--primary-text-color); font-size: 14px; }
      .heading { font-size: 16px; font-weight: 500; }
      ha-icon { --mdc-icon-size: 16px; color: var(--secondary-text-color); }
      button {
        all: unset; width: 18px; height: 18px; border-radius: 50%; text-align: center; font-size: 12px; line-height: 18px;
        cursor: help; color: var(--text-primary-color, #fff); background: var(--primary-color);
      }
      button:focus-visible { outline: 2px solid var(--primary-text-color); }
      :host(.wrap) { display: block; position: relative; height: 100%; }
      .corner { position: absolute; top: 6px; right: 6px; z-index: 1; }
      .tip {
        display: none; position: fixed; z-index: 1000; box-sizing: border-box; padding: 10px 12px; border-radius: 8px;
        max-width: min(${WIDTH}px, calc(100vw - ${2 * GAP}px)); white-space: pre-line; font-size: 13px; line-height: 1.4;
        color: var(--primary-text-color); background: var(--card-background-color, #222);
        border: 1px solid var(--divider-color); box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4);
      }
    </style><div class="row"></div><div class="tip" role="tooltip"></div>`;
    this.classList.toggle("wrap", !!this.config.card);
    if (this.config.card) return this.renderCard();
    const row = root.querySelector(".row");
    if (heading) row.append(this.entry(heading, hint, icon, "heading"));
    for (const item of items) row.append(this.entry(item.label, item.hint));
  }

  async renderCard() {
    const config = this.config;
    const helpers = await window.loadCardHelpers();
    if (this.config !== config) return;
    const card = helpers.createCardElement(config.card);
    card.style.display = "block";
    card.style.height = "100%";
    // A custom card that wasn't loaded yet comes as an error card, and asks to be built again once it is
    card.addEventListener("ll-rebuild", (event) => {
      event.stopPropagation();
      this.render();
    });
    if (this._hass) card.hass = this._hass;
    this.card = card;
    const row = this.shadowRoot.querySelector(".row");
    row.replaceWith(card);
    const button = this.button(this.config.card.primary || "this card", config.hint);
    button.classList.add("corner");
    card.after(button);
  }

  entry(label, hint, icon, className = "") {
    const entry = document.createElement("span");
    entry.className = `entry ${className}`;
    if (icon) {
      const iconElement = document.createElement("ha-icon");
      iconElement.setAttribute("icon", icon);
      entry.append(iconElement);
    }
    entry.append(label);
    if (hint) entry.append(this.button(label, hint));
    return entry;
  }

  button(label, hint) {
    const button = document.createElement("button");
    button.textContent = "?";
    button.setAttribute("aria-label", `About ${label}`);
    button.addEventListener("pointerenter", (event) => {
      if (event.pointerType === "mouse") this.show(button, hint);
    });
    button.addEventListener("pointerleave", (event) => {
      if (event.pointerType === "mouse") this.hide();
    });
    button.addEventListener("focus", () => this.show(button, hint));
    button.addEventListener("blur", () => this.hide());
    // A touch screen has no hover: a tap opens the hint, a second tap closes it
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      if (this.owner === button && event.pointerType !== "mouse") this.hide();
      else this.show(button, hint);
    });
    return button;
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

defineWhenReady("frog-hint-card", FrogHintCard);
