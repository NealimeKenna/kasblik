export function rangeStart(historyStart, today, months) {
  if (months === null) {
    return historyStart;
  }
  const [year, month, day] = today.split("-").map(Number);
  const lastDayOfMonth = new Date(Date.UTC(year, month - months, 0)).getUTCDate();
  const start = new Date(Date.UTC(year, month - 1 - months, Math.min(day, lastDayOfMonth))).toISOString().slice(0, 10);
  return start > historyStart ? start : historyStart;
}

export function inRange(payments, from) {
  return payments.filter((payment) => payment.date >= from);
}

export function amountTicks(lowest, highest, count) {
  const roughStep = (highest - lowest) / count;
  const magnitude = 10 ** Math.floor(Math.log10(roughStep));
  const step = [1, 2, 5, 10].map((factor) => factor * magnitude).find((candidate) => candidate >= roughStep);
  const first = Math.floor(lowest / step);
  const last = Math.ceil(highest / step);
  return Array.from({ length: last - first + 1 }, (_, index) => (first + index) * step);
}

export function monthTicks(from, to, count) {
  const [fromYear, fromMonth] = from.split("-").map(Number);
  const [toYear, toMonth] = to.split("-").map(Number);
  const first = fromYear * 12 + fromMonth - 1;
  const last = toYear * 12 + toMonth - 1;
  const step = [1, 2, 3, 6, 12, 24, 60].find((candidate) => (last - first) / candidate <= count) ?? 120;
  const ticks = [];
  for (let index = Math.ceil(first / step) * step; index <= last; index += step) {
    const start = `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}-01`;
    if (start >= from) {
      ticks.push(start);
    }
  }
  return ticks;
}
