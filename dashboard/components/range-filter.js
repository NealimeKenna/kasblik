const GRANULARITIES = [
  ["day", "Day"],
  ["week", "Week"],
  ["month", "Month"],
];

class RangeFilter extends HTMLElement {
  #presets = [];
  #preset = document.createElement("select");
  #from = document.createElement("input");
  #to = document.createElement("input");
  #granularity = "month";
  #granularityButtons = [];

  set presets({ presets, selected, granularity, from, to }) {
    this.#presets = presets;
    this.#granularity = granularity;
    this.#render(selected, from, to);
  }

  get value() {
    return { from: this.#from.value, to: this.#to.value, granularity: this.#granularity };
  }

  get selection() {
    return { preset: this.#preset.value, ...this.value };
  }

  #render(selected, from, to) {
    const isCustom = selected === "custom";
    this.#preset.replaceChildren(
      ...this.#presets.map((preset, index) => new Option(preset.label, String(index), false, index === selected)),
      new Option("Custom", "custom", false, isCustom),
    );
    this.#preset.setAttribute("aria-label", "Date range");
    this.#preset.addEventListener("change", () => this.#choosePreset());

    for (const input of [this.#from, this.#to]) {
      input.type = "date";
      input.addEventListener("change", () => {
        this.#preset.value = "custom";
        this.#changed();
      });
    }
    this.#from.setAttribute("aria-label", "From");
    this.#to.setAttribute("aria-label", "To");
    this.#from.value = isCustom ? from : this.#presets[selected].from;
    this.#to.value = isCustom ? to : this.#presets[selected].to;

    const dates = document.createElement("span");
    dates.className = "range-dates";
    dates.append(this.#from, document.createTextNode("to"), this.#to);

    const switcher = document.createElement("span");
    switcher.className = "segmented";
    switcher.setAttribute("role", "group");
    switcher.setAttribute("aria-label", "Granularity");
    this.#granularityButtons = GRANULARITIES.map(([value, label]) => {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.dataset.value = value;
      button.addEventListener("click", () => {
        this.#granularity = value;
        this.#changed();
      });
      return button;
    });
    switcher.append(...this.#granularityButtons);
    this.#markGranularity();

    this.replaceChildren(this.#preset, dates, switcher);
  }

  #choosePreset() {
    const preset = this.#presets[Number(this.#preset.value)];
    if (preset) {
      this.#from.value = preset.from;
      this.#to.value = preset.to;
    }
    this.#changed();
  }

  #markGranularity() {
    for (const button of this.#granularityButtons) {
      button.setAttribute("aria-pressed", String(button.dataset.value === this.#granularity));
    }
  }

  #changed() {
    this.#markGranularity();
    if (this.#from.value && this.#to.value && this.#from.value <= this.#to.value) {
      this.dispatchEvent(new CustomEvent("range-change", { detail: this.value }));
    }
  }
}

customElements.define("range-filter", RangeFilter);
