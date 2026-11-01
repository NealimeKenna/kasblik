const monthName = new Intl.DateTimeFormat("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });
const dayName = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const shortDay = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

let locale;
let money;
let wholeMoney;
let compactMoney;
let decimalSeparator;

export function setRegion(region) {
  locale = region.locale ?? undefined;
  const currency = region.currency ?? "EUR";
  money = new Intl.NumberFormat(locale, { style: "currency", currency });
  wholeMoney = new Intl.NumberFormat(locale, { style: "currency", currency, maximumFractionDigits: 0 });
  compactMoney = new Intl.NumberFormat(locale, { style: "currency", currency, notation: "compact", minimumFractionDigits: 0, maximumFractionDigits: 1 });
  decimalSeparator = new Intl.NumberFormat(locale).formatToParts(1.5).find((part) => part.type === "decimal").value;
}

setRegion({});

export function formatMoney(cents) {
  return money.format(cents / 100);
}

export function formatWholeMoney(cents) {
  return wholeMoney.format(cents / 100);
}

export function formatCompactMoney(cents) {
  return Math.abs(cents) < 100000 ? wholeMoney.format(cents / 100) : compactMoney.format(cents / 100);
}

export function formatPlainMoney(cents) {
  return formatNumber(cents / 100, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function formatNumber(value, options) {
  return value.toLocaleString(locale, options);
}

export function formatMonth(yearMonth) {
  return monthName.format(new Date(`${yearMonth}-01T00:00:00Z`));
}

export function formatDate(isoDate) {
  return dayName.format(new Date(`${isoDate.slice(0, 10)}T00:00:00Z`));
}

export function parseMoney(text) {
  const otherSeparator = decimalSeparator === "," ? "." : ",";
  const digits = text.replace(/[\s'’]/g, "").replace(/\u2212/g, "-").replace(/[^\d.,-]/g, "");
  const isGrouped = new RegExp(`^-?\\d{1,3}(\\${otherSeparator}\\d{3})+$`).test(digits);
  const normalized = digits.includes(decimalSeparator)
    ? digits.split(otherSeparator).join("").replace(decimalSeparator, ".")
    : isGrouped
      ? digits.split(otherSeparator).join("")
      : digits.replace(otherSeparator, ".");
  const amount = Number(normalized);
  if (!/\d/.test(normalized) || Number.isNaN(amount)) {
    throw new Error(`"${text}" is not an amount`);
  }
  return Math.round(amount * 100);
}

export function formatPeriod(start, granularity, withYear) {
  if (granularity === "month") {
    return formatMonth(start.slice(0, 7));
  }
  return withYear ? formatDate(start) : shortDay.format(new Date(`${start}T00:00:00Z`));
}

export function moneyTone(cents) {
  return !cents ? "" : cents > 0 ? "money-positive" : "money-negative";
}
