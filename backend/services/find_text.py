"""Short search text shared by USSD and Telegram.

USSD screens stay within 160 characters. The text names a place and a
straight-line distance. It does not include a coordinate.
"""

from app.branding import brand_name
from services.areas import CANONICAL


def _place_label(name: str, strings: dict) -> str:
    cleaned = " ".join((name or "").split())
    if not cleaned:
        return ""
    key = "sub_city." + cleaned.casefold().replace(" ", "_").replace("-", "_")
    if key == "sub_city.gullele" and key not in strings:
        key = "sub_city.gulele"
    return strings.get(key) or cleaned


def render_summary(key: str, values: dict, strings: dict) -> str:
    template = strings.get(key) or ""
    raw_places = str(values.get("places") or "").replace(" and ", " · ")
    places = " · ".join(_place_label(part.strip(), strings) for part in raw_places.split("·") if part.strip())
    safe = {
        "count": values.get("count", ""),
        "area": _place_label(str(values.get("area") or ""), strings),
        "places": places,
        "near_km": values.get("near_km", ""),
        "far_km": values.get("far_km", ""),
    }
    try:
        return template.format(**safe)
    except (KeyError, IndexError, ValueError):
        return template


def _fit(lines: list[str], limit: int = 160) -> str:
    text = "\n".join(lines)
    if len(text) <= limit:
        return text
    # Drop lines from the middle before cutting a character off a name.
    while len(lines) > 2 and len("\n".join(lines)) > limit:
        lines.pop(-2)
    text = "\n".join(lines)
    return text if len(text) <= limit else text[:limit]


def _short(value: str, limit: int = 22) -> str:
    value = " ".join((value or "").split())
    if len(value) <= limit:
        return value
    return value[: limit - 1] + "…"


def ussd_areas(lang: str, strings: dict, page: int = 0, page_size: int = 4) -> str:
    title = brand_name(lang)
    start = page * page_size
    chunk = CANONICAL[start : start + page_size]
    lines = [title]
    for index, name in enumerate(chunk, start=1):
        lines.append(f"{index} {strings.get('sub_city.' + _key(name), name)}")
    if start + page_size < len(CANONICAL):
        lines.append("8 " + strings.get("short.next", "Next"))
    if page > 0:
        lines.append("7 " + strings.get("short.prev", "Back"))
    lines.append("0 " + strings.get("short.wipe", "End"))
    return _fit(lines)


def ussd_results(result: dict, lang: str, strings: dict) -> str:
    title = brand_name(lang)
    lines = [title, _short(render_summary(result["summary_key"], result["summary_values"], strings), 80)]
    if result["services"]:
        for row in result["services"][:2]:
            lines.append(f"{_short(row['name'])} {row['distance_km']}km { _short(row.get('sub_city') or '', 16)}")
    else:
        lines.append(strings.get("search.call_first", "Call first"))
        for item in result["emergency"]:
            lines.append(f"{strings.get(item['name_key'], '')} {item['phone']}")
    if result.get("next_widen"):
        lines.append("8 " + strings.get("search.show_more", "More"))
    lines.append("9 " + strings.get("action.back", "Back"))
    return _fit(lines)


def telegram_results(result: dict, strings: dict) -> str:
    lines = [render_summary(result["summary_key"], result["summary_values"], strings)]
    for row in result["services"][:5]:
        distance = strings.get("search.straight_line", "").format(km=row["distance_km"])
        bits = [row["name"], row.get("sub_city") or "", distance]
        if row.get("reason_key"):
            bits.append(strings.get(row["reason_key"], ""))
        if row.get("unverified_label"):
            bits.append(strings.get("directory.unverified_label", row["unverified_label"]))
        lines.append(" — ".join(bit for bit in bits if bit))
    if not result["services"]:
        lines.append(strings.get("search.call_first", "Call first"))
        for item in result["emergency"]:
            lines.append(f"{strings.get(item['name_key'], '')} {item['phone']}")
    return "\n".join(lines)


def _key(name: str) -> str:
    return name.casefold().replace(" ", "_").replace("-", "_")
