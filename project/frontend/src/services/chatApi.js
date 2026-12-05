/**
 * Dedicated chat API client for Talk to TIRZAH.
 * Communicates strictly with the backend (`/api/chat`); no API keys live here.
 */

export const MAX_CHAT_CHARS = 800;

export class ChatApiError extends Error {
  constructor(code, status = 0) {
    super(code);
    this.code = code;
    this.status = status;
  }
}

export function errorKeyForCode(code) {
  switch (code) {
    case "empty_message":
      return "ux.chat.empty_error";
    case "message_too_long":
      return "ux.chat.too_long_error";
    case "assistant_rate_limited":
      return "ux.chat.rate_limit_error";
    case "assistant_unavailable":
      return "ux.chat.unavailable_error";
    case "assistant_timeout":
      return "ux.chat.timeout_error";
    default:
      return "ux.chat.network_error";
  }
}

export async function sendChatMessage({
  message,
  conversationId = null,
  lang = "en",
  languagePreference = "auto",
  signal,
} = {}) {
  const trimmed = String(message || "").trim();
  if (!trimmed) {
    throw new ChatApiError("empty_message", 400);
  }
  if (trimmed.length > MAX_CHAT_CHARS) {
    throw new ChatApiError("message_too_long", 400);
  }

  const body = {
    message: trimmed,
    lang: lang || "auto",
    language_preference: languagePreference || "auto",
  };
  if (conversationId) {
    body.conversation_id = conversationId;
  }

  let response;
  try {
    response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if (err?.name === "AbortError") throw err;
    throw new ChatApiError("assistant_network_error", 0);
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    const code = data?.error || (response.status === 429 ? "assistant_rate_limited" : "assistant_provider_error");
    throw new ChatApiError(code, response.status);
  }

  return {
    reply: String(data?.reply || ""),
    conversationId: data?.conversation_id || conversationId || null,
    languagePreference: data?.language_preference || languagePreference || "auto",
    actionLink: data?.action_link || null,
    redacted: Boolean(data?.redacted),
    legalGrounded: Boolean(data?.legal_grounded),
    sources: Array.isArray(data?.sources) ? data.sources : [],
    safetyAlert: data?.safety_alert || null,
  };
}

export async function clearChatConversation(conversationId) {
  if (!conversationId) return;
  try {
    await fetch(`/api/chat/${encodeURIComponent(conversationId)}`, {
      method: "DELETE",
      keepalive: true,
    });
  } catch {
    // Best-effort cleanup; local state still resets cleanly.
  }
}
