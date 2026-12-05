import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { ArrowRightIcon } from "../Icons";

const INLINE_TOKEN_RE = /(\*\*[^*]+\*\*|https:\/\/[^\s)<>"']+)/g;

function renderInlineText(text) {
  const parts = String(text || "").split(INLINE_TOKEN_RE);
  return parts.map((part, idx) => {
    if (!part) return null;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-ink">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("https://")) {
      const cleanUrl = part.replace(/[.,;:!?]+$/, "");
      const trailing = part.slice(cleanUrl.length);
      return (
        <span key={idx}>
          <a
            href={cleanUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="break-all font-medium text-link underline underline-offset-2"
          >
            {cleanUrl}
          </a>
          {trailing}
        </span>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

function FormattedMessageText({ text }) {
  return (
    <div className="whitespace-pre-wrap break-words space-y-2">
      {String(text || "")
        .split(/\n{2,}/)
        .map((block, idx) => (
          <p key={idx} className="leading-[1.7]">
            {renderInlineText(block)}
          </p>
        ))}
    </div>
  );
}

export default function ChatMessageList({ messages, loading, t, renderMessage }) {
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages.length, loading]);

  return (
    <div
      role="log"
      aria-live="polite"
      aria-label={t("ux.chat.log_label")}
      className="flex flex-col gap-4 p-4 sm:p-6"
    >
      {messages.map((msg) => {
        const isUser = msg.role === "user";
        const linkLabelKey = msg.actionLink?.label_key || msg.actionLink?.labelKey;
        const sources = Array.isArray(msg.sources) ? msg.sources : [];
        return (
          <div
            key={msg.id}
            className={`flex min-w-0 flex-col ${isUser ? "items-end" : "items-start"}`}
          >
            <span className="mb-1 px-1 text-xs font-medium text-muted">
              {isUser ? t("ux.chat.role_user") : t("ux.chat.role_assistant")}
            </span>
            <div
              className={`max-w-[92%] break-words rounded-2xl px-4 py-3 font-sans text-sm leading-[1.7] sm:max-w-[82%] ${
                isUser
                  ? "rounded-br-sm bg-ink text-bg"
                  : "rounded-bl-sm border border-line/20 bg-surface text-ink"
              }`}
            >
              {renderMessage ? (
                renderMessage(msg)
              ) : (
                <>
                  {isUser ? (
                    <p className="whitespace-pre-wrap break-words">{msg.text}</p>
                  ) : (
                    <FormattedMessageText text={msg.text} />
                  )}
                  {msg.redacted && (
                    <p className="mt-2 text-[11px] text-muted">{t("ux.chat.redacted_note")}</p>
                  )}
                  {sources.length > 0 && (
                    <div className="mt-3 space-y-2 border-t border-line/20 pt-3">
                      <p className="text-xs font-semibold uppercase tracking-wider text-muted">
                        {t("ux.chat.sources_heading")}
                      </p>
                      <ul className="space-y-2">
                        {sources.map((src) => (
                          <li
                            key={src.id}
                            className="rounded-xl border border-line/20 bg-raised/70 p-2.5 text-xs"
                          >
                            <a
                              href={src.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="font-semibold text-link underline underline-offset-2"
                            >
                              {src.legislation}
                            </a>
                            <p className="mt-0.5 text-muted">
                              {src.article}
                              {src.document_date ? ` · ${t("ux.chat.source_date")}: ${src.document_date}` : ""}
                              {src.version ? ` · ${t("ux.chat.source_version")} ${src.version}` : ""}
                            </p>
                            {src.status_note && (
                              <p className="mt-0.5 text-[11px] text-muted">{src.status_note}</p>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {msg.actionLink && linkLabelKey && (
                    <div className="mt-3 border-t border-line/20 pt-2.5">
                      <Link
                        to={msg.actionLink.to}
                        className="inline-flex items-center gap-1.5 text-xs font-semibold text-link no-underline hover:underline"
                      >
                        <span>{t(linkLabelKey)}</span>
                        <ArrowRightIcon size={14} />
                      </Link>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        );
      })}

      {loading && (
        <div className="flex flex-col items-start" role="status" aria-label={t("ux.chat.loading")}>
          <span className="mb-1 px-1 text-xs font-medium text-muted">
            {t("ux.chat.role_assistant")}
          </span>
          <div className="inline-flex items-center gap-2 rounded-2xl rounded-bl-sm border border-line/20 bg-surface px-4 py-3 text-sm text-muted">
            <span className="inline-flex gap-1" aria-hidden="true">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink/60" />
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink/60 [animation-delay:150ms]" />
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink/60 [animation-delay:300ms]" />
            </span>
            <span>{t("ux.chat.loading")}</span>
          </div>
        </div>
      )}

      <div ref={bottomRef} />
    </div>
  );
}
