import { formatMoney, formatPlainMoney, moneyTone, parseMoney } from "../lib/format.js";

class BudgetEditor extends HTMLElement {
  #budget = null;
  #rows = null;
  #startMonth = document.createElement("input");
  #status = document.createElement("span");

  set budget(budget) {
    this.#budget = budget;
    this.#render();
  }

  set status(message) {
    this.#status.textContent = message;
  }

  connectedCallback() {
    this.#render();
  }

  #render() {
    if (!this.#budget || !this.isConnected) {
      return;
    }
    const toolbar = document.createElement("div");
    toolbar.className = "budget-toolbar";
    const startLabel = document.createElement("label");
    startLabel.textContent = "Budget starts ";
    this.#startMonth.type = "month";
    this.#startMonth.value = this.#budget.start_month ?? "";
    startLabel.append(this.#startMonth);
    const addButton = this.#button("Add line", () => this.#rows.append(this.#lineRow({ name: "", cents: 0, match: [] })));
    const saveButton = this.#button("Save", () => this.#save());
    saveButton.classList.add("primary");
    this.#status.className = "budget-status";
    toolbar.append(startLabel, addButton, saveButton, this.#status);

    const table = document.createElement("table");
    const headerRow = table.createTHead().insertRow();
    const headings = [
      ["Line", ""],
      ["Per month", "align-end"],
      ["Match words", ""],
      ["Starts", ""],
      ["Ends", ""],
      ["Card", ""],
      [`Last ${this.#budget.comparison_months} months`, "align-end"],
      ["This month", "align-end"],
      ["Forecast uses", "align-end"],
      ["", ""],
      ["", ""],
    ];
    for (const [text, className] of headings) {
      const cell = document.createElement("th");
      cell.textContent = text;
      cell.className = className;
      headerRow.append(cell);
    }
    this.#rows = table.createTBody();
    for (const line of this.#budget.lines) {
      this.#rows.append(this.#lineRow(line));
    }

    const scroller = document.createElement("div");
    scroller.className = "table-scroller";
    scroller.append(table);
    this.replaceChildren(toolbar, scroller);
  }

  updateLine(index, { name, amount, match, starts, until, byCard }) {
    const row = [...this.#rows.rows].find((tableRow) => tableRow.dataset.index === String(index));
    if (!row) {
      throw new Error("this line was removed from the table");
    }
    const field = (role) => row.querySelector(`[data-role="${role}"]`);
    field("name").value = name;
    field("amount").value = amount;
    field("match").value = match;
    field("from").value = starts;
    field("until").value = until;
    field("by_card").checked = byCard;
    const savedIndex = [...this.#rows.rows].indexOf(row);
    this.#dispatchSave(this.#collectLines());
    return savedIndex;
  }

  #lineRow(line) {
    const row = document.createElement("tr");
    row.dataset.index = line.index ?? "";
    const name = this.#input(line.name, "name");
    const amount = this.#input(formatPlainMoney(line.cents), "amount");
    const match = this.#input(line.match.join(", "), "match");
    match.placeholder = "words in name or description";
    const starts = this.#input(line.from ?? "", "from");
    starts.type = "month";
    starts.title = "First month this line counts at its budget. Leave empty to use the budget's start.";
    const until = this.#input(line.until ?? "", "until");
    until.type = "month";
    until.title = "Last month this line counts. Leave empty if it keeps going.";
    const byCard = document.createElement("input");
    byCard.type = "checkbox";
    byCard.checked = Boolean(line.by_card);
    byCard.dataset.role = "by_card";
    byCard.setAttribute("aria-label", "Paid by credit card");
    byCard.title = "Paid by credit card: taken out of the card bill so it counts once";
    const hasStatistics = line.recent_average !== undefined;
    const forecastUses = !hasStatistics
      ? "Budget"
      : line.actual_recurring === null
        ? `Budget ${formatMoney(line.forecast)}`
        : `Actual ${formatMoney(line.forecast)}`;
    const remove = this.#button("Remove", () => row.remove());
    const details = this.#button("Details", () => this.dispatchEvent(new CustomEvent("budget-details", { detail: { index: line.index } })));
    details.hidden = line.index === undefined;
    const cells = [
      [name, "", null],
      [amount, "align-end", null],
      [match, "", null],
      [starts, "", "Starts"],
      [until, "", "Ends"],
      [byCard, "", "Card"],
      [hasStatistics ? formatMoney(line.recent_average) : "", `align-end ${hasStatistics ? moneyTone(line.recent_average) : ""}`, `Last ${this.#budget.comparison_months} months`],
      [hasStatistics ? formatMoney(line.this_month) : "", `align-end ${hasStatistics ? moneyTone(line.this_month) : ""}`, "This month"],
      [forecastUses, `align-end ${hasStatistics ? moneyTone(line.forecast) : ""}`, "Forecast uses"],
      [details, "", null],
      [remove, "", null],
    ];
    for (const [content, className, label] of cells) {
      const cell = row.insertCell();
      cell.className = className;
      if (label) {
        cell.dataset.label = label;
      }
      cell.append(content);
    }
    return row;
  }

  #input(value, role) {
    const input = document.createElement("input");
    input.type = "text";
    input.value = value;
    input.dataset.role = role;
    input.setAttribute("aria-label", role);
    return input;
  }

  #button(text, onClick) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "link";
    button.textContent = text;
    button.addEventListener("click", onClick);
    return button;
  }

  #collectLines() {
    return [...this.#rows.rows].map((row) => {
      const value = (role) => row.querySelector(`[data-role="${role}"]`).value;
      if (!value("name").trim()) {
        throw new Error("every line needs a name");
      }
      return {
        name: value("name"),
        cents: parseMoney(value("amount")),
        match: value("match").split(","),
        from: value("from") || null,
        until: value("until") || null,
        by_card: row.querySelector('[data-role="by_card"]').checked,
      };
    });
  }

  #dispatchSave(lines) {
    this.status = "Saving...";
    this.dispatchEvent(new CustomEvent("budget-save", { detail: { start_month: this.#startMonth.value || null, lines } }));
  }

  #save() {
    try {
      this.#dispatchSave(this.#collectLines());
    } catch (error) {
      this.status = `Not saved: ${error.message}`;
    }
  }
}

customElements.define("budget-editor", BudgetEditor);
