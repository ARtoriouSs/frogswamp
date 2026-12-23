// The Vacation card's tap. Off: a dialog with Cancel, Vacation, and Vacation + Arm mode for the same days
// (script.vacation_start). On: Cancel and Turn off. Loaded by frontend.extra_module_url in configuration.yaml
//   tap_action:
//     action: fire-dom-event
//     frog_vacation: {}
const pad = (number) => String(number).padStart(2, "0");

function period(hass) {
  const days = Number.parseInt(hass.states["input_number.mode_days_vacation"]?.state, 10);
  if (!days) return "with no end, until turned off";
  const end = new Date();
  end.setDate(end.getDate() + days);
  const day = end.toLocaleDateString("en-GB", { weekday: "short" });
  return `for ${days} ${days === 1 ? "day" : "days"}, until ${day} ${pad(end.getDate())}.${pad(end.getMonth() + 1)}, 00:00`;
}

function open(hass) {
  const on = hass.states["input_boolean.vacation"]?.state === "on";
  const dialog = document.createElement("dialog");
  dialog.className = "frog-vacation";
  dialog.innerHTML = `<style>
      dialog.frog-vacation {
        border: none; border-radius: 16px; padding: 24px; max-width: min(400px, calc(100vw - 48px));
        color: var(--primary-text-color); background: var(--card-background-color, #222);
        font-family: var(--paper-font-body1_-_font-family, sans-serif);
      }
      dialog.frog-vacation::backdrop { background: rgba(0, 0, 0, 0.5); }
      .frog-vacation h2 { margin: 0 0 12px; font-size: 20px; font-weight: 500; }
      .frog-vacation p { margin: 0 0 20px; font-size: 14px; line-height: 1.4; color: var(--secondary-text-color); }
      .frog-vacation .buttons { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
      .frog-vacation button {
        all: unset; cursor: pointer; padding: 8px 14px; border-radius: 18px; font-size: 14px; font-weight: 500;
        color: var(--primary-color);
      }
      .frog-vacation button.main { color: var(--text-primary-color, #fff); background: var(--primary-color); }
      .frog-vacation button:focus-visible { outline: 2px solid var(--primary-text-color); }
    </style>
    <h2>${on ? "Turn off Vacation?" : "Turn on Vacation?"}</h2>
    <p>${on ? "Arm mode stays as it is." : `Vacation ${period(hass)}. Arm mode can start with it for the same days.`}</p>
    <div class="buttons">
      <button value="cancel">Cancel</button>
      ${on ? `<button value="off" class="main">Turn off</button>` : `<button value="vacation">Vacation</button><button value="arm" class="main">Vacation + Arm mode</button>`}
    </div>`;
  dialog.addEventListener("click", (event) => {
    // A tap on the backdrop lands on the dialog itself
    if (event.target === dialog) return dialog.close();
    const choice = event.target.closest("button")?.value;
    if (!choice) return;
    dialog.close();
    if (choice === "off") hass.callService("input_boolean", "turn_off", { entity_id: "input_boolean.vacation" });
    if (choice === "vacation") hass.callService("script", "vacation_start", { arm: false });
    if (choice === "arm") hass.callService("script", "vacation_start", { arm: true });
  });
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
  dialog.querySelector("button.main").focus();
}

window.addEventListener("ll-custom", (event) => {
  if (!event.detail?.frog_vacation) return;
  const hass = document.querySelector("home-assistant")?.hass;
  if (hass) open(hass);
});
