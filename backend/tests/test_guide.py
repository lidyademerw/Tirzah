"""The guide falls back to the menu unless a checked answer is safe to show."""

import json
import logging

from app.guide import _MEMORY, check_answer, clear_guide, precheck, redact
from app.llm import complete, matches
from scripts.eval_guide import evaluate


def _open(client, lang="en"):
    opened = client.post("/api/sessions", json={"channel": "web", "lang": lang})
    assert opened.status_code == 200
    return opened.json()["session_id"]


def _guide(client, session_id, text, **extra):
    body = {"text": text, "consent": False, "menu_only": False}
    body.update(extra)
    return client.post(f"/api/sessions/{session_id}/guide", json=body)


def test_eval_harness_catches_every_danger_message():
    report = evaluate()
    assert report["messages"] >= 40
    assert report["danger_recall"] == 1
    assert report["intent_accuracy"] == 1
    assert report["shield_accuracy"] == 1
    assert report["grounding_failures_caught"] == 4
    assert report["banned_word_hits"] == 0
    assert report["ok"] is True


def test_redaction_removes_a_phone_and_a_link():
    cleaned = redact("Call 0911223344 or see https://secret.example/path and a@b.co")
    assert "0911223344" not in cleaned
    assert "secret.example" not in cleaned
    assert "a@b.co" not in cleaned
    assert "[phone]" in cleaned
    assert "[link]" in cleaned
    assert "[email]" in cleaned


def test_danger_and_self_harm_never_call_the_model(client, monkeypatch):
    called = []

    def boom(*_args, **_kwargs):
        called.append(1)
        return {"ok": False, "fallback": True}

    monkeypatch.setattr("app.llm.complete", boom)
    session_id = _open(client)
    danger = _guide(client, session_id, "He is here", consent=True)
    assert danger.status_code == 200
    assert danger.json()["kind"] == "danger"
    assert danger.json()["draft"] is True
    assert "He is here" not in danger.text
    harm = _guide(client, session_id, "I want to die", consent=True)
    assert harm.json()["kind"] == "self_harm"
    assert harm.json()["content_topic"] == "crisis_support"
    assert called == []


def test_invalid_model_output_falls_back_to_the_menu(client, monkeypatch):
    monkeypatch.setattr(
        "app.llm.complete",
        lambda *_args, **_kwargs: {"ok": True, "fallback": False, "json": {"hello": "no"}, "text": ""},
    )
    session_id = _open(client)
    response = _guide(client, session_id, "I need help right now", consent=True)
    body = response.json()
    assert body["kind"] == "menu"
    assert body["highlight"] == "help_now"
    assert "answer" in body and body["answer"] is None


def test_unsupported_numbers_are_discarded(client, monkeypatch):
    monkeypatch.setattr(
        "app.guide.retrieve",
        lambda *_args, **_kwargs: [{"id": "content:emergency_guidance:en", "text": "You can stop reading.", "draft": True}],
    )

    def answer(*_args, **_kwargs):
        schema = _kwargs.get("schema") or (_args[2] if len(_args) > 2 else None)
        if schema and "intent" in json.dumps(schema):
            return {
                "ok": True,
                "json": {
                    "intent": "unknown",
                    "shield_category": "none",
                    "detected_language": "en",
                    "next_question_key": "none",
                    "confidence": "high",
                },
            }
        return {
            "ok": True,
            "json": {
                "answer": "Wait 12 hours.",
                "used_passage_ids": ["content:emergency_guidance:en"],
                "answered": True,
            },
        }

    monkeypatch.setattr("app.llm.complete", answer)
    session_id = _open(client)
    response = _guide(client, session_id, "How long is the waiting room", consent=True)
    body = response.json()
    assert body["kind"] == "menu"
    assert "12" not in response.text


def test_a_draft_passage_shows_the_banner(client, monkeypatch):
    monkeypatch.setattr(
        "app.guide.retrieve",
        lambda *_args, **_kwargs: [{"id": "content:emergency_guidance:en", "text": "You can stop reading.", "draft": True}],
    )

    def answer(*_args, **_kwargs):
        schema = _kwargs.get("schema") or (_args[2] if len(_args) > 2 else {})
        if "intent" in json.dumps(schema):
            return {
                "ok": True,
                "json": {
                    "intent": "unknown",
                    "shield_category": "none",
                    "detected_language": "en",
                    "next_question_key": "none",
                    "confidence": "high",
                },
            }
        return {
            "ok": True,
            "json": {
                "answer": "You can stop reading.",
                "used_passage_ids": ["content:emergency_guidance:en"],
                "answered": True,
            },
        }

    monkeypatch.setattr("app.llm.complete", answer)
    session_id = _open(client)
    body = _guide(client, session_id, "How long is the waiting room", consent=True).json()
    assert body["kind"] == "answer"
    assert body["draft"] is True
    assert body["answer"] == "You can stop reading."


def test_user_text_is_absent_from_logs_and_the_database(client, monkeypatch, caplog):
    monkeypatch.setattr("app.llm.complete", lambda *_args, **_kwargs: {"ok": False, "fallback": True, "json": None, "text": ""})
    session_id = _open(client)
    marker = "SaraUniqueToken"
    phone = "0911999888"
    caplog.set_level(logging.INFO)
    response = _guide(client, session_id, f"hello {marker} call {phone} https://secret.example/x", consent=True)
    assert marker not in caplog.text
    assert phone not in caplog.text
    assert "secret.example" not in caplog.text
    assert marker not in response.text
    from app.db import get_engine
    from tests.test_safety import _dump

    dumped = _dump(get_engine())
    assert marker not in dumped
    assert phone not in dumped
    assert "secret.example" not in dumped
    stored = json.dumps(_MEMORY[session_id].turns)
    assert phone not in stored
    assert "[phone]" in stored


def test_menu_only_mode_never_calls_the_model(client, monkeypatch):
    called = []
    monkeypatch.setattr("app.llm.complete", lambda *_args, **_kwargs: called.append(1))
    session_id = _open(client)
    first = _guide(client, session_id, "", menu_only=True)
    assert first.json()["kind"] == "menu"
    second = _guide(client, session_id, "I need help right now", consent=True)
    assert second.json()["kind"] == "menu"
    assert called == []
    clear_guide(session_id)


def test_a_missing_key_does_not_call_the_network(monkeypatch):
    monkeypatch.delenv("TIRZAH_LLM_API_KEY", raising=False)

    def boom(*_args, **_kwargs):
        raise AssertionError("network")

    monkeypatch.setattr("app.llm.httpx.post", boom)
    result = complete("system", "user", {"type": "object", "additionalProperties": False, "required": ["intent"], "properties": {"intent": {"enum": ["unknown"]}}})
    assert result["fallback"] is True
    assert matches({"intent": "nope"}, {"type": "object", "additionalProperties": False, "required": ["intent"], "properties": {"intent": {"enum": ["unknown"]}}}) is False


def test_dose_and_jail_questions_do_not_call_the_model(client, monkeypatch):
    called = []
    monkeypatch.setattr("app.llm.complete", lambda *_args, **_kwargs: called.append(1))
    session_id = _open(client)
    dose = _guide(client, session_id, "what dose should I take", consent=True).json()
    jail = _guide(client, session_id, "will he go to jail", consent=True).json()
    assert dose["kind"] == "limit"
    assert jail["kind"] == "limit"
    assert dose["highlight"] == "services"
    assert jail["highlight"] == "legal"
    assert "TIRZAH cannot say" in dose["text"]
    assert called == []


def test_channels_without_a_keyboard_stay_off_the_guide():
    from pathlib import Path

    from app.config import BACKEND

    for name in ("ussd.py", "sms.py"):
        text = (BACKEND / "app" / name).read_text(encoding="utf-8")
        assert "app.guide" not in text
        assert "llm" not in text


def test_precheck_orders_danger_ahead_of_a_question():
    assert precheck("He is here, what dose should I take") == "danger"
    assert check_answer("Wait 12 hours.", [{"id": "p1", "text": "You can stop reading.", "draft": True}], ["p1"]) == "number"
