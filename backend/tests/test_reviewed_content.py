"""Draft flags, legal disclaimers, and the absence of citations."""

import json
from datetime import datetime, timezone

from app.content_loader import load_locales
from app.config import SHARED
from content.library import CITATION, DISCLAIMER, LEGAL_TOPICS, REQUIRED_TOPICS, content_dir, render_document


def test_draft_content_carries_the_draft_flag(client):
    body = client.get("/api/content/emergency_guidance?lang=en").json()
    assert body["status"] == "draft"
    assert body["draft"] is True
    assert body["reviewer_role"] == ""
    assert body["reviewed_at"] is None
    assert "TODO_REVIEW" in body["content"]
    assert "TODO_CLINICIAN_REVIEW" in body["content"]
    assert load_locales()["en"]["banner.draft"] == "Draft, not yet reviewed"


def test_reviewed_content_has_no_draft_flag(client):
    import app.database as database
    from app.models import ReviewedContent

    db = database.SessionLocal()
    row = db.query(ReviewedContent).filter_by(topic="scam_guidance", language="en").one()
    row.status = "reviewed"
    row.reviewer_role = "reviewer"
    row.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.close()

    body = client.get("/api/content/scam_guidance?lang=en").json()
    assert body["status"] == "reviewed"
    assert body["draft"] is False
    assert body["reviewer_role"] == "reviewer"
    assert body["reviewed_at"]


def test_every_legal_card_includes_the_not_legal_advice_sentence():
    assert LEGAL_TOPICS
    for language in ("am", "en"):
        sentence = DISCLAIMER[language]
        for topic in LEGAL_TOPICS:
            document = json.loads((content_dir() / language / f"{topic}.json").read_text(encoding="utf-8"))
            text = render_document(document)
            assert sentence in text
            assert text.endswith(sentence)


def test_no_content_file_contains_a_law_or_article_citation():
    paths = [path for language in ("am", "en") for path in (content_dir() / language).glob("*.json")]
    paths.extend((SHARED / "content").glob("*.json"))
    assert len(paths) >= len(REQUIRED_TOPICS) * 2
    for path in paths:
        assert CITATION.search(path.read_text(encoding="utf-8")) is None, path.name


def test_topics_load_and_the_minor_page_stays_a_placeholder(client):
    created = client.post("/api/sessions", json={"channel": "web", "lang": "en"})
    opened = client.post(
        f"/api/sessions/{created.json()['session_id']}/actions",
        json={"type": "open", "flow": "help_now"},
    )
    assert "emergency_guidance" in opened.json()["extra_content_ids"]

    minor = client.get("/api/content/safeguarding_minor?lang=en").json()
    assert minor["draft"] is True
    assert "not guidance for a child" in minor["content"]
    assert "not instructions about a child" in minor["content"]

    circle = client.get("/api/content/trusted_circle_guide?lang=en").json()["content"]
    for line in (
        "Listen without blame.",
        "Respect her choices.",
        "Do not forward private material.",
        "Do not contact the person who harmed her.",
        "Do not confront the person who harmed her.",
        "Do not make promises about outcomes.",
    ):
        assert line in circle

    ref = "11111111-1111-1111-1111-111111111111"
    client.post("/api/ussd", json={"session_ref": ref, "latest": "", "lang": "en"})
    client.post("/api/ussd", json={"session_ref": ref, "latest": "2", "lang": "en"})
    screen = client.post("/api/ussd", json={"session_ref": ref, "latest": "1", "lang": "en"})
    assert "Draft, not yet reviewed" in screen.json()["text"]
