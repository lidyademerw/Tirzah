"""Find-help screens for USSD, SMS, and Telegram.

The chosen area and any rounded coordinate live in this process only.
They are dropped on exit and are not written to the session row.
"""

from services.areas import CANONICAL, load_areas
from services.find_text import telegram_results, ussd_areas, ussd_results
from services.search import WIDEN_NEXT, search_services

_USSD: dict[str, dict] = {}
_CHAT: dict[int, dict] = {}


def round_point(lat: float, lng: float) -> tuple[float, float]:
    """About one kilometre. Called before a coordinate is used."""
    return round(float(lat), 2), round(float(lng), 2)


def clear_find(session_id: str | None = None, chat_id: int | None = None) -> None:
    if session_id is not None:
        _USSD.pop(session_id, None)
    if chat_id is not None:
        _CHAT.pop(chat_id, None)


def ussd_finding(session_id: str) -> bool:
    return session_id in _USSD or False


def begin_ussd(session_id: str) -> None:
    _USSD[session_id] = {"phase": "pick", "page": 0, "widen": None}


def render_ussd_find(db, session_id: str, lang: str, strings: dict) -> str:
    info = _USSD.setdefault(session_id, {"phase": "pick", "page": 0, "widen": None})
    if info.get("phase") != "results":
        return ussd_areas(lang, strings, info.get("page", 0))
    from app.models import ServiceProvider

    result = search_services(
        db.query(ServiceProvider).all(),
        load_areas(),
        sub_city=info.get("sub_city"),
        widen=info.get("widen"),
    )
    return ussd_results(result, lang, strings)


def apply_ussd_find(session_id: str, digit: str):
    """Return True when the session should end. The area is not returned."""
    info = _USSD.setdefault(session_id, {"phase": "pick", "page": 0, "widen": None})
    if digit == "0":
        clear_find(session_id)
        return True
    if info.get("phase") != "results":
        page = info.get("page", 0)
        if digit == "8":
            info["page"] = page + 1 if (page + 1) * 4 < len(CANONICAL) else page
            return False
        if digit == "7" and page > 0:
            info["page"] = page - 1
            return False
        if digit == "9":
            clear_find(session_id)
            return "back"
        if len(digit) == 1 and digit.isdigit():
            index = page * 4 + int(digit) - 1
            if 0 <= index < len(CANONICAL):
                info["phase"] = "results"
                info["sub_city"] = CANONICAL[index]
                info["widen"] = None
                return False
        return "invalid"
    if digit == "8":
        info["widen"] = WIDEN_NEXT.get(info.get("widen"))
        return False
    if digit == "9":
        info["phase"] = "pick"
        info["widen"] = None
        info.pop("sub_city", None)
        return False
    return "invalid"


def remember_chat(
    chat_id: int,
    *,
    sub_city: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    category: str | None = None,
    need: str | None = None,
) -> None:
    current = _CHAT.get(chat_id, {"widen": None})
    if sub_city is not None:
        current["sub_city"] = sub_city
        current.pop("lat", None)
        current.pop("lng", None)
    if lat is not None and lng is not None:
        current["lat"] = lat
        current["lng"] = lng
        current.pop("sub_city", None)
    if category is not None:
        current["category"] = category
        current.pop("need", None)
    if need is not None:
        current["need"] = need
        current.pop("category", None)
    current["widen"] = None
    _CHAT[chat_id] = current


def widen_chat(chat_id: int) -> None:
    current = _CHAT.get(chat_id)
    if current is None:
        return
    current["widen"] = WIDEN_NEXT.get(current.get("widen"))


def chat_search(db, chat_id: int) -> dict | None:
    info = _CHAT.get(chat_id)
    if not info:
        return None
    from app.models import ServiceProvider

    return search_services(
        db.query(ServiceProvider).all(),
        load_areas(),
        sub_city=info.get("sub_city"),
        lat=info.get("lat"),
        lng=info.get("lng"),
        widen=info.get("widen"),
        category=info.get("category"),
        need=info.get("need"),
    )


def telegram_text(result: dict, strings: dict) -> str:
    return telegram_results(result, strings)
