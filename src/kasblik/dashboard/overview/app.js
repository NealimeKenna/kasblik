import { formatDate, formatMoney, formatMonth, formatNumber, formatWholeMoney, setRegion } from "../lib/format.js";
import "./payments-chart.js";
import { inRange, rangeStart } from "./payment-range.js";

const UNCATEGORIZED = "Not categorised";
const FIRST_BENEFICIARIES = 40;
const PAYERS_SHOWN = 3;
const EXPENSE_KINDS = [
  { kind: "all", label: "All", adjective: "" },
  { kind: "recurring", label: "Recurring only", adjective: "recurring " },
  { kind: "incidental", label: "Incidental only", adjective: "incidental " },
];
const PAYMENT_RANGES = [
  { label: "All time", months: null },
  { label: "3 years", months: 36 },
  { label: "1 year", months: 12 },
  { label: "3 months", months: 3 },
];
const GROUP_COLORS = { Cash: "series-1", Investments: "series-2" };

const chosenCategories = new Set();
let expenseKind = EXPENSE_KINDS[0];
let isShowingAll = false;
let data;
let selectedPayee = null;
let payeePayments = null;
let paymentMonths = null;

function element(tag, properties, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

function fill(id, ...children) {
  document.getElementById(id).replaceChildren(...children);
}

function percent(share, options) {
  return `${formatNumber(share * 100, { maximumFractionDigits: 0, ...options })}%`;
}

function plural(count, one, many) {
  return `${formatNumber(count)} ${count === 1 ? one : many}`;
}

function amountRows(rows) {
  return element(
    "dl",
    { className: "amounts" },
    ...rows.map(({ name, cents }) => element("div", {}, element("dt", { textContent: name, title: name }), element("dd", { textContent: formatWholeMoney(cents) }))),
  );
}

function figure(id, label, value, ...details) {
  fill(id, element("h2", { textContent: label }), element("p", { className: "value", textContent: value }), ...details);
}

function accountLabel(account) {
  if (account.source === "savings") {
    return `${account.bank} savings`;
  }
  return account.is_joint ? `${account.bank} joint` : account.bank;
}

function showNetWorth({ cents, groups }) {
  const bar = element(
    "div",
    { className: "share-bar" },
    ...groups.map((group) => {
      const segment = element("span", { title: `${group.name} ${percent(group.cents / cents)}` });
      segment.style.flexGrow = Math.max(group.cents, 0);
      segment.style.setProperty("--key-color", `var(--${GROUP_COLORS[group.name]})`);
      return segment;
    }),
  );
  const row = (className, label, amount) =>
    element("tr", { className }, label, element("td", { textContent: formatMoney(amount) }), element("td", { textContent: cents ? percent(amount / cents) : "" }));
  const parts = groups.flatMap((group) => {
    const key = element("span", { className: "group-key" });
    key.style.setProperty("--key-color", `var(--${GROUP_COLORS[group.name]})`);
    return [
      row("group", element("th", { scope: "row" }, key, group.name), group.cents),
      ...group.accounts.map((account) => row("account", element("td", { textContent: accountLabel(account) }), account.cents)),
    ];
  });
  figure("net-worth", "Net worth", formatMoney(cents), bar, element("table", { className: "net-worth-parts" }, element("tbody", {}, ...parts)));
}

function showIncome({ average, lowest, highest, last_month: lastMonth }) {
  const track = element("div", { className: "range" }, element("span"));
  const spread = highest.cents - lowest.cents;
  track.style.setProperty("--position", spread ? (average - lowest.cents) / spread : 0.5);
  const end = (label, { month, cents }) =>
    element("div", {}, element("span", { className: "muted", textContent: label }), element("strong", { textContent: formatWholeMoney(cents) }), element("span", { className: "muted", textContent: formatMonth(month) }));
  figure("average-income", "Average income per month", formatWholeMoney(average), track, element("div", { className: "range-ends" }, end("Lowest", lowest), end("Highest", highest)));

  const { payers } = lastMonth;
  const rest = payers.slice(PAYERS_SHOWN);
  const rows = payers.slice(0, PAYERS_SHOWN);
  if (rest.length) {
    rows.push({ name: plural(rest.length, "other", "others"), cents: rest.reduce((total, payer) => total + payer.cents, 0) });
  }
  figure("last-income", `Income in ${formatMonth(lastMonth.month)}`, formatWholeMoney(lastMonth.cents), amountRows(rows));
}

function showFixedCosts({ cents, payments }) {
  figure(
    "fixed-costs",
    "Fixed costs per month",
    formatWholeMoney(-cents),
    element("p", { className: "muted", textContent: "Without investments and savings" }),
    element(
      "details",
      { hidden: !payments.length },
      element("summary", { textContent: plural(payments.length, "recurring payment", "recurring payments") }),
      amountRows(payments.map((payment) => ({ name: `${payment.name}, ${payment.period}`, cents: -payment.cents }))),
    ),
  );
}

function showGrowth(growth) {
  if (!growth) {
    figure("growth", "Trading 212 growth", "Unknown", element("p", { className: "muted", textContent: "Needs a connected account with a deposit" }));
    return;
  }
  const gained = `${formatWholeMoney(Math.abs(growth.gained))} ${growth.gained < 0 ? "lost" : "gained"} since ${formatDate(growth.since)}, deposits not counted`;
  figure(
    "growth",
    "Trading 212 growth, past 12 months",
    percent(growth.growth, { maximumFractionDigits: 1, signDisplay: "exceptZero" }),
    element("p", { className: "secondary", textContent: gained }),
    element("p", { className: "muted", hidden: !growth.is_estimate, textContent: "Estimate: some past share prices come from your own trades" }),
  );
}

function toggleCategory(name) {
  if (!chosenCategories.delete(name)) {
    chosenCategories.add(name);
  }
  isShowingAll = false;
  showChoice();
}

function expenseSegments(category) {
  const isStacked = expenseKind.kind === "all";
  const segments = EXPENSE_KINDS.slice(1)
    .filter(({ kind }) => isStacked || kind === expenseKind.kind)
    .map(({ kind, label }) => ({ kind, label, cents: data.expenses[kind].categories.find(({ name }) => name === category.name)?.cents ?? 0 }));
  return segments.filter((segment) => segment.cents);
}

function showCategories() {
  const { cents, categories } = data.expenses[expenseKind.kind];
  const largest = Math.max(...categories.map((category) => -category.cents));
  const { from, to } = data.period;
  document.getElementById("categories-summary").textContent = `${formatWholeMoney(-cents)} ${expenseKind.adjective}per month in total, ${formatMonth(from)} to ${formatMonth(to)}`;
  document.getElementById("categories-legend").hidden = expenseKind.kind !== "all";
  fill(
    "category-bars",
    ...categories.map((category) => {
      const name = category.name ?? UNCATEGORIZED;
      const segments = expenseSegments(category);
      const amounts = segments.length > 1 ? segments.map((segment) => `${segment.label.replace(" only", "")} ${formatWholeMoney(-segment.cents)}`).join(", ") : "";
      const bar = element(
        "button",
        {
          type: "button",
          className: category.name ? "bar" : "bar uncategorized",
          title: [category.description, amounts, plural(category.payees, "beneficiary", "beneficiaries"), `${percent(category.cents / cents)} of all ${expenseKind.adjective}expenses`].filter(Boolean).join("\n"),
        },
        element("span", { className: "bar-name", textContent: name }),
        element(
          "span",
          { className: "bar-track" },
          ...segments.map((segment) => {
            const part = element("span", { className: `bar-fill ${segment.kind}` });
            part.style.flexGrow = -segment.cents;
            return part;
          }),
        ),
        element("span", { className: "bar-value", textContent: formatWholeMoney(-category.cents) }),
      );
      bar.style.setProperty("--length", -category.cents / largest);
      bar.dataset.category = category.name ?? "";
      bar.addEventListener("click", () => toggleCategory(category.name));
      return bar;
    }),
  );
  const isAnyLabelled = categories.some((category) => category.name);
  const isOverlapping = data.beneficiaries.some((beneficiary) => beneficiary.categories.length > 1);
  document.getElementById("categories-note").textContent = !categories.length
    ? "No expenses in this period."
    : !isAnyLabelled
      ? "Nothing is categorised yet. Ask a connected agent to categorise your spending."
      : isOverlapping
        ? "Beneficiaries with several categories count fully in each, so the bars add up to more than the total."
        : "";
}

function showFilter() {
  const chips = data.expenses.all.categories.map((category) => {
    const chip = element("button", { type: "button", className: "chip", textContent: category.name ?? UNCATEGORIZED });
    chip.dataset.category = category.name ?? "";
    chip.addEventListener("click", () => toggleCategory(category.name));
    return chip;
  });
  const clear = element("button", { type: "button", className: "link", id: "clear-filter", textContent: "Clear" });
  clear.addEventListener("click", () => {
    chosenCategories.clear();
    showChoice();
  });
  fill("category-filter", ...chips, clear);
}

function showChoice() {
  const isFiltered = chosenCategories.size > 0;
  for (const button of document.querySelectorAll("#expense-kind button")) {
    button.setAttribute("aria-pressed", button.value === expenseKind.kind);
  }
  for (const button of document.querySelectorAll("[data-category]")) {
    button.setAttribute("aria-pressed", chosenCategories.has(button.dataset.category || null));
  }
  document.getElementById("category-bars").classList.toggle("filtered", isFiltered);
  document.getElementById("clear-filter").hidden = !isFiltered;

  const matching = data.beneficiaries
    .filter(({ categories }) => !isFiltered || categories.some((name) => chosenCategories.has(name)) || (!categories.length && chosenCategories.has(null)))
    .map((beneficiary) => ({ ...beneficiary, cents: expenseKind.kind === "all" ? beneficiary.cents : beneficiary[expenseKind.kind] }))
    .filter((beneficiary) => beneficiary.cents)
    .sort((first, second) => first.cents - second.cents);
  const total = matching.reduce((sum, beneficiary) => sum + beneficiary.cents, 0);
  document.getElementById("beneficiaries-summary").textContent = `${plural(matching.length, "beneficiary", "beneficiaries")}, ${formatWholeMoney(-total)} ${expenseKind.adjective}per month`;
  const shown = isShowingAll ? matching : matching.slice(0, FIRST_BENEFICIARIES);
  fill(
    "beneficiaries",
    ...shown.map(({ id, name, categories, cents }) => {
      const select = element("button", { type: "button", className: "payee", textContent: name });
      const row = element(
        "tr",
        {},
        element("th", { scope: "row" }, select),
        element("td", { textContent: categories.join(", ") || UNCATEGORIZED, className: categories.length ? "" : "muted" }),
        element("td", { textContent: formatMoney(-cents) }),
      );
      row.dataset.payee = id;
      row.addEventListener("click", () => selectPayee(id === selectedPayee ? null : id));
      return row;
    }),
  );
  markSelectedPayee();
  const showAll = document.getElementById("show-all");
  showAll.hidden = shown.length === matching.length;
  showAll.textContent = `Show all ${formatNumber(matching.length)}`;
}

function markSelectedPayee() {
  for (const row of document.querySelectorAll("[data-payee]")) {
    const isSelected = row.dataset.payee === selectedPayee;
    row.classList.toggle("selected", isSelected);
    row.querySelector(".payee").setAttribute("aria-pressed", isSelected);
  }
}

async function selectPayee(id) {
  selectedPayee = id;
  markSelectedPayee();
  if (id === null) {
    document.getElementById("payments").hidden = true;
    return;
  }
  let answer = null;
  let problem = "";
  try {
    const response = await fetch(`../api/overview/payments?${new URLSearchParams({ payee: id })}`);
    if (!response.ok) {
      throw new Error(`the server answered ${response.status}`);
    }
    answer = await response.json();
  } catch (error) {
    problem = `The payments didn't load: ${error.message}. Restart Kasblik after an update, then reload this page.`;
  }
  if (selectedPayee !== id) {
    return;
  }
  payeePayments = answer;
  document.getElementById("payments").hidden = false;
  document.getElementById("payments-heading").textContent = answer?.name ?? data.beneficiaries.find((beneficiary) => beneficiary.id === id).name;
  document.getElementById("payments-summary").textContent = problem;
  showPayments();
  document.querySelector("tr.selected")?.scrollIntoView({ block: "nearest" });
}

function showPayments() {
  for (const button of document.querySelectorAll("#payments-range button")) {
    button.setAttribute("aria-pressed", button.value === String(paymentMonths));
  }
  const isTable = document.getElementById("payments-table-toggle").getAttribute("aria-pressed") === "true";
  document.getElementById("payments-chart").hidden = isTable || !payeePayments;
  document.getElementById("payments-table").hidden = !isTable || !payeePayments;
  if (!payeePayments) {
    return;
  }
  const from = rangeStart(payeePayments.from, payeePayments.to, paymentMonths);
  const payments = inRange(payeePayments.payments, from);
  const paid = payments.filter((payment) => payment.cents < 0);
  const refunds = payments.filter((payment) => payment.cents > 0);
  const total = (rows) => Math.abs(rows.reduce((sum, payment) => sum + payment.cents, 0));
  const parts = [`${plural(paid.length, "payment", "payments")}, ${formatMoney(total(paid))} since ${formatDate(from)}`];
  if (refunds.length) {
    parts.push(`${formatMoney(total(refunds))} received back`);
  }
  document.getElementById("payments-summary").textContent = parts.join("; ");
  document.getElementById("payments-chart").data = { from, to: payeePayments.to, payments };
  fill(
    "payments-rows",
    ...payments.toReversed().map(({ date, party, cents }) =>
      element(
        "tr",
        {},
        element("td", { textContent: formatDate(date) }),
        element("td", { textContent: party }),
        element("td", { textContent: cents < 0 ? formatMoney(-cents) : `${formatMoney(cents)} back` }),
      ),
    ),
  );
}

fill(
  "expense-kind",
  ...EXPENSE_KINDS.map((choice) => {
    const button = element("button", { type: "button", value: choice.kind, textContent: choice.label });
    button.addEventListener("click", () => {
      expenseKind = choice;
      isShowingAll = false;
      showCategories();
      showChoice();
    });
    return button;
  }),
);

fill(
  "payments-range",
  ...PAYMENT_RANGES.map(({ label, months }) => {
    const button = element("button", { type: "button", value: String(months), textContent: label });
    button.addEventListener("click", () => {
      paymentMonths = months;
      showPayments();
    });
    return button;
  }),
);

document.getElementById("payments-table-toggle").addEventListener("click", ({ currentTarget }) => {
  currentTarget.setAttribute("aria-pressed", currentTarget.getAttribute("aria-pressed") !== "true");
  showPayments();
});

document.getElementById("payments-close").addEventListener("click", () => {
  const row = document.querySelector("tr.selected .payee");
  selectPayee(null);
  row?.focus();
});

document.getElementById("show-all").addEventListener("click", () => {
  isShowingAll = true;
  showChoice();
});

async function start() {
  const status = document.getElementById("status");
  try {
    const response = await fetch("../api/overview");
    if (!response.ok) {
      throw new Error(`the server answered ${response.status}`);
    }
    data = await response.json();
  } catch (error) {
    status.className = "error";
    status.textContent = `The overview didn't load: ${error.message}. Check that Kasblik is running, restart it after an update, then reload this page.`;
    return;
  }
  setRegion(data.region);
  showNetWorth(data.net_worth);
  showIncome(data.income);
  showFixedCosts(data.fixed_costs);
  showGrowth(data.trading212);
  showCategories();
  showFilter();
  showChoice();
  status.hidden = true;
  document.getElementById("overview").hidden = false;
}

start();
