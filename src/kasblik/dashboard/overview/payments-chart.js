import { formatCompactMoney, formatDate, formatMoney, formatMonth } from "../lib/format.js";
import { amountTicks, monthTicks } from "./payment-range.js";

const SVG = "http://www.w3.org/2000/svg";
const EDGE = { top: 10, end: 14, bottom: 24, start: 58 };
const LABEL_WIDTH = 66;
const LABEL_HEIGHT = 40;
const ROOM_PER_LARGE_DOT = 8;

function shape(tag, attributes, textContent = "") {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) {
    node.setAttribute(name, value);
  }
  node.textContent = textContent;
  return node;
}

function html(tag, className, textContent = "") {
  return Object.assign(document.createElement(tag), { className, textContent });
}

class PaymentsChart extends HTMLElement {
  #data = null;
  #days = [];
  #plot = html("div", "plot");
  #tooltip = html("div", "tooltip");
  #resize = new ResizeObserver(() => this.#draw());

  set data(data) {
    this.#data = data;
    this.#draw();
  }

  connectedCallback() {
    this.#tooltip.hidden = true;
    this.replaceChildren(html("ul", "legend"), this.#plot, this.#tooltip);
    this.#plot.addEventListener("pointermove", (event) => this.#point(event));
    this.#plot.addEventListener("pointerdown", (event) => this.#point(event));
    this.#plot.addEventListener("pointerleave", () => this.#unpoint());
    this.#resize.observe(this.#plot);
  }

  disconnectedCallback() {
    this.#resize.disconnect();
  }

  #draw() {
    const { clientWidth: width, clientHeight: height } = this.#plot;
    if (!this.#data || !width || !height) {
      return;
    }
    this.#unpoint();
    const { from, to, payments } = this.#data;
    const hasRefunds = payments.some((payment) => payment.cents > 0);
    const legend = [["payment", "Paid"], ["refund", "Received back"]].map(([kind, label]) => html("li", kind, label));
    this.querySelector(".legend").replaceChildren(...(hasRefunds ? legend : []));
    if (!payments.length) {
      this.#days = [];
      this.#plot.replaceChildren(html("p", "muted", "No payments in this period."));
      return;
    }

    const start = Date.parse(from);
    const span = Math.max(Date.parse(to) - start, 1);
    const innerWidth = width - EDGE.start - EDGE.end;
    const innerHeight = height - EDGE.top - EDGE.bottom;
    const amounts = payments.map((payment) => -payment.cents);
    const ticks = amountTicks(Math.min(0, ...amounts), Math.max(0, ...amounts), Math.max(2, Math.floor(innerHeight / LABEL_HEIGHT)));
    const [lowest, highest] = [ticks[0], ticks.at(-1)];
    const x = (day) => EDGE.start + ((Date.parse(day) - start) / span) * innerWidth;
    const y = (amount) => EDGE.top + ((highest - amount) / (highest - lowest)) * innerHeight;

    const drawing = shape("svg", { width, height, role: "img", "aria-label": `${payments.length} payments by date` });
    for (const tick of ticks) {
      drawing.append(
        shape("line", { class: tick === 0 ? "baseline" : "gridline", x1: EDGE.start, x2: width - EDGE.end, y1: y(tick), y2: y(tick) }),
        shape("text", { x: EDGE.start - 8, y: y(tick) + 4, "text-anchor": "end" }, formatCompactMoney(tick)),
      );
    }
    for (const day of monthTicks(from, to, Math.max(1, Math.floor(innerWidth / LABEL_WIDTH)))) {
      const isNearEdge = x(day) > width - EDGE.end - LABEL_WIDTH / 2;
      drawing.append(shape("text", { x: isNearEdge ? width : x(day), y: height - 4, "text-anchor": isNearEdge ? "end" : "middle" }, formatMonth(day.slice(0, 7))));
    }
    const isDense = payments.length > innerWidth / ROOM_PER_LARGE_DOT;
    drawing.classList.toggle("dense", isDense);
    const days = new Map();
    for (const payment of payments) {
      const kind = payment.cents < 0 ? "payment" : "refund";
      const position = { cx: x(payment.date), cy: y(-payment.cents) };
      const mark = shape("g", { class: kind });
      mark.append(shape("line", { x1: position.cx, x2: position.cx, y1: y(0), y2: position.cy }), shape("circle", { ...position, r: isDense ? 2.5 : 5 }));
      drawing.append(mark);
      const day = days.get(payment.date) ?? { date: payment.date, x: position.cx, payments: [], marks: [] };
      day.payments.push(payment);
      day.marks.push(mark);
      days.set(payment.date, day);
    }
    this.#days = [...days.values()];
    this.#plot.replaceChildren(drawing);
  }

  #point(event) {
    if (!this.#days.length) {
      return;
    }
    const pointer = event.clientX - this.#plot.getBoundingClientRect().left;
    const nearest = this.#days.reduce((best, day) => (Math.abs(day.x - pointer) < Math.abs(best.x - pointer) ? day : best));
    this.#unpoint();
    nearest.marks.forEach((mark) => mark.classList.add("pointed"));
    this.#tooltip.replaceChildren(
      html("span", "secondary", formatDate(nearest.date)),
      ...nearest.payments.flatMap(({ cents, party }) => [html("strong", "", cents < 0 ? formatMoney(-cents) : `${formatMoney(cents)} back`), html("span", "secondary", party)]),
    );
    this.#tooltip.hidden = false;
    const furthest = this.clientWidth - this.#tooltip.offsetWidth;
    const besidePoint = nearest.x + 12 > furthest ? nearest.x - 12 - this.#tooltip.offsetWidth : nearest.x + 12;
    this.#tooltip.style.left = `${Math.max(0, Math.min(besidePoint, furthest))}px`;
  }

  #unpoint() {
    this.#tooltip.hidden = true;
    this.#days.forEach((day) => day.marks.forEach((mark) => mark.classList.remove("pointed")));
  }
}

customElements.define("payments-chart", PaymentsChart);
