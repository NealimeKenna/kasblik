class StatTile extends HTMLElement {
  static observedAttributes = ["label", "value", "value-tone", "note", "tone"];
  #breakdown = [];

  set breakdown(rows) {
    this.#breakdown = rows;
    this.#render();
  }

  connectedCallback() {
    this.#render();
  }

  attributeChangedCallback() {
    this.#render();
  }

  #render() {
    this.classList.add("card");
    const label = document.createElement("div");
    label.className = "stat-label";
    label.textContent = this.getAttribute("label") ?? "";
    const value = document.createElement("div");
    value.className = `stat-value ${this.getAttribute("value-tone") ?? ""}`.trim();
    value.textContent = this.getAttribute("value") ?? "";
    const parts = [label, value];
    if (this.hasAttribute("note")) {
      const note = document.createElement("div");
      note.className = `stat-note ${this.getAttribute("tone") ?? ""}`;
      note.textContent = this.getAttribute("note");
      parts.push(note);
    }
    if (this.#breakdown.length) {
      parts.push(this.#breakdownPanel());
      this.tabIndex = 0;
    }
    this.replaceChildren(...parts);
  }

  #breakdownPanel() {
    const panel = document.createElement("table");
    panel.className = "stat-breakdown";
    for (const row of this.#breakdown) {
      const tableRow = panel.insertRow();
      tableRow.className = row.isTotal ? "total" : "";
      const label = tableRow.insertCell();
      label.textContent = row.label;
      label.title = row.label;
      const value = tableRow.insertCell();
      value.textContent = row.value;
      value.className = row.tone ?? "";
    }
    return panel;
  }
}

customElements.define("stat-tile", StatTile);
