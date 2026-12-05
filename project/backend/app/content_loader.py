"""Load language files and reviewed-later content.

Medical, legal, and safeguarding sentences are not written in Python.
If a file is missing a review mark or a language, the process refuses to serve.
"""

import json

from app.catalog import all_label_keys
from app.config import SHARED

# Amharic, English, Tigrinya, Afaan Oromoo. Content articles stay in am and en.
LANGS = ("am", "en", "ti", "om")

_ITEMS = None
_LOCALES = None


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_items(force: bool = False) -> dict:
    global _ITEMS
    if _ITEMS is None or force:
        raw = _read(SHARED / "content" / "items.json")
        validate_items(raw)
        _ITEMS = {item["id"]: item for item in raw}
    return _ITEMS


def validate_items(items: list[dict]) -> None:
    seen = set()
    for item in items:
        item_id = item.get("id")
        if not item_id or item_id in seen:
            raise ValueError("content id")
        seen.add(item_id)
        if item.get("review_status") not in {"TODO_REVIEW", "reviewed"}:
            raise ValueError(f"review mark missing: {item_id}")
        if item.get("domain") not in {"safeguarding", "legal", "wellbeing", "product"}:
            raise ValueError(f"domain: {item_id}")
        for key in ("am", "en", "am_short", "en_short"):
            text = item.get(key)
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"empty {key}: {item_id}")
        if not item["am_short"].startswith("ረቂቅ"):
            raise ValueError(f"short mark am: {item_id}")
        if not item["en_short"].startswith("Draft."):
            raise ValueError(f"short mark en: {item_id}")


def load_locales(force: bool = False) -> dict:
    global _LOCALES
    if _LOCALES is None or force:
        locales = {code: _read(SHARED / "locales" / f"{code}.json") for code in LANGS}
        validate_locales(locales)
        _LOCALES = locales
    return _LOCALES


def validate_locales(locales: dict) -> None:
    if set(locales) != set(LANGS):
        raise ValueError("languages")
    keys = set(locales["am"])
    for code in LANGS:
        if set(locales[code]) != keys:
            missing = keys - set(locales[code])
            extra = set(locales[code]) - keys
            raise ValueError(f"locale parity {code} missing={sorted(missing)} extra={sorted(extra)}")
    missing = all_label_keys() - set(locales["am"])
    if missing:
        raise ValueError(f"missing labels: {sorted(missing)}")
    for lang, table in locales.items():
        for key, value in table.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"empty string {lang}.{key}")


def public_content(item_id: str, lang: str, short: bool = False) -> dict:
    if lang not in LANGS:
        raise KeyError(lang)
    item = load_items()[item_id]
    text_key = f"{lang}_short" if short else lang
    # Long articles exist in Amharic and English. The other languages use Amharic until a review exists.
    if not isinstance(item.get(text_key), str) or not item.get(text_key, "").strip():
        text_key = "am_short" if short else "am"
    return {
        "id": item["id"],
        "domain": item["domain"],
        "review_status": item["review_status"],
        "draft": item["review_status"] != "reviewed",
        "text": item[text_key],
    }


def text(item_id: str, lang: str, short: bool = False) -> str:
    return public_content(item_id, lang, short=short)["text"]


def is_draft_content(item_id: str, lang: str, db=None) -> bool:
    """True when the line or the topic file is still a draft."""
    if db is not None:
        from app.models import ReviewedContent

        row = (
            db.query(ReviewedContent)
            .filter(ReviewedContent.topic == item_id, ReviewedContent.language == lang)
            .one_or_none()
        )
        if row is not None:
            return row.status != "reviewed"
    try:
        return public_content(item_id, lang)["draft"]
    except KeyError:
        # An unknown id is treated as draft so a missing review cannot look finished.
        return True


def draft_banner(item_id: str | None, lang: str) -> str | None:
    if not item_id or lang not in LANGS:
        return None
    if not is_draft_content(item_id, lang):
        return None
    return load_locales()[lang]["banner.draft"]
