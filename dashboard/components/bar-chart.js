import { ChartElement, token, withAlpha } from "../lib/chart-element.js";

const DENSE_BAR_COUNT = 60;

class BarChart extends ChartElement {
  legendEntries(data) {
    return data.series.map((series) => ({ name: series.name, color: series.color, shape: "area" }));
  }

  chartConfig(data) {
    const isFaded = (index) => data.fadedFrom !== undefined && index >= data.fadedFrom;
    const isDense = data.labels.length > DENSE_BAR_COUNT;
    const datasets = data.series.map((series) => {
      const color = token(series.color);
      return {
        label: series.name,
        data: series.values,
        backgroundColor: series.values.map((_, index) => (isFaded(index) ? withAlpha(color, 0.4) : color)),
        hoverBackgroundColor: series.values.map((_, index) => withAlpha(color, isFaded(index) ? 0.55 : 0.85)),
        maxBarThickness: 24,
        borderRadius: { topLeft: 4, topRight: 4 },
        borderSkipped: "start",
        borderWidth: isDense ? 0 : { left: 1, right: 1 },
        borderColor: token("surface"),
        categoryPercentage: isDense ? 1 : 0.7,
        barPercentage: 1,
      };
    });

    return {
      type: "bar",
      data: { labels: data.labels.map(data.formatLabel), datasets },
      options: {
        scales: this.axisOptions((value) => data.formatValue(value)),
      },
      tooltip: {
        callbacks: {
          title: (items) => {
            const index = items[0]?.dataIndex;
            const label = items[0]?.label ?? "";
            return isFaded(index) ? `${label} (forecast)` : label;
          },
          label: (item) => ` ${data.formatValue(item.raw)}  ${item.dataset.label}`,
        },
      },
    };
  }
}

customElements.define("bar-chart", BarChart);
