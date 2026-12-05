"""Citation-first Legal Guide API."""

import re

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.repo import get_active
from services import legal_guide

router = APIRouter(prefix="/api/legal-guide", tags=["legal-guide"])
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


class LegalGuideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str
    question: str
    language: str
    topic: str | None = None
    conversation_id: str | None = None
    consent: bool = False

    @field_validator("session_id", "conversation_id")
    @classmethod
    def valid_uuid(cls, value: str | None) -> str | None:
        if value is not None and not _UUID.fullmatch(value):
            raise ValueError("id")
        return value

    @field_validator("question")
    @classmethod
    def valid_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or len(cleaned) > legal_guide.MAX_QUESTION_CHARS:
            raise ValueError("question")
        if "data:image" in cleaned.lower() or "data:video" in cleaned.lower():
            raise ValueError("question")
        return cleaned

    @field_validator("language")
    @classmethod
    def valid_language(cls, value: str) -> str:
        if value not in legal_guide.ANSWER_LANGUAGES:
            raise ValueError("language")
        return value

    @field_validator("topic")
    @classmethod
    def valid_topic(cls, value: str | None) -> str | None:
        if value is not None and value not in legal_guide.LEGAL_TOPICS:
            raise ValueError("topic")
        return value


@router.get("/resources")
def read_resources():
    return {"resources": legal_guide.load_resources()}


@router.post("")
def ask_legal_guide(payload: LegalGuideIn, db: Session = Depends(get_db)):
    if not payload.consent:
        return JSONResponse({"error": "consent_required"}, status_code=400)
    row = get_active(db, payload.session_id)
    if row is None:
        return JSONResponse({"error": "session"}, status_code=404)
    result = legal_guide.answer_question(
        db,
        channel=row.channel,
        question=payload.question,
        language=payload.language,
        topic=payload.topic,
        conversation_id=payload.conversation_id,
    )
    return result


@router.delete("/{conversation_id}")
def clear_legal_conversation(conversation_id: str):
    if not _UUID.fullmatch(conversation_id):
        return JSONResponse({"error": "invalid"}, status_code=404)
    legal_guide.clear_conversation(conversation_id)
    return {"deleted": True}
