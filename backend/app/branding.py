"""Localized display name for the TIRZAH brand."""


def brand_name(lang: str) -> str:
    return {"am": "ትርዛህ", "ti": "ቲርዛህ"}.get(lang, "TIRZAH")
