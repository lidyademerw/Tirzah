// The browser is asked only when askOnce() runs. Nothing here is stored.

export function roundPair(latitude, longitude) {
  return {
    lat: Math.round(Number(latitude) * 100) / 100,
    lng: Math.round(Number(longitude) * 100) / 100,
  };
}

export function judgeFix(position) {
  const accuracy = position?.coords?.accuracy;
  if (typeof accuracy === "number" && accuracy > 3000) {
    return { ok: false, reason: "accuracy" };
  }
  const coords = position?.coords;
  if (!coords || typeof coords.latitude !== "number" || typeof coords.longitude !== "number") {
    return { ok: false, reason: "unavailable" };
  }
  return { ok: true, ...roundPair(coords.latitude, coords.longitude) };
}

export function judgeError(error) {
  if (error && error.code === 1) return "denied";
  if (error && error.code === 2) return "unavailable";
  return "timeout";
}

export function askOnce() {
  return new Promise((resolve) => {
    if (!navigator.geolocation) {
      resolve({ ok: false, reason: "unavailable" });
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => resolve(judgeFix(position)),
      (error) => resolve({ ok: false, reason: judgeError(error) }),
      { timeout: 10000, maximumAge: 0, enableHighAccuracy: false },
    );
  });
}
