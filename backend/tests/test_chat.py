"""Tests for POST /api/chat and the Grok AI service."""

import uuid

import httpx
import pytest
from sqlalchemy import text

from app.db import get_engine
from services import grok_chat


@pytest.fixture(autouse=True)
def _reset_chat_state(monkeypatch):
    grok_chat.clear_all_conversations()
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("XAI_MODEL", raising=False)
    monkeypatch.delenv("XAI_BASE_URL", raising=False)
    yield
    grok_chat.clear_all_conversations()


def _db_dump() -> str:
    engine = get_engine()
    chunks = []
    with engine.connect() as conn:
        tables = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        ).fetchall()
        for (name,) in tables:
            rows = conn.execute(text(f"SELECT * FROM {name}")).fetchall()
            chunks.append(str(rows))
    return "\n".join(chunks)


def _mock_xai(monkeypatch, responder):
    captured = []

    class FakeResponse:
        status_code = 200

        def __init__(self, text_reply):
            self._text_reply = text_reply

        def json(self):
            return {
                "id": "resp_test",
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


def test_missing_api_key_returns_503(client):
    res = client.post("/api/chat", json={"message": "How can I find legal support?", "lang": "en"})
    assert res.status_code == 503
    body = res.json()
    assert body["error"] == "assistant_unavailable"
    assert "XAI_API_KEY" not in res.text


def test_empty_and_whitespace_messages_rejected(client, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-key")
    for bad in ("", "   ", "\n\t"):
        res = client.post("/api/chat", json={"message": bad, "lang": "en"})
        assert res.status_code == 400
        assert res.json()["error"] == "empty_message"


def test_very_long_message_rejected(client, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-key")
    long_msg = "a" * (grok_chat.MAX_MESSAGE_CHARS + 1)
    res = client.post("/api/chat", json={"message": long_msg, "lang": "en"})
    assert res.status_code == 400
    assert res.json()["error"] == "message_too_long"
    assert long_msg not in res.text


def test_normal_question_multi_turn_pii_redaction_and_no_db_storage(client, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-secret-value")
    captured_requests = _mock_xai(monkeypatch, lambda _payload: "Here are calm options for legal support.")

    res1 = client.post(
        "/api/chat",
        json={
            "message": "Call me at 0911223344 or user@example.com about https://evil.example/link and @baduser",
            "lang": "en",
            "language_preference": "en",
        },
    )
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["reply"] == "Here are calm options for legal support."
    assert body1["redacted"] is True
    assert body1["language_preference"] == "en"
    cid = body1["conversation_id"]
    assert uuid.UUID(cid)
    assert "xai-secret-value" not in res1.text

    req1 = captured_requests[0]
    assert req1["url"] == "https://api.x.ai/v1/responses"
    assert req1["headers"]["Authorization"] == "Bearer xai-secret-value"
    assert req1["json"]["model"] == "grok-4.7"
    assert req1["json"]["store"] is False
    sent_text = req1["json"]["input"][-1]["content"]
    assert "0911223344" not in sent_text
    assert "user@example.com" not in sent_text
    assert "evil.example" not in sent_text
    assert "@baduser" not in sent_text

    res2 = client.post(
        "/api/chat",
        json={"message": "How can I find legal support?", "conversation_id": cid, "lang": "en"},
    )
    assert res2.status_code == 200
    assert res2.json()["conversation_id"] == cid
    assert res2.json()["action_link"]["to"] == "/legal"
    req2_input = captured_requests[1]["json"]["input"]
    assert len(req2_input) == 3

    dump = _db_dump()
    assert "Here are calm options" not in dump
    assert "0911223344" not in dump
    assert "How can I find legal support?" not in dump

    deleted = client.delete(f"/api/chat/{cid}")
    assert deleted.status_code == 200
    assert cid not in grok_chat._CONVERSATIONS


def test_multilingual_seven_scenarios(client, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-key")

    def fake_reply(payload):
        text_in = payload["input"][-1]["content"]
        instr = payload["instructions"]
        if "Explicit preference selected by user -> Amharic" in instr or "ሕግ" in text_in:
            return "ሰላም፣ ስለ ሕጋዊ አማራጮች በ /legal ማንበብ ይችላሉ።"
        if "Endemin" in text_in or "Erdata" in text_in:
            return "Selam, erdata lemegignet /help weyim /legal mekfet yichilalu."
        if "ሕጋዊ ደገፍ" in text_in:
            return "ሰላም፣ ብዛዕባ ሕጋዊ ደገፍ ኣብ /legal ክትርእዪ ትኽእሊ።"
        if "Akkam jirta" in text_in or "Gargaarsa seeraa" in text_in:
            return "Nagaa, waa'ee deeggarsa seeraa /legal irratti dubbisuu dandeessa."
        if text_in.strip().lower() in {"selam", "hi?"}:
            return "Which language do you prefer: English, አማርኛ, ትግርኛ, or Afaan Oromoo?"
        return "You can view support options on /legal or /find."

    captured = _mock_xai(monkeypatch, fake_reply)

    # 1. English input and response
    r_en = client.post("/api/chat", json={"message": "How can I find legal support?", "language_preference": "en"})
    assert r_en.status_code == 200
    assert "options" in r_en.json()["reply"]
    assert "Explicit preference selected by user -> English" in captured[-1]["json"]["instructions"]

    # 2. Amharic Ge'ez input and response
    r_am = client.post("/api/chat", json={"message": "ሰላም፣ የሕግ ድጋፍ እንዴት ማግኘት እችላለሁ?", "language_preference": "am"})
    assert r_am.status_code == 200
    assert "ሰላም" in r_am.json()["reply"]
    assert r_am.json()["action_link"]["to"] == "/legal"
    assert "አማርኛ" in captured[-1]["json"]["instructions"]

    # 3. Amharic Latin-letter input and response (auto mode preserves Latin script)
    r_am_lat = client.post("/api/chat", json={"message": "Endemin nesh? Erdata efelegalehu.", "language_preference": "auto"})
    assert r_am_lat.status_code == 200
    assert "erdata" in r_am_lat.json()["reply"].lower()
    assert "romanized/transliterated Amharic" in captured[-1]["json"]["instructions"]

    # 4. Tigrinya input and response
    r_ti = client.post("/api/chat", json={"message": "ሰላም፣ ብዛዕባ ሕጋዊ ደገፍ ክሓትት ደልየ።", "language_preference": "ti"})
    assert r_ti.status_code == 200
    assert "ትኽእሊ" in r_ti.json()["reply"]
    assert r_ti.json()["action_link"]["to"] == "/legal"

    # 5. Afaan Oromo input and response
    r_om = client.post("/api/chat", json={"message": "Akkam jirta? Gargaarsa seeraa akkamitti argachuu danda'a?", "language_preference": "om"})
    assert r_om.status_code == 200
    assert "deeggarsa seeraa" in r_om.json()["reply"]
    assert r_om.json()["action_link"]["to"] == "/legal"

    # 6. Switching languages midway through a conversation (English -> Amharic Ge'ez)
    t1 = client.post("/api/chat", json={"message": "Someone is threatening me online.", "language_preference": "auto"})
    assert t1.status_code == 200
    cid = t1.json()["conversation_id"]
    t2 = client.post("/api/chat", json={"message": "አሁን በአማርኛ መነጋገር እፈልጋለሁ፣ የሕግ መረጃ የት አገኛለሁ?", "conversation_id": cid, "language_preference": "auto"})
    assert t2.status_code == 200
    assert t2.json()["conversation_id"] == cid
    assert "ሰላም" in t2.json()["reply"]
    assert len(captured[-1]["json"]["input"]) == 3

    # 7. Ambiguous Latin-script message asks for language preference
    r_ambig = client.post("/api/chat", json={"message": "Selam", "language_preference": "auto"})
    assert r_ambig.status_code == 200
    assert "አማርኛ" in r_ambig.json()["reply"]
    assert "Afaan Oromoo" in r_ambig.json()["reply"]


def test_invalid_language_preference_rejected(client):
    res = client.post("/api/chat", json={"message": "hello", "language_preference": "fr"})
    assert res.status_code == 422


def test_network_timeout_rate_limit_and_provider_failures(client, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "xai-test-key")

    class ErrorAsyncClient:
        mode = "timeout"

        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            if self.mode == "timeout":
                raise httpx.ReadTimeout("timed out")
            if self.mode == "network":
                raise httpx.ConnectError("connection refused")
            if self.mode == "rate_limit":
                return httpx.Response(429, json={"error": "rate_limit"})
            if self.mode == "auth":
                return httpx.Response(401, json={"error": "unauthorized"})
            if self.mode == "server_err":
                return httpx.Response(500, json={"error": "boom"})
            return httpx.Response(200, json={"output": []})

    monkeypatch.setattr(grok_chat.httpx, "AsyncClient", ErrorAsyncClient)

    ErrorAsyncClient.mode = "timeout"
    assert client.post("/api/chat", json={"message": "hello"}).status_code == 504

    ErrorAsyncClient.mode = "network"
    assert client.post("/api/chat", json={"message": "hello"}).status_code == 502

    ErrorAsyncClient.mode = "rate_limit"
    assert client.post("/api/chat", json={"message": "hello"}).status_code == 429

    ErrorAsyncClient.mode = "auth"
    assert client.post("/api/chat", json={"message": "hello"}).status_code == 503

    ErrorAsyncClient.mode = "server_err"
    assert client.post("/api/chat", json={"message": "hello"}).status_code == 502

    ErrorAsyncClient.mode = "empty"
    assert client.post("/api/chat", json={"message": "hello"}).status_code == 502
