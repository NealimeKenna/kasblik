import { formatMoney, formatMonth, moneyTone, parseMoney } from "../lib/format.js";

const PENCIL_ICON =
  '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 3a2.85 2.85 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z" /><path d="m15 5 4 4" /></svg>';

const STATUS_LABELS = {
  planned: ["Planned", "", "Counted in the forecast"],
  matched: ["Paid, matched", "", "Its payments add up to the amount, so nothing is left in the forecast"],
  paid: ["Marked paid", "", "Left out of the forecast"],
  "not matched yet": ["Not matched yet", "badge-warning", "Its month has passed without payments for all of it. The rest stays in the forecast for tomorrow until you mark it paid or move it."],
};

export function periodLabel(purchase) {
  return purchase.until ? `${formatMonth(purchase.month)} to ${formatMonth(purchase.until)}` : formatMonth(purchase.month);
}

class PlannedPurchases extends HTMLElement {
  #purchases = null;
  #status = document.createElement("span");

  set purchases(purchases) {
    this.#purchases = purchases;
    this.#render();
  }

  set status(message) {
    this.#status.textContent = message;
  }

  connectedCallback() {
    this.#render();
  }

  #render() {
    if (!this.#purchases || !this.isConnected) {
      return;
    }
    const toolbar = document.createElement("div");
    toolbar.className = "budget-toolbar";
    const addButton = document.createElement("button");
    addButton.type = "button";
    addButton.className = "link";
    addButton.textContent = "Add purchase";
    addButton.addEventListener("click", () => this.dispatchEvent(new CustomEvent("planned-add")));
    this.#status.className = "budget-status";
    toolbar.append(addButton, this.#status);

    const list = document.createElement("ul");
    list.className = "budget-lines";
    list.append(...this.#purchases.map((purchase) => this.#purchaseItem(purchase)));
    if (!this.#purchases.length) {
      list.append(Object.assign(document.createElement("li"), { className: "muted", textContent: "None yet" }));
    }
    this.replaceChildren(toolbar, list);
  }

  #purchaseItem(purchase) {
    const item = document.createElement("li");
    item.className = "budget-line";
    const name = Object.assign(document.createElement("span"), { className: "budget-line-name", textContent: purchase.name });
    const amount = Object.assign(document.createElement("span"), { className: `budget-line-amount ${moneyTone(purchase.cents)}`, textContent: formatMoney(purchase.cents) });
    const edit = document.createElement("button");
    edit.type = "button";
    edit.className = "icon-button budget-line-edit";
    edit.setAttribute("aria-label", `Edit ${purchase.name}`);
    edit.title = "Edit, with its payments";
    edit.innerHTML = PENCIL_ICON;
    edit.addEventListener("click", () => this.dispatchEvent(new CustomEvent("planned-edit", { detail: { index: purchase.index } })));

    const [statusText, statusTone, statusTitle] = STATUS_LABELS[purchase.status];
    const badges = [
      [periodLabel(purchase), "", purchase.until ? "Spread evenly over these months" : null],
      [statusText, statusTone, statusTitle],
      purchase.matched !== 0 && [`Paid so far ${formatMoney(purchase.matched)}`, "", "Payments matching its words since it was added"],
      purchase.remaining !== 0 && purchase.remaining !== purchase.cents && [`Still to come ${formatMoney(purchase.remaining)}`, moneyTone(purchase.remaining), "What the forecast still counts"],
    ].filter(Boolean);
    const badgeList = document.createElement("span");
    badgeList.className = "budget-badges";
    badgeList.append(
      ...badges.map(([text, tone, title]) => Object.assign(document.createElement("span"), { className: `badge ${tone}`, textContent: text, title: title ?? "" })),
    );
    if (purchase.status === "not matched yet") {
      const markPaid = Object.assign(document.createElement("button"), { type: "button", className: "link", textContent: "Mark paid" });
      markPaid.addEventListener("click", () => this.markPaid(purchase.index));
      const move = Object.assign(document.createElement("button"), { type: "button", className: "link", textContent: "Move" });
      move.addEventListener("click", () => this.dispatchEvent(new CustomEvent("planned-edit", { detail: { index: purchase.index } })));
      badgeList.append(markPaid, move);
    }
    item.append(name, amount, edit, badgeList);
    return item;
  }

  #savedPurchases() {
    return this.#purchases.map((purchase) => ({
      name: purchase.name,
      cents: purchase.cents,
      month: purchase.month,
      until: purchase.until ?? null,
      match: purchase.match,
      added: purchase.added,
      is_paid: purchase.is_paid,
    }));
  }

  #purchaseFrom({ name, amount, match, month, until, isPaid }, added = null) {
    if (!name.trim()) {
      throw new Error("every purchase needs a name");
    }
    if (!month) {
      throw new Error("choose the month it's paid");
    }
    return { name, cents: parsedAmount(amount), match: match.split(","), month, until: until || null, added, is_paid: isPaid };
  }

  updatePurchase(index, fields) {
    const purchases = this.#savedPurchases();
    purchases[index] = this.#purchaseFrom(fields, purchases[index].added);
    this.#dispatchSave(purchases);
  }

  addPurchase(fields) {
    const purchases = [...this.#savedPurchases(), this.#purchaseFrom(fields)];
    this.#dispatchSave(purchases);
    return purchases.length - 1;
  }

  removePurchase(index) {
    this.#dispatchSave(this.#savedPurchases().filter((purchase, position) => position !== index));
  }

  markPaid(index) {
    const purchases = this.#savedPurchases();
    purchases[index].is_paid = true;
    this.#dispatchSave(purchases);
  }

  #dispatchSave(purchases) {
    this.status = "Saving...";
    this.dispatchEvent(new CustomEvent("planned-save", { detail: purchases }));
  }
}

function parsedAmount(text) {
  const cents = parseMoney(text);
  return text.trim().startsWith("+") ? cents : -Math.abs(cents);
}

customElements.define("planned-purchases", PlannedPurchases);
