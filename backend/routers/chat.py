"""Chat API router for Talk to TIRZAH.

Messages are scrubbed of common personal identifiers before reaching the AI
provider and held only briefly in volatile process memory (never saved to SQLite).
"""

from __future__ import annotations

import re

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, field_validator

from services.grok_chat import (
    ALLOWED_CHAT_LANGS,
    MAX_MESSAGE_CHARS,
    ChatServiceError,
    clear_conversation,
    send_chat,
)

router = APIRouter(prefix="/api", tags=["chat"])

_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


ALLOWED_CHANNELS = {"web", "telegram", "sms"}


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str
    conversation_id: str | None = None
    lang: str = "auto"
    language_preference: str | None = None
    channel: str = "web"

    @field_validator("conversation_id")
    @classmethod
    def check_conversation_id(cls, value: str | None) -> str | None:
        if value is not None and not _UUID.fullmatch(value):
            raise ValueError("conversation_id")
        return value

    @field_validator("lang")
    @classmethod
    def check_lang(cls, value: str) -> str:
        if value not in ALLOWED_CHAT_LANGS:
            raise ValueError("lang")
        return value

    @field_validator("language_preference")
    @classmethod
    def check_language_preference(cls, value: str | None) -> str | None:
        if value is not None and value not in ALLOWED_CHAT_LANGS:
            raise ValueError("language_preference")
        return value

    @field_validator("channel")
    @classmethod
    def check_channel(cls, value: str) -> str:
        if value not in ALLOWED_CHANNELS:
            raise ValueError("channel")
        return value


@router.post("/chat")
async def chat_endpoint(payload: ChatIn):
    trimmed = payload.message.strip()
    if not trimmed:
        return JSONResponse(
            {"error": "empty_message", "message": "Please enter a message before sending."},
            status_code=400,
        )
    if len(trimmed) > MAX_MESSAGE_CHARS:
        return JSONResponse(
            {
                "error": "message_too_long",
                "message": f"Please keep messages under {MAX_MESSAGE_CHARS} characters.",
            },
            status_code=400,
        )
    if "data:image" in trimmed.lower() or "data:video" in trimmed.lower():
        return JSONResponse(
            {"error": "uploads_not_accepted", "message": "TIRZAH does not accept images or files."},
            status_code=415,
        )

    effective_preference = (
        payload.language_preference
        if payload.language_preference is not None
        else payload.lang
    )

    try:
        result = await send_chat(
            message=trimmed,
            conversation_id=payload.conversation_id,
            lang=effective_preference,
            channel=payload.channel,
        )
    except ChatServiceError as exc:
        return JSONResponse(
            {"error": exc.code, "message": exc.message},
            status_code=exc.status_code,
        )

    return result


@router.delete("/chat/{conversation_id}")
def delete_chat_conversation(conversation_id: str):
    if not _UUID.fullmatch(conversation_id):
        return JSONResponse({"error": "invalid"}, status_code=404)
    clear_conversation(conversation_id)
    return {"deleted": True}
