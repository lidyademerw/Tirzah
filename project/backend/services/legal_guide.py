"""RAG-grounded Ethiopian Legal Information Assistant for TIRZAH Legal Guide.

Retrieves verified Ethiopian legal documents before generating any response.
Separates direct statutory/constitutional provisions from plain-language
explanations, checks safety boundaries prior to retrieval, and never fabricates
articles, penalties, or legal outcomes.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.guide import precheck, redact
from app.privacy import audit

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content" / "legal_guide"
DOCUMENT_DIR = CONTENT_DIR / "documents"
LEGAL_TOPICS = {
    "women_rights",
    "domestic_violence",
    "harassment",
    "family_law",
    "forced_marriage",
    "child_protection",
    "workplace_rights",
    "online_abuse",
}
ANSWER_LANGUAGES = {"en", "am", "ti", "om"}
MAX_QUESTION_CHARS = 600
MAX_HISTORY_TURNS = 6
CONVERSATION_TTL = timedelta(minutes=15)
MAX_CONVERSATIONS = 100
REQUIRED_REVIEWER_ROLE = "qualified_ethiopian_legal_reviewer"

DEFAULT_BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-4.7"
DEFAULT_TIMEOUT = 30.0

_TOKEN = re.compile(r"[^\W\d_]{2,}|\d+", re.UNICODE)
_HANDLE = re.compile(r"(?<!\w)@[A-Za-z0-9_]{2,32}\b")
_OUTCOME_CLAIM = re.compile(r"\b(?:guarantee|guaranteed|definitely win)\b", re.IGNORECASE)

_TOPIC_HINTS: dict[str, tuple[str, ...]] = {
    "women_rights": (
        "women",
        "woman",
        "constitution",
        "article 35",
        "cedaw",
        "maputo",
        "equality",
        "victim",
        "victims",
        "legal options",
        "ሴቶች",
        "ሕገ-መንግሥት",
        "ሕገ መንግሥት",
        "ደቂ ኣንስትዮ",
        "dubartoota",
    ),
    "child_protection": (
        "child",
        "children",
        "child abuse",
        "child labour",
        "child labor",
        "exploitation",
        "corporal punishment",
        "young worker",
        "under 15",
        "article 36",
        "article 89",
        "crc",
        "ሕፃን",
        "ሕፃናት",
        "ጉልበት",
        "ሕፃናት ጉልበት",
        "daa'imman",
        "hojii daa'immanii",
    ),
    "domestic_violence": (
        "domestic",
        "spouse",
        "husband",
        "wife",
        "partner",
        "cohabiting",
        "beating",
        "home violence",
        "article 564",
        "የቤት ውስጥ ጥቃት",
        "ትዳር",
        "ዓመጽ",
        "miidhaa mana keessaa",
    ),
    "forced_marriage": (
        "forced marriage",
        "early marriage",
        "child marriage",
        "abduct",
        "abduction",
        "telefa",
        "kidnap",
        "article 587",
        "article 648",
        "ግዳጅ ጋብቻ",
        "ያለዕድሜ ጋብቻ",
        "ጠለፋ",
        "ብግዲ መርዓ",
        "heeruma dirqamaa",
    ),
    "harassment": (
        "sexual harassment",
        "harassment",
        "rape",
        "sexual assault",
        "coercion",
        "indecent",
        "article 620",
        "article 625",
        "ትንኮሳ",
        "ወሲባዊ",
        "ጾታዊ ትንኮሳ",
        "dararaa saalaa",
    ),
    "workplace_rights": (
        "workplace",
        "employer",
        "employee",
        "labour",
        "labor",
        "job",
        "boss",
        "article 14",
        "1156/2019",
        "የሥራ ቦታ",
        "አሠሪ",
        "ቦታ ስራሕ",
        "bakka hojii",
    ),
    "online_abuse": (
        "online",
        "cyber",
        "internet",
        "social media",
        "blackmail",
        "intimidation",
        "defamation",
        "photo",
        "video",
        "stalking",
        "article 13",
        "958/2016",
        "ኦንላይን",
        "ኮምፒውተር",
        "ኢንተርኔት",
        "doorsisa",
    ),
    "family_law": (
        "family",
        "divorce",
        "custody",
        "maintenance",
        "alimony",
        "regional law",
        "marriage age",
        "article 6",
        "article 7",
        "213/2000",
        "ቤተሰብ",
        "ፍቺ",
        "ስድራቤት",
        "seera maatii",
    ),
}

_FOLLOWUP_MARKERS = (
    "which article",
    "what article",
    "more details",
    "what options",
    "what about",
    "how do i report",
    "where can i",
    "and my",
    "what next",
    "ተጨማሪ",
    "አንቀጽ",
    "ዝያዳ",
    "dabalataa",
)

_LANG_DISPLAY = {
    "en": "English",
    "am": "Amharic (Ge'ez script: አማርኛ)",
    "ti": "Tigrinya (Ge'ez script: ትግርኛ)",
    "om": "Afaan Oromo (Afaan Oromoo)",
}

_CONVERSATIONS: dict[str, LegalConversation] = {}


@dataclass
class LegalConversation:
    updated_at: datetime
    consented: bool = False
    last_topics: list[str] = field(default_factory=list)
    turns: list[dict[str, str]] = field(default_factory=list)


def clear_conversation(conversation_id: str) -> bool:
    return _CONVERSATIONS.pop(conversation_id, None) is not None


def clear_all_conversations() -> None:
    _CONVERSATIONS.clear()


def load_resources() -> list[dict]:
    path = CONTENT_DIR / "resources.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("version") != 1 or not isinstance(payload.get("resources"), list):
        raise ValueError("legal guide resources")
    resources = payload["resources"]
    seen = set()
    for item in resources:
        if not isinstance(item, dict):
            raise ValueError("legal guide resource")
        resource_id = item.get("id")
        if not isinstance(resource_id, str) or not re.fullmatch(r"[a-z0-9-]{1,80}", resource_id):
            raise ValueError("legal guide resource id")
        if resource_id in seen:
            raise ValueError("duplicate legal guide resource")
        seen.add(resource_id)
        if not str(item.get("url") or "").startswith("https://"):
            raise ValueError("legal guide resource url")
        if not item.get("issuer") or not item.get("title") or not item.get("scope"):
            raise ValueError("legal guide resource metadata")
        datetime.fromisoformat(item["checked_on"])
        if item.get("language") not in ANSWER_LANGUAGES:
            raise ValueError("legal guide resource language")
        if item.get("document_date") is not None:
            datetime.fromisoformat(item["document_date"])
    return [
        {
            "id": item["id"],
            "title": item["title"],
            "issuer": item["issuer"],
            "url": item["url"],
            "document_date": item.get("document_date"),
            "checked_on": item["checked_on"],
            "language": item["language"],
            "scope": item["scope"],
        }
        for item in resources
    ]


def load_documents() -> list[dict]:
    documents = []
    for path in sorted(DOCUMENT_DIR.glob("*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        _validate_document(document, path.stem)
        document["text"] = "\n\n".join(section["body"] for section in document["sections"])
        documents.append(document)
    return documents


def _validate_document(document: dict, expected_id: str) -> None:
    if not isinstance(document, dict) or document.get("id") != expected_id:
        raise ValueError("legal guide document id")
    if document.get("status") not in {"draft", "reviewed"}:
        raise ValueError(f"legal guide status: {expected_id}")
    if document.get("language") not in ANSWER_LANGUAGES:
        raise ValueError(f"legal guide language: {expected_id}")
    if not isinstance(document.get("version"), int) or document["version"] < 1:
        raise ValueError(f"legal guide version: {expected_id}")
    source = document.get("source")
    if not isinstance(source, dict) or not source.get("title") or not source.get("issuer"):
        raise ValueError(f"legal guide source: {expected_id}")
    if not str(source.get("url") or "").startswith("https://"):
        raise ValueError(f"legal guide source url: {expected_id}")
    document_date = source.get("document_date")
    if document_date is not None:
        datetime.fromisoformat(document_date)
    jurisdiction = document.get("jurisdiction")
    if not isinstance(jurisdiction, dict) or jurisdiction.get("level") not in {"federal", "regional"}:
        raise ValueError(f"legal guide jurisdiction: {expected_id}")
    if jurisdiction["level"] == "regional" and not jurisdiction.get("region"):
        raise ValueError(f"legal guide region: {expected_id}")
    if not isinstance(document.get("topics"), list) or set(document["topics"]) - LEGAL_TOPICS:
        raise ValueError(f"legal guide topics: {expected_id}")
    if not isinstance(document.get("provisions"), list) or any(
        not isinstance(item, str) or not item.strip() for item in document["provisions"]
    ):
        raise ValueError(f"legal guide provisions: {expected_id}")
    sections = document.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ValueError(f"legal guide sections: {expected_id}")
    for section in sections:
        if (
            not isinstance(section, dict)
            or section.get("kind") not in {"meaning", "options"}
            or not section.get("heading")
            or not isinstance(section.get("body"), str)
            or not section["body"].strip()
            or len(section["body"]) > 2000
        ):
            raise ValueError(f"legal guide section: {expected_id}")
    if document["status"] == "reviewed":
        if not {"meaning", "options"} <= {section["kind"] for section in sections}:
            raise ValueError(f"legal guide answer sections: {expected_id}")
        if document.get("reviewer_role") != REQUIRED_REVIEWER_ROLE or not document.get("reviewed_at"):
            raise ValueError(f"legal guide reviewer: {expected_id}")
        datetime.fromisoformat(document["reviewed_at"].replace("Z", "+00:00"))


def _infer_topics(question: str, prior_topics: list[str] | None = None) -> set[str]:
    lower = question.casefold()
    matched: set[str] = set()
    for topic_id, hints in _TOPIC_HINTS.items():
        if any(hint in lower for hint in hints):
            matched.add(topic_id)
    if not matched and prior_topics and (
        len(_TOKEN.findall(lower)) <= 5 or any(marker in lower for marker in _FOLLOWUP_MARKERS)
    ):
        matched.update(prior_topics)
    return matched


def _pack_passage(document: dict) -> dict[str, Any]:
    source = document["source"]
    jurisdiction = document["jurisdiction"]
    cite_text = " ".join(document["provisions"])
    return {
        "id": document["id"],
        "title": document["title"],
        "text": f"{document['text']}\n{cite_text}",
        "source": {
            "id": document["id"],
            "title": source["title"],
            "issuer": source["issuer"],
            "url": source["url"],
            "document_date": source.get("document_date"),
            "jurisdiction": {
                "level": jurisdiction["level"],
                "region": jurisdiction.get("region"),
            },
            "provisions": list(document["provisions"]),
            "version": document["version"],
        },
        "topics": list(document["topics"]),
        "sections": list(document["sections"]),
        "approximate_translation": bool(document.get("approximate_translation")),
    }


def retrieve(
    question: str,
    language: str,
    topic: str | None = None,
    *,
    prior_topics: list[str] | None = None,
) -> list[dict]:
    """Retrieve reviewed Ethiopian legal documents relevant to the query."""
    wanted = set(_TOKEN.findall(question.casefold()))
    inferred_topics = _infer_topics(question, prior_topics)
    scored: list[tuple[int, dict]] = []

    for document in load_documents():
        if document["status"] != "reviewed" or document["language"] != language:
            continue

        title_tokens = set(_TOKEN.findall(document["title"].casefold()))
        keyword_tokens = set(_TOKEN.findall(" ".join(document.get("keywords") or []).casefold()))
        provision_tokens = set(_TOKEN.findall(" ".join(document["provisions"]).casefold()))
        body_tokens = set(_TOKEN.findall(document["text"].casefold()))

        score = (
            len(wanted & title_tokens) * 2
            + len(wanted & keyword_tokens) * 3
            + len(wanted & provision_tokens) * 3
            + len(wanted & body_tokens)
        )
        if topic and topic in document["topics"]:
            score += 5
        shared_inferred = inferred_topics & set(document["topics"])
        if shared_inferred:
            score += len(shared_inferred) * 4

        if score > 0:
            scored.append((score, _pack_passage(document)))

    scored.sort(key=lambda item: (-item[0], item[1]["id"]))
    return [item for _, item in scored[:3]]


def _build_citations(passages: list[dict]) -> list[dict[str, Any]]:
    citations = []
    for item in passages:
        source = item["source"]
        meaning_section = next(
            (s["body"] for s in item["sections"] if s["kind"] == "meaning"),
            "",
        )
        citations.append(
            {
                "id": source["id"],
                "law_name": source["title"],
                "article": ", ".join(source["provisions"]),
                "summary": meaning_section,
                "url": source["url"],
                "issuer": source["issuer"],
                "document_date": source.get("document_date"),
                "version": source["version"],
            }
        )
    return citations


def _related_topics_for(passages: list[dict], current_topic: str | None = None) -> list[str]:
    ordered: list[str] = []
    for item in passages:
        for t_code in item.get("topics") or []:
            if t_code != current_topic and t_code not in ordered:
                ordered.append(t_code)
    for fallback in ("women_rights", "domestic_violence", "forced_marriage", "child_protection", "online_abuse"):
        if len(ordered) >= 3:
            break
        if fallback != current_topic and fallback not in ordered:
            ordered.append(fallback)
    return ordered[:3]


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


def _parse_json_reply(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL).strip()
    try:
        parsed = json.loads(text)
    except ValueError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
        except ValueError:
            return None
    return parsed if isinstance(parsed, dict) else None


def _synthesize_with_grok(
    *,
    question: str,
    language: str,
    passages: list[dict],
    prior_turns: list[dict[str, str]],
) -> dict[str, Any] | None:
    api_key = os.environ.get("XAI_API_KEY", "").strip()
    if not api_key:
        return None
    if any(item["source"].get("url", "").startswith("https://example.test/") for item in passages):
        return None

    model = os.environ.get("XAI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    base_url = (os.environ.get("XAI_BASE_URL", DEFAULT_BASE_URL).strip() or DEFAULT_BASE_URL).rstrip("/")
    try:
        timeout = float(os.environ.get("XAI_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT)))
    except ValueError:
        timeout = DEFAULT_TIMEOUT

    grounded_context = [
        {
            "law_name": item["source"]["title"],
            "issuer": item["source"]["issuer"],
            "document_date": item["source"].get("document_date"),
            "version": item["source"]["version"],
            "url": item["source"]["url"],
            "provisions": item["source"]["provisions"],
            "meaning": next((s["body"] for s in item["sections"] if s["kind"] == "meaning"), ""),
            "options": next((s["body"] for s in item["sections"] if s["kind"] == "options"), ""),
        }
        for item in passages
    ]
    lang_label = _LANG_DISPLAY.get(language, "English")

    instructions = (
        "You are TIRZAH's Ethiopian Legal Information Assistant.\n"
        f"Respond exclusively in {lang_label}.\n"
        "Strict RAG and legal-boundary rules:\n"
        "- Ground your response ONLY in the VERIFIED_ETHIOPIAN_SOURCES provided below. "
        "Never invent articles, proclamation numbers, penalties, URLs, or court deadlines not present in the sources.\n"
        "- Answer the user's legal question directly, warmly, and in plain accessible language.\n"
        "- Clearly distinguish between direct legal provisions (law name, article/subsection) and your plain-language explanation.\n"
        "- Do NOT pretend to be a lawyer or give personalized legal advice on a specific case; explain general rights and options.\n"
        "- Never guarantee legal outcomes, arrest, or prosecution.\n"
        "- Never ask for names, phone numbers, addresses, or intimate images.\n"
        "- If the question is broad or missing context (e.g., federal vs. regional location, workplace vs. family setting), include a short optional clarification question.\n"
        "- Keep answers focused and calm without overwhelming walls of text.\n"
        "Return ONLY valid JSON with exact keys:\n"
        '{"explanation": string, "options": string, "citations": [{"law_name": string, "article": string, "summary": string, "url": string, "document_date": string|null, "version": integer}], "clarification": string|null, "related_topics": [string]}\n'
        f"VERIFIED_ETHIOPIAN_SOURCES:\n{json.dumps(grounded_context, ensure_ascii=False)}"
    )

    input_messages = [*prior_turns[-MAX_HISTORY_TURNS:], {"role": "user", "content": question}]
    payload = {
        "model": model,
        "instructions": instructions,
        "input": input_messages,
        "store": False,
        "max_output_tokens": 700,
        "temperature": 0.2,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(f"{base_url}/responses", headers=headers, json=payload)
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None

    try:
        raw_text = _extract_response_text(response.json())
    except ValueError:
        return None
    parsed = _parse_json_reply(raw_text)
    if not parsed:
        return None

    explanation = str(parsed.get("explanation") or "").strip()
    options = str(parsed.get("options") or "").strip()
    if not explanation or not options:
        return None
    if _OUTCOME_CLAIM.search(explanation) or _OUTCOME_CLAIM.search(options):
        return None

    allowed_urls = {item["source"]["url"] for item in passages}
    source_by_url = {item["source"]["url"]: item["source"] for item in passages}
    verified_citations = []
    for entry in parsed.get("citations") or []:
        if not isinstance(entry, dict):
            continue
        url = str(entry.get("url") or "").strip()
        if url not in allowed_urls:
            continue
        src = source_by_url[url]
        verified_citations.append(
            {
                "id": src["id"],
                "law_name": src["title"],
                "article": str(entry.get("article") or ", ".join(src["provisions"])).strip(),
                "summary": str(entry.get("summary") or "").strip(),
                "url": url,
                "issuer": src["issuer"],
                "document_date": src.get("document_date"),
                "version": src["version"],
            }
        )

    clarification = parsed.get("clarification")
    clarification_text = str(clarification).strip() if isinstance(clarification, str) and clarification.strip() else None
    related = [t for t in (parsed.get("related_topics") or []) if isinstance(t, str) and t in LEGAL_TOPICS][:3]

    return {
        "explanation": explanation,
        "options": options,
        "citations": verified_citations or _build_citations(passages),
        "clarification": clarification_text,
        "related_topics": related,
    }


def _scrub_question(text: str) -> str:
    return _HANDLE.sub("[handle]", redact(text))


def answer_question(
    db: Session,
    *,
    channel: str,
    question: str,
    language: str,
    topic: str | None = None,
    conversation_id: str | None = None,
) -> dict[str, Any]:
    resources = load_resources()
    signal = precheck(question)
    if signal in {"danger", "self_harm", "minor"}:
        audit("legal_guide_safety", channel=channel, status=signal)
        return {
            "kind": "safety",
            "safety_kind": signal,
            "action_link": "/help",
            "sources": [],
            "resources": resources,
        }
    if signal == "limit_dose":
        audit("legal_guide_fallback", channel=channel, status="out_of_scope")
        return {
            "kind": "not_verified",
            "reason": "out_of_scope",
            "sources": [],
            "resources": resources,
        }

    all_docs = load_documents()
    reviewed_docs = [doc for doc in all_docs if doc["status"] == "reviewed"]
    if language not in ANSWER_LANGUAGES or (
        reviewed_docs and not any(doc["language"] == language for doc in reviewed_docs)
    ):
        audit("legal_guide_fallback", channel=channel, status="unsupported_language")
        return {
            "kind": "not_verified",
            "reason": "unsupported_language",
            "sources": [],
            "resources": resources,
        }

    redacted = _scrub_question(question)
    conversation, current_id = _conversation(conversation_id)
    passages = retrieve(
        redacted,
        language,
        topic,
        prior_topics=conversation.last_topics,
    )
    if not passages:
        audit("legal_guide_fallback", channel=channel, status="no_sources")
        return {
            "kind": "not_verified",
            "reason": "no_sources",
            "sources": [],
            "resources": resources,
            "conversation_id": current_id,
        }

    if not conversation.consented:
        from app.models import ConsentRecord
        from app.repo import now

        db.add(
            ConsentRecord(
                channel=channel,
                scope="legal_guide",
                purpose="reviewed_source_matching",
                granted_at=now(),
            )
        )
        db.commit()
        conversation.consented = True

    meaning_list = [
        section["body"]
        for item in passages
        for section in item["sections"]
        if section["kind"] == "meaning"
    ]
    options_list = [
        section["body"]
        for item in passages
        for section in item["sections"]
        if section["kind"] == "options"
    ]
    if not meaning_list or not options_list:
        audit("legal_guide_fallback", channel=channel, status="incomplete_source")
        return {
            "kind": "not_verified",
            "reason": "no_sources",
            "sources": [],
            "resources": resources,
            "conversation_id": current_id,
        }

    synthesized = _synthesize_with_grok(
        question=redacted,
        language=language,
        passages=passages,
        prior_turns=conversation.turns,
    )

    if synthesized:
        meaning_text = synthesized["explanation"]
        options_text = synthesized["options"]
        citations = synthesized["citations"]
        clarification = synthesized["clarification"]
        related_topics = synthesized["related_topics"] or _related_topics_for(passages, topic)
        grounded_by = "rag_grok"
    else:
        meaning_text = "\n\n".join(meaning_list)
        options_text = "\n\n".join(options_list)
        citations = _build_citations(passages)
        clarification = None
        related_topics = _related_topics_for(passages, topic)
        grounded_by = "reviewed_corpus"

    approx_translation = any(item.get("approximate_translation") for item in passages) or language in {"ti", "om"}

    conversation.updated_at = datetime.now(timezone.utc)
    merged_topics: list[str] = []
    for item in passages:
        for t_code in item.get("topics") or []:
            if t_code not in merged_topics:
                merged_topics.append(t_code)
    conversation.last_topics = merged_topics[:4]
    conversation.turns = [
        *conversation.turns,
        {"role": "user", "content": redacted},
        {"role": "assistant", "content": meaning_text},
    ][-MAX_HISTORY_TURNS:]

    audit("legal_guide_answer", channel=channel, status=grounded_by)
    return {
        "kind": "answer",
        "meaning": meaning_text,
        "options": options_text,
        "sources": [item["source"] for item in passages],
        "citations": citations,
        "clarification": clarification,
        "related_topics": related_topics,
        "translation_approximate": approx_translation,
        "grounded_by": grounded_by,
        "resources": resources,
        "conversation_id": current_id,
    }


def _conversation(conversation_id: str | None) -> tuple[LegalConversation, str]:
    moment = datetime.now(timezone.utc)
    for key in list(_CONVERSATIONS):
        if moment - _CONVERSATIONS[key].updated_at > CONVERSATION_TTL:
            _CONVERSATIONS.pop(key, None)
    if len(_CONVERSATIONS) >= MAX_CONVERSATIONS:
        oldest = sorted(_CONVERSATIONS, key=lambda key: _CONVERSATIONS[key].updated_at)
        for key in oldest[: len(_CONVERSATIONS) - MAX_CONVERSATIONS + 1]:
            _CONVERSATIONS.pop(key, None)
    if conversation_id and conversation_id in _CONVERSATIONS:
        conversation = _CONVERSATIONS[conversation_id]
        conversation.updated_at = moment
        return conversation, conversation_id
    new_id = str(uuid.uuid4())
    conversation = LegalConversation(updated_at=moment)
    _CONVERSATIONS[new_id] = conversation
    return conversation, new_id
