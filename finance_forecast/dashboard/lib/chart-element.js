const darkScheme = window.matchMedia("(prefers-color-scheme: dark)");

export function token(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim();
}

export function withAlpha(hex, alpha) {
  const channel = (start) => parseInt(hex.slice(start, start + 2), 16);
  return `rgba(${channel(1)}, ${channel(3)}, ${channel(5)}, ${alpha})`;
}

export class ChartElement extends HTMLElement {
  #data = null;
  #chart = null;
  #redraw = () => this.#render();

  set data(data) {
    this.#data = data;
    this.#render();
  }

  get data() {
    return this.#data;
  }

  connectedCallback() {
    darkScheme.addEventListener("change", this.#redraw);
    this.#render();
  }

  disconnectedCallback() {
    darkScheme.removeEventListener("change", this.#redraw);
    this.#chart?.destroy();
    this.#chart = null;
  }

  #render() {
    if (!this.#data || !this.isConnected) {
      return;
    }
    this.#chart?.destroy();
    this.replaceChildren();

    const legend = document.createElement("ul");
    legend.className = "chart-legend";
    for (const entry of this.legendEntries(this.#data)) {
      const item = document.createElement("li");
      const key = document.createElement("span");
      key.className = `legend-key legend-key-${entry.shape}${entry.dashed ? " legend-key-dashed" : ""}`;
      key.style.setProperty("--key-color", token(entry.color));
      item.append(key, document.createTextNode(entry.name));
      legend.append(item);
    }
    if (legend.children.length > 1) {
      this.append(legend);
    }

    const frame = document.createElement("div");
    frame.className = "chart-frame";
    const canvas = document.createElement("canvas");
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", this.getAttribute("aria-label") ?? "");
    frame.append(canvas);
    this.append(frame);

    const config = this.chartConfig(this.#data);
    this.#chart = new window.Chart(canvas, {
      ...config,
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "index", intersect: false },
        ...config.options,
        plugins: {
          legend: { display: false },
          tooltip: { ...this.#tooltipOptions(), ...config.tooltip },
        },
      },
    });
  }

  #tooltipOptions() {
    return {
      backgroundColor: token("surface"),
      borderColor: token("border"),
      borderWidth: 1,
      titleColor: token("text-secondary"),
      bodyColor: token("text-primary"),
      bodyFont: { weight: "600" },
      padding: 10,
      boxWidth: 12,
      boxHeight: 2,
      usePointStyle: false,
    };
  }

  axisOptions(formatTick) {
    const font = { family: token("font"), size: 12 };
    return {
      x: {
        grid: { display: false },
        border: { color: token("baseline") },
        ticks: { color: token("text-muted"), font, maxRotation: 0, autoSkipPadding: 12 },
      },
      y: {
        grid: { color: token("gridline") },
        border: { display: false },
        ticks: { color: token("text-muted"), font, callback: formatTick, maxTicksLimit: 6 },
      },
    };
  }
}
