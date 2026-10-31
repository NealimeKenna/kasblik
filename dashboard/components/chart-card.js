import "./data-table.js";
import { loadStored, store } from "../lib/stored.js";

class ChartCard extends HTMLElement {
  #content = null;
  #tableView = document.createElement("data-table");
  #toggle = document.createElement("button");
  #showsTable = false;

  set table(table) {
    this.#tableView.table = table;
    this.#toggle.hidden = false;
  }

  connectedCallback() {
    if (this.#content) {
      return;
    }
    this.classList.add("card");
    this.#content = [...this.childNodes];

    const header = document.createElement("header");
    const titles = document.createElement("div");
    const heading = document.createElement("h2");
    heading.textContent = this.getAttribute("heading") ?? "";
    titles.append(heading);
    if (this.hasAttribute("subtitle")) {
      const subtitle = document.createElement("p");
      subtitle.className = "subtitle";
      subtitle.textContent = this.getAttribute("subtitle");
      titles.append(subtitle);
    }
    this.#toggle.className = "link";
    this.#toggle.textContent = "Table";
    this.#toggle.hidden = true;
    this.#toggle.addEventListener("click", () => this.#switchView());
    header.append(titles, this.#toggle);

    const body = document.createElement("div");
    body.className = "card-body";
    body.append(...this.#content);
    this.replaceChildren(header, body, this.#tableView);
    this.#showView(this.id !== "" && loadStored(`table-view:${this.id}`, false));
  }

  #switchView() {
    this.#showView(!this.#showsTable);
    if (this.id) {
      store(`table-view:${this.id}`, this.#showsTable);
    }
  }

  #showView(showsTable) {
    this.#showsTable = showsTable;
    this.#toggle.textContent = showsTable ? "Chart" : "Table";
    this.querySelector(".card-body").hidden = showsTable;
    this.#tableView.hidden = !showsTable;
  }
}

customElements.define("chart-card", ChartCard);
