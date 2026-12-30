// The Announce card's tap: a text for the Satellite1 to say now, at a time or after a delay (script.announce).
// Loaded by frontend.extra_module_url in configuration.yaml
//   tap_action:
//     action: fire-dom-event
//     frog_announce: {}
const STYLE = `
  dialog.frog-announce {
    border: none; border-radius: 16px; padding: 24px; width: min(420px, calc(100vw - 32px)); box-sizing: border-box;
    color: var(--primary-text-color); background: var(--card-background-color, #222);
    font-family: var(--paper-font-body1_-_font-family, sans-serif);
  }
  dialog.frog-announce::backdrop { background: rgba(0, 0, 0, 0.5); }
  .frog-announce h2 { margin: 0 0 12px; font-size: 20px; font-weight: 500; }
  .frog-announce textarea, .frog-announce input:not([type="radio"]), .frog-announce select {
    box-sizing: border-box; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--divider-color, #555);
    background: var(--secondary-background-color, #333); color: inherit; font: inherit; font-size: 16px; color-scheme: light dark;
  }
  .frog-announce textarea { width: 100%; min-height: 84px; resize: vertical; }
  .frog-announce .when { display: flex; gap: 4px; margin: 12px 0; padding: 4px; border-radius: 20px; background: var(--secondary-background-color, #333); }
  .frog-announce .when label { flex: 1; cursor: pointer; }
  .frog-announce .when input { position: absolute; opacity: 0; pointer-events: none; }
  .frog-announce .when span { display: block; padding: 8px 4px; border-radius: 16px; text-align: center; font-size: 14px; }
  .frog-announce .when input:checked + span { color: var(--text-primary-color, #fff); background: var(--primary-color); font-weight: 500; }
  .frog-announce .when input:focus-visible + span { outline: 2px solid var(--primary-text-color); }
  .frog-announce .field { display: flex; gap: 8px; }
  .frog-announce .field[hidden] { display: none; }
  .frog-announce .field > * { flex: 1; min-width: 0; }
  .frog-announce .note { min-height: 20px; margin: 8px 0 12px; font-size: 14px; line-height: 1.4; color: var(--secondary-text-color); }
  .frog-announce .note.error { color: var(--error-color); }
  .frog-announce .buttons { display: flex; justify-content: flex-end; gap: 8px; }
  .frog-announce button {
    all: unset; cursor: pointer; padding: 8px 14px; border-radius: 18px; font-size: 14px; font-weight: 500; color: var(--primary-color);
  }
  .frog-announce button[type="submit"] { color: var(--text-primary-color, #fff); background: var(--primary-color); }
  .frog-announce button:disabled { opacity: 0.4; cursor: default; }
  .frog-announce button:focus-visible { outline: 2px solid var(--primary-text-color); }`;

function open(host) {
  const dialog = document.createElement("dialog");
  dialog.className = "frog-announce";
  dialog.innerHTML = `<style>${STYLE}</style>
    <form novalidate>
      <h2>Announce</h2>
      <textarea name="message" maxlength="300" placeholder="What should the Satellite1 say?" aria-label="Text"></textarea>
      <div class="when">
        <label><input type="radio" name="when" value="now" checked><span>Now</span></label>
        <label><input type="radio" name="when" value="at"><span>At a time</span></label>
        <label><input type="radio" name="when" value="after"><span>After a delay</span></label>
      </div>
      <div class="field" data-when="at"><input type="time" name="at" aria-label="Time"></div>
      <div class="field" data-when="after">
        <input type="number" name="delay" min="1" step="1" value="10" inputmode="numeric" aria-label="Delay">
        <select name="unit" aria-label="Unit"><option value="1">minutes</option><option value="60">hours</option></select>
      </div>
      <div class="note" role="status"></div>
      <div class="buttons"><button type="button" value="cancel">Cancel</button><button type="submit">Announce</button></div>
    </form>`;
  const form = dialog.querySelector("form");
  const { message, at, delay, unit } = form.elements;
  const note = dialog.querySelector(".note");
  const submit = dialog.querySelector('[type="submit"]');
  let sending = false;
  const when = () => form.elements.when.value;
  const minutes = () => Number(delay.value) * Number(unit.value);

  const say = (text, error = false) => {
    note.textContent = text;
    note.classList.toggle("error", error);
  };
  const update = () => {
    for (const field of form.querySelectorAll(".field")) field.hidden = field.dataset.when !== when();
    const delayOk = Number.isInteger(minutes()) && minutes() >= 1 && minutes() <= 1440;
    const ready = when() === "now" || (when() === "at" ? at.value !== "" : delayOk);
    submit.disabled = sending || !message.value.trim() || !ready;
    submit.textContent = when() === "now" ? "Announce" : "Schedule";
    if (when() === "after" && !delayOk) say("From 1 minute to 24 hours");
    else if (when() === "at" && at.value) {
      const now = new Date().toTimeString().slice(0, 5);
      say(at.value > now ? "Today" : "Tomorrow, this time has passed today");
    } else say("");
  };

  form.addEventListener("input", update);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submit.disabled) return;
    const data = { message: message.value.trim() };
    if (when() === "at") data.at = at.value;
    if (when() === "after") data.in_min = minutes();
    sending = true;
    submit.disabled = true;
    try {
      const { response } = await host.hass.callService("script", "announce", data, undefined, false, true);
      if (response?.error) throw new Error(response.error);
      dialog.close();
      host.dispatchEvent(new CustomEvent("hass-notification", { detail: { message: response?.result ?? "Done" } }));
    } catch (error) {
      sending = false;
      update();
      say(error.message || "It didn't work", true);
    }
  });
  dialog.addEventListener("click", (event) => {
    // A tap on the backdrop lands on the dialog itself
    if (event.target === dialog || event.target.value === "cancel") dialog.close();
  });
  // HA's own keyboard shortcuts must not catch the typing
  dialog.addEventListener("keydown", (event) => event.stopPropagation());
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  update();
  dialog.showModal();
  message.focus();
}

window.addEventListener("ll-custom", (event) => {
  if (!event.detail?.frog_announce) return;
  const host = document.querySelector("home-assistant");
  if (host?.hass) open(host);
});
