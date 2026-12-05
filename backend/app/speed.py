"""The short path shared by the website, Telegram, USSD, and SMS.

A person picks a need, then a place, then sees one result. The need and the
area live in process memory. They are not written onto the session row.
"""

import re

from app.branding import brand_name
from services.areas import CANONICAL, load_areas
from services.search import search_services


def _fit(lines: list[str], limit: int = 160) -> str:
    text = "\n".join(lines)
    if len(text) <= limit:
        return text
    # Keep the first line and the last three (number or control, wipe, footer).
    while len(lines) > 4 and len("\n".join(lines)) > limit:
        lines.pop(1)
    text = "\n".join(lines)
    return text if len(text) <= limit else text[:limit]

NEEDS = ("care", "online", "talk")
TOPICS = ("photos_threat", "photos_shared", "fake_account", "harassment")
PAGE = 4

# session id or "chat:{id}" -> {phase, need, topic, page, mode}
_PATH: dict[str, dict] = {}


def clear_speed(key: str) -> None:
    _PATH.pop(str(key), None)
    _PATH.pop(f"chat:{key}", None)


def remember(key: str, **fields) -> dict:
    state = _PATH.setdefault(str(key), {"phase": "menu", "need": "", "topic": "", "page": 0, "mode": "counsel"})
    state.update(fields)
    return state


def path_for(key: str) -> dict | None:
    return _PATH.get(str(key))


def _label(strings: dict, name: str) -> str:
    code = name.casefold().replace(" ", "_").replace("-", "_")
    return strings.get(f"sub_city.{code}", name)


def menu_text(lang: str, strings: dict) -> str:
    title = brand_name(lang)
    lines = [
        title,
        f"1 {strings['speed.care_short']}",
        f"2 {strings['speed.online_short']}",
        f"3 {strings['speed.talk_short']}",
        f"0 {strings['short.wipe']}",
        strings["ussd.footer"],
    ]
    return _fit(lines)


def _where_text(lang: str, strings: dict, state: dict) -> str:
    title = brand_name(lang)
    start = state["page"] * PAGE
    chunk = CANONICAL[start : start + PAGE]
    lines = [title, strings["speed.where"]]
    for index, name in enumerate(chunk, start=1):
        lines.append(f"{index} {_label(strings, name)}")
    if start + PAGE < len(CANONICAL):
        lines.append(f"8 {strings['short.next']}")
    if start:
        lines.append(f"7 {strings['short.prev']}")
    lines.append(f"9 {strings['action.home']}")
    lines.append(f"0 {strings['short.wipe']}")
    return _fit(lines)


def _online_text(lang: str, strings: dict) -> str:
    title = brand_name(lang)
    lines = [title, strings["speed.what"]]
    for index, code in enumerate(TOPICS, start=1):
        lines.append(f"{index} {strings[f'speed.{code}_short']}")
    lines.append(f"9 {strings['action.home']}")
    lines.append(f"0 {strings['short.wipe']}")
    return _fit(lines)


def _plan_text(lang: str, strings: dict) -> str:
    title = brand_name(lang)
    lines = [
        title,
        strings["banner.draft"],
        strings["speed.step1"],
        f"1 {strings['speed.legal_near_short']}",
        f"9 {strings['action.home']}",
        f"0 {strings['short.wipe']}",
    ]
    return _fit(lines)


def _phone(row: dict) -> str:
    first_contact = str(row.get("contact") or "").split("|")[0].strip()
    digits = re.sub(r"\D", "", first_contact)
    if len(digits) >= 12 and digits.startswith("251"):
        return f"+{digits}"
    if len(digits) >= 6:
        return digits
    return "991"


def _result_text(db, lang: str, strings: dict, state: dict, sub_city: str) -> str:
    title = brand_name(lang)
    need = "medical" if state["need"] == "care" else None
    category = None
    if state["need"] == "talk":
        category = "legal_aid" if state.get("mode") == "legal" else "shelter"
    elif state["need"] == "online":
        category = "legal_aid"
    from app.models import ServiceProvider

    all_rows = db.query(ServiceProvider).all()
    found = search_services(
        all_rows,
        load_areas(),
        sub_city=sub_city,
        category=category,
        need=need,
    )
    if not found.get("services"):
        # Fall back to any verified provider in the requested sub-city, then city-wide.
        found = search_services(all_rows, load_areas(), sub_city=sub_city)
    if not found.get("services") and category:
        found = search_services(all_rows, load_areas(), category=category)

    phone = "991"
    name = strings["search.call_first"]
    note = ""
    if found["services"]:
        row = found["services"][0]
        name = row["name"][:36]
        phone = _phone(row)
        if row.get("unverified_label"):
            note = strings["speed.not_confirmed"]
    lines = [title, name, phone]
    if note:
        lines.append(note)
    if state.get("need") == "talk":
        switch_label = strings.get("speed.legal_near_short", "Legal") if state.get("mode") != "legal" else strings.get("speed.talk_short", "Talk")
        lines.append(f"2 {switch_label}")
    lines.append(f"7 {strings.get('short.prev', 'Back')}")
    lines.append(f"9 {strings['action.home']}")
    lines.append(f"0 {strings['short.wipe']}")
    return _fit(lines)


def render_speed(db, key: str, lang: str, strings: dict) -> str:
    state = _PATH.get(str(key)) or {"phase": "menu", "page": 0}
    phase = state.get("phase", "menu")
    if phase == "where":
        return _where_text(lang, strings, state)
    if phase == "online":
        return _online_text(lang, strings)
    if phase == "plan":
        return _plan_text(lang, strings)
    if phase == "result":
        return _result_text(db, lang, strings, state, state.get("area") or CANONICAL[0])
    return menu_text(lang, strings)


def apply_speed(key: str, digit: str) -> str:
    """Move the short path. Returns 'end', 'invalid', or 'ok'. Does not store the digit."""
    state = remember(key)
    if digit == "0":
        clear_speed(key)
        return "end"
    phase = state["phase"]
    if digit == "9" and phase != "menu":
        clear_speed(key)
        return "ok"
    if phase == "menu":
        if digit == "1":
            state.update(phase="where", need="care", page=0)
            return "ok"
        if digit == "2":
            state.update(phase="online", need="online")
            return "ok"
        if digit == "3":
            state.update(phase="where", need="talk", page=0)
            return "ok"
        return "invalid"
    if phase == "where":
        start = state["page"] * PAGE
        if digit == "8" and start + PAGE < len(CANONICAL):
            state["page"] += 1
            return "ok"
        if digit == "7" and start:
            state["page"] -= 1
            return "ok"
        if len(digit) == 1 and digit.isdigit():
            index = start + int(digit) - 1
            if 0 <= index < len(CANONICAL) and int(digit) <= PAGE:
                state.update(phase="result", area=CANONICAL[index])
                return "ok"
        return "invalid"
    if phase == "online":
        if len(digit) == 1 and digit.isdigit():
            index = int(digit) - 1
            if 0 <= index < len(TOPICS):
                state.update(phase="plan", topic=TOPICS[index])
                return "ok"
        return "invalid"
    if phase == "plan" and digit == "1":
        state.update(phase="where", page=0, mode="legal")
        return "ok"
    if phase == "result" and digit == "7":
        state["phase"] = "where"
        return "ok"
    if phase == "result" and digit == "2" and state.get("need") == "talk":
        state["mode"] = "legal" if state.get("mode") != "legal" else "counsel"
        return "ok"
    return "invalid"


def one_place(result: dict, strings: dict) -> str:
    """One result for Telegram. A phone number is included so she can call."""
    if not result.get("services"):
        return f"{strings['search.call_first']}\n991"
    row = result["services"][0]
    lines = [row["name"], _phone(row)]
    if row.get("distance_km") is not None:
        lines.insert(1, strings["speed.away"].format(km=row["distance_km"]))
    if row.get("unverified_label"):
        lines.append(strings["speed.not_confirmed"])
    return "\n".join(lines)


def screens_until_phone() -> int:
    """Menu, one area page, then a result that carries a phone number."""
    return 3
