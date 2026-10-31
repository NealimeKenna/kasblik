import { ChartElement, token, withAlpha } from "../lib/chart-element.js";

class LineChart extends ChartElement {
  legendEntries(data) {
    return data.series.map((series) => ({ name: series.name, color: series.color, shape: series.band ? "area" : "line", dashed: series.dashed }));
  }

  chartConfig(data) {
    const datasets = data.series.flatMap((series) => {
      const color = token(series.color);
      if (series.band) {
        const edge = { label: series.name, borderColor: color, borderWidth: 0, pointRadius: 0, pointHoverRadius: 0, spanGaps: false, tension: 0 };
        return [
          { ...edge, data: series.band.low, isBandLow: true, fill: false },
          { ...edge, data: series.band.high, bandLow: series.band.low, fill: "-1", backgroundColor: withAlpha(color, 0.1) },
        ];
      }
      const lastIndex = series.values.findLastIndex((value) => value !== null);
      return {
        label: series.name,
        data: series.values,
        borderColor: color,
        backgroundColor: color,
        borderWidth: 2,
        borderDash: series.dashed ? [6, 4] : [],
        borderCapStyle: "round",
        borderJoinStyle: "round",
        pointRadius: series.values.map((_, index) => (series.endDot && index === lastIndex ? 4 : 0)),
        pointBorderColor: token("surface"),
        pointBorderWidth: 2,
        pointHoverRadius: 5,
        pointHoverBorderWidth: 2,
        pointHoverBorderColor: token("surface"),
        spanGaps: false,
        tension: 0,
      };
    });

    return {
      type: "line",
      data: { labels: data.labels.map(data.formatLabel), datasets },
      options: {
        scales: this.axisOptions((value) => data.formatValue(value)),
      },
      tooltip: {
        filter: (item) => item.raw !== null && !item.dataset.isBandLow,
        callbacks: {
          label: (item) =>
            item.dataset.bandLow
              ? ` ${data.formatValue(item.dataset.bandLow[item.dataIndex])} to ${data.formatValue(item.raw)}  ${item.dataset.label}`
              : ` ${data.formatValue(item.raw)}  ${item.dataset.label}`,
        },
      },
    };
  }
}

customElements.define("line-chart", LineChart);
