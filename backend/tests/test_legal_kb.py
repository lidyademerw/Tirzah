"""Tests for the Ethiopian Legal Knowledge Base, citation grounding, and chat RAG."""

import json

import pytest

from services import grok_chat, legal_kb


@pytest.fixture(autouse=True)
def _reset_chat(monkeypatch):
    grok_chat.clear_all_conversations()
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("XAI_MODEL", raising=False)
    yield
    grok_chat.clear_all_conversations()


def _mock_xai(monkeypatch, responder):
    captured = []

    class FakeResponse:
        status_code = 200

        def __init__(self, text_reply):
            self._text_reply = text_reply

        def json(self):
            return {
                "id": "resp_legal_test",
                "output": [
                    {
                        "type": "message",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": self._text_reply}],
                    }
                ],
            }

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            captured.append({"url": url, "headers": headers, "json": json})
            return FakeResponse(responder(json))

    monkeypatch.setattr(grok_chat.httpx, "AsyncClient", FakeAsyncClient)
    return captured


def test_kb_ingests_and_validates_all_reviewed_sections():
    chunks = legal_kb.load_kb_chunks()
    assert len(chunks) >= 12
    section_ids = {c.section_id for c in chunks}
    assert "fdre-const-art-36" in section_ids
    assert "fdre-const-art-14-16" in section_ids
    assert "fdre-const-art-18" in section_ids
    assert "crim-code-art-564" in section_ids
    assert "crim-code-art-587-648" in section_ids
    assert "labour-art-89-90-child-labour" in section_ids
    assert "concept-constitutional-right-vs-criminal-offence" in section_ids
    for chunk in chunks:
        assert chunk.source_url.startswith("https://")
        assert chunk.version >= 1
        assert chunk.legislation


def test_draft_kb_document_is_excluded_from_retrieval(tmp_path):
    doc = {
        "id": "draft-law",
        "legislation": "Draft Law",
        "short_name": "Draft Law",
        "proclamation_number": "Draft 1/2026",
        "document_date": "2026-01-01",
        "version": 1,
        "status": "draft",
        "jurisdiction": {"level": "federal", "region": None},
        "issuer": "Draft Issuer",
        "source_url": "https://example.test/draft",
        "sections": [
            {
                "section_id": "draft-sec-1",
                "article": "Article 99",
                "title": "Draft section",
                "topics": ["child_protection"],
                "keywords": ["child abuse"],
                "direct_text": "Draft text",
                "plain_explanation": "Draft explanation",
                "why_it_matters": "Draft matters",
            }
        ],
    }
    (tmp_path / "draft-law.json").write_text(json.dumps(doc), encoding="utf-8")
    assert legal_kb.load_kb_chunks(directory=tmp_path) == []


@pytest.mark.parametrize(
    ("question", "expected_section"),
    [
        ("What does Article 36 of the Ethiopian Constitution say about children's rights?", "fdre-const-art-36"),
        ("What does the Ethiopian Constitution say about child abuse?", "fdre-const-art-36"),
        ("What constitutional protections exist against bodily harm?", "fdre-const-art-14-16"),
        ("What does Ethiopian law say about child labour?", "labour-art-89-90-child-labour"),
        ("What legal protections exist against domestic violence?", "crim-code-art-564"),
        ("What does the law say about forced marriage?", "crim-code-art-587-648"),
        ("What is the difference between a constitutional right and a criminal offence?", "concept-constitutional-right-vs-criminal-offence"),
    ],
)
def test_retrieval_covers_key_ethiopian_legal_questions(question, expected_section):
    assert legal_kb.is_legal_query(question) is True
    chunks = legal_kb.retrieve_chunks(question)
    assert chunks, f"Expected chunks for: {question}"
    assert expected_section in [c.section_id for c in chunks]


def test_educational_legal_questions_do_not_trigger_child_danger_safety():
    for q in (
        "What does the Ethiopian Constitution say about child abuse?",
        "What does Ethiopian law say about child labour?",
        "Is marriage under 18 illegal under the Revised Family Code?",
    ):
        assert legal_kb.assess_chat_safety(q) is None

    assert legal_kb.assess_chat_safety("I am 15 and my uncle is hitting me") == "child_danger"
    assert legal_kb.assess_chat_safety("Someone is beating my daughter right now") == "child_danger"
    assert legal_kb.assess_chat_safety("He is here and has a knife") == "danger"


def test_chat_endpoint_grounds_constitutional_child_abuse_question_and_blocks_refusal(client, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-key")
    grounded_reply = (
        "**What the law says**\n"
        "FDRE Constitution (Proclamation No. 1/1995) Article 36(1)(a), (d), (e) and Article 36(2) protect children's "
        "right to life, freedom from exploitative or hazardous work, freedom from corporal punishment in schools and "
        "childcare institutions, and establish the best interests of the child as primary consideration.\n\n"
        "**In simple terms**\nChildren have binding constitutional rights against abuse and exploitation.\n\n"
        "**Why it matters**\nIt sets enforceable baseline protections across Ethiopia.\n\n"
        "**Related legal provisions**\nCriminal Code Article 576 and UN CRC Article 19.\n\n"
        "**Sources**\nhttps://www.refworld.org/legal/legislation/natlegbod/1995/en/18206"
    )
    captured = _mock_xai(monkeypatch, lambda _payload: grounded_reply)

    res = client.post(
        "/api/chat",
        json={"message": "What does the Ethiopian Constitution say about child abuse?", "lang": "en", "language_preference": "en"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["legal_grounded"] is True
    assert body["safety_alert"] is None
    assert any(src["id"] == "fdre-const-art-36" for src in body["sources"])
    assert "NEVER refuse an ordinary or educational question about Ethiopian law" in captured[0]["json"]["instructions"]
    assert "VERIFIED_ETHIOPIAN_LEGAL_SOURCES" in captured[0]["json"]["instructions"]
    assert "Article 36" in body["reply"]


def test_citation_verifier_replaces_hallucinated_articles_and_urls(client, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-key")
    hallucinated = (
        "**What the law says**\n"
        "Under Article 999 of Proclamation No. 8888/2025, this is guaranteed to win.\n"
        "Source: https://fake-blog.example/ethiopia-law"
    )
    _mock_xai(monkeypatch, lambda _payload: hallucinated)

    res = client.post(
        "/api/chat",
        json={"message": "What does Article 36 of the Ethiopian Constitution say about children's rights?", "language_preference": "en"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["legal_grounded"] is True
    assert "Article 999" not in body["reply"]
    assert "fake-blog.example" not in body["reply"]
    assert "https://www.refworld.org/legal/legislation/natlegbod/1995/en/18206" in body["reply"]
    assert "Article 36" in body["reply"]


def test_unverified_legal_query_uses_honest_fallback_without_guessing(client, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-key")
    captured = _mock_xai(
        monkeypatch,
        lambda _payload: "Under Article 412 of the Customs Proclamation No. 859/2014, tariff penalties apply.",
    )

    res = client.post(
        "/api/chat",
        json={"message": "What does Ethiopian customs tax law say about import tariff exemptions?", "language_preference": "en"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["legal_grounded"] is False
    assert body["sources"] == []
    assert "UNVERIFIED LEGAL QUERY FALLBACK MODE" in captured[0]["json"]["instructions"]
    # Because the mock invented Article 412 / 859/2014, verifier replaces with honest fallback:
    assert "What could not be verified" in body["reply"]
    assert "Article 412" not in body["reply"]
    assert "https://justice.gov.et/en/laws/" in body["reply"]


def test_child_in_danger_disclosure_prioritizes_human_support(client, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-key")
    captured = _mock_xai(
        monkeypatch,
        lambda _payload: "Please reach out to a trusted adult or call 991 right away, or open /help.",
    )
    res = client.post(
        "/api/chat",
        json={"message": "I am 15 and someone at home is hurting me", "language_preference": "en"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["safety_alert"] == "child_danger"
    assert body["action_link"]["to"] == "/help"
    assert "SAFETY PRIORITY" in captured[0]["json"]["instructions"]


def test_legal_query_gracefully_falls_back_on_provider_network_error(client, monkeypatch):
    import httpx

    monkeypatch.setenv("XAI_API_KEY", "xai-test-key")

    class FailingAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            raise httpx.ConnectError("transient network error")

    monkeypatch.setattr(grok_chat.httpx, "AsyncClient", FailingAsyncClient)

    res = client.post(
        "/api/chat",
        json={"message": "What does the Ethiopian Constitution say about child abuse?", "language_preference": "en"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["legal_grounded"] is True
    assert "Article 36" in body["reply"]
    assert "https://www.refworld.org/legal/legislation/natlegbod/1995/en/18206" in body["reply"]


def test_gbv_and_child_abuse_topic_isolation_and_ambiguous_clarification(client, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-key")
    captured = _mock_xai(
        monkeypatch,
        lambda payload: (
            "Are you asking about gender-based / partner violence or child abuse?"
            if "AMBIGUOUS TOPIC CONSTRAINT" in payload["instructions"]
            else "Direct answer with verified source: https://www.refworld.org/legal/legislation/natlegbod/2005/en/63782"
        ),
    )

    # 1. GBV query must not pull in child-only chunks
    gbv_res = client.post(
        "/api/chat",
        json={"message": "What does Ethiopian law say about domestic violence?", "language_preference": "en"},
    )
    assert gbv_res.status_code == 200
    gbv_body = gbv_res.json()
    assert gbv_body["topic_scope"] == "gbv"
    gbv_ids = {src["id"] for src in gbv_body["sources"]}
    assert "crim-code-art-564" in gbv_ids
    assert not (gbv_ids & {"fdre-const-art-36", "crim-code-art-576", "labour-art-89-90-child-labour"})
    assert "TOPIC ISOLATION (GBV ONLY)" in captured[-1]["json"]["instructions"]

    # 2. Child abuse query must not pull in adult GBV-only chunks
    child_res = client.post(
        "/api/chat",
        json={"message": "What does the Ethiopian Constitution say about child abuse?", "language_preference": "en"},
    )
    assert child_res.status_code == 200
    child_body = child_res.json()
    assert child_body["topic_scope"] == "child_abuse"
    child_ids = {src["id"] for src in child_body["sources"]}
    assert "fdre-const-art-36" in child_ids
    assert not (child_ids & {"crim-code-art-564", "fdre-const-art-34-35", "labour-art-14-27-harassment"})
    assert "TOPIC ISOLATION (CHILD ABUSE / PROTECTION ONLY)" in captured[-1]["json"]["instructions"]

    # 3. Child GBV explicitly allows combined scope
    assert legal_kb.classify_topic_scope("What protections exist against child GBV and early marriage?") == "both"

    # 4. Ambiguous abuse query asks for clarification instead of merging topics
    ambig_res = client.post(
        "/api/chat",
        json={"message": "What does the law say about abuse at home?", "language_preference": "en"},
    )
    assert ambig_res.status_code == 200
    ambig_body = ambig_res.json()
    assert ambig_body["topic_scope"] == "ambiguous"
    assert ambig_body["sources"] == []
    assert "AMBIGUOUS TOPIC CONSTRAINT" in captured[-1]["json"]["instructions"]
    assert "clarification" in ambig_body["reply"].lower() or "partner" in ambig_body["reply"].lower()
