import { ChartElement, token, withAlpha } from "../lib/chart-element.js";

const DENSE_BAR_COUNT = 60;
const TOP_CORNERS = { topLeft: 4, topRight: 4 };

class BarChart extends ChartElement {
  legendEntries(data) {
    return data.series.filter((series) => !series.faded).map((series) => ({ name: series.name, color: series.color, shape: "area" }));
  }

  chartConfig(data) {
    const isDense = data.labels.length > DENSE_BAR_COUNT;
    const hasPartAbove = (seriesIndex, index) =>
      data.series.some((other, otherIndex) => otherIndex > seriesIndex && other.stack === data.series[seriesIndex].stack && other.values[index]);
    const hasOtherPart = (seriesIndex, index) =>
      data.series.some((other, otherIndex) => otherIndex !== seriesIndex && other.stack === data.series[seriesIndex].stack && other.values[index]);
    const datasets = data.series.map((series, seriesIndex) => {
      const color = token(series.color);
      return {
        label: series.name,
        data: series.values,
        stack: series.stack,
        backgroundColor: series.faded ? withAlpha(color, 0.4) : color,
        hoverBackgroundColor: withAlpha(color, series.faded ? 0.55 : 0.85),
        maxBarThickness: 24,
        borderRadius: (context) => (hasPartAbove(seriesIndex, context.dataIndex) ? 0 : TOP_CORNERS),
        borderSkipped: "start",
        borderWidth: isDense ? 0 : { left: 1, right: 1 },
        borderColor: token("surface"),
        categoryPercentage: isDense ? 1 : 0.7,
        barPercentage: 1,
      };
    });
    const scales = this.axisOptions((value) => data.formatValue(value));
    const isStacked = data.series.some((series) => series.stack);

    return {
      type: "bar",
      data: { labels: data.labels.map(data.formatLabel), datasets },
      options: {
        scales: { x: { ...scales.x, stacked: isStacked }, y: { ...scales.y, stacked: isStacked } },
      },
      tooltip: {
        filter: (item) => item.raw !== 0 || !(data.series[item.datasetIndex].faded || hasOtherPart(item.datasetIndex, item.dataIndex)),
        callbacks: {
          label: (item) => ` ${data.formatValue(item.raw)}  ${item.dataset.label}`,
        },
      },
    };
  }
}

customElements.define("bar-chart", BarChart);
