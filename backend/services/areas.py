"""Addis Ababa sub-city boundaries.

The polygons come from OpenStreetMap. A centre is the polygon centroid, and
neighbours are the areas whose borders meet. A place is assigned by
point-in-polygon. The sheet value is used only when a place has no coordinates.
"""

import json
from pathlib import Path

from app.config import ROOT

AREAS_PATH = ROOT / "shared" / "subcities.geojson"
CANONICAL = (
    "Addis Ketema",
    "Akaki Kaliti",
    "Arada",
    "Bole",
    "Gullele",
    "Kirkos",
    "Kolfe Keranio",
    "Lideta",
    "Nifas Silk-Lafto",
    "Yeka",
    "Lemi Kura",
)
_ALIASES = {
    "gulele": "Gullele",
    "gullele": "Gullele",
    "nifas silk lafto": "Nifas Silk-Lafto",
    "kolfe keranyo": "Kolfe Keranio",
    "akaki kality": "Akaki Kaliti",
    "lemi-kura": "Lemi Kura",
}
_CACHE: list[dict] | None = None


def canonical_name(value: str | None) -> str:
    if not value:
        return ""
    folded = " ".join(value.casefold().replace("-", " ").split())
    if folded in _ALIASES:
        return _ALIASES[folded]
    for name in CANONICAL:
        if name.casefold() == folded:
            return name
    return ""


def _ring_contains(ring: list, lng: float, lat: float) -> bool:
    inside = False
    if len(ring) < 3:
        return False
    previous = ring[-1]
    for point in ring:
        x1, y1 = previous
        x2, y2 = point
        if (y1 > lat) != (y2 > lat):
            cross = (x2 - x1) * (lat - y1) / ((y2 - y1) or 1e-15) + x1
            if lng < cross:
                inside = not inside
        previous = point
    return inside


def _polygon_contains(rings: list, lng: float, lat: float) -> bool:
    if not rings or not _ring_contains(rings[0], lng, lat):
        return False
    return not any(_ring_contains(hole, lng, lat) for hole in rings[1:])


def geometry_contains(geometry: dict, lng: float, lat: float) -> bool:
    kind = geometry.get("type")
    coordinates = geometry.get("coordinates") or []
    if kind == "Polygon":
        return _polygon_contains(coordinates, lng, lat)
    if kind == "MultiPolygon":
        return any(_polygon_contains(polygon, lng, lat) for polygon in coordinates)
    return False


def _outer_ring(geometry: dict) -> list:
    kind = geometry.get("type")
    coordinates = geometry.get("coordinates") or []
    if kind == "Polygon" and coordinates:
        return coordinates[0]
    if kind == "MultiPolygon" and coordinates:
        rings = [polygon[0] for polygon in coordinates if polygon]
        return max(rings, key=len) if rings else []
    return []


def centroid(ring: list) -> tuple[float, float] | None:
    """Return (lat, lng) for the outer ring. None when the ring is empty."""
    points = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else list(ring)
    if len(points) < 3:
        return None
    area = 0.0
    lng_sum = 0.0
    lat_sum = 0.0
    for index, (lng1, lat1) in enumerate(points):
        lng2, lat2 = points[(index + 1) % len(points)]
        cross = lng1 * lat2 - lng2 * lat1
        area += cross
        lng_sum += (lng1 + lng2) * cross
        lat_sum += (lat1 + lat2) * cross
    if abs(area) < 1e-12:
        lng = sum(point[0] for point in points) / len(points)
        lat = sum(point[1] for point in points) / len(points)
        return lat, lng
    area *= 0.5
    return lat_sum / (6 * area), lng_sum / (6 * area)


def _sample(ring: list) -> list:
    step = max(1, len(ring) // 400)
    return ring[::step] or ring[:1]


def _touches(left: dict, right: dict) -> bool:
    box_a, box_b = left["bbox"], right["bbox"]
    if box_a[2] < box_b[0] - 0.004 or box_b[2] < box_a[0] - 0.004:
        return False
    if box_a[3] < box_b[1] - 0.004 or box_b[3] < box_a[1] - 0.004:
        return False
    for lng1, lat1 in _sample(left["outer"]):
        for lng2, lat2 in _sample(right["outer"]):
            if abs(lng1 - lng2) <= 0.003 and abs(lat1 - lat2) <= 0.003:
                return True
    return False


def _bbox(ring: list) -> tuple[float, float, float, float]:
    lngs = [point[0] for point in ring]
    lats = [point[1] for point in ring]
    return min(lngs), min(lats), max(lngs), max(lats)


def prepare_features(features: list[dict]) -> list[dict]:
    """Attach a centre, a bbox, and the names of touching areas."""
    prepared = []
    for feature in features:
        geometry = feature.get("geometry") or {}
        name = canonical_name((feature.get("properties") or {}).get("name"))
        outer = _outer_ring(geometry)
        centre = centroid(outer)
        if not name or centre is None:
            continue
        if not geometry_contains(geometry, centre[1], centre[0]):
            centre = (outer[0][1], outer[0][0])
        prepared.append(
            {
                "name": name,
                "center_lat": centre[0],
                "center_lng": centre[1],
                "geometry": geometry,
                "outer": outer,
                "bbox": _bbox(outer),
                "neighbours": [],
            }
        )
    for index, area in enumerate(prepared):
        names = []
        for other in prepared[index + 1 :]:
            if _touches(area, other):
                names.append(other["name"])
                other["neighbours"].append(area["name"])
        area["neighbours"].extend(names)
    for area in prepared:
        area.pop("outer", None)
        area.pop("bbox", None)
    return prepared


def load_areas(path: Path | None = None, *, refresh: bool = False) -> list[dict]:
    global _CACHE
    source = path or AREAS_PATH
    if path is None and _CACHE is not None and not refresh:
        return _CACHE
    if not source.exists():
        areas: list[dict] = []
    else:
        payload = json.loads(source.read_text(encoding="utf-8"))
        areas = prepare_features(payload.get("features") or [])
    if path is None:
        _CACHE = areas
    return areas


def locate(lng: float, lat: float, areas: list[dict] | None = None) -> str:
    """The sub-city that contains this point, or an empty string."""
    for area in areas if areas is not None else load_areas():
        if geometry_contains(area["geometry"], lng, lat):
            return area["name"]
    return ""


def area_by_name(name: str, areas: list[dict] | None = None) -> dict | None:
    pool = areas if areas is not None else load_areas()
    wanted = canonical_name(name)
    if wanted:
        for area in pool:
            if area["name"] == wanted:
                return area
    folded = " ".join((name or "").casefold().split())
    for area in pool:
        if area["name"].casefold() == folded:
            return area
    return None


def place_area(latitude: float | None, longitude: float | None, sheet_value: str | None, areas: list[dict] | None = None) -> str:
    """Polygon first. The sheet name is kept only when the point is missing."""
    if latitude is not None and longitude is not None:
        found = locate(longitude, latitude, areas)
        if found:
            return found
        return ""
    return canonical_name(sheet_value)
