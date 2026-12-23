// A card whose entity is unavailable goes grey with a red outline, on every tab. Wraps the cards' update so it
// works for Mushroom's Lit cards and our own frog-bar-card alike
const CARDS = [
  "mushroom-template-card",
  "mushroom-entity-card",
  "mushroom-light-card",
  "mushroom-cover-card",
  "mushroom-climate-card",
  "mushroom-media-player-card",
  "mushroom-select-card",
  "mushroom-number-card",
  "mushroom-fan-card",
  "mushroom-vacuum-card",
  "mushroom-lock-card",
  "mushroom-alarm-control-panel-card",
  "frog-bar-card",
];

function mark(card) {
  const config = card._config || card.config;
  const hass = card.hass || card._hass;
  const haCard = card.shadowRoot?.querySelector("ha-card") || card.querySelector?.("ha-card");
  if (!config?.entity || !hass || !haCard) return;
  const unavailable = hass.states[config.entity]?.state === "unavailable";
  if (unavailable === (haCard.dataset.unavailable === "1")) return;
  haCard.dataset.unavailable = unavailable ? "1" : "";
  haCard.style.outline = unavailable ? "2px solid var(--red-color, #db4437)" : "";
  haCard.style.outlineOffset = unavailable ? "-2px" : "";
  haCard.style.filter = unavailable ? "grayscale(1)" : "";
}

for (const tag of CARDS) {
  customElements.whenDefined(tag).then((element) => {
    const proto = element.prototype;
    if (proto.__frogUnavailable) return;
    proto.__frogUnavailable = true;
    if (typeof proto.updated === "function" || tag.startsWith("mushroom-")) {
      const updated = proto.updated;
      proto.updated = function (changed) {
        if (updated) updated.call(this, changed);
        mark(this);
      };
    } else {
      // A plain HTMLElement card: after each hass update
      const descriptor = Object.getOwnPropertyDescriptor(proto, "hass");
      if (!descriptor?.set) return;
      Object.defineProperty(proto, "hass", {
        ...descriptor,
        set(hass) {
          descriptor.set.call(this, hass);
          requestAnimationFrame(() => mark(this));
        },
      });
    }
  });
}
