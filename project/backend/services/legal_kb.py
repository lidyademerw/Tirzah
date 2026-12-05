"""Section-aware Ethiopian Legal Knowledge Base (ingestion, retrieval, and citation verification).

Loads versioned, reviewed Ethiopian legal source documents from
`backend/content/legal_kb/documents/*.json`, splits them into article/section
chunks, retrieves relevant provisions for legal questions across English,
Amharic (Ge'ez & Latin script), Tigrinya, and Afaan Oromo, and verifies
post-generation citations against the retrieved sources.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from app.guide import precheck

KB_DIR = Path(__file__).resolve().parents[1] / "content" / "legal_kb"
KB_DOCUMENT_DIR = KB_DIR / "documents"

OFFICIAL_REPOSITORIES: list[dict[str, str]] = [
    {
        "title": "Ethiopian Ministry of Justice — Laws",
        "url": "https://justice.gov.et/en/laws/",
    },
    {
        "title": "Ethiopian Ministry of Justice — Free Legal Aid",
        "url": "https://justice.gov.et/am/article/free-legal-aid-service/",
    },
    {
        "title": "Ethiopian Human Rights Commission (EHRC)",
        "url": "https://ehrc.org/",
    },
    {
        "title": "Ethiopian Women Lawyers Association (EWLA)",
        "url": "https://ewla-et.org/",
    },
]

_TOKEN = re.compile(r"[^\W\d_]{2,}|\d+", re.UNICODE)
_ARTICLE_NUM = re.compile(r"\b(?:articles?|arts?\.?|አንቀጽ|ዓንቀጽ|keewwata)\s*(\d{1,3})\b", re.IGNORECASE)
_PROC_NUM = re.compile(r"\b(\d{1,4}/\d{4})\b")
_URL_RE = re.compile(r"https?://[^\s\)\]>\"']+", re.IGNORECASE)
_AGE_SELF_RE = re.compile(
    r"\b(?:i am|i'm|im|my age is|aged)\s+(\d{1,2})\b|(?:ዕድሜዬ|እድሜዬ|edmeye)\s*(\d{1,2})\b",
    re.IGNORECASE,
)
_CHILD_DANGER_PHRASES = (
    "hurting a child",
    "hurting my child",
    "beating a child",
    "beating my child",
    "beating my daughter",
    "beating my son",
    "abusing a child",
    "abusing my child",
    "abusing my daughter",
    "abusing my son",
    "child is in danger",
    "child in danger",
    "child is being abused",
    "child is being beaten",
    "daughter is being",
    "son is being",
    "minor is being",
    "hitting my child",
    "hitting a child",
    "touched my child",
    "touched my daughter",
    "i am a child",
    "i'm a child",
    "i am a minor",
    "i'm a minor",
    "ልጅ ነኝ",
    "ሕፃን እየተጠቃ",
    "ልጄን እየመታ",
    "lij negn",
)
_OUTCOME_BAN = re.compile(
    r"\b(?:guarantee|guaranteed|definitely win|will definitely be arrested|100% certain)\b",
    re.IGNORECASE,
)

# Keywords indicating a user is asking a general/educational Ethiopian legal question.
_LEGAL_QUERY_MARKERS = (
    "law",
    "laws",
    "legal",
    "constitution",
    "constitutional",
    "article",
    "articles",
    "subsection",
    "proclamation",
    "criminal code",
    "penal code",
    "family code",
    "labour proclamation",
    "labor proclamation",
    "cybercrime",
    "computer crime",
    "right",
    "rights",
    "offence",
    "offense",
    "crime",
    "crimes",
    "penalty",
    "penalties",
    "punishment",
    "punishable",
    "illegal",
    "unlawful",
    "prohibited",
    "minimum age",
    "corporal punishment",
    "best interests",
    "child abuse",
    "child labour",
    "child labor",
    "young worker",
    "bodily harm",
    "security of person",
    "inhuman treatment",
    "domestic violence",
    "forced marriage",
    "early marriage",
    "child marriage",
    "abduction",
    "telefa",
    "rape",
    "sexual harassment",
    "sexual violence",
    "maltreatment",
    "trafficking",
    "fgm",
    "female circumcision",
    "harmful custom",
    "harmful traditional",
    "treaty",
    "treaties",
    "convention",
    "crc",
    "uncrc",
    "acrwc",
    "cedaw",
    "maputo",
    "iccpr",
    "ratified",
    "regional law",
    "regional family",
    "jurisdiction",
    "divorce",
    "custody",
    "maintenance",
    "annulment",
    "difference between",
    "what does ethiopian",
    "what does the ethiopian",
    "what does the law",
    "ሕግ",
    "ሕጎች",
    "ሕገ-መንግሥት",
    "ሕገ መንግሥት",
    "አንቀጽ",
    "መብት",
    "መብቶች",
    "ወንጀል",
    "አዋጅ",
    "ቅጣት",
    "ፍቺ",
    "ጋብቻ",
    "ሰብአዊ መብት",
    "ዓንቀጽ",
    "ሕጊ",
    "seera",
    "heera",
    "keewwata",
    "mirga",
    "yakka",
    "hig",
    "higg",
    "mebt",
    "anqets",
)

# Canonical topic expansion across English, Amharic (Ge'ez & Latin), Tigrinya, Afaan Oromo.
_TOPIC_MAP: dict[str, tuple[str, ...]] = {
    "child_protection": (
        "child",
        "children",
        "minor",
        "minors",
        "child abuse",
        "maltreatment",
        "corporal punishment",
        "best interests",
        "article 36",
        "article 576",
        "article 626",
        "article 627",
        "crc",
        "uncrc",
        "acrwc",
        "orphan",
        "school",
        "childcare",
        "ሕፃን",
        "ሕፃናት",
        "አካላዊ ቅጣት",
        "daa'imman",
        "hitsanat",
    ),
    "child_labour": (
        "child labour",
        "child labor",
        "young worker",
        "minimum age",
        "under 15",
        "hazardous work",
        "exploitative",
        "article 89",
        "article 90",
        "1156/2019",
        "ጉልበት",
        "የሕፃናት ሥራ",
        "hojii daa'immanii",
    ),
    "bodily_harm": (
        "bodily harm",
        "security of person",
        "physical harm",
        "physical violence",
        "willful injury",
        "grave injury",
        "assault",
        "inhuman treatment",
        "cruel",
        "degrading",
        "torture",
        "article 16",
        "article 18",
        "article 555",
        "article 556",
        "article 560",
        "አካላዊ ጉዳት",
        "ድብደባ",
        "ጭካኔ",
        "miidhaa qaamaa",
    ),
    "domestic_violence": (
        "domestic violence",
        "spouse",
        "husband",
        "wife",
        "partner",
        "irregular union",
        "cohabiting",
        "article 564",
        "የቤት ውስጥ ጥቃት",
        "የትዳር አጋር",
        "miidhaa mana keessaa",
    ),
    "forced_marriage": (
        "forced marriage",
        "early marriage",
        "child marriage",
        "abduction",
        "telefa",
        "butii",
        "marriage age",
        "free and full consent",
        "annulment",
        "article 34",
        "article 587",
        "article 648",
        "ግዳጅ ጋብቻ",
        "ጠለፋ",
        "ያለዕድሜ ጋብቻ",
        "heeruma dirqamaa",
        "ብግዲ መርዓ",
    ),
    "women_rights": (
        "women",
        "woman",
        "equality",
        "harmful custom",
        "harmful traditional",
        "fgm",
        "female circumcision",
        "article 35",
        "article 25",
        "article 565",
        "cedaw",
        "maputo",
        "1082/2018",
        "ሴቶች",
        "ጎጂ ልማድ",
        "dubartoota",
        "ደቂ ኣንስትዮ",
    ),
    "harassment": (
        "harassment",
        "sexual harassment",
        "sexual violence",
        "rape",
        "sexual assault",
        "coercion",
        "article 620",
        "article 625",
        "article 14",
        "article 27",
        "ትንኮሳ",
        "ወሲባዊ",
        "አስገድዶ መድፈር",
        "dararaa saalaa",
    ),
    "workplace_rights": (
        "workplace",
        "employer",
        "employee",
        "worker",
        "severance",
        "1156/2019",
        "የሥራ ቦታ",
        "አሠሪ",
        "bakka hojii",
    ),
    "online_abuse": (
        "online",
        "cyber",
        "computer crime",
        "internet",
        "social media",
        "blackmail",
        "sextortion",
        "intimidation",
        "stalking",
        "defamation",
        "958/2016",
        "article 13",
        "article 26",
        "privacy",
        "ኦንላይን",
        "ኢንተርኔት",
        "doorsisa",
    ),
    "family_law": (
        "family code",
        "family law",
        "regional family",
        "regional law",
        "amhara",
        "oromia",
        "tigray",
        "divorce",
        "custody",
        "maintenance",
        "alimony",
        "213/2000",
        "article 6",
        "article 7",
        "ቤተሰብ ሕግ",
        "ፍቺ",
        "ቀለብ",
        "seera maatii",
    ),
    "trafficking": (
        "trafficking",
        "slavery",
        "servitude",
        "forced labour",
        "forced labor",
        "1178/2020",
        "909/2015",
        "596",
        "597",
        "ዝውውር",
    ),
    "legal_concepts": (
        "constitutional right",
        "criminal offence",
        "criminal offense",
        "difference between",
        "constitutional vs criminal",
        "fundamental right",
        "supreme law",
        "article 9",
        "article 13",
        "civil remedy",
        "ልዩነት",
        "ሕገ-መንግሥታዊ መብት",
    ),
    "international_treaties": (
        "international",
        "treaty",
        "treaties",
        "convention",
        "ratified",
        "crc",
        "uncrc",
        "acrwc",
        "cedaw",
        "maputo",
        "iccpr",
        "article 9(4)",
        "article 13(2)",
    ),
}

_FOLLOWUP_MARKERS = (
    "which article",
    "what article",
    "subsection",
    "what about",
    "tell me more",
    "more details",
    "compare",
    "how does the criminal",
    "how does family",
    "what else",
    "and what about",
    "explain that term",
    "what does that mean",
    "ተጨማሪ",
    "አንቀጽ",
)


@dataclass(frozen=True)
class LegalChunk:
    doc_id: str
    section_id: str
    legislation: str
    short_name: str
    proclamation_number: str
    document_date: str | None
    version: int
    verification_status: str
    status_note: str
    jurisdiction_level: str
    jurisdiction_region: str | None
    issuer: str
    source_url: str
    article: str
    subsections: tuple[str, ...]
    title: str
    topics: tuple[str, ...]
    keywords: tuple[str, ...]
    direct_text: str
    plain_explanation: str
    why_it_matters: str
    related_provisions: tuple[str, ...]
    human_support: str
    article_nums: frozenset[str] = field(default_factory=frozenset)
    proc_nums: frozenset[str] = field(default_factory=frozenset)
    title_tokens: frozenset[str] = field(default_factory=frozenset)
    keyword_tokens: frozenset[str] = field(default_factory=frozenset)
    body_tokens: frozenset[str] = field(default_factory=frozenset)

    def to_source_dict(self) -> dict[str, Any]:
        return {
            "id": self.section_id,
            "doc_id": self.doc_id,
            "legislation": self.legislation,
            "short_name": self.short_name,
            "proclamation_number": self.proclamation_number,
            "article": self.article,
            "subsections": list(self.subsections),
            "title": self.title,
            "document_date": self.document_date,
            "version": self.version,
            "verification_status": self.verification_status,
            "status_note": self.status_note,
            "jurisdiction": {
                "level": self.jurisdiction_level,
                "region": self.jurisdiction_region,
            },
            "issuer": self.issuer,
            "url": self.source_url,
        }


def _extract_article_numbers(text: str) -> frozenset[str]:
    nums: set[str] = set()
    for match in _ARTICLE_NUM.finditer(text):
        nums.add(match.group(1))
    # Also detect ranges like "Articles 555-560" or "555–560"
    for start_s, end_s in re.findall(r"\b(\d{1,3})\s*[-–]\s*(\d{1,3})\b", text):
        start, end = int(start_s), int(end_s)
        if 1 <= start <= end <= 900 and end - start <= 20:
            for num in range(start, end + 1):
                nums.add(str(num))
    return frozenset(nums)


def _validate_kb_document(doc: dict[str, Any], expected_id: str) -> None:
    if not isinstance(doc, dict) or doc.get("id") != expected_id:
        raise ValueError(f"legal_kb invalid id: {expected_id}")
    if doc.get("status") not in {"draft", "reviewed"}:
        raise ValueError(f"legal_kb invalid status: {expected_id}")
    if not isinstance(doc.get("version"), int) or doc["version"] < 1:
        raise ValueError(f"legal_kb invalid version: {expected_id}")
    for req in ("legislation", "short_name", "proclamation_number", "issuer"):
        if not isinstance(doc.get(req), str) or not doc[req].strip():
            raise ValueError(f"legal_kb missing {req}: {expected_id}")
    if not str(doc.get("source_url") or "").startswith("https://"):
        raise ValueError(f"legal_kb invalid source_url: {expected_id}")
    if doc.get("document_date") is not None:
        datetime.fromisoformat(doc["document_date"])
    jurisdiction = doc.get("jurisdiction")
    if not isinstance(jurisdiction, dict) or jurisdiction.get("level") not in {
        "federal",
        "regional",
        "international_ratified",
    }:
        raise ValueError(f"legal_kb invalid jurisdiction: {expected_id}")
    sections = doc.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ValueError(f"legal_kb missing sections: {expected_id}")
    seen_sec: set[str] = set()
    for sec in sections:
        if not isinstance(sec, dict):
            raise ValueError(f"legal_kb invalid section: {expected_id}")
        sec_id = sec.get("section_id")
        if not isinstance(sec_id, str) or not sec_id.strip() or sec_id in seen_sec:
            raise ValueError(f"legal_kb invalid section_id: {expected_id}")
        seen_sec.add(sec_id)
        for field_name in ("article", "title", "direct_text", "plain_explanation", "why_it_matters"):
            if not isinstance(sec.get(field_name), str) or not sec[field_name].strip():
                raise ValueError(f"legal_kb missing {field_name} in {sec_id}")
        sec_url = sec.get("section_source_url")
        if sec_url is not None and not str(sec_url).startswith("https://"):
            raise ValueError(f"legal_kb invalid section_source_url in {sec_id}")


_KB_CACHE: dict[tuple[str, tuple[tuple[str, int], ...]], list[LegalChunk]] = {}


def load_kb_chunks(*, directory: Path | None = None) -> list[LegalChunk]:
    """Ingest and section-chunk all reviewed documents from the Ethiopian legal KB."""
    target_dir = directory or KB_DOCUMENT_DIR
    if not target_dir.exists():
        return []
    paths = sorted(target_dir.glob("*.json"))
    cache_key = (
        str(target_dir.resolve()),
        tuple((p.name, p.stat().st_mtime_ns) for p in paths),
    )
    cached = _KB_CACHE.get(cache_key)
    if cached is not None:
        return cached

    chunks: list[LegalChunk] = []
    for path in paths:
        doc = json.loads(path.read_text(encoding="utf-8"))
        _validate_kb_document(doc, path.stem)
        if doc["status"] != "reviewed":
            continue
        jurisdiction = doc["jurisdiction"]
        doc_proc_nums = frozenset(_PROC_NUM.findall(f"{doc['legislation']} {doc['proclamation_number']}"))
        for sec in doc["sections"]:
            url = sec.get("section_source_url") or doc["source_url"]
            article_str = sec["article"]
            subsections = tuple(sec.get("subsections") or ())
            keywords = tuple(sec.get("keywords") or ())
            topics = tuple(sec.get("topics") or ())
            related = tuple(sec.get("related_provisions") or ())
            art_blob = f"{article_str} {' '.join(subsections)} {' '.join(keywords)}"
            proc_blob = f"{doc['proclamation_number']} {' '.join(keywords)} {sec['direct_text']}"
            body_blob = f"{sec['direct_text']} {sec['plain_explanation']} {sec['why_it_matters']} {' '.join(related)}"
            chunks.append(
                LegalChunk(
                    doc_id=doc["id"],
                    section_id=sec["section_id"],
                    legislation=doc["legislation"],
                    short_name=doc["short_name"],
                    proclamation_number=doc["proclamation_number"],
                    document_date=doc.get("document_date"),
                    version=doc["version"],
                    verification_status=doc.get("verification_status", "verified"),
                    status_note=sec.get("status_note") or doc.get("status_note") or "",
                    jurisdiction_level=jurisdiction["level"],
                    jurisdiction_region=jurisdiction.get("region"),
                    issuer=doc["issuer"],
                    source_url=url,
                    article=article_str,
                    subsections=subsections,
                    title=sec["title"],
                    topics=topics,
                    keywords=keywords,
                    direct_text=sec["direct_text"],
                    plain_explanation=sec["plain_explanation"],
                    why_it_matters=sec["why_it_matters"],
                    related_provisions=related,
                    human_support=sec.get("human_support") or "",
                    article_nums=_extract_article_numbers(art_blob),
                    proc_nums=doc_proc_nums | frozenset(_PROC_NUM.findall(proc_blob)),
                    title_tokens=frozenset(_TOKEN.findall(f"{doc['short_name']} {sec['title']} {article_str}".casefold())),
                    keyword_tokens=frozenset(_TOKEN.findall(" ".join(keywords).casefold())),
                    body_tokens=frozenset(_TOKEN.findall(body_blob.casefold())),
                )
            )
    _KB_CACHE[cache_key] = chunks
    return chunks


def assess_chat_safety(text: str) -> str | None:
    """Detect immediate danger, self-harm, or active child-in-danger disclosures.

    Educational or legal-information questions (such as 'What does the Ethiopian
    Constitution say about child abuse?' or 'What does Ethiopian law say about
    child labour?') must NOT be flagged here.
    """
    signal = precheck(text)
    if signal in {"danger", "self_harm"}:
        return signal

    folded = text.casefold()
    for match in _AGE_SELF_RE.finditer(text):
        age_str = match.group(1) or match.group(2)
        if age_str and 1 <= int(age_str) <= 17:
            return "child_danger"

    if any(phrase.casefold() in folded for phrase in _CHILD_DANGER_PHRASES):
        return "child_danger"

    return None


def infer_legal_topics(query: str, prior_topics: list[str] | None = None) -> set[str]:
    folded = query.casefold()
    matched: set[str] = set()
    for topic, hints in _TOPIC_MAP.items():
        if any(hint.casefold() in folded for hint in hints):
            matched.add(topic)
    if not matched and prior_topics and any(marker in folded for marker in _FOLLOWUP_MARKERS):
        matched.update(prior_topics)
    return matched


# Navigation phrases asking where to get legal support/aid (not substantive statutory queries).
_NAVIGATION_ONLY_PHRASES = (
    "find legal support",
    "find legal help",
    "get legal help",
    "legal aid",
    "lawyer near",
    "የሕግ ድጋፍ እንዴት",
    "የሕግ መረጃ የት",
    "gargaarsa seeraa akkamitti",
    "ብዛዕባ ሕጋዊ ደገፍ",
)


def is_legal_query(query: str, prior_topics: list[str] | None = None) -> bool:
    folded = query.casefold()
    if any(nav in folded for nav in _NAVIGATION_ONLY_PHRASES) and not (
        _ARTICLE_NUM.search(query) or _PROC_NUM.search(query)
    ):
        return False
    if _ARTICLE_NUM.search(query) or _PROC_NUM.search(query):
        return True
    if any(marker.casefold() in folded for marker in _LEGAL_QUERY_MARKERS):
        return True
    if prior_topics and any(marker in folded for marker in _FOLLOWUP_MARKERS):
        return True
    return False


_STOPWORDS = frozenset(
    {
        "what", "does", "the", "say", "about", "ethiopia", "ethiopian", "law", "laws",
        "legal", "under", "between", "difference", "exist", "exists", "against", "into",
        "with", "from", "that", "this", "for", "and", "are", "can", "how", "who",
        "when", "where", "which", "is", "in", "on", "of", "to", "a", "an", "or",
        "proclamation", "code", "article", "articles", "provision", "provisions",
    }
)


def _keyword_matches(keyword: str, folded_query: str, query_tokens: frozenset[str]) -> bool:
    kw = keyword.casefold().strip()
    if len(kw) < 4:
        return False
    if " " in kw:
        return kw in folded_query
    return kw in query_tokens


_GBV_MARKERS = (
    "gbv",
    "gender-based violence",
    "gender based violence",
    "domestic violence",
    "spouse",
    "husband",
    "wife",
    "partner",
    "cohabiting",
    "irregular union",
    "sexual assault",
    "sexual violence",
    "sexual harassment",
    "rape",
    "forced marriage",
    "abduction",
    "telefa",
    "fgm",
    "female circumcision",
    "harmful custom",
    "harmful traditional",
    "women",
    "woman",
    "cedaw",
    "maputo",
    "article 35",
    "article 564",
    "article 565",
    "article 587",
    "article 620",
    "article 625",
    "online abuse",
    "sextortion",
    "blackmail",
    "stalking",
    "የቤት ውስጥ ጥቃት",
    "ግዳጅ ጋብቻ",
    "ወሲባዊ",
    "ሴቶች",
    "miidhaa mana keessaa",
    "heeruma dirqamaa",
    "dubartoota",
)

_CHILD_ABUSE_MARKERS = (
    "child abuse",
    "child protection",
    "child labour",
    "child labor",
    "child neglect",
    "children's rights",
    "rights of children",
    "corporal punishment",
    "maltreatment of minors",
    "young worker",
    "article 36",
    "article 576",
    "article 89",
    "article 90",
    "crc",
    "uncrc",
    "acrwc",
    "child",
    "children",
    "minor",
    "minors",
    "ሕፃን",
    "ሕፃናት",
    "daa'imman",
)

_BOTH_CHILD_GBV_PHRASES = (
    "child gbv",
    "child sexual",
    "child marriage",
    "early marriage",
    "girl",
    "girls",
    "article 626",
    "article 627",
    "article 648",
    "trafficking in women and children",
    "women and children",
    "ያለዕድሜ ጋብቻ",
)

_AMBIGUOUS_ABUSE_PHRASES = (
    "abuse at home",
    "violence at home",
    "someone at home is hurting",
    "abuse in the family",
    "family violence",
    "what does the law say about abuse",
    "what does ethiopian law say about abuse",
    "laws against abuse",
)

_CHILD_ONLY_SECTIONS = frozenset(
    {
        "fdre-const-art-36",
        "crim-code-art-576",
        "labour-art-89-90-child-labour",
        "intl-crc-acrwc-children",
    }
)

_GBV_ONLY_SECTIONS = frozenset(
    {
        "crim-code-art-564",
        "crim-code-art-561-570",
        "fdre-const-art-34-35",
        "labour-art-14-27-harassment",
        "cyber-proc-958-art-13",
        "intl-cedaw-maputo-iccpr",
    }
)


def classify_topic_scope(query: str, prior_scope: str | None = None) -> str:
    """Classify query topic scope into 'gbv', 'child_abuse', 'both', 'ambiguous', or 'general'."""
    folded = query.casefold()
    raw_tokens = frozenset(_TOKEN.findall(folded))

    has_both_phrase = any(p in folded for p in _BOTH_CHILD_GBV_PHRASES)
    has_gbv = any((m in raw_tokens if " " not in m and m.isascii() else m in folded) for m in _GBV_MARKERS)
    has_child = any((m in raw_tokens if " " not in m and m.isascii() else m in folded) for m in _CHILD_ABUSE_MARKERS)

    if has_both_phrase or (has_gbv and has_child):
        return "both"
    if has_gbv:
        return "gbv"
    if has_child:
        return "child_abuse"

    if any(p in folded for p in _AMBIGUOUS_ABUSE_PHRASES):
        return "ambiguous"

    if prior_scope in {"gbv", "child_abuse", "both"} and any(m in folded for m in _FOLLOWUP_MARKERS):
        return prior_scope

    return "general"


def retrieve_chunks(
    query: str,
    *,
    prior_topics: list[str] | None = None,
    topic_scope: str | None = None,
    top_k: int = 3,
    directory: Path | None = None,
) -> list[LegalChunk]:
    """Score and retrieve section-aware legal chunks relevant to the user's question."""
    scope = topic_scope or classify_topic_scope(query)
    if scope == "ambiguous":
        return []

    chunks = load_kb_chunks(directory=directory)
    if not chunks:
        return []

    folded = query.casefold()
    raw_tokens = frozenset(_TOKEN.findall(folded))
    query_tokens = raw_tokens - _STOPWORDS
    query_articles = _extract_article_numbers(query)
    query_procs = frozenset(_PROC_NUM.findall(query))
    inferred_topics = infer_legal_topics(query, prior_topics)

    # Check if user explicitly mentions a specific legislation/concept
    wants_constitution = any(w in folded for w in ("constitution", "constitutional", "ሕገ-መንግሥት", "ሕገ መንግሥት", "heera"))
    wants_criminal = any(w in folded for w in ("criminal", "offence", "offense", "crime", "penalty", "penalties", "ወንጀል", "yakka"))
    wants_family = any(w in folded for w in ("family", "marriage", "divorce", "custody", "regional", "ቤተሰብ", "ጋብቻ", "seera maatii"))
    wants_labour = any(w in folded for w in ("labour", "labor", "work", "employer", "employee", "1156", "ሥራ", "ጉልበት"))

    scored: list[tuple[int, LegalChunk]] = []
    for chunk in chunks:
        # Enforce strict GBV vs. Child Abuse topic boundary unless explicitly 'both'.
        if scope == "gbv" and chunk.section_id in _CHILD_ONLY_SECTIONS and not (query_articles & chunk.article_nums):
            continue
        if scope == "child_abuse" and chunk.section_id in _GBV_ONLY_SECTIONS and not (query_articles & chunk.article_nums):
            continue
        art_hits = query_articles & chunk.article_nums
        proc_hits = query_procs & chunk.proc_nums
        phrase_hits = sum(1 for kw in chunk.keywords if _keyword_matches(kw, folded, raw_tokens))
        title_hits = len(query_tokens & (chunk.title_tokens - _STOPWORDS))
        kw_hits = len(query_tokens & (chunk.keyword_tokens - _STOPWORDS))
        distinct_header_hits = len(query_tokens & ((chunk.title_tokens | chunk.keyword_tokens) - _STOPWORDS))
        body_hits = len(query_tokens & (chunk.body_tokens - _STOPWORDS))
        topic_hits = inferred_topics & set(chunk.topics)

        # Require a meaningful domain signal so unrelated legal queries fail closed.
        has_domain_signal = bool(
            art_hits
            or proc_hits
            or phrase_hits > 0
            or topic_hits
            or distinct_header_hits >= 2
        )
        if not has_domain_signal:
            continue

        score = (
            14 * len(art_hits)
            + 14 * len(proc_hits)
            + phrase_hits * 5
            + title_hits * 3
            + kw_hits * 3
            + body_hits
            + len(topic_hits) * 4
        )

        # Slight legislation-type alignment boost when user names the instrument.
        if wants_constitution and chunk.doc_id == "fdre-constitution-1995":
            score += 4
        if wants_criminal and chunk.doc_id == "criminal-code-2004":
            score += 4
        if wants_family and chunk.doc_id == "revised-family-code-and-regional-2000":
            score += 4
        if wants_labour and chunk.doc_id == "labour-proclamation-1156-2019":
            score += 4

        if score >= 5:
            scored.append((score, chunk))

    if not scored:
        return []

    scored.sort(key=lambda pair: (-pair[0], pair[1].doc_id, pair[1].section_id))

    # Select top_k while encouraging cross-law diversity if multiple laws are relevant
    # (unless an explicit article match puts multiple chunks from one doc clearly ahead).
    selected: list[LegalChunk] = []
    seen_docs: dict[str, int] = {}
    max_score = scored[0][0]
    for score, chunk in scored:
        if len(selected) >= top_k:
            break
        doc_count = seen_docs.get(chunk.doc_id, 0)
        # Allow up to 2 chunks from the same document, or more if exact article match.
        if doc_count >= 2 and not (query_articles & chunk.article_nums):
            continue
        # Skip very weak tail chunks far below the top hit.
        if selected and score < max(5, max_score * 0.28):
            continue
        selected.append(chunk)
        seen_docs[chunk.doc_id] = doc_count + 1

    return selected


def build_rag_context(chunks: list[LegalChunk]) -> str:
    """Serialize retrieved chunks compactly for low-latency Grok prompt grounding."""
    records = [
        {
            "legislation": c.legislation,
            "proclamation": c.proclamation_number,
            "date": c.document_date,
            "version": c.version,
            "jurisdiction": c.jurisdiction_level,
            "article": c.article,
            "subsections": list(c.subsections),
            "direct_text": c.direct_text,
            "explanation": c.plain_explanation,
            "related": list(c.related_provisions),
            "status_note": c.status_note,
            "url": c.source_url,
        }
        for c in chunks
    ]
    return json.dumps(records, ensure_ascii=False, separators=(",", ":"))


def verify_legal_response(reply: str, chunks: list[LegalChunk]) -> tuple[str, list[str]]:
    """Verify URLs and legal citations in a generated answer against retrieved chunks.

    Returns `(cleaned_reply, issues)` where `issues` lists any detected unverified
    claims (empty when fully grounded).
    """
    issues: list[str] = []
    if _OUTCOME_BAN.search(reply):
        issues.append("outcome_guarantee")

    allowed_urls = {c.source_url for c in chunks} | {item["url"] for item in OFFICIAL_REPOSITORIES}
    cleaned = reply
    for found_url in _URL_RE.findall(reply):
        stripped = found_url.rstrip(".,;:!?")
        if stripped not in allowed_urls:
            issues.append(f"unverified_url:{stripped}")
            cleaned = cleaned.replace(stripped, "https://justice.gov.et/en/laws/")

    # Check explicit Article X citations against retrieved chunks (plus well-known cross-refs in chunk text).
    ground_blob = "\n".join(
        f"{c.legislation} {c.proclamation_number} {c.title} {c.article} {' '.join(c.subsections)} "
        f"{c.direct_text} {c.plain_explanation} {' '.join(c.related_provisions)} {c.status_note}"
        for c in chunks
    )
    grounded_articles = _extract_article_numbers(ground_blob)
    # Also allow standalone numbers mentioned inside related_provisions like "Articles 555-560" or "9(4)", "93(4)(c)"
    for num in re.findall(r"\b\d{1,3}\b", ground_blob):
        grounded_articles |= {num}

    cited_articles = _extract_article_numbers(cleaned)
    unverified_articles = sorted(a for a in cited_articles if a not in grounded_articles)
    if unverified_articles:
        issues.append(f"unverified_articles:{','.join(unverified_articles)}")

    grounded_procs = set()
    for c in chunks:
        grounded_procs |= set(c.proc_nums)
        grounded_procs |= set(_PROC_NUM.findall(ground_blob))
    cited_procs = set(_PROC_NUM.findall(cleaned))
    unverified_procs = sorted(p for p in cited_procs if p not in grounded_procs)
    if unverified_procs:
        issues.append(f"unverified_proclamations:{','.join(unverified_procs)}")

    return cleaned, issues


def format_grounded_legal_reply(chunks: list[LegalChunk]) -> str:
    """Deterministic concise, source-grounded reply built strictly from verified chunks."""
    primary = chunks[0]
    bullets: list[str] = [
        f"- **What the law says ({primary.legislation}, {primary.article})**: {primary.direct_text}",
        f"- **In simple terms**: {primary.plain_explanation}",
    ]
    if len(chunks) > 1:
        secondary = chunks[1]
        bullets.append(
            f"- **Related provision ({secondary.short_name}, {secondary.article})**: {secondary.plain_explanation}"
        )
    elif primary.related_provisions:
        bullets.append(f"- **Related provisions**: {', '.join(primary.related_provisions[:3])}.")

    sources_lines = []
    seen_urls: set[str] = set()
    for c in chunks:
        key = f"{c.legislation}|{c.source_url}"
        if key in seen_urls:
            continue
        seen_urls.add(key)
        date_label = c.document_date or "date not stated"
        sources_lines.append(
            f"- {c.legislation} — {c.article} (date: {date_label}, v{c.version}): {c.source_url}"
        )

    next_step = (
        primary.human_support
        or "For individual legal advice, consult a qualified Ethiopian legal professional, or visit /legal or /find."
    )
    return (
        f"**{primary.title}** ({primary.short_name}, {primary.article}; {primary.document_date or 'date unverified'}, v{primary.version}):\n\n"
        + "\n".join(bullets)
        + "\n\n**Sources**\n"
        + "\n".join(sources_lines)
        + f"\n\n**Next step**: {next_step} *(General legal information, not individual legal advice.)*"
    )


def format_unverified_legal_fallback() -> str:
    """Honest fallback when no verified chunks in the KB cover the user's legal question."""
    repo_lines = "\n".join(f"- {item['title']}: {item['url']}" for item in OFFICIAL_REPOSITORIES)
    return (
        "**What could not be verified**\n"
        "TIRZAH's verified Ethiopian legal knowledge base does not currently contain enough primary statutory "
        "or constitutional text to answer that specific legal question reliably without guessing. "
        "TIRZAH covers the FDRE Constitution (human rights, women's and children's protections, bodily harm), "
        "Criminal Code protections against violence and abuse, the Revised Family Code, Labour Proclamation No. 1156/2019 "
        "(young workers & workplace harassment), Computer Crime Proclamation No. 958/2016, Anti-Trafficking Proclamation No. 1178/2020, "
        "and core ratified treaties.\n\n"
        "**What you can check next**\n"
        "To verify exact proclamation numbers, recent amendments, or regional laws, consult the official repositories below "
        "or speak with a qualified Ethiopian legal professional (such as Ministry of Justice Free Legal Aid or EWLA).\n\n"
        "**Sources**\n"
        f"{repo_lines}"
    )
