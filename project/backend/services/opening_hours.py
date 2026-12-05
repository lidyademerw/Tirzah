"""A small opening_hours reader.

Only a 24/7 value or a list of weekday ranges is kept. Anything with a
holiday, a comment, or a second range in one day is left empty so the
directory does not invent a schedule.
"""

import re

from app.schemas import weekday_hours

_DAYS = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
_TO_KEY = {"Mo": "mon", "Tu": "tue", "We": "wed", "Th": "thu", "Fr": "fri", "Sa": "sat", "Su": "sun"}
_INDEX = {day: index for index, day in enumerate(_DAYS)}
_RULE = re.compile(r"^([A-Za-z,\-]+)\s+(\d{2}):(\d{2})-(\d{2}):(\d{2})$")
_CLOSED = {"open": None, "close": None}


def _clock(hour: str, minute: str) -> str | None:
    hour_i, minute_i = int(hour), int(minute)
    if hour_i == 24 and minute_i == 0:
        return "23:59"
    if hour_i > 23 or minute_i > 59:
        return None
    return f"{hour_i:02d}:{minute_i:02d}"


def _span(text: str) -> list[str] | None:
    if any(mark in text for mark in (",-", "-,")):
        return None
    if "," in text:
        parts = text.split(",")
        if any("-" in part for part in parts):
            return None
        if any(part not in _TO_KEY for part in parts):
            return None
        return [_TO_KEY[part] for part in parts]
    if "-" in text:
        start, end = text.split("-", 1)
        if start not in _INDEX or end not in _INDEX or _INDEX[end] < _INDEX[start]:
            return None
        return [_TO_KEY[day] for day in _DAYS[_INDEX[start] : _INDEX[end] + 1]]
    if text not in _TO_KEY:
        return None
    return [_TO_KEY[text]]


def parse_opening_hours(raw: str | None) -> dict:
    """Return a hours document, or {} when the text is not a clean schedule."""
    if not raw or not isinstance(raw, str):
        return {}
    text = " ".join(raw.replace("–", "-").split())
    if text in {"24/7", "Mo-Su 00:00-24:00", "Mo-Su 00:00-23:59"}:
        return weekday_hours(is_24h=True)
    lowered = text.lower()
    if any(token in lowered for token in ("off", "ph", "sunrise", "sunset", "week ", "public", "jan", "feb")):
        return {}
    rules = [part.strip() for part in text.split(";") if part.strip()]
    if not rules:
        return {}
    hours = {day: dict(_CLOSED) for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}
    seen: set[str] = set()
    for rule in rules:
        match = _RULE.fullmatch(rule)
        if match is None:
            return {}
        span = _span(match.group(1))
        opening = _clock(match.group(2), match.group(3))
        closing = _clock(match.group(4), match.group(5))
        if span is None or opening is None or closing is None or closing <= opening:
            return {}
        for day in span:
            if day in seen:
                return {}
            seen.add(day)
            hours[day] = {"open": opening, "close": closing}
    if not seen:
        return {}
    return {"is_24h": False, **hours}
