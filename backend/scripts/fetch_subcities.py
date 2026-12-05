"""Download Addis Ababa sub-city boundaries from the Overpass API.

Run from the backend folder:

    python -m scripts.fetch_subcities

The GeoJSON is written to shared/subcities.geojson. Centres and neighbours
are computed from the polygons. Coordinates are not printed.
"""

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

OVERPASS = "https://overpass-api.de/api/interpreter"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "TIRZAH-directory/1.0 (Addis sub-city boundaries; local prototype)"
OUT = Path(__file__).resolve().parents[2] / "shared" / "subcities.geojson"

# Nominatim is only used to learn the relation id. The geometry comes from Overpass.
QUERIES = (
    ("Addis Ketema", "Addis Ketema, Addis Ababa"),
    ("Akaki Kaliti", "Akaki Kaliti, Addis Ababa"),
    ("Arada", "Arada, Addis Ababa"),
    ("Bole", "Bole, Addis Ababa"),
    ("Gullele", "Gullele, Addis Ababa"),
    ("Kirkos", "Kirkos, Addis Ababa"),
    ("Kolfe Keranio", "Kolfe Keranio, Addis Ababa"),
    ("Lideta", "Lideta, Addis Ababa"),
    ("Nifas Silk-Lafto", "Nifas Silk-Lafto, Addis Ababa"),
    ("Yeka", "Yeka, Addis Ababa"),
    ("Lemi Kura", "Lemi Kura, Addis Ababa"),
)
ALIASES = {"Gullele": ("Gulele, Addis Ababa", "Gulale, Addis Ababa")}
# Relation ids confirmed from an Overpass admin-boundary query when Nominatim
# returns a suburb node instead of the boundary relation.
KNOWN = {
    "Gullele": 11589562,
    "Nifas Silk-Lafto": 11589616,
    "Lemi Kura": 15993361,
}


def _get(url: str) -> dict | list:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode())


def _relation_id(query: str) -> int | None:
    url = NOMINATIM + "?" + urllib.parse.urlencode({"q": query, "format": "jsonv2", "limit": 5})
    rows = _get(url)
    for row in rows:
        if row.get("osm_type") == "relation" and row.get("category") == "boundary":
            return int(row["osm_id"])
        if row.get("osm_type") == "relation" and row.get("addresstype") in {"county", "suburb", "city_district", "borough"}:
            return int(row["osm_id"])
    for row in rows:
        if row.get("osm_type") == "relation":
            return int(row["osm_id"])
    return None


def _near(left, right) -> bool:
    return abs(left[0] - right[0]) < 0.00005 and abs(left[1] - right[1]) < 0.00005


def _stitch(lines: list[list]) -> list[list]:
    unused = [line for line in lines if len(line) >= 2]
    rings = []
    while unused:
        ring = unused.pop()
        moved = True
        while moved and unused:
            moved = False
            for index, line in enumerate(unused):
                if _near(ring[-1], line[0]):
                    ring.extend(line[1:])
                elif _near(ring[-1], line[-1]):
                    ring.extend(list(reversed(line[:-1])))
                elif _near(ring[0], line[-1]):
                    ring = line[:-1] + ring
                elif _near(ring[0], line[0]):
                    ring = list(reversed(line[1:])) + ring
                else:
                    continue
                unused.pop(index)
                moved = True
                break
        if not _near(ring[0], ring[-1]):
            ring.append(ring[0])
        rings.append(ring)
    return rings


def _contains_ring(ring, lng, lat) -> bool:
    inside = False
    j = len(ring) - 1
    for i, point in enumerate(ring):
        xi, yi = point
        xj, yj = ring[j]
        if ((yi > lat) != (yj > lat)) and (lng < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-15) + xi):
            inside = not inside
        j = i
    return inside


def relation_geometry(element: dict) -> dict | None:
    outers = []
    inners = []
    for member in element.get("members") or []:
        if member.get("type") != "way":
            continue
        line = [[point["lon"], point["lat"]] for point in member.get("geometry") or [] if "lon" in point and "lat" in point]
        if len(line) < 2:
            continue
        if member.get("role") == "inner":
            inners.append(line)
        else:
            outers.append(line)
    outer_rings = _stitch(outers)
    inner_rings = _stitch(inners)
    polygons = []
    for outer in outer_rings:
        holes = [hole for hole in inner_rings if hole and _contains_ring(outer, hole[0][0], hole[0][1])]
        polygons.append([outer, *holes])
    if not polygons:
        return None
    if len(polygons) == 1:
        return {"type": "Polygon", "coordinates": polygons[0]}
    return {"type": "MultiPolygon", "coordinates": polygons}


def _overpass(ids: list[int]) -> list[dict]:
    body = "[out:json][timeout:180];\n(\n" + "\n".join(f"  relation({item});" for item in ids) + "\n);\nout geom;"
    data = urllib.parse.urlencode({"data": body}).encode()
    request = urllib.request.Request(
        OVERPASS,
        data=data,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        payload = json.loads(response.read().decode())
    return payload.get("elements") or []


def main() -> int:
    found = []
    for name, query in QUERIES:
        relation_id = _relation_id(query)
        if relation_id is None:
            for alias in ALIASES.get(name, ()):
                time.sleep(1.1)
                relation_id = _relation_id(alias)
                if relation_id is not None:
                    break
        if relation_id is None:
            relation_id = KNOWN.get(name)
        if relation_id is None:
            print(f"missing {name}")
        else:
            found.append((name, relation_id))
            print(f"id {name} {relation_id}")
        time.sleep(1.1)
    if not found:
        print("overpass_unavailable")
        return 1
    elements = {element.get("id"): element for element in _overpass([item[1] for item in found])}
    features = []
    for name, relation_id in found:
        geometry = relation_geometry(elements.get(relation_id) or {})
        if geometry is None:
            print(f"no_geometry {name}")
            continue
        features.append(
            {
                "type": "Feature",
                "properties": {"name": name, "osm_id": relation_id},
                "geometry": geometry,
            }
        )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"features={len(features)}")
    return 0 if len(features) == len(QUERIES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
