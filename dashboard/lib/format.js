const money = new Intl.NumberFormat("nl-NL", { style: "currency", currency: "EUR" });
const wholeMoney = new Intl.NumberFormat("nl-NL", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
const monthName = new Intl.DateTimeFormat("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });
const dayName = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

export function formatMoney(cents) {
  return money.format(cents / 100);
}

export function formatWholeMoney(cents) {
  return wholeMoney.format(cents / 100);
}

export function formatCompactMoney(cents) {
  const euros = cents / 100;
  if (Math.abs(euros) < 1000) {
    return wholeMoney.format(euros);
  }
  return `€ ${(euros / 1000).toLocaleString("nl-NL", { maximumFractionDigits: 1 })}K`;
}

export function formatMonth(yearMonth) {
  return monthName.format(new Date(`${yearMonth}-01T00:00:00Z`));
}

export function formatDate(isoDate) {
  return dayName.format(new Date(`${isoDate.slice(0, 10)}T00:00:00Z`));
}

export function parseMoney(text) {
  const cleaned = text.replace(/[€\s]/g, "");
  const usesDutchSeparators = cleaned.includes(",") || /^-?\d{1,3}(\.\d{3})+$/.test(cleaned);
  const normalized = usesDutchSeparators ? cleaned.replace(/\./g, "").replace(",", ".") : cleaned;
  const euros = Number(normalized);
  if (normalized === "" || Number.isNaN(euros)) {
    throw new Error(`"${text}" is not an amount`);
  }
  return Math.round(euros * 100);
}

export function formatPlainMoney(cents) {
  return (cents / 100).toLocaleString("nl-NL", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

const shortDay = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

export function formatPeriod(start, granularity, withYear) {
  if (granularity === "month") {
    return formatMonth(start.slice(0, 7));
  }
  return withYear ? formatDate(start) : shortDay.format(new Date(`${start}T00:00:00Z`));
}

export function moneyTone(cents) {
  return !cents ? "" : cents > 0 ? "money-positive" : "money-negative";
}
