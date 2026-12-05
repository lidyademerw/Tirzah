"""USSD screens over the shared state machine.

The gateway (and the on-screen simulator) sends one menu digit. The digit is
not stored. What is stored is the catalogue code that digit selected.
"""

from app.branding import brand_name
from app.content_loader import draft_banner, text
from app.engine import FlowError, State, present, reduce

PAGE_SIZE = 5


def render(state: State, locales: dict) -> str:
    shown = present(state)
    strings = locales[state.lang]
    title = brand_name(state.lang)
    lines = [title, strings[shown["title_key"]]]
    banner = draft_banner(shown.get("content_id"), state.lang)
    if banner:
        lines.append(banner)
    if shown["view"] == "result":
        lines.append(text(shown["triage"]["summary_content_id"], state.lang, short=True))
    elif shown.get("content_id") and shown["view"] in {
        "read",
        "checklist_summary",
        "slip_preview",
        "link_check",
        "slip",
    }:
        lines.append(text(shown["content_id"], state.lang, short=True))
    entries, has_prev, has_next = page_entries(state, shown)
    if shown["multi"]:
        picked = set(state.choices.get(shown["choice_key"], []))
        for index, entry in enumerate(entries, start=1):
            mark = "* " if entry["code"] in picked else ""
            lines.append(f"{index} {mark}{strings[entry['short_key']]}")
        lines.append(f"6 {strings['action.continue']}")
    else:
        for index, entry in enumerate(entries, start=1):
            lines.append(f"{index} {strings[entry['short_key']]}")
    if has_prev:
        lines.append(f"7 {strings['short.prev']}")
    if has_next:
        lines.append(f"8 {strings['short.next']}")
    if shown["can_back"]:
        lines.append(f"9 {strings['action.back']}")
    elif state.flow != "home":
        lines.append(f"9 {strings['action.home']}")
    lines.append(f"0 {strings['short.wipe']}")
    lines.append(strings["ussd.footer"])
    return "\n".join(lines)


def page_entries(state: State, shown: dict | None = None):
    shown = shown or present(state)
    entries = list(shown["options"])
    # Multi screens submit with digit 6, so the list itself is only the boxes.
    start = state.menu_page * PAGE_SIZE
    chunk = entries[start : start + PAGE_SIZE]
    return chunk, start > 0, start + PAGE_SIZE < len(entries)


def apply_digit(state: State, digit: str) -> tuple[State, bool]:
    """Apply one keypad entry. The second value is True when the session should end."""
    if digit == "":
        return state, False
    if digit == "0":
        return state, True
    shown = present(state)
    entries, has_prev, has_next = page_entries(state, shown)
    if digit == "6" and shown["multi"]:
        action = {
            "type": "choose",
            "key": shown["choice_key"],
            "values": list(state.choices.get(shown["choice_key"], [])),
        }
        return reduce(state, action), False
    if digit == "7" and has_prev:
        return reduce(state, {"type": "page", "page": state.menu_page - 1}), False
    if digit == "8" and has_next:
        return reduce(state, {"type": "page", "page": state.menu_page + 1}), False
    if digit == "9":
        if shown["can_back"]:
            return reduce(state, {"type": "back"}), False
        if state.flow != "home":
            return reduce(state, {"type": "open", "flow": "home"}), False
        raise FlowError("digit")
    if len(digit) == 1 and digit.isdigit():
        index = int(digit) - 1
        if 0 <= index < len(entries):
            return reduce(state, entries[index]["action"]), False
    raise FlowError("digit")
