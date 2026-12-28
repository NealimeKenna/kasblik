import "./components/stat-tile.js";
import "./components/chart-card.js";
import "./components/data-table.js";
import "./components/line-chart.js";
import "./components/bar-chart.js";
import "./components/budget-editor.js";
import { periodLabel } from "./components/planned-purchases.js";
import "./components/range-filter.js";
import { decodeCsv } from "./lib/csv-text.js";
import { forget, loadStored, store } from "./lib/stored.js";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatNumber,
  formatPeriod,
  formatPlainMoney,
  formatWholeMoney,
  moneyTone,
  setRegion,
} from "./lib/format.js";

const CONSENT_WARNING_DAYS = 14;
let testedBanks = [];

function daysUntil(isoDate) {
  return (new Date(isoDate) - new Date()) / 86_400_000;
}

function setTile(id, attributes) {
  const tile = document.getElementById(id);
  for (const [name, value] of Object.entries(attributes)) {
    tile.setAttribute(name, value);
  }
}

function percent(fraction) {
  return `${formatNumber(fraction * 100, { maximumFractionDigits: 1 })}%`;
}

function sum(values) {
  return values.reduce((total, value) => total + value, 0);
}

function consentStatus(validUntil) {
  if (!validUntil) {
    return "API key";
  }
  const daysLeft = daysUntil(validUntil);
  const [color, icon, text] =
    daysLeft < 0
      ? ["status-critical", "✕", "Ended"]
      : daysLeft < CONSENT_WARNING_DAYS
        ? ["status-warning", "!", "Renew by"]
        : ["status-good", "✓", "Until"];
  const status = document.createElement("span");
  status.className = "status";
  const dot = document.createElement("span");
  dot.className = "status-dot";
  dot.style.setProperty("--status-color", `var(--${color})`);
  status.append(dot, document.createTextNode(`${icon} ${text} ${formatDate(validUntil)}`));
  return status;
}

function showConsentWarning(accounts) {
  const ending = accounts.filter((account) => account.consent_valid_until && daysUntil(account.consent_valid_until) < CONSENT_WARNING_DAYS);
  const warning = document.getElementById("consent-warning");
  warning.hidden = ending.length === 0;
  const banks = [...new Set(ending.map((account) => account.bank))];
  warning.replaceChildren(
    ...banks.flatMap((bank) => {
      const button = Object.assign(document.createElement("button"), { type: "button", className: "link primary", textContent: `Reconnect ${bank}` });
      button.addEventListener("click", () => openReconnect(bank));
      return [document.createTextNode(`${bank} access ends soon. `), button, document.createTextNode(" ")];
    }),
  );
  const connections = {};
  for (const account of accounts.filter((account) => account.source === "enable_banking")) {
    connections[account.bank] ??= account.consent_valid_until;
  }
  document.getElementById("bank-connections").replaceChildren(
    ...Object.entries(connections).map(([bank, validUntil]) => {
      const item = document.createElement("li");
      const button = Object.assign(document.createElement("button"), { type: "button", className: "link", textContent: "Reconnect" });
      button.addEventListener("click", () => openReconnect(bank));
      const beta = testedBanks.includes(bank) ? "" : " (beta, untested bank)";
      item.append(document.createTextNode(`${bank}${beta}, access until ${formatDate(validUntil)} `), button);
      return item;
    }),
  );
}

function accountLabel(account) {
  if (account.source === "card") {
    return `${account.bank} credit card`;
  }
  if (account.source === "savings") {
    return `${account.bank} savings`;
  }
  const hasSeveralHolders = account.name?.includes(",");
  return hasSeveralHolders ? `${account.bank} joint` : account.bank;
}

function showNetWorth(accounts, today) {
  const groups = [
    { name: "Cash", color: "series-1", accounts: accounts.filter((account) => ["enable_banking", "savings"].includes(account.source)) },
    { name: "Investments", color: "series-2", accounts: accounts.filter((account) => account.source === "trading212") },
  ]
    .filter((group) => group.accounts.length)
    .map((group) => ({ ...group, cents: sum(group.accounts.map((account) => account.balance ?? 0)) }));
  const netWorth = sum(groups.map((group) => group.cents));
  const share = (cents) => `${formatNumber((cents / netWorth) * 100, { maximumFractionDigits: cents / netWorth < 0.01 ? 1 : 0 })}%`;

  document.getElementById("net-worth-label").textContent = `Net worth, ${formatDate(today)}`;
  document.getElementById("net-worth").textContent = formatMoney(netWorth);
  document.getElementById("net-worth-bar").replaceChildren(
    ...groups.map((group) => {
      const segment = document.createElement("span");
      segment.style.flexGrow = Math.max(group.cents, 0);
      segment.style.setProperty("--key-color", `var(--${group.color})`);
      segment.title = `${group.name} ${share(group.cents)}`;
      return segment;
    }),
  );

  const row = (label, cents, className) => {
    const tableRow = document.createElement("tr");
    tableRow.className = className;
    for (const text of [formatMoney(cents), share(cents)]) {
      const cell = document.createElement("td");
      cell.textContent = text;
      tableRow.append(cell);
    }
    tableRow.prepend(label);
    return tableRow;
  };
  document.getElementById("net-worth-parts").replaceChildren(
    ...groups.flatMap((group) => {
      const label = document.createElement("th");
      label.scope = "row";
      const key = document.createElement("span");
      key.className = "legend-key legend-key-area";
      key.style.setProperty("--key-color", `var(--${group.color})`);
      label.append(key, document.createTextNode(group.name));
      return [
        row(label, group.cents, "group"),
        ...group.accounts.map((account) => {
          const accountCell = document.createElement("td");
          accountCell.textContent = accountLabel(account);
          return row(accountCell, account.balance ?? 0, "account");
        }),
      ];
    }),
  );
}

function showSummary(forecast, accounts, lastSynced) {
  showNetWorth(accounts, forecast.today);
  document.getElementById("updated").textContent = `Last synced ${formatDate(lastSynced)}`;

  const averages = forecast.average_gain;
  setTile("tile-income", {
    label: `Fixed income per month, next ${averages.months} months`,
    value: formatWholeMoney(averages.income),
    "value-tone": moneyTone(averages.income),
    note: "Recurring payments, budget and extra pay",
  });

  const average = forecast.average_gain;
  const gain = average.kept + average.investment_growth;
  const isPastGrowthKnown = average.past_investment_growth !== null;
  const pastGain = average.past_kept + average.past_investment_growth;
  setTile("tile-saving", {
    label: `Average gain per month, next ${average.months} months`,
    value: formatWholeMoney(gain),
    "value-tone": moneyTone(gain),
    note: `${forecast.has_investments ? "Kept plus Trading 212 growth" : "Income minus costs and one-offs"}. Last ${average.months} months: ${isPastGrowthKnown ? `${formatWholeMoney(pastGain)} per month` : "unknown"}`,
    tone: !isPastGrowthKnown ? "" : gain >= pastGain ? "good" : "bad",
  });

  const investments = forecast.investments;
  const growth = forecast.settings.trading212_growth ? `Grows ${percent(investments.portfolio_annual)} per year` : "Growth off";
  const growthPerMonth = forecast.average_gain.investment_growth;
  const pastGrowthPerMonth = forecast.average_gain.past_investment_growth;
  setTile("tile-investments", {
    label: `Trading 212 growth per month, next ${forecast.average_gain.months} months`,
    value: formatWholeMoney(growthPerMonth),
    "value-tone": moneyTone(growthPerMonth),
    note: `${growth}, on top of ${formatWholeMoney(forecast.average_gain.investment_deposits)} deposits per month. Last ${forecast.average_gain.months} months: ${isPastGrowthKnown ? `${formatWholeMoney(pastGrowthPerMonth)} per month` : "unknown"}`,
    tone: !isPastGrowthKnown ? "" : growthPerMonth >= pastGrowthPerMonth ? "good" : "bad",
  });

  setTile("tile-dividends", {
    label: `Dividends per month, next ${averages.months} months`,
    value: formatMoney(averages.investment_dividends),
    "value-tone": moneyTone(averages.investment_dividends),
    note: `${percent(investments.dividend_annual)} per year, reinvested. Last ${averages.months} months: ${formatMoney(investments.dividends_last_year / 12)} per month`,
    tone: averages.investment_dividends >= investments.dividends_last_year / 12 ? "good" : "bad",
  });

  setTile("tile-fixed", {
    label: `Fixed costs per month, next ${averages.months} months`,
    value: formatWholeMoney(averages.fixed),
    "value-tone": moneyTone(averages.fixed),
    note: "Recurring payments and the budget",
  });

  const oneOffs = forecast.average_gain;
  const plannedNote = oneOffs.planned ? `, ${formatWholeMoney(oneOffs.planned)} of it planned` : "";
  setTile("tile-variable", {
    label: `One-off spending per month, next ${oneOffs.months} months`,
    value: formatWholeMoney(oneOffs.one_off),
    "value-tone": moneyTone(oneOffs.one_off),
    note: `After money back${plannedNote}. Last ${oneOffs.months} months: ${formatWholeMoney(oneOffs.past_one_off)} per month`,
    tone: oneOffs.one_off >= oneOffs.past_one_off ? "good" : "bad",
  });

  showBreakdowns(forecast);
}

function moneyRow(label, cents, isTotal = false) {
  return { label, value: formatMoney(cents), tone: moneyTone(cents), isTotal };
}

function showBreakdowns(forecast) {
  const income = forecast.average_parts.filter((part) => part.cents > 0);
  const costs = forecast.average_parts.filter((part) => part.cents < 0);
  document.getElementById("tile-income").breakdown = [
    ...income.map((part) => moneyRow(part.label, part.cents)),
    moneyRow("Average per month", forecast.average_gain.income, true),
  ];
  document.getElementById("tile-fixed").breakdown = [
    ...costs.map((part) => moneyRow(part.label, part.cents)),
    moneyRow("Average per month", forecast.average_gain.fixed, true),
  ];

  const season = forecast.one_off_season;
  const oneTime = forecast.large_one_offs.filter((purchase) => purchase.is_one_time);
  document.getElementById("tile-variable").breakdown = [
    ...forecast.average_gain.one_off_months.map((part) => moneyRow(formatMonth(part.month), part.cents)),
    moneyRow(`Average per month`, forecast.average_gain.one_off, true),
    ...(forecast.average_gain.planned ? [moneyRow("Of which planned purchases", forecast.average_gain.planned)] : []),
    moneyRow(`Based on last ${season.level_months / 12} years, after money back`, season.monthly),
    ...(oneTime.length ? [{ label: "Left out as one-time", value: `${oneTime.length} purchases` }] : []),
  ];

  const average = forecast.average_gain;
  document.getElementById("tile-saving").breakdown = [
    moneyRow("Fixed income", average.income),
    moneyRow("Fixed costs", average.fixed),
    moneyRow("One-off spending", average.one_off),
    moneyRow("Kept", average.kept, true),
    moneyRow("Trading 212 growth", average.investment_growth),
    moneyRow(`Gain per month, next ${average.months} months`, average.kept + average.investment_growth, true),
    moneyRow(`Last ${average.months} months, kept`, average.past_kept),
    average.past_investment_growth === null
      ? { label: `Last ${average.months} months, Trading 212 growth`, value: "Unknown" }
      : moneyRow(`Last ${average.months} months, Trading 212 growth`, average.past_investment_growth),
  ];

  const coming = forecast.average_gain;
  const yearEnd = coming.investment_end;
  document.getElementById("tile-investments").breakdown = [
    moneyRow("Price growth per month", coming.investment_growth - coming.investment_dividends),
    moneyRow("Dividends per month", coming.investment_dividends),
    moneyRow("Growth per month", coming.investment_growth, true),
    moneyRow("Your deposits per month", coming.investment_deposits),
    { label: "Value now", value: formatMoney(forecast.investments.value) },
    { label: `Value, ${formatMonth(yearEnd.start.slice(0, 7))}`, value: formatMoney(yearEnd.investment_value), isTotal: true },
    ...(yearEnd.investment_low === null ? [] : [{ label: "Likely range", value: `${formatWholeMoney(yearEnd.investment_low)} to ${formatWholeMoney(yearEnd.investment_high)}` }]),
  ];

  const stocks = forecast.dividends_by_stock;
  const shown = stocks.slice(0, 5);
  const rest = stocks.slice(5);
  document.getElementById("tile-dividends").breakdown = [
    moneyRow("Expected next 12 months", forecast.average_gain.investment_dividends * 12, true),
    ...shown.map((stock) => moneyRow(`${stock.stock}, last 12 months`, stock.cents)),
    ...(rest.length ? [moneyRow(`${rest.length} other stocks`, sum(rest.map((stock) => stock.cents)))] : []),
    moneyRow("Received last 12 months", forecast.investments.dividends_last_year, true),
  ];
}

function joinedForecast(rows, key, actualKey = key) {
  const firstForecast = rows.findIndex((row) => row.is_forecast);
  return rows.map((row, index) => (row.is_forecast ? row[key] : index === firstForecast - 1 ? row[actualKey] : null));
}

function likelyRangeColumn(lowKey, highKey) {
  return {
    key: lowKey,
    label: "Likely range",
    align: "end",
    noWrap: true,
    format: (cents, row) => (row.is_forecast ? `${formatWholeMoney(cents)} to ${formatWholeMoney(row[highKey])}` : ""),
  };
}

function showTimeline(rows, granularity) {
  const spansYears = rows[0].start.slice(0, 4) !== rows.at(-1).end.slice(0, 4);
  const formatLabel = (start) => formatPeriod(start, granularity, spansYears);
  const actual = (key) => rows.map((row) => (row.is_forecast ? null : row[key]));
  const labels = rows.map((row) => row.start);
  const hasRanges = hasInvestments && rows.some((row) => row.investment_low !== null);

  document.getElementById("balance-chart").data = {
    labels,
    formatLabel,
    formatValue: formatCompactMoney,
    series: [
      ...(hasInvestments
        ? [
            { name: "Total actual", color: "series-4", endDot: true, values: actual("total") },
            { name: "Total forecast", color: "series-4", dashed: true, values: joinedForecast(rows, "total") },
          ]
        : []),
      ...(hasRanges
        ? [{ name: "Total likely range", color: "series-4", band: { low: joinedForecast(rows, "total_low", "total"), high: joinedForecast(rows, "total_high", "total") } }]
        : []),
      { name: "Bank actual", color: "series-1", endDot: true, values: actual("balance") },
      { name: "Bank forecast", color: "series-1", dashed: true, values: joinedForecast(rows, "balance") },
    ],
  };

  const optionalMoney = (cents) => (cents === null ? "Unknown" : formatMoney(cents));
  const periodColumn = { key: "start", label: "Period", format: formatLabel, noWrap: true };
  const kindColumn = {
    key: "is_forecast",
    label: "",
    format: (isForecast) => Object.assign(document.createElement("span"), { className: isForecast ? "forecast-mark" : "muted", textContent: isForecast ? "Forecast" : "Actual" }),
  };
  const flowKindColumn = {
    ...kindColumn,
    format: (isForecast, row) =>
      row.is_partly_forecast
        ? Object.assign(document.createElement("span"), { className: "forecast-mark", textContent: "Actual + forecast" })
        : kindColumn.format(isForecast),
  };
  document.getElementById("balance-card").table = {
    columns: [
      periodColumn,
      kindColumn,
      { key: "balance", label: "Bank", align: "end", format: optionalMoney },
      { key: "investment_value", label: "Trading 212", align: "end", format: optionalMoney },
      { key: "total", label: "Total", align: "end", format: optionalMoney },
      ...(hasRanges ? [likelyRangeColumn("total_low", "total_high")] : []),
    ],
    rows,
  };

  document.getElementById("investments-chart").data = {
    labels,
    formatLabel,
    formatValue: formatCompactMoney,
    series: [
      { name: "Invested", color: "series-3", values: actual("invested") },
      { name: "Value actual", color: "series-2", endDot: true, values: actual("investment_value") },
      { name: "Value forecast", color: "series-2", dashed: true, values: joinedForecast(rows, "investment_value") },
      ...(hasRanges
        ? [
            {
              name: "Likely range",
              color: "series-2",
              band: { low: joinedForecast(rows, "investment_low", "investment_value"), high: joinedForecast(rows, "investment_high", "investment_value") },
            },
          ]
        : []),
    ],
  };

  document.getElementById("investments-card").table = {
    columns: [
      periodColumn,
      kindColumn,
      { key: "invested", label: "Invested", align: "end", format: (cents, row) => (row.is_forecast ? "" : formatMoney(cents)) },
      { key: "investment_value", label: "Value", align: "end", format: optionalMoney },
      ...(hasRanges ? [likelyRangeColumn("investment_low", "investment_high")] : []),
    ],
    rows,
  };

  document.getElementById("cash-flow-chart").data = {
    labels,
    formatLabel,
    formatValue: formatCompactMoney,
    series: [
      { name: "Money in", color: "series-1", stack: "in", values: rows.map((row) => row.money_in - row.forecast_money_in) },
      { name: "Money in, forecast", color: "series-1", stack: "in", faded: true, values: rows.map((row) => row.forecast_money_in) },
      { name: "Money out", color: "series-2", stack: "out", values: rows.map((row) => row.forecast_money_out - row.money_out) },
      { name: "Money out, forecast", color: "series-2", stack: "out", faded: true, values: rows.map((row) => -row.forecast_money_out) },
    ],
  };

  document.getElementById("cash-flow-card").table = {
    columns: [
      periodColumn,
      flowKindColumn,
      { key: "money_in", label: "In", align: "end", signed: true, format: formatMoney },
      { key: "money_out", label: "Out", align: "end", signed: true, format: formatMoney },
      { key: "net", label: "Net", align: "end", signed: true, format: formatMoney },
    ],
    rows,
  };

  document.getElementById("dividends-chart").data = {
    labels,
    formatLabel,
    formatValue: formatMoney,
    series: [
      { name: "Dividends", color: "series-3", stack: "dividends", values: rows.map((row) => row.dividends - row.forecast_dividends) },
      { name: "Dividends, forecast", color: "series-3", stack: "dividends", faded: true, values: rows.map((row) => row.forecast_dividends) },
    ],
  };

  document.getElementById("dividends-card").table = {
    columns: [periodColumn, flowKindColumn, { key: "dividends", label: "Dividends", align: "end", signed: true, format: formatMoney }],
    rows,
  };
}

function fullMonthName(month) {
  return new Date(Date.UTC(2000, month - 1, 1)).toLocaleString("en-GB", { month: "long", timeZone: "UTC" });
}

function busiestMonths(factors) {
  const [first, second] = factors.map((factor, index) => ({ factor, month: index + 1 })).sort((a, b) => b.factor - a.factor);
  return `${fullMonthName(first.month)} and ${fullMonthName(second.month)}`;
}

function budgetDetail(budget) {
  const ownStarts = budget.lines.filter((line) => line.from).length;
  const general = budget.start_month ? `${budget.lines.length} lines from ${formatMonth(budget.start_month)}` : `${budget.lines.length} lines, no general start month`;
  const own = ownStarts ? `, ${ownStarts} with their own start` : "";
  return `${general}${own}. Off: matched spending counts as one-offs`;
}

function plannedDetail(planned) {
  const counted = planned.filter((purchase) => purchase.remaining);
  return planned.length
    ? `${counted.length} of ${planned.length} still counted, ${formatWholeMoney(sum(counted.map((purchase) => purchase.remaining)))} in total. Off: left out of the forecast`
    : "None added";
}

function showSettings(forecast) {
  const { settings, budget, recurring, one_off_season: season, investments } = forecast;
  const varyingBills = recurring.filter((payment) => payment.period.endsWith("varies"));
  const deposits = recurring.filter((payment) => payment.party === "Trading 212 deposit");
  const items = [
    { label: "Recurring payments", detail: `${recurring.length} active, always included` },
    {
      name: "budget",
      label: "Budget lines",
      detail: budgetDetail(budget),
    },
    {
      name: "varying_bills",
      label: "Bills that change amount",
      detail: settings.varying_bills
        ? varyingBills.map((payment) => `${payment.party.slice(0, 32)} ${formatMoney(-payment.cents)} per month`).join(", ") || "None found"
        : "Off: they count as one-offs",
    },
    {
      name: "one_offs",
      label: "Seasonal one-off allowance",
      detail: `${formatWholeMoney(-season.monthly)} per month on average after money back, most in ${busiestMonths(season.factors)}`,
    },
    {
      name: "planned",
      label: "Planned purchases",
      detail: plannedDetail(forecast.planned),
    },
    {
      name: "extra_pay",
      label: "Extra pay (holiday pay, 13th month)",
      detail: forecast.extra_pay.length
        ? forecast.extra_pay
            .map(
              (extra) =>
                `${fullMonthName(extra.month)} ${formatMoney(extra.cents)}: ` +
                (extra.years
                  ? `${formatNumber(extra.ratio, { maximumFractionDigits: 2 })} × monthly salary, learned from ${extra.years} past years`
                  : "8% of a year's salary, the Dutch minimum, until your history has one"),
            )
            .join("; ")
        : "None found in your salary history",
    },
    {
      name: "trading212_deposits",
      label: "Recurring Trading 212 deposits",
      detail: deposits.map((payment) => `${formatMoney(-payment.cents)} ${payment.period}`).join(", ") || "None recurring",
    },
    { name: "trading212_growth", label: "Trading 212 growth", detail: `${percent(investments.portfolio_annual)} per year, dividends included` },
    { name: "likely_ranges", label: "Likely ranges", detail: "Where 8 in 10 Trading 212 outcomes land" },
  ].filter((item) => forecast.has_investments || !["trading212_deposits", "trading212_growth", "likely_ranges"].includes(item.name));
  document.getElementById("settings-list").replaceChildren(
    ...items.map((item) => {
      const row = document.createElement("label");
      const isOn = item.name ? settings[item.name] : true;
      row.className = isOn ? "setting" : "setting is-off";
      const toggle = document.createElement("input");
      toggle.type = "checkbox";
      toggle.checked = isOn;
      toggle.disabled = !item.name;
      toggle.name = item.name ?? "recurring";
      const text = document.createElement("span");
      const title = document.createElement("span");
      title.className = "setting-label";
      title.textContent = item.label;
      const detail = document.createElement("span");
      detail.className = "muted";
      detail.textContent = item.detail;
      text.append(title, detail);
      row.append(toggle, text);
      return row;
    }),
  );
}

function showLargeOneOffs(forecast) {
  document.getElementById("large-one-off-minimum").textContent = formatWholeMoney(forecast.large_one_off_minimum);
  const months = forecast.one_off_season.level_months;
  const ticked = forecast.large_one_offs.filter((purchase) => purchase.is_one_time);
  document.getElementById("large-one-offs-status").textContent = ticked.length
    ? `${ticked.length} left out: ${formatWholeMoney(-sum(ticked.map((purchase) => purchase.cents)) / months)} per month less in the average`
    : "";
  document.getElementById("large-one-offs").replaceChildren(
    ...(forecast.large_one_offs.length
      ? forecast.large_one_offs.map((purchase) => {
          const row = document.createElement("label");
          row.className = purchase.is_one_time ? "setting is-off" : "setting";
          const toggle = document.createElement("input");
          toggle.type = "checkbox";
          toggle.checked = purchase.is_one_time;
          toggle.disabled = purchase.planned !== null;
          toggle.value = purchase.id;
          const text = document.createElement("span");
          const title = document.createElement("span");
          title.className = "setting-label";
          const amount = Object.assign(document.createElement("span"), { className: "money-negative", textContent: formatMoney(purchase.cents) });
          title.append(amount, ` ${purchase.party}`);
          const detail = document.createElement("span");
          detail.className = "muted";
          const choice = purchase.planned !== null ? `planned purchase ${purchase.planned}, left out` : purchase.is_one_time ? "one-time, left out" : "counted in the average";
          detail.textContent = `${formatDate(purchase.date)}, ${choice}`;
          text.append(title, detail);
          row.append(toggle, text);
          return row;
        })
      : [Object.assign(document.createElement("p"), { className: "muted", textContent: "None" })]),
  );
}

function repeatLabel(repeat) {
  if (!repeat) {
    return "One-off";
  }
  const unit = repeat.every === 1 ? repeat.unit.slice(0, -1) : repeat.unit;
  const every = repeat.every === 1 ? `Every ${unit}` : `Every ${repeat.every} ${unit}`;
  return repeat.until ? `${every} until ${formatDate(repeat.until)}` : every;
}

function showNewPayments(forecast) {
  document.getElementById("new-payments").replaceChildren(
    ...(forecast.new_payments.length
      ? forecast.new_payments.map((payment) => {
          const row = document.createElement("div");
          row.className = "setting cadence-row";
          const choose = document.createElement("button");
          choose.type = "button";
          choose.className = payment.repeat ? "link primary" : "link";
          choose.textContent = repeatLabel(payment.repeat);
          choose.addEventListener("click", () => openRepeatDialog(payment));
          const text = document.createElement("span");
          const title = document.createElement("span");
          title.className = "setting-label";
          const amount = Object.assign(document.createElement("span"), { className: moneyTone(payment.cents), textContent: formatMoney(payment.cents) });
          title.append(amount, ` ${payment.party}`);
          const detail = document.createElement("span");
          detail.className = "muted";
          detail.textContent = `${formatDate(payment.date)}, ${payment.repeat ? "forecast as repeating" : "one-off unless it repeats"}`;
          text.append(title, detail);
          row.append(text, choose);
          return row;
        })
      : [Object.assign(document.createElement("p"), { className: "muted", textContent: "None" })]),
  );
}

function showBudget(forecast) {
  document.getElementById("budget-editor").budget = forecast.budget;
  document.getElementById("one-offs-table").table = {
    columns: [
      { key: "party", label: "Counterparty", format: (party) => (party.length > 48 ? `${party.slice(0, 47)}…` : party) },
      { key: "average", label: "Per month", align: "end", signed: true, format: formatMoney },
    ],
    rows: forecast.recent_one_offs,
  };
}

function showTables(forecast, accounts) {
  document.getElementById("recurring-table").table = {
    columns: [
      { key: "party", label: "Counterparty" },
      { key: "period", label: "Every", format: (period, row) => (row.until ? `${period} until ${formatDate(row.until)}` : period) },
      { key: "last_date", label: "Last", format: formatDate, noWrap: true },
      { key: "cents", label: "Amount", align: "end", signed: true, format: formatMoney },
    ],
    rows: forecast.recurring,
  };

  document.getElementById("accounts-table").table = {
    columns: [
      { key: "bank", label: "Bank" },
      { key: "name", label: "Account" },
      { key: "balance", label: "Balance", align: "end", format: (cents) => (cents === null ? "" : formatMoney(cents)) },
      {
        key: "consent_valid_until",
        label: "Access",
        format: (validUntil, account) => (["card", "savings"].includes(account.source) ? `CSV import, up to ${formatDate(account.last_transaction)}` : consentStatus(validUntil)),
      },
    ],
    rows: accounts,
  };
}

function showFooter(forecast, accounts, transactionCount) {
  document.getElementById("history-since").textContent = `History since ${formatDate(forecast.first_date)}`;
  document.getElementById("transaction-count").textContent = `${formatNumber(transactionCount)} transactions`;
  const consentEnds = accounts.map((account) => account.consent_valid_until).filter(Boolean).sort();
  const accessUntil = document.getElementById("access-until");
  accessUntil.textContent = consentEnds.length ? `Bank access until ${formatDate(consentEnds[0])}` : "";
  accessUntil.className = consentEnds.length && daysUntil(consentEnds[0]) < CONSENT_WARNING_DAYS ? "money-negative" : "";
  document.getElementById("account-count").textContent = `${accounts.length} accounts`;
}

function setUpTabs() {
  for (const tabList of document.querySelectorAll("[role=tablist]")) {
    const tabs = [...tabList.querySelectorAll("[role=tab]")];
    const select = (chosen) => {
      for (const tab of tabs) {
        const isChosen = tab === chosen;
        tab.setAttribute("aria-selected", String(isChosen));
        document.getElementById(tab.dataset.panel).hidden = !isChosen;
      }
      store(`tab:${tabList.dataset.tabs}`, chosen.dataset.panel);
    };
    const saved = loadStored(`tab:${tabList.dataset.tabs}`, null);
    select(tabs.find((tab) => tab.dataset.panel === saved) ?? tabs[0]);
    for (const tab of tabs) {
      tab.addEventListener("click", () => select(tab));
    }
  }
}

setUpTabs();

let hasInvestments = true;

function showDashboard({ forecast, region, accounts, last_synced: lastSynced, transaction_count: transactionCount }) {
  setRegion(region);
  hasInvestments = forecast.has_investments;
  document.body.classList.toggle("no-investments", !hasInvestments);
  showBlocks();
  showSummary(forecast, accounts, lastSynced);
  showFooter(forecast, accounts, transactionCount);
  syncSources = { accounts, lastSynced };
  showConsentWarning(accounts);
  showBudget(forecast);
  plannedList = forecast.planned;
  plannedPurchases.purchases = forecast.planned;
  showSettings(forecast);
  showLargeOneOffs(forecast);
  showNewPayments(forecast);
  showTables(forecast, accounts);
}

async function fetchDashboard(request) {
  const response = await fetch(request);
  if (!response.ok) {
    throw new Error(`${response.status} ${await response.text()}`);
  }
  return response.json();
}

const charts = document.getElementById("charts");
const rangeFilter = document.getElementById("range-filter");

async function loadTimeline({ from, to, granularity }) {
  charts.classList.add("refreshing");
  const whatIf = loadStored("what-if-deposit", null);
  const query = { from, to, granularity, ...(whatIf === null ? {} : { deposit: whatIf * 100 }) };
  try {
    showTimeline(await fetchDashboard(`api/timeline?${new URLSearchParams(query)}`), granularity);
  } finally {
    charts.classList.remove("refreshing");
  }
}

function isoDate(day) {
  return day.toISOString().slice(0, 10);
}

function shiftMonths(isoDay, months) {
  const day = new Date(`${isoDay}T00:00:00Z`);
  day.setUTCMonth(day.getUTCMonth() + months);
  return isoDate(day);
}

function rangePresets(forecast) {
  const today = forecast.today;
  const year = today.slice(0, 4);
  return [
    { label: "This year", from: `${year}-01-01`, to: `${year}-12-31` },
    { label: "Last 12 months", from: shiftMonths(today, -12), to: today },
    { label: "Next 12 months", from: today, to: shiftMonths(today, 12) },
    { label: "2 years back and ahead", from: shiftMonths(today, -24), to: shiftMonths(today, 24) },
    { label: "Last 5 years", from: shiftMonths(today, -60), to: today },
    { label: "Next 5 years", from: today, to: shiftMonths(today, 60) },
    { label: "All", from: forecast.first_date, to: shiftMonths(today, 12) },
  ];
}

rangeFilter.addEventListener("range-change", (event) => {
  store("range", rangeFilter.selection);
  loadTimeline(event.detail).catch(showError);
});

function savedRange(presets) {
  const saved = loadStored("range", null);
  if (saved?.preset === "custom") {
    return { presets, selected: "custom", granularity: saved.granularity, from: saved.from, to: saved.to };
  }
  const index = Number(saved?.preset);
  return { presets, selected: presets[index] ? index : 0, granularity: saved?.granularity ?? "month" };
}

const settingsDialog = document.getElementById("settings-dialog");

function openSettings(panel) {
  if (panel) {
    settingsDialog.querySelector(`[role=tab][data-panel="${panel}"]`).click();
  }
  settingsDialog.showModal();
}

document.getElementById("settings-button").addEventListener("click", () => openSettings(null));
document.getElementById("imports-button").addEventListener("click", () => openSettings("settings-imports"));

const themeChoice = document.getElementById("theme-choice");
themeChoice.querySelector(`input[value="${loadStored("theme", "system")}"]`).checked = true;
themeChoice.addEventListener("change", (event) => {
  store("theme", event.target.value);
  document.dispatchEvent(new Event("kasblik-theme-chosen"));
});

const BLOCKS = [
  { id: "balance-card", label: "Balance" },
  { id: "cash-flow-card", label: "Money in and out" },
  { id: "investments-card", label: "Trading 212", investmentsOnly: true },
  { id: "dividends-card", label: "Trading 212 dividends", investmentsOnly: true },
  { id: "what-if-card", label: "What if: Trading 212 deposit per month", investmentsOnly: true },
  { id: "budget-card", label: "Budget" },
  { id: "planned-card", label: "Planned purchases" },
  { id: "forecast-details", label: "Forecast details", detail: "Payments and one-offs" },
];

function showBlocks() {
  const hiddenBlocks = loadStored("hidden-blocks", []);
  for (const block of BLOCKS) {
    document.getElementById(block.id).hidden = hiddenBlocks.includes(block.id);
  }
  document.getElementById("block-list").replaceChildren(
    ...BLOCKS.filter((block) => hasInvestments || !block.investmentsOnly).map((block) => {
      const row = document.createElement("label");
      row.className = "setting";
      const toggle = Object.assign(document.createElement("input"), { type: "checkbox", name: block.id, checked: !hiddenBlocks.includes(block.id) });
      const text = document.createElement("span");
      text.append(Object.assign(document.createElement("span"), { className: "setting-label", textContent: block.label }));
      if (block.detail) {
        text.append(Object.assign(document.createElement("span"), { className: "muted", textContent: block.detail }));
      }
      row.append(toggle, text);
      return row;
    }),
  );
}

document.getElementById("block-list").addEventListener("change", (event) => {
  const hiddenBlocks = loadStored("hidden-blocks", []).filter((id) => id !== event.target.name);
  store("hidden-blocks", event.target.checked ? hiddenBlocks : [...hiddenBlocks, event.target.name]);
  showBlocks();
});

async function importFile(event, log) {
  const [file] = event.target.files;
  if (!file) {
    return;
  }
  log.replaceChildren(Object.assign(document.createElement("li"), { textContent: `Importing ${file.name}...` }));
  try {
    const result = await fetchDashboard(
      new Request("api/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: file.name, content: decodeCsv(await file.arrayBuffer()) }),
      }),
    );
    const lines = result.error ? [`Not imported: ${result.error}`] : result.log;
    log.replaceChildren(...lines.map((line) => Object.assign(document.createElement("li"), { className: result.error ? "money-negative" : "", textContent: line })));
    if (!result.error) {
      showDashboard(await fetchDashboard("api/dashboard"));
      await loadTimeline(rangeFilter.value);
    }
  } catch (error) {
    log.replaceChildren(Object.assign(document.createElement("li"), { className: "money-negative", textContent: `Not imported: ${error.message}` }));
  } finally {
    event.target.value = "";
  }
}

for (const [input, log] of [
  ["import-history-file", "import-history-log"],
  ["import-card-file", "import-card-log"],
]) {
  document.getElementById(input).addEventListener("change", (event) => importFile(event, document.getElementById(log)));
}

const reconnectDialog = document.getElementById("reconnect-dialog");

async function openReconnect(bank) {
  document.getElementById("reconnect-heading").textContent = bank ? `Reconnect ${bank}` : "Connect a bank";
  document.getElementById("reconnect-link").hidden = true;
  document.getElementById("reconnect-finish-form").hidden = true;
  for (const status of reconnectDialog.querySelectorAll(".setup-status")) {
    status.textContent = "";
  }
  settingsDialog.close();
  reconnectDialog.showModal();
  const select = document.getElementById("reconnect-bank");
  select.replaceChildren(...(bank ? [new Option(bank, bank)] : []));
  try {
    const banks = (await postSetup({ step: "banks", country: document.getElementById("reconnect-country").value })).banks;
    select.replaceChildren(...banks.map((name) => new Option(name, name, false, name === bank)));
  } catch (error) {
    setupStatus(document.getElementById("reconnect-login-form"), error.message, true);
  }
}

document.getElementById("connect-new-bank").addEventListener("click", () => openReconnect(null));

document.getElementById("reconnect-country").addEventListener("change", async (event) => {
  try {
    const banks = (await postSetup({ step: "banks", country: event.target.value })).banks;
    document.getElementById("reconnect-bank").replaceChildren(...banks.map((name) => new Option(name, name)));
  } catch (error) {
    setupStatus(event.target.form, error.message, true);
  }
});

document.getElementById("reconnect-login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  setupStatus(form, "Asking the bank...");
  try {
    const login = await postSetup({ step: "login", bank: document.getElementById("reconnect-bank").value, country: document.getElementById("reconnect-country").value });
    const link = Object.assign(document.createElement("a"), { href: login.url, target: "_blank", rel: "noopener", textContent: `Log in at ${login.bank}` });
    const paragraph = document.getElementById("reconnect-link");
    paragraph.replaceChildren(link, ` (access runs until ${formatDate(login.valid_until)})`);
    paragraph.hidden = false;
    document.getElementById("reconnect-finish-form").hidden = false;
    setupStatus(form, "");
  } catch (error) {
    setupStatus(form, error.message, true);
  }
});

document.getElementById("reconnect-paste").addEventListener("click", async () => {
  const form = document.getElementById("reconnect-finish-form");
  try {
    const address = (await navigator.clipboard.readText()).trim();
    if (!address.includes("code=")) {
      setupStatus(form, "The clipboard doesn't hold the bank's address yet. Copy the address bar of the page you landed on first.", true);
      return;
    }
    document.getElementById("reconnect-landed-url").value = address;
    form.requestSubmit();
  } catch {
    setupStatus(form, "The browser didn't allow reading the clipboard. Paste the address in the field instead.", true);
  }
});

document.getElementById("reconnect-finish-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  setupStatus(form, "Connecting and fetching transactions...");
  try {
    const result = await postSetup({ step: "finish", redirect_url: document.getElementById("reconnect-landed-url").value });
    form.reset();
    setupStatus(form, result.log.join(" "));
    showDashboard(await fetchDashboard("api/dashboard"));
    await loadTimeline(rangeFilter.value);
  } catch (error) {
    setupStatus(form, error.message, true);
  }
});

const syncButton = document.getElementById("sync-button");
const syncDialog = document.getElementById("sync-dialog");
let syncSources = { accounts: [], lastSynced: null };

function showSyncSources() {
  const banks = {};
  for (const account of syncSources.accounts.filter((account) => account.source === "enable_banking")) {
    banks[account.bank] = (banks[account.bank] ?? 0) + 1;
  }
  const lines = [
    ...Object.entries(banks).map(([bank, count]) => `${bank} (${count} ${count === 1 ? "account" : "accounts"}): new transactions (with a week of overlap) and balances, via PSD2`),
    ...(syncSources.accounts.some((account) => account.source === "trading212") ? ["Trading 212: transactions, orders, dividends and current value"] : []),
    "Stock closing prices (Tiingo) and EUR/USD rates (ECB) for the Trading 212 history",
  ];
  document.getElementById("sync-sources").replaceChildren(...lines.map((line) => Object.assign(document.createElement("li"), { textContent: line })));
}

syncButton.addEventListener("click", () => {
  showSyncSources();
  syncDialog.showModal();
});

syncDialog.addEventListener("close", async () => {
  if (syncDialog.returnValue !== "sync") {
    return;
  }
  syncButton.disabled = true;
  syncButton.classList.add("spinning");
  document.getElementById("updated").textContent = "Syncing...";
  const log = document.getElementById("sync-log");
  try {
    const result = await fetchDashboard(
      new Request("api/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }),
    );
    const summary = document.getElementById("sync-summary");
    summary.textContent = result.error ? `Sync stopped: ${result.error}` : "Sync done";
    summary.className = result.error ? "money-negative" : "money-positive";
    document.getElementById("sync-lines").replaceChildren(
      ...result.log.map((line) => {
        const item = document.createElement("li");
        item.textContent = line;
        return item;
      }),
    );
    log.hidden = false;
    showDashboard(await fetchDashboard("api/dashboard"));
    await loadTimeline(rangeFilter.value);
  } catch (error) {
    showError(error);
  } finally {
    syncButton.disabled = false;
    syncButton.classList.remove("spinning");
    document.getElementById("updated").textContent = `Last synced ${formatDate(syncSources.lastSynced)}`;
  }
});

document.getElementById("settings-list").addEventListener("change", async (event) => {
  const status = document.getElementById("settings-status");
  status.textContent = "Saving...";
  try {
    const data = await fetchDashboard(
      new Request("api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ [event.target.name]: event.target.checked }),
      }),
    );
    showDashboard(data);
    await loadTimeline(rangeFilter.value);
    status.textContent = "Saved";
  } catch (error) {
    status.textContent = `Not saved: ${error.message}`;
  }
});

document.getElementById("large-one-offs").addEventListener("change", async (event) => {
  const status = document.getElementById("large-one-offs-status");
  status.textContent = "Saving...";
  try {
    const data = await fetchDashboard(
      new Request("api/one-time", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: event.target.value, is_one_time: event.target.checked }),
      }),
    );
    showDashboard(data);
    await loadTimeline(rangeFilter.value);
  } catch (error) {
    status.textContent = `Not saved: ${error.message}`;
  }
});

const whatIfSlider = document.getElementById("what-if-deposit");
let currentDeposit = 0;
let whatIfTimer = null;

function showWhatIfValue() {
  const isCurrent = loadStored("what-if-deposit", null) === null;
  document.getElementById("what-if-value").textContent =
    `${formatWholeMoney(Number(whatIfSlider.value) * 100)} per month${isCurrent ? " (current)" : ""}`;
  document.getElementById("what-if-reset").hidden = isCurrent;
}

async function loadWhatIf() {
  const result = await fetchDashboard(`api/what-if?deposit=${Number(whatIfSlider.value) * 100}`);
  const lowest = result.lowest_balance;
  const lowestText = document.getElementById("what-if-lowest");
  lowestText.textContent = `Lowest bank balance in the next ${result.horizons.at(-1).years} years: ${formatWholeMoney(lowest.cents)} in ${formatMonth(lowest.month)}`;
  lowestText.className = moneyTone(lowest.cents);
  document.getElementById("what-if-table").table = {
    columns: [
      { key: "years", label: "In", format: (years, row) => `${years} ${years === 1 ? "year" : "years"} (${formatMonth(row.month)})`, noWrap: true },
      { key: "balance", label: "Bank", align: "end", format: formatWholeMoney },
      { key: "invested", label: "Put in", align: "end", format: formatWholeMoney },
      { key: "investment_value", label: "Trading 212", align: "end", format: formatWholeMoney },
      {
        key: "investment_low",
        label: "Likely range",
        align: "end",
        noWrap: true,
        format: (cents, row) => (cents === null ? "" : `${formatWholeMoney(cents)} to ${formatWholeMoney(row.investment_high)}`),
      },
      { key: "total", label: "Net worth", align: "end", format: formatWholeMoney },
    ],
    rows: result.horizons,
  };
}

function startWhatIf(forecast) {
  currentDeposit = Math.round(forecast.deposit_now / 500) * 5;
  whatIfSlider.value = loadStored("what-if-deposit", currentDeposit);
  showWhatIfValue();
  return loadWhatIf();
}

whatIfSlider.addEventListener("input", () => {
  store("what-if-deposit", Number(whatIfSlider.value));
  showWhatIfValue();
  clearTimeout(whatIfTimer);
  whatIfTimer = setTimeout(() => {
    loadWhatIf().catch(showError);
    loadTimeline(rangeFilter.value).catch(showError);
  }, 250);
});

document.getElementById("what-if-reset").addEventListener("click", () => {
  forget("what-if-deposit");
  whatIfSlider.value = currentDeposit;
  showWhatIfValue();
  loadWhatIf().catch(showError);
  loadTimeline(rangeFilter.value).catch(showError);
});

const repeatDialog = document.getElementById("repeat-dialog");
let repeatPayment = null;

function openRepeatDialog(payment) {
  repeatPayment = payment;
  const repeat = payment.repeat ?? { every: 1, unit: "months", until: null };
  document.getElementById("repeat-payment").textContent = `${formatMoney(payment.cents)} ${payment.party}, ${formatDate(payment.date)}`;
  document.getElementById("repeat-every").value = repeat.every;
  document.getElementById("repeat-unit").value = repeat.unit;
  document.getElementById("repeat-until").value = repeat.until ?? "";
  repeatDialog.showModal();
}

repeatDialog.addEventListener("close", async () => {
  if (repeatDialog.returnValue === "cancel" || !repeatPayment) {
    return;
  }
  const repeat =
    repeatDialog.returnValue === "save"
      ? {
          every: Number(document.getElementById("repeat-every").value),
          unit: document.getElementById("repeat-unit").value,
          until: document.getElementById("repeat-until").value || null,
        }
      : null;
  const status = document.getElementById("new-payments-status");
  status.textContent = "Saving...";
  try {
    const data = await fetchDashboard(
      new Request("api/repeating", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: repeatPayment.id, repeat }),
      }),
    );
    showDashboard(data);
    await loadTimeline(rangeFilter.value);
    status.textContent = "";
  } catch (error) {
    status.textContent = `Not saved: ${error.message}`;
  }
});

const lineDialog = document.getElementById("line-dialog");
const lineEditStatus = document.getElementById("line-edit-status");
const lineRemove = document.getElementById("line-remove");
let detailsLineIndex = null;

function openLineDialog() {
  lineEditStatus.textContent = "";
  lineRemove.textContent = "Remove line";
  lineDialog.showModal();
}

function openNewLine() {
  detailsLineIndex = null;
  document.getElementById("line-dialog-heading").textContent = "New budget line";
  document.getElementById("line-edit").reset();
  document.getElementById("line-details").hidden = true;
  lineRemove.hidden = true;
  openLineDialog();
}

async function showLineDetails(index) {
  const details = await fetchDashboard(`api/budget-line?index=${index}`);
  detailsLineIndex = index;
  document.getElementById("line-details").hidden = false;
  lineRemove.hidden = false;
  const isIncome = details.line.cents > 0;
  document.getElementById("line-dialog-heading").textContent = details.line.name;
  document.getElementById("line-name").value = details.line.name;
  document.getElementById("line-amount").value = formatPlainMoney(details.line.cents);
  document.getElementById("line-match").value = details.line.match.join(", ");
  document.getElementById("line-from").value = details.line.from ?? "";
  document.getElementById("line-until").value = details.line.until ?? "";
  document.getElementById("line-by-card").checked = details.line.by_card;
  const stats = [
    ["Budget per month", details.line.cents],
    [details.is_actual ? "Forecast uses (actual)" : "Forecast uses", details.forecast],
    ["This month", details.this_month],
    ["Average, last 3 months", details.average_3_months],
    ["Average, last 12 months", details.average_12_months],
  ];
  document.getElementById("line-summary").replaceChildren(
    ...stats.map(([label, cents]) => {
      const stat = document.createElement("div");
      const value = Object.assign(document.createElement("div"), { className: `line-stat-value ${moneyTone(cents)}`, textContent: formatMoney(cents) });
      stat.append(Object.assign(document.createElement("div"), { className: "muted", textContent: label }), value);
      return stat;
    }),
  );
  document.getElementById("line-chart").data = {
    labels: details.months.map((month) => month.month),
    formatLabel: (month) => formatMonth(month),
    formatValue: formatCompactMoney,
    series: [{ name: isIncome ? "Received" : "Spent", color: isIncome ? "series-1" : "series-2", values: details.months.map((month) => Math.abs(month.cents)) }],
  };
  document.getElementById("line-transactions-note").textContent =
    `${details.transactions.length} of ${details.transaction_count} matched transactions, since ${formatDate(details.transactions_from)}. Match words: ${details.line.match.join(", ") || "none"}`;
  document.getElementById("line-transactions").table = {
    columns: [
      { key: "date", label: "Date", format: formatDate, noWrap: true },
      { key: "party", label: "Counterparty" },
      { key: "account", label: "Account", format: accountLabel, noWrap: true },
      { key: "is_recurring", label: "", format: (isRecurring) => (isRecurring ? "Recurring" : "") },
      { key: "cents", label: "Amount", align: "end", signed: true, format: formatMoney },
    ],
    rows: details.transactions,
  };
  if (!lineDialog.open) {
    openLineDialog();
  }
}

document.getElementById("line-edit").addEventListener("submit", (event) => {
  event.preventDefault();
  try {
    const fields = {
      name: document.getElementById("line-name").value,
      amount: document.getElementById("line-amount").value,
      match: document.getElementById("line-match").value,
      starts: document.getElementById("line-from").value,
      until: document.getElementById("line-until").value,
      byCard: document.getElementById("line-by-card").checked,
    };
    if (detailsLineIndex === null) {
      detailsLineIndex = budgetEditor.addLine(fields);
    } else {
      budgetEditor.updateLine(detailsLineIndex, fields);
    }
    lineEditStatus.textContent = "Saving...";
  } catch (error) {
    lineEditStatus.textContent = `Not saved: ${error.message}`;
  }
});

lineRemove.addEventListener("click", () => {
  if (lineRemove.textContent === "Remove line") {
    lineRemove.textContent = "Click again to remove";
    return;
  }
  budgetEditor.removeLine(detailsLineIndex);
  lineDialog.close();
});

const budgetEditor = document.getElementById("budget-editor");
budgetEditor.addEventListener("budget-add", openNewLine);
budgetEditor.addEventListener("budget-details", (event) => showLineDetails(event.detail.index).catch(showError));
budgetEditor.addEventListener("budget-save", async (event) => {
  try {
    const data = await fetchDashboard(
      new Request("api/budget", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(event.detail) }),
    );
    showDashboard(data);
    await loadTimeline(rangeFilter.value);
    budgetEditor.status = "Saved";
    if (lineDialog.open) {
      await showLineDetails(detailsLineIndex);
      lineEditStatus.textContent = "Saved";
    }
  } catch (error) {
    budgetEditor.status = `Not saved: ${error.message}`;
    lineEditStatus.textContent = `Not saved: ${error.message}`;
  }
});

const plannedPurchases = document.getElementById("planned-purchases");
const plannedDialog = document.getElementById("planned-dialog");
const plannedEditStatus = document.getElementById("planned-edit-status");
const plannedRemove = document.getElementById("planned-remove");
let plannedIndex = null;
let plannedList = [];

function openPlannedDialog(purchase) {
  plannedIndex = purchase?.index ?? null;
  plannedEditStatus.textContent = "";
  plannedRemove.textContent = "Remove purchase";
  plannedRemove.hidden = true;
  document.getElementById("planned-details").hidden = true;
  document.getElementById("planned-dialog-heading").textContent = "New planned purchase";
  document.getElementById("planned-edit").reset();
  if (purchase) {
    showPlannedPurchase(purchase);
  }
  if (!plannedDialog.open) {
    plannedDialog.showModal();
  }
}

function showPlannedPurchase(purchase) {
  plannedRemove.hidden = false;
  document.getElementById("planned-details").hidden = false;
  document.getElementById("planned-dialog-heading").textContent = purchase.name;
  document.getElementById("planned-name").value = purchase.name;
  document.getElementById("planned-amount").value = purchase.cents > 0 ? `+${formatPlainMoney(purchase.cents)}` : formatPlainMoney(-purchase.cents);
  document.getElementById("planned-match").value = purchase.match.join(", ");
  document.getElementById("planned-month").value = purchase.month;
  document.getElementById("planned-until").value = purchase.until ?? "";
  document.getElementById("planned-paid").checked = purchase.is_paid;
  const stats = [
    ["Amount", purchase.cents],
    ["Paid so far", purchase.matched],
    ["Forecast still counts", purchase.remaining],
  ];
  document.getElementById("planned-summary").replaceChildren(
    ...stats.map(([label, cents]) => {
      const stat = document.createElement("div");
      const value = Object.assign(document.createElement("div"), { className: `line-stat-value ${moneyTone(cents)}`, textContent: formatMoney(cents) });
      stat.append(Object.assign(document.createElement("div"), { className: "muted", textContent: label }), value);
      return stat;
    }),
  );
  document.getElementById("planned-payments-note").textContent =
    `${periodLabel(purchase)}. ${purchase.payments.length} matched ${purchase.payments.length === 1 ? "payment" : "payments"} since ${formatDate(purchase.added)}. Match words: ${purchase.match.join(", ") || "none, mark it paid yourself"}`;
  document.getElementById("planned-payments").table = {
    columns: [
      { key: "date", label: "Date", format: formatDate, noWrap: true },
      { key: "party", label: "Counterparty" },
      { key: "description", label: "Description" },
      { key: "cents", label: "Amount", align: "end", signed: true, format: formatMoney },
    ],
    rows: purchase.payments,
  };
}

document.getElementById("planned-edit").addEventListener("submit", (event) => {
  event.preventDefault();
  try {
    const fields = {
      name: document.getElementById("planned-name").value,
      amount: document.getElementById("planned-amount").value,
      match: document.getElementById("planned-match").value,
      month: document.getElementById("planned-month").value,
      until: document.getElementById("planned-until").value,
      isPaid: document.getElementById("planned-paid").checked,
    };
    if (plannedIndex === null) {
      plannedIndex = plannedPurchases.addPurchase(fields);
    } else {
      plannedPurchases.updatePurchase(plannedIndex, fields);
    }
    plannedEditStatus.textContent = "Saving...";
  } catch (error) {
    plannedEditStatus.textContent = `Not saved: ${error.message}`;
  }
});

plannedRemove.addEventListener("click", () => {
  if (plannedRemove.textContent === "Remove purchase") {
    plannedRemove.textContent = "Click again to remove";
    return;
  }
  plannedPurchases.removePurchase(plannedIndex);
  plannedDialog.close();
});

plannedPurchases.addEventListener("planned-add", () => openPlannedDialog(null));
plannedPurchases.addEventListener("planned-edit", (event) => openPlannedDialog(plannedList[event.detail.index]));
plannedPurchases.addEventListener("planned-save", async (event) => {
  try {
    const data = await fetchDashboard(
      new Request("api/planned", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(event.detail) }),
    );
    showDashboard(data);
    await loadTimeline(rangeFilter.value);
    plannedPurchases.status = "Saved";
    if (plannedDialog.open) {
      showPlannedPurchase(plannedList[plannedIndex]);
      plannedEditStatus.textContent = "Saved";
    }
  } catch (error) {
    plannedPurchases.status = `Not saved: ${error.message}`;
    plannedEditStatus.textContent = `Not saved: ${error.message}`;
  }
});

function showError(error) {
  const message = document.createElement("p");
  message.className = "card error";
  message.textContent = `Could not load the dashboard data: ${error.message}`;
  document.querySelector("main").prepend(message);
}

async function postSetup(step) {
  const result = await fetchDashboard(
    new Request("api/setup", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(step) }),
  );
  if (result.error) {
    throw new Error(result.error);
  }
  return result;
}

function setupStatus(form, text, isError = false) {
  const status = form.querySelector(".setup-status");
  status.textContent = text;
  status.className = `setup-status form-status ${isError ? "money-negative" : "muted"}`;
}

function showSetupProgress(status) {
  document.getElementById("setup-step-bank-access").classList.toggle("is-done", status.enable_banking);
  document.getElementById("setup-step-connect").classList.toggle("is-done", status.banks.length > 0);
  document.getElementById("setup-step-keys").classList.toggle("is-done", status.trading212 || status.tiingo);
  document.getElementById("setup-connected").replaceChildren(
    ...status.banks.map((bank) =>
      Object.assign(document.createElement("li"), { textContent: `${bank.bank}: ${bank.accounts} account(s), access until ${formatDate(bank.valid_until)}` }),
    ),
  );
  document.getElementById("setup-done").disabled = status.banks.length === 0;
  document.getElementById("setup-done-note").textContent = status.banks.length ? "The first sync fetches your history; it can take a minute." : "Connect at least one bank first.";
}

function showSavedKeys(status) {
  const saved = [status.trading212 && "Trading 212", status.tiingo && "Tiingo"].filter(Boolean);
  document.getElementById("saved-keys").textContent = saved.length
    ? `Saved now: ${new Intl.ListFormat("en", { type: "conjunction" }).format(saved)}.`
    : "No keys saved yet.";
}

function fillCountries(status) {
  const names = new Intl.DisplayNames(["en"], { type: "region" });
  const guessed = navigator.languages.map((language) => language.split("-")[1]?.toUpperCase()).find((country) => status.countries.includes(country));
  const chosen = status.country ?? guessed ?? "";
  const options = () => [
    new Option("Choose your country", "", false, chosen === ""),
    ...status.countries.map((code) => new Option(names.of(code), code, false, code === chosen)).sort((a, b) => a.text.localeCompare(b.text)),
  ];
  for (const id of ["setup-home-country", "setup-country", "reconnect-country"]) {
    document.getElementById(id).replaceChildren(...options());
  }
}

function showImportFormats(importers) {
  for (const list of document.querySelectorAll(".import-formats")) {
    list.replaceChildren(
      ...importers
        .filter((importer) => importer.kind === list.dataset.kind)
        .map((importer) => {
          const item = document.createElement("li");
          item.append(Object.assign(document.createElement("strong"), { textContent: importer.name }), `: ${importer.how_to}`);
          return item;
        }),
    );
  }
}

function showTestedBanks(banks) {
  testedBanks = banks;
  const names = new Intl.ListFormat("en", { type: "conjunction" }).format(banks);
  for (const note of document.querySelectorAll(".tested-banks")) {
    note.textContent = `Tested with ${names}. Other banks connect the same way but are untested (beta): please report what doesn't work.`;
  }
}

function showBankChoices(banks) {
  document.getElementById("setup-bank").replaceChildren(...banks.map((bank) => new Option(bank, bank)));
}

async function runSetup(status) {
  document.body.classList.add("setting-up");
  document.getElementById("setup").hidden = false;
  document.getElementById("setup-redirect-shown").textContent = status.redirect_url;
  document.getElementById("setup-redirect-url").value = status.redirect_url;
  document.getElementById("setup-application-id").value = status.application_id;
  showSetupProgress(status);
  if (status.enable_banking) {
    showBankChoices((await postSetup({ step: "banks", country: document.getElementById("setup-country").value })).banks);
  }
}

document.getElementById("setup-redirect-url").addEventListener("input", (event) => {
  document.getElementById("setup-redirect-shown").textContent = event.target.value;
});

document.getElementById("setup-bank-access-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  setupStatus(form, "Checking...");
  try {
    const result = await postSetup({
      step: "enable_banking",
      application_id: document.getElementById("setup-application-id").value,
      key: await document.getElementById("setup-key-file").files[0].text(),
      redirect_url: document.getElementById("setup-redirect-url").value,
      country: document.getElementById("setup-home-country").value,
    });
    document.getElementById("setup-country").value = document.getElementById("setup-home-country").value;
    showBankChoices(result.banks);
    showSetupProgress(await fetchDashboard("api/setup"));
    setupStatus(form, "Saved, the connection works");
  } catch (error) {
    setupStatus(form, `Not saved: ${error.message}`, true);
  }
});

document.getElementById("setup-country").addEventListener("change", async (event) => {
  const form = event.target.form;
  try {
    showBankChoices((await postSetup({ step: "banks", country: event.target.value })).banks);
    setupStatus(form, "");
  } catch (error) {
    setupStatus(form, error.message, true);
  }
});

document.getElementById("setup-login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  setupStatus(form, "Asking the bank...");
  try {
    const login = await postSetup({ step: "login", bank: document.getElementById("setup-bank").value, country: document.getElementById("setup-country").value });
    const link = Object.assign(document.createElement("a"), { href: login.url, target: "_blank", rel: "noopener", textContent: `Log in at ${login.bank}` });
    const paragraph = document.getElementById("setup-login-link");
    paragraph.replaceChildren(link, ` (access runs until ${formatDate(login.valid_until)})`);
    paragraph.hidden = false;
    document.getElementById("setup-finish-form").hidden = false;
    setupStatus(form, "");
  } catch (error) {
    setupStatus(form, error.message, true);
  }
});

document.getElementById("setup-finish-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  setupStatus(form, "Connecting and fetching transactions...");
  try {
    const result = await postSetup({ step: "finish", redirect_url: document.getElementById("setup-landed-url").value });
    setupStatus(form, result.log.join(" "));
    form.reset();
    showSetupProgress(await fetchDashboard("api/setup"));
  } catch (error) {
    setupStatus(form, error.message, true);
  }
});

document.getElementById("setup-paste").addEventListener("click", async () => {
  const form = document.getElementById("setup-finish-form");
  try {
    const address = (await navigator.clipboard.readText()).trim();
    if (!address.includes("code=")) {
      setupStatus(form, "The clipboard doesn't hold the bank's address yet. Copy the address bar of the page you landed on first.", true);
      return;
    }
    document.getElementById("setup-landed-url").value = address;
    form.requestSubmit();
  } catch {
    setupStatus(form, "The browser didn't allow reading the clipboard. Paste the address in the field instead.", true);
  }
});

for (const form of document.querySelectorAll(".keys-form")) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const keys = Object.fromEntries(new FormData(form));
    setupStatus(form, keys.trading212_api_key ? "Checking with Trading 212..." : "Saving...");
    try {
      await postSetup({ step: "keys", ...keys });
      form.reset();
      const status = await fetchDashboard("api/setup");
      showSetupProgress(status);
      showSavedKeys(status);
      setupStatus(form, keys.trading212_api_key ? "Saved, Trading 212 accepted the key. Sync to fetch your portfolio." : "Saved");
    } catch (error) {
      setupStatus(form, `Not saved: ${error.message}`, true);
    }
  });
}

document.getElementById("setup-history-file").addEventListener("change", (event) => importFile(event, document.getElementById("setup-history-log")));

document.getElementById("setup-done").addEventListener("click", async (event) => {
  event.target.disabled = true;
  document.getElementById("setup-done-note").textContent = "Fetching your data...";
  await fetchDashboard(new Request("api/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }));
  location.reload();
});

async function startDashboard() {
  const data = await fetchDashboard("api/dashboard");
  showDashboard(data);
  rangeFilter.presets = savedRange(rangePresets(data.forecast));
  await Promise.all([loadTimeline(rangeFilter.value), startWhatIf(data.forecast)]);
}

try {
  const status = await fetchDashboard("api/setup");
  fillCountries(status);
  showImportFormats(status.importers);
  showSavedKeys(status);
  showTestedBanks(status.tested_banks);
  await (status.banks.length ? startDashboard() : runSetup(status));
} catch (error) {
  showError(error);
}
