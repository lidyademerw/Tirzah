const KEY = "tirzah_theme";

const ALLOWED = new Set([
  "system",
  "winter-bloom",
  "ivory",
  "lotus",
  "moss",
  "blush",
  "pond",
  "midnight",
  "contrast-light",
  "contrast-dark",
]);

export function readRemembered() {
  try {
    const value = localStorage.getItem(KEY);
    return ALLOWED.has(value) ? value : null;
  } catch {
    return null;
  }
}

export function writeRemembered(name) {
  if (!ALLOWED.has(name)) return;
  try {
    localStorage.setItem(KEY, name);
  } catch {
    // Private mode can refuse the write. The theme still applies in memory.
  }
}

export function clearRemembered() {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // Nothing stored.
  }
}
