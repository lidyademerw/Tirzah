"""The short path reaches a phone number in three USSD screens."""

import re
import uuid

from app.speed import NEEDS, TOPICS, screens_until_phone


def test_tigrinya_and_oromo_share_every_label():
    from app.content_loader import load_locales

    locales = load_locales(force=True)
    assert set(locales) == {"am", "en", "ti", "om"}
    assert locales["ti"]["speed.ask"] != locales["en"]["speed.ask"]
    assert locales["om"]["speed.ask"] != locales["en"]["speed.ask"]
    assert "ኣይድምስስን" in locales["ti"]["quick_exit.note"]
    assert "hin haqu" in locales["om"]["quick_exit.note"]


def test_menu_has_three_needs_and_online_has_four():
    assert len(NEEDS) == 3
    assert len(TOPICS) == 4
    assert screens_until_phone() <= 3


def test_ussd_reaches_a_phone_in_three_screens(client):
    ref = str(uuid.uuid4())
    screens = []
    for digit in ("", "1", "1"):
        response = client.post("/api/ussd", json={"session_ref": ref, "latest": digit, "lang": "en"})
        assert response.status_code == 200
        text = response.json()["text"]
        assert len(text) <= 160
        screens.append(text)
    assert len(screens) <= 3
    assert re.search(r"\d{3}", screens[-1])
    from app.db import SessionLocal
    from app.repo import get_active

    db = SessionLocal()
    row = get_active(db, ref)
    assert row is not None
    assert "care" not in (row.choices_json or "")
    db.close()
