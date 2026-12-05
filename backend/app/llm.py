"""One call into an external model. No tools, no browsing, no stored chat.

The provider, key, and model name come from the environment. A missing key,
a failed call, or JSON that does not match the schema comes back as a
fallback. The caller then shows the ordinary menu.
"""

import json
import os

import httpx

from app.privacy import audit

TIMEOUT = 8.0
# One retry covers a short network blip. A second failure is a fallback.
ATTEMPTS = 2


def complete(system: str, user: str, schema: dict | None = None) -> dict:
    """Return {"ok": True, "json": ...} or {"ok": True, "text": ...} or a fallback."""
    provider, key, model, base = _config()
    if provider in {"", "none", "off"} or not key or not model:
        return _fallback()
    prompt = system
    if schema is not None:
        prompt += (
            "\n\nReturn only a JSON object that matches this schema. "
            "No markdown and no extra keys.\n"
            + json.dumps(schema, ensure_ascii=False)
        )
    try:
        raw = _call(provider, key, model, base, prompt, user)
    except Exception:
        # The exception text can contain the prompt. Log a code only.
        audit("llm_fallback", status="error")
        return _fallback()
    if raw is None:
        audit("llm_fallback", status="error")
        return _fallback()
    if schema is None:
        return {"ok": True, "fallback": False, "text": raw, "json": None}
    parsed = _parse_json(raw)
    if parsed is None or not matches(parsed, schema):
        audit("llm_fallback", status="invalid")
        return _fallback()
    return {"ok": True, "fallback": False, "text": raw, "json": parsed}


def matches(data, schema: dict) -> bool:
    """A small checker for the object schemas this guide uses."""
    if schema.get("type") != "object" or not isinstance(data, dict):
        return False
    props = schema.get("properties") or {}
    required = schema.get("required") or list(props)
    if any(key not in data for key in required):
        return False
    if schema.get("additionalProperties") is False and any(key not in props for key in data):
        return False
    for key, spec in props.items():
        if key not in data:
            continue
        value = data[key]
        if "enum" in spec and value not in spec["enum"]:
            return False
        kind = spec.get("type")
        if kind == "string" and not isinstance(value, str):
            return False
        if kind == "boolean" and not isinstance(value, bool):
            return False
        if kind == "array":
            if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                return False
    return True


def _config() -> tuple[str, str, str, str]:
    provider = os.environ.get("TIRZAH_LLM_PROVIDER", "openai").strip().lower()
    key = os.environ.get("TIRZAH_LLM_API_KEY", "").strip()
    model = os.environ.get("TIRZAH_LLM_MODEL", "").strip()
    base = os.environ.get("TIRZAH_LLM_BASE_URL", "").strip()
    return provider, key, model, base


def _fallback() -> dict:
    return {"ok": False, "fallback": True, "text": "", "json": None}


def _parse_json(raw: str):
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text.split("\n", 1)[-1]
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None


def _call(provider: str, key: str, model: str, base: str, system: str, user: str) -> str | None:
    if provider == "anthropic":
        url = base or "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": model,
            "max_tokens": 500,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        body = _post(url, headers, payload)
        if not body:
            return None
        parts = body.get("content") or []
        if not parts or not isinstance(parts[0], dict):
            return None
        return str(parts[0].get("text") or "")
    url = (base or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
    headers = {"authorization": f"Bearer {key}", "content-type": "application/json"}
    payload = {
        "model": model,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    body = _post(url, headers, payload)
    if not body:
        return None
    choices = body.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return None
    message = choices[0].get("message") or {}
    return str(message.get("content") or "")


def _post(url: str, headers: dict, payload: dict):
    last = None
    for _attempt in range(ATTEMPTS):
        try:
            response = httpx.post(url, headers=headers, json=payload, timeout=TIMEOUT)
        except httpx.HTTPError:
            last = None
            continue
        if response.status_code >= 500:
            last = None
            continue
        if response.status_code != 200:
            return None
        try:
            last = response.json()
        except json.JSONDecodeError:
            return None
        return last
    return last
