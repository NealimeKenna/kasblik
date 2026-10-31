const PREFIX = "finance-forecast:";

export function loadStored(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(PREFIX + key)) ?? fallback;
  } catch {
    return fallback;
  }
}

export function store(key, value) {
  localStorage.setItem(PREFIX + key, JSON.stringify(value));
}

export function forget(key) {
  localStorage.removeItem(PREFIX + key);
}
