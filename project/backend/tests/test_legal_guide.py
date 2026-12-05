import json

import pytest
from sqlalchemy import text

from services import legal_guide


def _open(client, lang="en"):
    response = client.post("/api/sessions", json={"channel": "web", "lang": lang})
    assert response.status_code == 200
    return response.json()["session_id"]


def _document(status="reviewed"):
    document = {
        "id": "women-rights-source",
        "title": "Test-only reviewed source",
        "language": "en",
        "version": 1,
        "status": status,
        "jurisdiction": {"level": "federal", "region": None},
        "source": {
            "title": "Test fixture source",
            "issuer": "Test fixture only",
            "url": "https://example.test/legal-source",
            "document_date": "2024-01-15",
        },
        "provisions": ["TEST-ONLY-Article-12"],
        "topics": ["women_rights"],
        "sections": [
            {
                "kind": "meaning",
                "heading": "What this means",
                "body": "Test-only reviewed text for the women's rights topic.",
            },
            {
                "kind": "options",
                "heading": "Possible options",
                "body": "Test-only reviewed text describing generic assistance options.",
            },
        ],
    }
    if status == "reviewed":
        document["reviewer_role"] = "qualified_ethiopian_legal_reviewer"
        document["reviewed_at"] = "2026-10-10T12:00:00+00:00"
    return document


def _write_document(directory, document):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{document['id']}.json").write_text(
        json.dumps(document),
        encoding="utf-8",
    )


def test_official_resources_are_marked_as_references_not_referrals(client):
    response = client.get("/api/legal-guide/resources")
    assert response.status_code == 200
    resources = response.json()["resources"]
    assert any(item["url"] == "https://justice.gov.et/en/laws/" for item in resources)
    assert all(item["document_date"] is None for item in resources)
    assert all(item["checked_on"] == "2026-12-04" for item in resources)


def test_question_requires_explicit_consent(client):
    question = "A private question that must not be processed without consent"
    response = client.post(
        "/api/legal-guide",
        json={
            "session_id": _open(client),
            "question": question,
            "language": "en",
            "consent": False,
        },
    )
    assert response.status_code == 400
    assert response.json() == {"error": "consent_required"}
    assert question not in response.text


def test_draft_only_corpus_fails_closed_without_calling_a_model(client, tmp_path, monkeypatch):
    documents = tmp_path / "documents"
    _write_document(documents, _document(status="draft"))
    monkeypatch.setattr(legal_guide, "DOCUMENT_DIR", documents)

    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("legal guide must not call a language model")

    monkeypatch.setattr("app.llm.complete", fail_if_called)
    response = client.post(
        "/api/legal-guide",
        json={
            "session_id": _open(client),
            "question": "What does the source say about women's rights?",
            "language": "en",
            "topic": "women_rights",
            "consent": True,
        },
    )
    assert response.status_code == 200
    assert response.json()["kind"] == "not_verified"
    assert response.json()["reason"] == "no_sources"
    assert response.json()["sources"] == []


def test_reviewed_document_requires_a_qualified_legal_reviewer():
    document = _document()
    document["reviewer_role"] = "administrator"
    with pytest.raises(ValueError, match="legal guide reviewer"):
        legal_guide._validate_document(document, document["id"])


def test_reviewed_exact_language_passages_are_returned_with_citations(
    client, tmp_path, monkeypatch
):
    documents = tmp_path / "documents"
    _write_document(documents, _document())
    monkeypatch.setattr(legal_guide, "DOCUMENT_DIR", documents)

    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("legal guide must return reviewed passages verbatim")

    monkeypatch.setattr("app.llm.complete", fail_if_called)
    response = client.post(
        "/api/legal-guide",
        json={
            "session_id": _open(client),
            "question": "What does the source say about women's rights?",
            "language": "en",
            "topic": "women_rights",
            "consent": True,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["kind"] == "answer"
    assert body["meaning"] == "Test-only reviewed text for the women's rights topic."
    assert body["options"] == "Test-only reviewed text describing generic assistance options."
    assert body["sources"][0]["provisions"] == ["TEST-ONLY-Article-12"]
    assert body["sources"][0]["document_date"] == "2024-01-15"
    assert body["sources"][0]["jurisdiction"] == {"level": "federal", "region": None}

    assert legal_guide._CONVERSATIONS[body["conversation_id"]].consented


def test_other_language_sources_are_not_translated(client, tmp_path, monkeypatch):
    documents = tmp_path / "documents"
    _write_document(documents, _document())
    monkeypatch.setattr(legal_guide, "DOCUMENT_DIR", documents)
    monkeypatch.setattr(
        "app.llm.complete",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("unexpected model call")),
    )

    response = client.post(
        "/api/legal-guide",
        json={
            "session_id": _open(client),
            "question": "women rights",
            "language": "ti",
            "topic": "women_rights",
            "consent": True,
        },
    )
    assert response.status_code == 200
    assert response.json()["reason"] == "unsupported_language"
    assert response.json()["sources"] == []


def test_minor_safety_path_does_not_retrieve_or_store_the_question(client, monkeypatch):
    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("minor safety must be handled before retrieval")

    monkeypatch.setattr(legal_guide, "retrieve", fail_if_called)
    response = client.post(
        "/api/legal-guide",
        json={
            "session_id": _open(client),
            "question": "I am 15 and need legal help",
            "language": "en",
            "consent": True,
        },
    )
    assert response.status_code == 200
    assert response.json()["kind"] == "safety"
    assert response.json()["safety_kind"] == "minor"
    assert "I am 15" not in response.text


def test_questions_are_not_written_to_database_and_conversation_can_be_cleared(
    client, tmp_path, monkeypatch
):
    documents = tmp_path / "documents"
    _write_document(documents, _document())
    monkeypatch.setattr(legal_guide, "DOCUMENT_DIR", documents)
    question_marker = "UniqueLegalQuestionMarker"
    response = client.post(
        "/api/legal-guide",
        json={
            "session_id": _open(client),
            "question": f"What does the source say about women's rights? {question_marker}",
            "language": "en",
            "topic": "women_rights",
            "consent": True,
        },
    )
    assert response.status_code == 200
    conversation_id = response.json()["conversation_id"]
    from app.database import get_engine

    engine = get_engine()
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT purpose, scope FROM consent_records "
                "WHERE scope = 'legal_guide'"
            )
        ).fetchall()
        table_names = [
            row[0]
            for row in connection.execute(
                text("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
            ).fetchall()
        ]
        dumped = []
        for table_name in table_names:
            dumped.extend(
                connection.execute(text(f'SELECT * FROM "{table_name}"')).fetchall()
            )
    assert rows == [("reviewed_source_matching", "legal_guide")]
    assert question_marker not in str(dumped)

    deleted = client.delete(f"/api/legal-guide/{conversation_id}")
    assert deleted.status_code == 200
    assert conversation_id not in legal_guide._CONVERSATIONS
