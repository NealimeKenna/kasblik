import { moneyTone } from "../lib/format.js";

function columnClass(column, row) {
  const tone = column.signed && row ? moneyTone(row[column.key]) : "";
  return [column.align === "end" ? "align-end" : "", column.noWrap ? "no-wrap" : "", tone].join(" ").trim();
}

class DataTable extends HTMLElement {
  #columns = [];
  #rows = [];

  set table({ columns, rows }) {
    this.#columns = columns;
    this.#rows = rows;
    this.#render();
  }

  connectedCallback() {
    this.#render();
  }

  #render() {
    const table = document.createElement("table");
    const headerRow = table.createTHead().insertRow();
    for (const column of this.#columns) {
      const cell = document.createElement("th");
      cell.textContent = column.label;
      cell.className = columnClass(column);
      headerRow.append(cell);
    }
    const body = table.createTBody();
    for (const row of this.#rows) {
      const tableRow = body.insertRow();
      for (const column of this.#columns) {
        const cell = tableRow.insertCell();
        cell.className = columnClass(column, row);
        const content = column.format ? column.format(row[column.key], row) : row[column.key];
        if (content instanceof Node) {
          cell.append(content);
        } else {
          cell.textContent = content ?? "";
        }
      }
    }
    const scroller = document.createElement("div");
    scroller.className = "table-scroller";
    scroller.append(table);
    this.replaceChildren(scroller);
  }
}

customElements.define("data-table", DataTable);
