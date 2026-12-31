// The Inbox card's tap: the Satellite1's unread messages with a button to mark them as read, and the read ones under them
// (packages/satellite_inbox.yaml). Loaded by frontend.extra_module_url in configuration.yaml
//   tap_action:
//     action: fire-dom-event
//     frog_inbox: {}
const INBOX = "sensor.satellite_inbox";
const STYLE = `
  dialog.frog-inbox {
    border: none; border-radius: 16px; padding: 20px 24px; width: min(520px, calc(100vw - 24px)); max-height: min(720px, calc(100dvh - 32px));
    box-sizing: border-box; color: var(--primary-text-color); font-family: var(--paper-font-body1_-_font-family, sans-serif);
    background: linear-gradient(var(--card-background-color, #222), var(--card-background-color, #222)), var(--primary-background-color, #111);
  }
  dialog.frog-inbox[open] { display: flex; flex-direction: column; }
  dialog.frog-inbox::backdrop { background: rgba(0, 0, 0, 0.5); }
  .frog-inbox header { display: flex; align-items: center; gap: 8px; min-height: 36px; }
  .frog-inbox h2 { flex: 1; margin: 0; font-size: 20px; font-weight: 500; }
  .frog-inbox .list { overflow-y: auto; margin: 8px 0 12px; }
  .frog-inbox h3 { margin: 16px 0 4px; font-size: 13px; font-weight: 500; color: var(--secondary-text-color); }
  .frog-inbox p { margin: 8px 0; color: var(--secondary-text-color); }
  .frog-inbox .message { display: flex; align-items: center; gap: 12px; padding: 10px 0; border-top: 1px solid var(--divider-color); }
  .frog-inbox .message > div { flex: 1; min-width: 0; overflow-wrap: anywhere; line-height: 1.4; }
  .frog-inbox time { display: block; font-size: 12px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .frog-inbox .read { color: var(--secondary-text-color); }
  .frog-inbox .dot { flex: none; width: 8px; height: 8px; border-radius: 50%; background: var(--green-color, #43a047); }
  .frog-inbox .note { margin: 0 0 8px; font-size: 14px; color: var(--error-color); }
  .frog-inbox .note:empty { display: none; }
  .frog-inbox button {
    all: unset; flex: none; cursor: pointer; padding: 8px 14px; border-radius: 18px; font-size: 14px; font-weight: 500; color: var(--primary-color);
  }
  .frog-inbox .close { align-self: flex-end; color: var(--text-primary-color, #fff); background: var(--primary-color); }
  .frog-inbox button:disabled { opacity: 0.4; cursor: default; }
  .frog-inbox button:focus-visible { outline: 2px solid var(--primary-text-color); }`;

const escape = (text) =>
  String(text ?? "").replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char]);

const two = (value) => String(value).padStart(2, "0");
const timeText = (time, now) => {
  const date = new Date(time);
  const clock = `${two(date.getHours())}:${two(date.getMinutes())}`;
  return date.toDateString() === now.toDateString() ? clock : `${two(date.getDate())}.${two(date.getMonth() + 1)} ${clock}`;
};

const messageHtml = (item, now) =>
  `<div class="message${item.read ? " read" : ""}">${item.read ? "" : '<span class="dot"></span>'}<div><time>${timeText(item.time, now)}</time>${escape(item.text)}</div>${
    item.read ? "" : `<button type="button" data-read="${escape(item.time)}" aria-label="Mark as read: ${escape(item.text)}">Read</button>`
  }</div>`;

const listHtml = (items, now = new Date()) => {
  const unread = items.filter((item) => !item.read);
  const read = items.filter((item) => item.read);
  const list = (some, none) => some.map((item) => messageHtml(item, now)).join("") || `<p>${none}</p>`;
  return `<h3>Unread</h3>${list(unread, "No new messages")}<h3>History</h3>${list(read, "Nothing read yet")}`;
};

function open(host) {
  const dialog = document.createElement("dialog");
  dialog.className = "frog-inbox";
  dialog.innerHTML = `<style>${STYLE}</style>
    <header><h2>Inbox</h2><button type="button" data-read="all">Mark all as read</button></header>
    <div class="list"></div><div class="note" role="status"></div><button type="button" class="close">Close</button>`;
  const list = dialog.querySelector(".list");
  const all = dialog.querySelector('[data-read="all"]');
  const note = dialog.querySelector(".note");
  let drawn = null;
  // New messages come in while it is open
  const update = () => {
    const state = host.hass.states[INBOX];
    if (state === drawn) return;
    drawn = state;
    const items = state?.attributes.items || [];
    list.innerHTML = listHtml(items);
    all.disabled = !items.some((item) => !item.read);
  };
  const timer = setInterval(update, 300);

  dialog.addEventListener("click", async (event) => {
    // A tap on the backdrop lands on the dialog itself
    if (event.target === dialog || event.target.className === "close") return dialog.close();
    const times = event.target.dataset?.read;
    if (!times || event.target.disabled) return;
    event.target.disabled = true;
    note.textContent = "";
    try {
      await host.hass.callService("script", "satellite_inbox_mark", { times: times === "all" ? "all" : [times] });
    } catch (error) {
      event.target.disabled = false;
      note.textContent = error.message || "It didn't work";
    }
  });
  // HA's own keyboard shortcuts must not catch the keys
  dialog.addEventListener("keydown", (event) => event.stopPropagation());
  dialog.addEventListener("close", () => {
    clearInterval(timer);
    dialog.remove();
  });
  document.body.append(dialog);
  update();
  dialog.showModal();
}

window.addEventListener("ll-custom", (event) => {
  if (!event.detail?.frog_inbox) return;
  const host = document.querySelector("home-assistant");
  if (host?.hass) open(host);
});
