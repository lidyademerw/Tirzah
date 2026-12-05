"""Load topic files and keep the ReviewedContent table in step with them.

Medical, legal, and safeguarding sentences live in the files, not in Python.
A missing review mark, a citation, or a legal card without the disclaimer
stops the process from serving.
"""

import json
import re
from datetime import datetime

from sqlalchemy.orm import Session

CONTENT_DIR_NAME = ("am", "en")

MEDICAL_TOPICS = (
    "emergency_guidance",
    "time_sensitive_care",
    "what_to_expect_at_facility",
)
SHIELD_TOPICS = (
    "shield_sextortion",
    "shield_image_sharing",
    "shield_deepfake",
    "shield_impersonation",
    "shield_doxxing",
    "shield_harassment",
    "shield_stalking",
)
LEGAL_TOPICS = (
    "legal_info_general",
    "legal_card_what_information",
    "legal_card_reporting_paths",
    "legal_card_protection_orders",
    "legal_card_helper",
)
OTHER_TOPICS = (
    "evidence_checklist_general",
    "platform_reporting_generic",
    "trusted_circle_guide",
    "neutral_message_templates",
    "scam_guidance",
    "safeguarding_minor",
    "crisis_support",
)
REQUIRED_TOPICS = MEDICAL_TOPICS + SHIELD_TOPICS + LEGAL_TOPICS + OTHER_TOPICS

DISCLAIMER = {
    "en": "This is general information, not legal advice.",
    "am": "ይህ አጠቃላይ መረጃ ነው፣ የሕግ ምክር አይደለም።",
}

# A citation names a rule. These templates must not do that.
CITATION = re.compile(
    r"(article\s+\d+|articles?\s+\d+|art\.\s*\d+|§|"
    r"proclamation\s*(no\.?)?\s*\d+|penal\s+code|criminal\s+code|"
    r"section\s+\d+|law\s+no\.?\s*\d+|አንቀጽ\s*\d+|የወንጀል\s*ሕግ|የቅጣት)",
    re.IGNORECASE,
)
BANNED = re.compile(
    r"confirmed abuser|\bproof\b|\bcriminal\b|guarantee|zero traces|anonym|"
    r"you are safe|you will be safe|\barrest|prosecution|takedown",
    re.IGNORECASE,
)

SHIELD_GUIDE = {
    "image_based_abuse": "shield_image_sharing",
    "sextortion": "shield_sextortion",
    "deepfake": "shield_deepfake",
    "impersonation": "shield_impersonation",
    "doxxing": "shield_doxxing",
    "harassment": "shield_harassment",
    "stalking": "shield_stalking",
}
LEGAL_CARD = {
    "what_information": "legal_card_what_information",
    "reporting_paths": "legal_card_reporting_paths",
    "protection_orders": "legal_card_protection_orders",
    "helper": "legal_card_helper",
}


def content_dir():
    from content import CONTENT_DIR

    return CONTENT_DIR


def render_document(document: dict) -> str:
    parts = []
    for section in document["sections"]:
        heading = section["heading"].strip()
        body = section["body"].strip()
        parts.append(f"{heading}\n\n{body}" if heading else body)
    closing = document.get("closing")
    if closing:
        parts.append(closing.strip())
    return "\n\n".join(parts).strip()


def _choice(choices: dict, key: str) -> str | None:
    values = choices.get(key) or []
    if len(values) == 1:
        return values[0]
    return None


def guide_ids(flow: str, step: str, choices: dict) -> list[str]:
    """Longer templates to show beside the short line the state machine already uses."""
    guides: list[str] = []
    if flow == "help_now" and step in {"pace", "leave"}:
        guides.append("emergency_guidance")
    if flow == "dignity" and step == "read" and _choice(choices, "topic") == "health_service":
        guides.extend(["time_sensitive_care", "what_to_expect_at_facility"])
    if flow == "shield" and step in {"indicators", "result"}:
        topic = _choice(choices, "topic")
        guide = SHIELD_GUIDE.get(topic or "")
        if guide:
            guides.append(guide)
        if topic in {"sextortion", "impersonation"}:
            guides.append("scam_guidance")
    if flow == "evidence" and step in {"checklist", "summary"}:
        guides.append("evidence_checklist_general")
    if flow == "legal" and step in {"topic", "read"}:
        guides.append("legal_info_general")
    if flow == "legal" and step == "read":
        card = LEGAL_CARD.get(_choice(choices, "topic") or "")
        if card:
            guides.append(card)
    if flow == "circle" and step in {"role", "read"}:
        guides.append("trusted_circle_guide")
    if flow == "circle" and step == "read":
        guides.append("neutral_message_templates")
    if flow == "guardian" and step == "read" and _choice(choices, "topic") == "block_report":
        guides.append("platform_reporting_generic")
    return guides


def load_documents() -> list[dict]:
    documents = []
    root = content_dir()
    for language in CONTENT_DIR_NAME:
        folder = root / language
        if not folder.is_dir():
            raise ValueError(f"content language folder {language}")
        for path in sorted(folder.glob("*.json")):
            document = json.loads(path.read_text(encoding="utf-8"))
            if document.get("topic") != path.stem or document.get("language") != language:
                raise ValueError(f"content file name {path.name}")
            document["content"] = render_document(document)
            documents.append(document)
    validate_documents(documents)
    return documents


def validate_documents(documents: list[dict]) -> None:
    seen = {(item["topic"], item["language"]) for item in documents}
    for topic in REQUIRED_TOPICS:
        for language in CONTENT_DIR_NAME:
            if (topic, language) not in seen:
                raise ValueError(f"missing content {language}/{topic}")
    for document in documents:
        topic = document["topic"]
        language = document["language"]
        if language not in {"am", "en"}:
            raise ValueError(f"language {topic}")
        if document.get("status") not in {"draft", "reviewed"}:
            raise ValueError(f"status {topic}")
        text = document["content"]
        if not text.strip():
            raise ValueError(f"empty {topic}")
        if CITATION.search(text):
            raise ValueError(f"citation {topic}")
        if BANNED.search(text):
            raise ValueError(f"banned {topic}")
        if document["status"] == "draft" and "TODO_REVIEW" not in text:
            raise ValueError(f"TODO_REVIEW {topic}")
        if topic in MEDICAL_TOPICS and "TODO_CLINICIAN_REVIEW" not in text:
            raise ValueError(f"TODO_CLINICIAN_REVIEW {topic}")
        if topic in LEGAL_TOPICS:
            if "TODO_LAWYER_REVIEW" not in text:
                raise ValueError(f"TODO_LAWYER_REVIEW {topic}")
            if not text.endswith(DISCLAIMER[language]):
                raise ValueError(f"disclaimer {topic}")
        if document["status"] == "reviewed":
            if not document.get("reviewer_role") or not document.get("reviewed_at"):
                raise ValueError(f"reviewer {topic}")
        if not isinstance(document.get("sections"), list) or not document["sections"]:
            raise ValueError(f"sections {topic}")


def sync_reviewed_content(db: Session) -> int:
    """Replace stored wording from the files. Draft files stay draft."""
    from app.models import ReviewedContent

    documents = load_documents()
    for document in documents:
        rows = (
            db.query(ReviewedContent)
            .filter(
                ReviewedContent.topic == document["topic"],
                ReviewedContent.language == document["language"],
            )
            .all()
        )
        reviewed_at = _reviewed_at(document.get("reviewed_at"))
        if rows:
            row = rows[0]
            for extra in rows[1:]:
                db.delete(extra)
        else:
            row = ReviewedContent(topic=document["topic"], language=document["language"])
            db.add(row)
        row.content = document["content"]
        row.reviewer_role = document.get("reviewer_role") or ""
        row.reviewed_at = reviewed_at
        row.version = int(document.get("version") or 1)
        row.status = document["status"]
    db.commit()
    return len(documents)


def _reviewed_at(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value)


def public_reviewed(row) -> dict:
    """API shape. draft is true only while status is draft."""
    reviewed_at = row.reviewed_at.isoformat() if row.reviewed_at else None
    draft = row.status == "draft"
    return {
        "topic": row.topic,
        "language": row.language,
        "content": row.content,
        "reviewer_role": row.reviewer_role,
        "reviewed_at": reviewed_at,
        "version": row.version,
        "status": row.status,
        "draft": draft,
        # The website already reads id, text, and draft.
        "id": row.topic,
        "text": row.content,
        "review_status": "TODO_REVIEW" if draft else "reviewed",
    }
