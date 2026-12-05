"""SMS keyword channel.

There is no free-text field. An unknown keyword is answered with the menu and
then discarded. It is not written to the session.
"""

from app.catalog import SMS_KEYWORDS
from app.branding import brand_name
from app.content_loader import draft_banner, text
from app.engine import State, present, reduce


def apply_keyword(state: State, keyword: str, locales: dict) -> tuple[State, str, bool]:
    """Return the next state, the reply, and whether the caller should wipe."""
    if keyword == "WIPE":
        return state, locales[state.lang]["ussd.ended"], True
    if keyword == "AM":
        state = reduce(state, {"type": "set_lang", "lang": "am"})
    elif keyword == "TI":
        state = reduce(state, {"type": "set_lang", "lang": "ti"})
    elif keyword == "OM":
        state = reduce(state, {"type": "set_lang", "lang": "om"})
    elif keyword == "EN":
        state = reduce(state, {"type": "set_lang", "lang": "en"})
    elif keyword in SMS_KEYWORDS:
        state = reduce(state, {"type": "open", "flow": SMS_KEYWORDS[keyword]})
    else:
        # Leave the state untouched so the rejected word cannot be saved.
        return state, locales[state.lang]["sms.unknown"], False
    return state, render_sms(state, locales), False


def render_sms(state: State, locales: dict) -> str:
    """Keyword replies stay short. Walking a form is the USSD and website job."""
    shown = present(state)
    strings = locales[state.lang]
    lines = [brand_name(state.lang), strings[shown["title_key"]]]
    banner = draft_banner(shown.get("content_id"), state.lang)
    if banner:
        lines.append(banner)
    if shown["view"] == "result":
        lines.append(text(shown["triage"]["summary_content_id"], state.lang, short=True))
    elif shown.get("content_id"):
        lines.append(text(shown["content_id"], state.lang, short=True))
    lines.append(strings["sms.hint"])
    return "\n".join(lines)
