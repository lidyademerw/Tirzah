import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import { Banner } from "./components/Banner";
import { LockIcon, Phone } from "./components/Icons";
import PageHeader from "./components/PageHeader";
import ChatComposer from "./components/chat/ChatComposer";
import ChatMessageList from "./components/chat/ChatMessageList";
import SuggestedPrompts from "./components/chat/SuggestedPrompts";
import { clearChatConversation, errorKeyForCode, sendChatMessage } from "./services/chatApi";

const CHAT_LANG_OPTIONS = [
  { code: "auto", labelKey: "ux.chat.lang_auto" },
  { code: "en", labelKey: "lang.en" },
  { code: "am", labelKey: "lang.am" },
  { code: "ti", labelKey: "lang.ti" },
  { code: "om", labelKey: "lang.om" },
];

function makeIntroMessage(translate) {
  return {
    id: "intro",
    role: "assistant",
    text: translate("ux.chat.intro"),
  };
}

export default function TalkToTirzah() {
  const { t, lang, strings } = useTirzah();
  const [chatLang, setChatLang] = useState("auto");

  // Use selected chat language for starter prompts/intro when explicitly chosen;
  // otherwise follow the site UI language.
  const ct = useCallback(
    (key) => {
      if (chatLang !== "auto" && strings?.[chatLang]?.[key]) {
        return strings[chatLang][key];
      }
      return t(key);
    },
    [chatLang, strings, t],
  );

  const [messages, setMessages] = useState(() => [makeIntroMessage(ct)]);
  const [conversationId, setConversationId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [lastFailedText, setLastFailedText] = useState("");
  const abortRef = useRef(null);
  const inFlightRef = useRef(false);

  // Keep intro text synchronized when language switches before conversation begins.
  useEffect(() => {
    setMessages((prev) => {
      if (prev.length === 1 && prev[0].id === "intro") {
        return [makeIntroMessage(ct)];
      }
      return prev;
    });
  }, [ct]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  function startNewConversation() {
    abortRef.current?.abort();
    abortRef.current = null;
    inFlightRef.current = false;
    if (conversationId) {
      clearChatConversation(conversationId);
    }
    setConversationId(null);
    setLoading(false);
    setErrorMsg("");
    setLastFailedText("");
    setMessages([makeIntroMessage(ct)]);
  }

  async function handleSend(text, { appendUser = true } = {}) {
    const trimmed = String(text || "").trim();
    if (!trimmed || inFlightRef.current) return false;

    inFlightRef.current = true;
    setErrorMsg("");
    setLastFailedText("");

    if (appendUser) {
      const userMessage = {
        id: `u-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        role: "user",
        text: trimmed,
      };
      setMessages((prev) => [...prev, userMessage]);
    }

    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);

    try {
      const res = await sendChatMessage({
        message: trimmed,
        conversationId,
        lang,
        languagePreference: chatLang,
        signal: controller.signal,
      });
      if (res.conversationId) {
        setConversationId(res.conversationId);
      }
      const assistantMessage = {
        id: `a-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        role: "assistant",
        text: res.reply,
        actionLink: res.actionLink || null,
        redacted: res.redacted,
        legalGrounded: res.legalGrounded,
        sources: res.sources || [],
        safetyAlert: res.safetyAlert || null,
      };
      setMessages((prev) => [...prev, assistantMessage]);
      return true;
    } catch (err) {
      if (err?.name === "AbortError") return false;
      setErrorMsg(t(errorKeyForCode(err?.code)));
      setLastFailedText(trimmed);
      return false;
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
      inFlightRef.current = false;
      setLoading(false);
    }
  }

  const hasUserMessages = messages.some((m) => m.role === "user");

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader
        t={t}
        title={t("ux.chat.title")}
        subtitle={t("ux.chat.subtitle")}
      />

      {/* Top action bar: Get Help Now + New conversation + Compact Language Selector */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <Link to="/help" className="btn btn-primary">
            <Phone size={16} />
            <span>{t("flow.help_now")}</span>
          </Link>
          <Link to="/find" className="btn btn-ghost">
            {t("ux.page.find_title")}
          </Link>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={startNewConversation}
          >
            {t("ux.chat.new_chat")}
          </button>
        </div>

        <label className="flex items-center gap-2 text-sm text-muted" htmlFor="chat-lang-select">
          <span className="font-medium text-ink">{t("ux.chat.lang_label")}</span>
          <select
            id="chat-lang-select"
            value={chatLang}
            onChange={(e) => setChatLang(e.target.value)}
            className="select w-auto min-w-[9.5rem] py-1.5 text-sm"
          >
            {CHAT_LANG_OPTIONS.map((opt) => (
              <option key={opt.code} value={opt.code}>
                {t(opt.labelKey)}
              </option>
            ))}
          </select>
        </label>
      </div>

      {/* Visible Privacy & Translation Notice */}
      <Banner kind="info">
        <div className="flex items-start gap-2.5 text-sm text-muted">
          <LockIcon size={18} className="mt-0.5 flex-none text-ink" />
          <div className="space-y-1">
            <p>{t("ux.chat.ai_notice")}</p>
            <p>{t("ux.chat.privacy_notice")}</p>
            <p className="text-xs">{t("ux.chat.translation_note")}</p>
          </div>
        </div>
      </Banner>

      {/* Conversation Surface */}
      <section
        aria-label={t("ux.chat.title")}
        className="card flex min-h-[26rem] flex-col overflow-hidden"
      >
        <div className="max-h-[55vh] flex-1 overflow-y-auto">
          <ChatMessageList messages={messages} loading={loading} t={ct} />
        </div>

        {!hasUserMessages && (
          <SuggestedPrompts
            onPick={(prompt) => handleSend(prompt)}
            disabled={loading}
            t={ct}
          />
        )}

        {errorMsg && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 border-t border-line/20 bg-accent-soft px-4 py-3 text-sm text-ink"
          >
            <span>{errorMsg}</span>
            {lastFailedText && (
              <button
                type="button"
                className="btn btn-ghost text-xs"
                disabled={loading}
                onClick={() => handleSend(lastFailedText, { appendUser: false })}
              >
                {t("ux.chat.retry")}
              </button>
            )}
          </div>
        )}

        <ChatComposer onSend={handleSend} disabled={loading} resetKey={messages.length} t={ct} />
      </section>
    </div>
  );
}
