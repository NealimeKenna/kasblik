import { formatMoney, formatMonth, moneyTone, parseMoney } from "../lib/format.js";

const PENCIL_ICON =
  '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 3a2.85 2.85 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z" /><path d="m15 5 4 4" /></svg>';

class BudgetEditor extends HTMLElement {
  #budget = null;
  #startMonth = document.createElement("input");
  #status = document.createElement("span");

  constructor() {
    super();
    this.#startMonth.type = "month";
    this.#startMonth.placeholder = "YYYY-MM";
    this.#startMonth.addEventListener("change", () => this.#dispatchSave(this.#savedLines()));
  }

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
    this.#startMonth.value = this.#budget.start_month ?? "";
    startLabel.append(this.#startMonth);
    const addButton = document.createElement("button");
    addButton.type = "button";
    addButton.className = "link";
    addButton.textContent = "Add line";
    addButton.addEventListener("click", () => this.dispatchEvent(new CustomEvent("budget-add")));
    this.#status.className = "budget-status";
    toolbar.append(startLabel, addButton, this.#status);

    const list = document.createElement("ul");
    list.className = "budget-lines";
    list.append(...this.#budget.lines.map((line) => this.#lineItem(line)));
    this.replaceChildren(toolbar, list);
  }

  #lineItem(line) {
    const item = document.createElement("li");
    item.className = "budget-line";
    const name = Object.assign(document.createElement("span"), { className: "budget-line-name", textContent: line.name });
    const amount = Object.assign(document.createElement("span"), { className: `budget-line-amount ${moneyTone(line.cents)}`, textContent: formatMoney(line.cents) });
    const edit = document.createElement("button");
    edit.type = "button";
    edit.className = "icon-button budget-line-edit";
    edit.setAttribute("aria-label", `Edit ${line.name}`);
    edit.title = "Edit, with its transactions";
    edit.innerHTML = PENCIL_ICON;
    edit.addEventListener("click", () => this.dispatchEvent(new CustomEvent("budget-details", { detail: { index: line.index } })));

    const badges = [
      [`${line.actual_recurring === null ? "Budget" : "Actual"} ${formatMoney(line.forecast)}`, moneyTone(line.forecast), "What the forecast uses"],
      [`This month ${formatMoney(line.this_month)}`, "", null],
      [`Last ${this.#budget.comparison_months} months ${formatMoney(line.recent_average)}`, "", "Average per month"],
      line.from && [`From ${formatMonth(line.from)}`, "", null],
      line.until && [`Until ${formatMonth(line.until)}`, "", null],
      line.by_card && ["Card", "", "Paid by credit card"],
    ].filter(Boolean);
    const badgeList = document.createElement("span");
    badgeList.className = "budget-badges";
    badgeList.append(
      ...badges.map(([text, tone, title]) => Object.assign(document.createElement("span"), { className: `badge ${tone}`, textContent: text, title: title ?? "" })),
    );
    item.append(name, amount, edit, badgeList);
    return item;
  }

  #savedLines() {
    return this.#budget.lines.map((line) => ({
      name: line.name,
      cents: line.cents,
      match: line.match,
      from: line.from ?? null,
      until: line.until ?? null,
      by_card: Boolean(line.by_card),
    }));
  }

  #lineFrom({ name, amount, match, starts, until, byCard }) {
    if (!name.trim()) {
      throw new Error("every line needs a name");
    }
    return { name, cents: parseMoney(amount), match: match.split(","), from: starts || null, until: until || null, by_card: byCard };
  }

  updateLine(index, fields) {
    const lines = this.#savedLines();
    lines[index] = this.#lineFrom(fields);
    this.#dispatchSave(lines);
  }

  addLine(fields) {
    const lines = [...this.#savedLines(), this.#lineFrom(fields)];
    this.#dispatchSave(lines);
    return lines.length - 1;
  }

  removeLine(index) {
    this.#dispatchSave(this.#savedLines().filter((line, position) => position !== index));
  }

  #dispatchSave(lines) {
    this.status = "Saving...";
    this.dispatchEvent(new CustomEvent("budget-save", { detail: { start_month: this.#startMonth.value || null, lines } }));
  }
}

customElements.define("budget-editor", BudgetEditor);
