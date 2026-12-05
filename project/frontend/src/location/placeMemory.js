// The chosen place lives in this tab's memory. It is not written to storage.

const listeners = new Set();

export function clearPlace() {
  listeners.forEach((listener) => listener());
}

export function onClearPlace(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
