// The car service history from the Notion Maintenance log: newest first, a part filter, delete with a confirmation.
// Loaded by frontend.extra_module_url in configuration.yaml
//   type: custom:frog-car-log-card
//   entity: sensor.car_log            (optional, this is the default)
//   failure_entity: sensor.car_log_failure   (optional, this is the default; the last failed save or delete)
const escape = (text) => String(text ?? "").replace(/[&<>"]/g, (char) => `&#${char.charCodeAt(0)};`);

class FrogCarLogCard extends HTMLElement {
  static rows(records, part) {
    return (records || []).filter((record) => part === "all" || record.part === part);
  }

  static formatDate(iso) {
    const [year, month, day] = String(iso).split("-");
    return `${day}.${month}.${year}`;
  }

  static formatKm(km) {
    return km === null || km === undefined ? "–" : String(km).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  }

  setConfig(config) {
    this.config = { entity: "sensor.car_log", failure_entity: "sensor.car_log_failure", ...config };
    this.part = "all";
    this.failure = null;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
  }

  // HA sets hass on every state change; rebuilding then would close an open part list
  set hass(hass) {
    this._hass = hass;
    const watched = [hass.states[this.config.entity], hass.states[this.config.failure_entity]];
    if (this._watched && watched.every((stateObj, i) => stateObj === this._watched[i]) && this.shadowRoot.innerHTML) return;
    this._watched = watched;
    this.render();
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: 12, rows: "auto" };
  }

  get records() {
    return this._hass?.states[this.config.entity]?.attributes.records || [];
  }

  async remove(id) {
    const record = this.records.find((row) => row.id === id);
    if (!record || !window.confirm(`Delete ${record.label} ${FrogCarLogCard.formatDate(record.date)}?`)) return;
    this.failure = null;
    try {
      await this._hass.callService("script", "car_log_delete", { id });
    } catch (error) {
      this.failure = error?.message || String(error);
    }
    this.render();
  }

  render() {
    if (!this.shadowRoot || !this._hass) return;
    const stateObj = this._hass.states[this.config.entity];
    const records = this.records;
    const parts = [...new Map(records.map((record) => [record.part, record.label])).entries()].sort((a, b) => a[1].localeCompare(b[1]));
    if (this.part !== "all" && !parts.some(([part]) => part === this.part)) this.part = "all";
    const readAt = stateObj && !["unknown", "unavailable"].includes(stateObj.state) ? new Date(stateObj.state) : null;
    const down = !stateObj || stateObj.state === "unavailable";
    const warning = down ? null : stateObj.attributes.error;
    const lastFailure = this._hass.states[this.config.failure_entity]?.state;
    const failure = this.failure || (lastFailure && !["unknown", "unavailable"].includes(lastFailure) ? lastFailure : null);
    const rows = FrogCarLogCard.rows(records, this.part)
      .map(
        (record) => `<tr>
          <td>${escape(FrogCarLogCard.formatDate(record.date))}</td>
          <td>${escape(record.label)}</td>
          <td class="km">${escape(FrogCarLogCard.formatKm(record.km))}</td>
          <td class="note">${escape(record.note)}</td>
          <td><button class="delete" data-id="${escape(record.id)}" title="Delete" aria-label="Delete"><ha-icon icon="mdi:delete-outline"></ha-icon></button></td>
        </tr>`
      )
      .join("");
    this.shadowRoot.innerHTML = `
      <style>
        ha-card { padding: 12px 16px; }
        .top { display: flex; gap: 12px; align-items: center; justify-content: space-between; flex-wrap: wrap; }
        select { font: inherit; padding: 4px 8px; border-radius: 6px; background: var(--card-background-color); color: var(--primary-text-color); border: 1px solid var(--divider-color); }
        .meta { color: var(--secondary-text-color); font-size: 0.85em; }
        .warning, .failure { color: var(--error-color); margin-top: 8px; }
        table { width: 100%; border-collapse: collapse; margin-top: 8px; }
        th { text-align: left; color: var(--secondary-text-color); font-weight: 500; }
        th, td { padding: 6px 4px; border-bottom: 1px solid var(--divider-color); vertical-align: middle; }
        .km { text-align: right; white-space: nowrap; }
        button.delete { background: none; border: none; color: var(--secondary-text-color); cursor: pointer; padding: 2px; }
        button.delete:hover { color: var(--error-color); }
        .empty { color: var(--secondary-text-color); padding: 12px 0; }
        @media (max-width: 450px) { .note { display: none; } }
      </style>
      <ha-card>
        <div class="top">
          <select aria-label="Part">
            <option value="all">All parts</option>
            ${parts.map(([part, label]) => `<option value="${escape(part)}"${part === this.part ? " selected" : ""}>${escape(label)}</option>`).join("")}
          </select>
          <span class="meta">${readAt ? `Read from Notion ${escape(readAt.toLocaleString())}` : ""}</span>
        </div>
        ${down ? `<div class="warning">car-log-sync is down, so the history and the service bars can't be read. Check it on the server: journalctl -u car-log-sync</div>` : ""}
        ${warning ? `<div class="warning">Notion read failed: ${escape(warning)}. Showing the last good read</div>` : ""}
        ${failure ? `<div class="failure">${escape(failure)}</div>` : ""}
        ${
          rows
            ? `<table><thead><tr><th>Date</th><th>Part</th><th class="km">Km</th><th class="note">Note</th><th></th></tr></thead><tbody>${rows}</tbody></table>`
            : `<div class="empty">No records</div>`
        }
      </ha-card>`;
    this.shadowRoot.querySelector("select")?.addEventListener("change", (event) => {
      this.part = event.target.value;
      this.render();
    });
    this.shadowRoot.querySelectorAll("button.delete").forEach((button) => button.addEventListener("click", () => this.remove(button.dataset.id)));
  }
}

// HA puts its own registry in place of window.customElements while it starts, and it doesn't see an element
// defined in the browser's registry before that. So define it once HA has started (5 s at most)
const defineWhenReady = (name, element) =>
  Promise.race([customElements.whenDefined("home-assistant"), new Promise((resolve) => setTimeout(resolve, 5000))]).then(
    () => window.customElements.get(name) || window.customElements.define(name, element)
  );

defineWhenReady("frog-car-log-card", FrogCarLogCard);
