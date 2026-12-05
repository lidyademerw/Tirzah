// A destination only. The person's position is never added to this link.

export function destinationLink(latitude, longitude, narrow) {
  const lat = Number(latitude);
  const lng = Number(longitude);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return "";
  if (narrow) return `geo:${lat},${lng}`;
  return `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lng}#map=16/${lat}/${lng}`;
}

export function narrowScreen() {
  return typeof window !== "undefined" && window.matchMedia("(max-width: 720px)").matches;
}
