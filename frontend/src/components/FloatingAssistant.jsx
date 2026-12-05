import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { CloseIcon, MessageCircle, Phone, ArrowRightIcon, TelegramIcon } from "./Icons";
import ChatComposer from "./chat/ChatComposer";
import ChatMessageList from "./chat/ChatMessageList";
import { errorKeyForCode, sendChatMessage } from "../services/chatApi";

const CHAT_LANG_OPTIONS = [
  ["auto", "ux.chat.lang_auto"],
  ["en", "lang.en"],
  ["am", "lang.am"],
  ["ti", "lang.ti"],
  ["om", "lang.om"],
];

function makeIntro(translate) {
  return {
    id: "intro",
    role: "assistant",
    text: translate("ux.chat.intro"),
  };
}

export default function FloatingAssistant({ t, lang, strings }) {
  const [open, setOpen] = useState(false);
  const [chatLang, setChatLang] = useState("auto");
  const [messages, setMessages] = useState(() => [makeIntro(t)]);
  const [conversationId, setConversationId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [lastFailedText, setLastFailedText] = useState("");
  const inputRef = useRef(null);
  const triggerRef = useRef(null);
  const abortRef = useRef(null);
  const inFlightRef = useRef(false);
  const mountedRef = useRef(true);
  const wasOpenRef = useRef(false);

  const ct = useCallback(
    (key) => {
      if (chatLang !== "auto" && strings?.[chatLang]?.[key]) {
        return strings[chatLang][key];
      }
      return t(key);
    },
    [chatLang, strings, t],
  );

  useEffect(() => {
    setMessages((previous) => {
      if (previous.length === 1 && previous[0].id === "intro") {
        return [makeIntro(ct)];
      }
      return previous;
    });
  }, [ct]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (open) {
      inputRef.current?.focus();
    } else if (wasOpenRef.current) {
      triggerRef.current?.focus();
    }
    wasOpenRef.current = open;
  }, [open]);

  useEffect(() => {
    if (!open) return undefined;
    function onKeyDown(event) {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      setOpen(false);
    }
    document.addEventListener("keydown", onKeyDown, true);
    return () => document.removeEventListener("keydown", onKeyDown, true);
  }, [open]);

  async function handleSend(text, { appendUser = true } = {}) {
    const trimmed = String(text || "").trim();
    if (!trimmed || inFlightRef.current) return false;

    inFlightRef.current = true;
    setErrorMsg("");
    setLastFailedText("");

    if (appendUser) {
      setMessages((previous) => [
        ...previous,
        {
          id: `u-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          role: "user",
          text: trimmed,
        },
      ]);
    }

    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);

    try {
      const response = await sendChatMessage({
        message: trimmed,
        conversationId,
        lang,
        languagePreference: chatLang,
        signal: controller.signal,
      });
      if (!mountedRef.current) return false;
      if (response.conversationId) setConversationId(response.conversationId);
      setMessages((previous) => [
        ...previous,
        {
          id: `a-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          role: "assistant",
          text: response.reply,
          actionLink: response.actionLink || null,
          redacted: response.redacted,
        },
      ]);
      return true;
    } catch (error) {
      if (error?.name === "AbortError") return false;
      if (mountedRef.current) {
        setErrorMsg(t(errorKeyForCode(error?.code)));
        setLastFailedText(trimmed);
      }
      return false;
    } finally {
      inFlightRef.current = false;
      if (mountedRef.current) {
        if (abortRef.current === controller) abortRef.current = null;
        setLoading(false);
      }
    }
  }

  return (
    <>
      <nav className="assistant-widget-left-dock" aria-label={t("channels.title")}>
        <Link
          to="/ussd"
          className="assistant-widget-channel assistant-widget-ussd"
          aria-label="Open USSD *333#"
          title="USSD *333#"
        >
          <Phone size={17} />
          <span>*333#</span>
        </Link>

        <a
          href="https://t.me/tirzahher_bot"
          target="_blank"
          rel="noopener noreferrer"
          className="assistant-widget-channel assistant-widget-telegram"
          aria-label="Open @tirzahher_bot on Telegram"
          title="Telegram Bot @tirzahher_bot"
        >
          <TelegramIcon size={17} />
          <span className="assistant-widget-telegram-full">@tirzahher_bot</span>
          <span className="assistant-widget-telegram-short">TG</span>
        </a>
      </nav>

      <div className="assistant-widget-root">
        <button
          ref={triggerRef}
          type="button"
          className="assistant-widget-trigger"
          aria-label={t(open ? "settings.close" : "ux.chat.nav")}
          aria-controls="tirzah-assistant-panel"
          aria-expanded={open}
          onClick={() => setOpen((value) => !value)}
        >
          {open ? <CloseIcon size={19} /> : <MessageCircle size={19} />}
          <span>{t(open ? "settings.close" : "ux.chat.nav")}</span>
        </button>

      {open && (
        <section
          id="tirzah-assistant-panel"
          className="assistant-widget-panel"
          role="dialog"
          aria-labelledby="tirzah-assistant-title"
          aria-modal="false"
        >
          <header className="assistant-widget-header">
            <div>
              <div className="assistant-widget-title-row">
                <h2 id="tirzah-assistant-title" className="assistant-widget-title">
                  {t("ux.chat.title")}
                </h2>
                <span className="assistant-widget-ai-badge">AI</span>
              </div>
              <p className="assistant-widget-ai-notice">{t("ux.chat.ai_notice")}</p>
            </div>
            <button
              type="button"
              className="assistant-widget-close"
              aria-label={t("settings.close")}
              onClick={() => setOpen(false)}
            >
              <CloseIcon size={18} />
            </button>
          </header>

          <div className="assistant-widget-controls">
            <label htmlFor="assistant-widget-language" className="font-medium">
              {t("ux.chat.lang_label")}
            </label>
            <select
              id="assistant-widget-language"
              value={chatLang}
              onChange={(event) => setChatLang(event.target.value)}
            >
              {CHAT_LANG_OPTIONS.map(([code, labelKey]) => (
                <option key={code} value={code}>{t(labelKey)}</option>
              ))}
            </select>
            <Link to="/help" className="assistant-widget-help">
              <Phone size={14} />
              <span>{t("flow.help_now")}</span>
            </Link>
          </div>

          <details className="assistant-widget-privacy">
            <summary>{t("speed.privacy_title")}</summary>
            <p>{t("ux.chat.privacy_notice")}</p>
          </details>

          <div className="assistant-widget-log">
            <ChatMessageList messages={messages} loading={loading} t={ct} />
          </div>

          {errorMsg && (
            <div role="alert" className="assistant-widget-error">
              <span>{errorMsg}</span>
              {lastFailedText && (
                <button
                  type="button"
                  className="btn btn-ghost"
                  disabled={loading}
                  onClick={() => handleSend(lastFailedText, { appendUser: false })}
                >
                  {t("ux.chat.retry")}
                </button>
              )}
            </div>
          )}

          <div className="assistant-widget-composer">
            <ChatComposer
              inputId="assistant-widget-message-input"
              inputRef={inputRef}
              onSend={handleSend}
              disabled={loading}
              resetKey={messages.length}
              t={ct}
            />
          </div>

          <Link to="/assistant" className="assistant-widget-expand">
            <span>{t("ux.chat.expand")}</span>
            <ArrowRightIcon size={15} />
          </Link>
        </section>
      )}
      </div>
    </>
  );
}
