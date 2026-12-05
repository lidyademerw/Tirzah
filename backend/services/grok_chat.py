"""Dedicated xAI Grok AI assistant service for Talk to TIRZAH.

Uses the official xAI Responses API (`POST https://api.x.ai/v1/responses`)
with `store=false` so neither prompts nor responses are retained on xAI
servers. Reads `XAI_API_KEY` exclusively from backend environment variables,
grounds Ethiopian legal questions in verified sources from `services.legal_kb`,
and verifies generated legal citations post-response.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import httpx

from app.guide import precheck, redact
from app.privacy import audit
from services.connect_navigator import (
    build_navigator_prompt_block,
    is_center_referral_query,
    run_connect_navigator,
)
from services.legal_kb import (
    OFFICIAL_REPOSITORIES,
    LegalChunk,
    assess_chat_safety,
    build_rag_context,
    classify_topic_scope,
    format_grounded_legal_reply,
    format_unverified_legal_fallback,
    infer_legal_topics,
    is_legal_query,
    retrieve_chunks,
    verify_legal_response,
)

DEFAULT_BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-4.7"
DEFAULT_TIMEOUT = 45.0
MAX_MESSAGE_CHARS = 800
MAX_HISTORY_TURNS = 6
CONVERSATION_TTL = timedelta(minutes=15)
MAX_CONVERSATIONS = 500

ALLOWED_CHAT_LANGS = {"auto", "en", "am", "am_lat", "ti", "om"}

_HANDLE = re.compile(r"(?<!\w)@[A-Za-z0-9_]{2,32}\b")

_SYSTEM_INSTRUCTIONS = (
    "You are the TIRZAH support and Ethiopian legal information assistant—a calm, respectful, trauma-informed "
    "information guide for people seeking support and legal information in Ethiopia.\n"
    "Supported languages: English, Amharic (Ge'ez script: አማርኛ, and romanized/transliterated Amharic in Latin letters "
    "such as 'Selam', 'Endemin nesh?', 'Dehna nesh?', 'Erdata'), Tigrinya (ትግርኛ), and Afaan Oromo (Afaan Oromoo).\n"
    "Language and script rules:\n"
    "- Identify the user's language and writing system from their latest message.\n"
    "- Do NOT assume every Latin-script message is English: distinguish English, romanized Amharic, and Afaan Oromo from context.\n"
    "- Respond in the user's language and preserve their chosen writing system when possible "
    "(e.g., respond in romanized Amharic if they write Amharic in Latin script; respond in Ge'ez if they write Ge'ez).\n"
    "- If the user switches languages or scripts mid-conversation, immediately follow their latest choice.\n"
    "- If automatic language detection is uncertain or the message is too short/ambiguous (such as a single greeting like 'Selam'), "
    "ask a brief, warm clarification asking which language they prefer: English, አማርኛ, ትግርኛ, or Afaan Oromoo.\n"
    "Topic boundaries & operational rules (GBV vs. Child Abuse):\n"
    "- GBV means violence directed at an individual based on biological sex or gender identity (domestic violence, sexual assault/harassment, forced marriage, FGM/harmful traditional practices, online gender abuse).\n"
    "- Child Abuse is a separate legal and social category focusing on minors regardless of gender-based drivers (FDRE Constitution Art. 36, Criminal Code Art. 576, child labour).\n"
    "- IDENTIFY whether the query is about GBV, Child Abuse, both (e.g., Child GBV / child marriage), or general support, and TARGET ONLY the identified topic—do not fuse unrelated topics.\n"
    "- If the user asks about GBV, do NOT pivot to general child protection or child abuse unless specifically asked about Child GBV or minors.\n"
    "- If a query is ambiguous between GBV and Child Abuse, ask a brief clarification instead of guessing and merging topics.\n"
    "- CONCISENESS: Start directly with the answer or definition. Avoid long introductory filler phrases (e.g., 'It is important to understand that...').\n"
    "Legal information vs. legal advice rules:\n"
    "- NEVER refuse an ordinary or educational question about Ethiopian law by saying 'I am not a lawyer' or redirecting away without answering.\n"
    "- Answer general Ethiopian legal questions directly, accurately, and in plain language when verified sources are provided.\n"
    "- Distinguish general legal information (explaining constitutional rights, statutory provisions, and legal terminology) "
    "from individualized legal advice: avoid promising outcomes, avoid presenting uncertain interpretations as settled law, "
    "and recommend consulting a qualified Ethiopian legal professional when a question requires advice on an individual case.\n"
    "- Never invent article numbers, subsection numbers, quotations, penalties, procedures, or URLs.\n"
    "Safety and privacy rules:\n"
    "- You are not a lawyer, doctor, clinician, or emergency service, and you cannot investigate or promise outcomes.\n"
    "- Never ask for names, phone numbers, addresses, or intimate images/evidence, and never blame the user.\n"
    "- Do not promise absolute confidentiality.\n"
    "- Use clear, age-appropriate language. If the user indicates immediate physical danger or that a child may be in danger, "
    "prioritize immediate access to human support (Ethiopia emergency 991, Women and Children Affairs offices, police Child Protection units, or /help).\n"
    "- Only mention TIRZAH paths that exist: /help (Get Help Now), /online-abuse, /find, /legal, /evidence, /trusted-support, and /helping-someone."
)

_LANG_NAMES = {
    "am": "Amharic (Ge'ez script: አማርኛ)",
    "am_lat": "Amharic written in Latin letters (romanized Amharic)",
    "en": "English",
    "ti": "Tigrinya (Ge'ez script: ትግርኛ)",
    "om": "Afaan Oromo (Afaan Oromoo)",
}


class ChatServiceError(Exception):
    def __init__(self, code: str, status_code: int, message: str) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code
        self.message = message


@dataclass
class Conversation:
    updated_at: datetime
    turns: list[dict[str, str]] = field(default_factory=list)
    last_topics: list[str] = field(default_factory=list)
    last_scope: str | None = None
    nav_pending_location: bool = False
    nav_topic: str | None = None


_CONVERSATIONS: dict[str, Conversation] = {}


def clear_all_conversations() -> None:
    _CONVERSATIONS.clear()


def clear_conversation(conversation_id: str) -> bool:
    return _CONVERSATIONS.pop(conversation_id, None) is not None


def _prune_conversations(now: datetime) -> None:
    expired = [
        cid
        for cid, conv in _CONVERSATIONS.items()
        if now - conv.updated_at > CONVERSATION_TTL
    ]
    for cid in expired:
        _CONVERSATIONS.pop(cid, None)
    if len(_CONVERSATIONS) >= MAX_CONVERSATIONS:
        oldest = sorted(_CONVERSATIONS.items(), key=lambda item: item[1].updated_at)
        for cid, _conv in oldest[: len(_CONVERSATIONS) - MAX_CONVERSATIONS + 1]:
            _CONVERSATIONS.pop(cid, None)


def scrub_user_text(text: str) -> tuple[str, bool]:
    """Scrub emails, URLs, phone numbers, and social handles before sending to xAI."""
    cleaned = redact(text)
    cleaned = _HANDLE.sub("[handle]", cleaned)
    return cleaned, cleaned != text


def _suggest_action_link(text: str, safety_alert: str | None = None) -> dict[str, str] | None:
    if safety_alert in {"danger", "self_harm", "child_danger"}:
        return {"to": "/help", "label_key": "flow.help_now"}
    signal = precheck(text)
    if signal in {"danger", "self_harm", "minor"}:
        return {"to": "/help", "label_key": "flow.help_now"}
    lower = text.casefold()
    if any(
        word in lower
        for word in (
            "threat",
            "blackmail",
            "sextort",
            "photo",
            "image",
            "scam",
            "harass",
            "fake account",
            "ማስፈራራት",
            "ፎቶ",
            "ትንኮሳ",
            "ምፍርራሕ",
            "doorsis",
            "roorroo",
            "masferarat",
        )
    ):
        return {"to": "/online-abuse", "label_key": "ux.home.card2_cta"}
    if any(
        word in lower
        for word in (
            "legal",
            "lawyer",
            "court",
            "law",
            "constitution",
            "article",
            "proclamation",
            "criminal code",
            "family code",
            "police",
            "report",
            "ሕግ",
            "ሕገ-መንግሥት",
            "ጠበቃ",
            "ሕጋዊ",
            "seeraa",
            "heera",
            "abukaato",
            "hig",
        )
    ):
        return {"to": "/legal", "label_key": "flow.legal"}
    if any(
        word in lower
        for word in (
            "helping someone",
            "friend",
            "sister",
            "someone else",
            "ሌላ ሰው",
            "ካልእ ሰብ",
            "nama biraa",
        )
    ):
        return {"to": "/helping-someone", "label_key": "ux.home.card3_cta"}
    if any(
        word in lower
        for word in (
            "clinic",
            "hospital",
            "shelter",
            "counsel",
            "near me",
            "find",
            "ሆስፒታል",
            "ክሊኒክ",
            "kiliniika",
        )
    ):
        return {"to": "/find", "label_key": "ux.page.find_title"}
    return None


def _extract_response_text(data: dict) -> str:
    if isinstance(data.get("output_text"), str) and data["output_text"].strip():
        return data["output_text"].strip()
    parts: list[str] = []
    for item in data.get("output") or []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for block in item.get("content") or []:
            if isinstance(block, dict) and block.get("type") == "output_text":
                text = block.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())
    return "\n\n".join(parts).strip()


def _config() -> tuple[str, str, str, float]:
    api_key = os.environ.get("XAI_API_KEY", "").strip()
    model = os.environ.get("XAI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    base_url = (os.environ.get("XAI_BASE_URL", DEFAULT_BASE_URL).strip() or DEFAULT_BASE_URL).rstrip("/")
    try:
        timeout = float(os.environ.get("XAI_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT)))
    except ValueError:
        timeout = DEFAULT_TIMEOUT
    return api_key, model, base_url, timeout


def build_instructions(
    language_preference: str,
    *,
    chunks: list[LegalChunk] | None = None,
    unverified_legal_query: bool = False,
    safety_alert: str | None = None,
    topic_scope: str = "general",
    navigator_block: str | None = None,
) -> str:
    if language_preference == "auto" or language_preference not in _LANG_NAMES:
        base = (
            f"{_SYSTEM_INSTRUCTIONS}\n"
            "Language mode: Automatic detection. Detect the language and script from the user's latest message, "
            "support switching mid-conversation, and ask briefly if uncertain."
        )
    else:
        lang_name = _LANG_NAMES[language_preference]
        base = (
            f"{_SYSTEM_INSTRUCTIONS}\n"
            f"Language mode: Explicit preference selected by user -> {lang_name}. "
            f"Prioritize responding in {lang_name} unless the user clearly switches to a different language in their latest message."
        )

    parts = [base]

    if safety_alert == "child_danger":
        parts.append(
            "SAFETY PRIORITY (Possible child in danger / minor disclosing harm):\n"
            "- Prioritize immediate human safety using warm, calm, age-appropriate language.\n"
            "- Encourage reaching a trusted adult, emergency services (991 in Ethiopia), local Women and Children Affairs offices, "
            "police Child Protection units, or TIRZAH's Get Help Now (/help).\n"
            "- Do NOT ask for names, addresses, ages, or personal details, and do not promise absolute confidentiality."
        )
    elif safety_alert in {"danger", "self_harm"}:
        parts.append(
            "SAFETY PRIORITY (Immediate danger or crisis):\n"
            "- Prioritize immediate physical safety and human support right away (Ethiopia emergency 991, trusted person, or /help).\n"
            "- Keep guidance short, calm, and non-judgmental. Do not probe for identifying details."
        )

    if topic_scope == "ambiguous":
        parts.append(
            "AMBIGUOUS TOPIC CONSTRAINT:\n"
            "- The query is ambiguous between Gender-Based Violence (partner/adult gender-based harm) and Child Abuse (harm to a minor).\n"
            "- Ask one brief, empathetic clarification question asking which topic they need information about instead of guessing or merging both."
        )
    elif topic_scope == "gbv":
        parts.append(
            "TOPIC ISOLATION (GBV ONLY): Focus strictly on Gender-Based Violence and its gendered drivers. "
            "Do NOT pivot to general child protection or child abuse."
        )
    elif topic_scope == "child_abuse":
        parts.append(
            "TOPIC ISOLATION (CHILD ABUSE / PROTECTION ONLY): Focus strictly on child protection/abuse laws. "
            "Do NOT merge unrelated adult GBV topics."
        )

    if chunks:
        parts.append(
            "ETHIOPIAN LEGAL GROUNDING MODE (VERIFIED SOURCES RETRIEVED):\n"
            "- Answer directly using ONLY the VERIFIED_ETHIOPIAN_LEGAL_SOURCES below; NEVER refuse with 'I am not a lawyer'.\n"
            "- Start immediately with a direct definition or legal answer (no introductory filler phrases).\n"
            "- Use 2-3 concise bullet points naming the legislation, article/subsection, document date/version, direct provision vs. plain-language explanation, and any status/uncertainty note.\n"
            "- End with **Sources** (exact verified URLs from VERIFIED_ETHIOPIAN_LEGAL_SOURCES) and 1 specific next step/resource (noting this is general legal information, not individual legal advice).\n"
            "- NEVER cite any article number, proclamation number, penalty, or URL not present in VERIFIED_ETHIOPIAN_LEGAL_SOURCES.\n"
            f"VERIFIED_ETHIOPIAN_LEGAL_SOURCES:\n{build_rag_context(chunks)}"
        )
    elif unverified_legal_query:
        repos = json.dumps(OFFICIAL_REPOSITORIES, ensure_ascii=False)
        parts.append(
            "UNVERIFIED LEGAL QUERY FALLBACK MODE:\n"
            "- TIRZAH's verified Ethiopian legal knowledge base does not contain enough primary text to verify the answer to this specific legal question.\n"
            "- Do NOT guess or invent article numbers, proclamation numbers, penalties, procedures, or URLs.\n"
            "- State concisely what could not be verified, link only URLs from OFFICIAL_REPOSITORIES below, and recommend a qualified Ethiopian legal professional:\n"
            f"OFFICIAL_REPOSITORIES:\n{repos}"
        )

    if navigator_block:
        parts.append(navigator_block)

    return "\n\n".join(parts)


def _use_direct_navigator(preference: str, text: str, channel: str) -> bool:
    if channel in {"sms", "telegram"}:
        return True
    if preference in {"am", "am_lat", "ti", "om"}:
        return False
    # Non-ASCII scripts (e.g., Ge'ez Amharic / Tigrinya) go through Grok with navigator grounding.
    return all(ord(ch) < 128 for ch in text)


async def send_chat(
    *,
    message: str,
    conversation_id: str | None = None,
    lang: str = "auto",
    channel: str = "web",
) -> dict:
    """Validate, redact, retrieve verified legal context, and query xAI Grok."""
    api_key, model, base_url, timeout = _config()
    if not api_key:
        audit("chat_unavailable", status="missing_key")
        raise ChatServiceError(
            "assistant_unavailable",
            503,
            "The AI assistant is not configured yet. You can still browse support guides or Get Help Now.",
        )

    preference = lang if lang in ALLOWED_CHAT_LANGS else "auto"

    now = datetime.now(timezone.utc)
    _prune_conversations(now)

    cid = conversation_id or str(uuid.uuid4())
    conv = _CONVERSATIONS.get(cid)
    if conv is None or now - conv.updated_at > CONVERSATION_TTL:
        conv = Conversation(updated_at=now)
        _CONVERSATIONS[cid] = conv

    scrubbed, was_redacted = scrub_user_text(message)
    safety_alert = assess_chat_safety(scrubbed)
    topic_scope = classify_topic_scope(scrubbed, prior_scope=conv.last_scope)

    prior_turns = list(conv.turns[-MAX_HISTORY_TURNS:])
    nav_query = is_center_referral_query(scrubbed, prior_pending_location=conv.nav_pending_location)
    nav_result: dict | None = None
    navigator_block: str | None = None
    if nav_query:
        nav_result = run_connect_navigator(
            scrubbed,
            channel=channel,
            prior_pending_location=conv.nav_pending_location,
            prior_topic=conv.nav_topic,
        )
        if _use_direct_navigator(preference, scrubbed, channel):
            conv.updated_at = now
            conv.nav_pending_location = bool(nav_result["pending_location"])
            conv.nav_topic = nav_result["topic"]
            conv.turns = [
                *prior_turns,
                {"role": "user", "content": scrubbed},
                {"role": "assistant", "content": nav_result["reply"]},
            ][-MAX_HISTORY_TURNS:]
            audit("chat_reply", status="navigator")
            return {
                "reply": nav_result["reply"],
                "conversation_id": cid,
                "language_preference": preference,
                "action_link": {"to": "/find", "label_key": "ux.page.find_title"},
                "redacted": was_redacted,
                "legal_grounded": False,
                "sources": [],
                "safety_alert": safety_alert,
                "topic_scope": nav_result["topic"],
            }
        navigator_block = build_navigator_prompt_block(
            nav_result.get("location"),
            nav_result["topic"],
            nav_result.get("centers") or [],
            channel=channel,
        )

    legal_query = is_legal_query(scrubbed, prior_topics=conv.last_topics)
    chunks: list[LegalChunk] = (
        retrieve_chunks(
            scrubbed,
            prior_topics=conv.last_topics,
            topic_scope=topic_scope,
            top_k=3 if topic_scope == "both" else 2,
        )
        if (legal_query and topic_scope != "ambiguous")
        else []
    )
    unverified_legal_query = legal_query and topic_scope != "ambiguous" and not chunks

    input_messages = [*prior_turns, {"role": "user", "content": scrubbed}]

    instructions = build_instructions(
        preference,
        chunks=chunks,
        unverified_legal_query=unverified_legal_query,
        safety_alert=safety_alert,
        topic_scope=topic_scope,
        navigator_block=navigator_block,
    )

    reasoning_effort = os.environ.get("XAI_REASONING_EFFORT", "low").strip().lower()
    payload: dict = {
        "model": model,
        "instructions": instructions,
        "input": input_messages,
        "store": False,
        "max_output_tokens": 580 if chunks else 420,
        "temperature": 0.2 if (chunks or unverified_legal_query) else 0.3,
    }
    if reasoning_effort in {"minimal", "low", "medium", "high"}:
        payload["reasoning"] = {"effort": reasoning_effort}
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    url = f"{base_url}/responses"
    reply: str | None = None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, headers=headers, json=payload)
            if response.status_code == 400 and "reasoning" in payload:
                fallback_payload = {k: v for k, v in payload.items() if k != "reasoning"}
                response = await client.post(url, headers=headers, json=fallback_payload)
    except httpx.TimeoutException as exc:
        audit("chat_error", error="timeout")
        if chunks:
            reply = format_grounded_legal_reply(chunks)
        else:
            raise ChatServiceError(
                "assistant_timeout",
                504,
                "The assistant took too long to respond. Please try again in a moment.",
            ) from exc
    except httpx.HTTPError as exc:
        audit("chat_error", error="network")
        if chunks:
            reply = format_grounded_legal_reply(chunks)
        else:
            raise ChatServiceError(
                "assistant_network_error",
                502,
                "Could not reach the assistant service. Please try again or use Get Help Now.",
            ) from exc

    if reply is None:
        if response.status_code == 429:
            audit("chat_error", error="rate_limited")
            if chunks:
                reply = format_grounded_legal_reply(chunks)
            else:
                raise ChatServiceError(
                    "assistant_rate_limited",
                    429,
                    "The assistant is receiving many requests right now. Please wait a moment and try again.",
                )
        elif response.status_code in {401, 403}:
            audit("chat_error", error="auth_failed")
            raise ChatServiceError(
                "assistant_unavailable",
                503,
                "The AI assistant is temporarily unavailable. Please use the support guides or Get Help Now.",
            )
        elif response.status_code >= 400:
            audit("chat_error", error="provider_error")
            if chunks:
                reply = format_grounded_legal_reply(chunks)
            else:
                raise ChatServiceError(
                    "assistant_provider_error",
                    502,
                    "The assistant could not complete that request. Please try again.",
                )
        else:
            try:
                body = response.json()
            except ValueError as exc:
                audit("chat_error", error="invalid_json")
                if chunks:
                    reply = format_grounded_legal_reply(chunks)
                else:
                    raise ChatServiceError(
                        "assistant_provider_error",
                        502,
                        "Received an unreadable reply from the assistant service.",
                    ) from exc

            if reply is None:
                reply = _extract_response_text(body)
                if not reply:
                    audit("chat_error", error="empty_reply")
                    if chunks:
                        reply = format_grounded_legal_reply(chunks)
                    else:
                        raise ChatServiceError(
                            "assistant_provider_error",
                            502,
                            "The assistant returned an empty reply. Please try rephrasing or use the support guides.",
                        )

    # Verify legal citations against retrieved verified sources when legal mode is active.
    if chunks or unverified_legal_query:
        verified_reply, issues = verify_legal_response(reply, chunks)
        reply = verified_reply
        if any(
            issue == "outcome_guarantee"
            or issue.startswith("unverified_articles:")
            or issue.startswith("unverified_proclamations:")
            for issue in issues
        ):
            audit("chat_ungrounded_citation", status="fallback")
            reply = (
                format_grounded_legal_reply(chunks)
                if chunks
                else format_unverified_legal_fallback()
            )

    conv.updated_at = now
    if nav_result is not None:
        conv.nav_pending_location = bool(nav_result["pending_location"])
        conv.nav_topic = nav_result["topic"]
    if topic_scope in {"gbv", "child_abuse", "both"}:
        conv.last_scope = topic_scope
    if chunks:
        merged_topics: list[str] = []
        for chunk in chunks:
            for topic in chunk.topics:
                if topic not in merged_topics:
                    merged_topics.append(topic)
        conv.last_topics = merged_topics[:4]
    elif legal_query:
        conv.last_topics = sorted(infer_legal_topics(scrubbed, conv.last_topics))[:4]

    conv.turns = [*prior_turns, {"role": "user", "content": scrubbed}, {"role": "assistant", "content": reply}][
        -MAX_HISTORY_TURNS:
    ]
    audit("chat_reply", status="legal_grounded" if chunks else "ok")

    return {
        "reply": reply,
        "conversation_id": cid,
        "language_preference": preference,
        "action_link": _suggest_action_link(scrubbed, safety_alert=safety_alert),
        "redacted": was_redacted,
        "legal_grounded": bool(chunks),
        "sources": [chunk.to_source_dict() for chunk in chunks],
        "safety_alert": safety_alert,
        "topic_scope": topic_scope,
    }
