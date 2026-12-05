import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTirzah } from "../App";
import { Banner } from "./Banner";
import {
  askLegalGuide,
  clearLegalGuideConversation,
  legalGuideResources,
} from "../api";
import ChatMessageList from "./chat/ChatMessageList";
import SuggestedPrompts from "./chat/SuggestedPrompts";
import { ArrowRightIcon, LockIcon, Phone } from "./Icons";

const TOPICS = [
  "women_rights",
  "domestic_violence",
  "harassment",
  "family_law",
  "forced_marriage",
  "child_protection",
  "workplace_rights",
  "online_abuse",
];

const LANGUAGES = ["en", "am", "ti", "om"];
const TOPIC_PROMPTS = TOPICS.map((topic) => `legal.guide.topic_${topic}`);

function sourceDate(value, t) {
  return value || t("legal.guide.date_not_stated");
}

function LawyerQuestions({ t }) {
  return (
    <details className="legal-guide-lawyer-questions">
      <summary>{t("legal.guide.prepare_lawyer")}</summary>
      <p className="mt-2 text-sm text-muted">{t("legal.guide.prepare_lawyer_note")}</p>
      <ul className="mt-2 list-disc space-y-2 ps-5 text-sm text-muted">
        {[1, 2, 3, 4].map((number) => (
          <li key={number}>{t(`legal.guide.lawyer_question_${number}`)}</li>
        ))}
      </ul>
    </details>
  );
}

function GuideAnswer({ message, t }) {
  const { response } = message;

  if (response.kind === "safety") {
    const key =
      response.safety_kind === "minor"
        ? "legal.guide.safety_minor"
        : response.safety_kind === "self_harm"
          ? "legal.guide.safety_self_harm"
        : response.safety_kind === "limit_law"
          ? "legal.guide.safety_personal"
          : "legal.guide.safety_danger";
    return (
      <div className="space-y-3">
        <p>{t(key)}</p>
        <Link className="btn btn-primary" to={response.action_link || "/help"}>
          {t("legal.guide.human_support")}
          <ArrowRightIcon size={16} />
        </Link>
      </div>
    );
  }

  if (response.kind !== "answer") {
    const messageKey =
      response.reason === "unsupported_language"
        ? "legal.guide.language_unavailable"
        : "legal.guide.not_verified";
    return (
      <div className="space-y-3">
        <p>{t(messageKey)}</p>
        <Link className="text-sm font-semibold underline" to="/find?need=legal">
          {t("legal.guide.find_legal_help")}
        </Link>
        <LawyerQuestions t={t} />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <section>
        <h4 className="mb-1 font-semibold text-ink">{t("legal.guide.meaning")}</h4>
        <p className="whitespace-pre-line text-sm leading-relaxed text-muted">{response.meaning}</p>
      </section>
      <section>
        <h4 className="mb-1 font-semibold text-ink">{t("legal.guide.options")}</h4>
        <p className="whitespace-pre-line text-sm leading-relaxed text-muted">{response.options}</p>
      </section>
      <section>
        <h4 className="mb-1 font-semibold text-ink">{t("legal.guide.where_help")}</h4>
        <p className="mb-3 text-sm leading-relaxed text-muted">{t("legal.guide.human_support_note")}</p>
        <div className="flex flex-wrap gap-3">
          <Link className="btn btn-ghost" to="/connect">{t("connect.title")}</Link>
          <Link className="btn btn-ghost" to="/find?need=legal">{t("legal.guide.find_legal_help")}</Link>
        </div>
      </section>
      <section>
        <h4 className="mb-2 font-semibold text-ink">{t("legal.guide.sources")}</h4>
        <ul className="space-y-3">
          {response.sources.map((source) => (
            <li key={`${source.id}-${source.version}`} className="rounded-xl border border-line/20 bg-bg/50 p-3">
              <a
                className="font-semibold underline"
                href={source.url}
                target="_blank"
                rel="noreferrer"
              >
                {source.title}
              </a>
              <p className="mt-1 text-xs text-muted">
                {source.issuer} ·{" "}
                {source.jurisdiction.level === "federal"
                  ? t("legal.guide.jurisdiction_federal")
                  : `${t("legal.guide.jurisdiction_regional")}: ${source.jurisdiction.region}`}
              </p>
              <p className="text-xs text-muted">
                {t("legal.guide.document_date")}: {sourceDate(source.document_date, t)}
              </p>
              {source.provisions.length > 0 && (
                <p className="text-xs text-muted">
                  {t("legal.guide.provisions")}: {source.provisions.join(", ")}
                </p>
              )}
              <p className="text-xs text-muted">
                {t("legal.guide.version")}: {source.version}
              </p>
            </li>
          ))}
        </ul>
      </section>
      <LawyerQuestions t={t} />
    </div>
  );
}

export default function LegalGuide() {
  const { t, lang, view } = useTirzah();
  const [language, setLanguage] = useState(lang);
  const [topic, setTopic] = useState("");
  const [draft, setDraft] = useState("");
  const [consent, setConsent] = useState(false);
  const [conversationId, setConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [resources, setResources] = useState(null);
  const [resourceError, setResourceError] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [retryable, setRetryable] = useState(false);

  useEffect(() => {
    let active = true;
    legalGuideResources()
      .then(({ resources: items }) => {
        if (active) setResources(items);
      })
      .catch(() => {
        if (active) setResourceError(true);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    setLanguage(lang);
  }, [lang]);

  async function sendQuestion(question) {
    setError("");
    setRetryable(false);
    setLoading(true);
    setDraft("");
    const userMessage = {
      id: `u-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      role: "user",
      text: question,
    };
    setMessages((current) => [...current, userMessage]);
    try {
      const response = await askLegalGuide({
        session_id: view.session_id,
        question,
        language,
        topic: topic || null,
        conversation_id: conversationId,
        consent: true,
      });
      if (response.conversation_id) setConversationId(response.conversation_id);
      if (response.resources) setResources(response.resources);
      setMessages((current) => [
        ...current,
        {
          id: `a-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          role: "assistant",
          response,
        },
      ]);
      setTopic("");
    } catch (requestError) {
      setMessages((current) => current.filter((item) => item !== userMessage));
      setDraft(question);
      setRetryable(true);
      setError(
        requestError.status === 400
          ? t("legal.guide.consent_required")
          : t("legal.guide.network_error"),
      );
    } finally {
      setLoading(false);
    }
  }

  async function submit(event) {
    event.preventDefault();
    const question = draft.trim();
    setRetryable(false);
    if (!question) {
      setError(t("ux.chat.empty_error"));
      return;
    }
    if (question.length > 600) {
      setError(t("legal.guide.too_long"));
      return;
    }
    if (!consent) {
      setError(t("legal.guide.consent_required"));
      return;
    }
    if (!view?.session_id) {
      setError(t("legal.guide.service_unavailable"));
      return;
    }
    await sendQuestion(question);
  }

  function chooseTopicPrompt(prompt, key) {
    setTopic(key.replace("legal.guide.topic_", ""));
    setDraft(prompt);
    setError("");
    setRetryable(false);
  }

  async function startNewConversation() {
    if (loading) return;
    if (conversationId) {
      try {
        await clearLegalGuideConversation(conversationId);
      } catch {
        setError(t("legal.guide.network_error"));
        return;
      }
    }
    setMessages([]);
    setConversationId(null);
    setConsent(false);
    setTopic("");
    setDraft("");
    setError("");
    setRetryable(false);
  }

  const chatMessages = [
    { id: "legal-guide-intro", role: "assistant", text: t("legal.guide.intro") },
    ...messages,
  ];
  const hasUserMessages = messages.some((message) => message.role === "user");

  return (
    <section className="space-y-6" aria-labelledby="legal-guide-title">
      <header className="space-y-2">
        <p className="meta">{t("legal.guide.eyebrow")}</p>
        <h2 id="legal-guide-title" className="section-title">
          {t("legal.guide.title")}
        </h2>
      </header>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <Link to="/help" className="btn btn-primary">
            <Phone size={16} />
            <span>{t("flow.help_now")}</span>
          </Link>
          <Link to="/find?need=legal" className="btn btn-ghost">
            {t("legal.guide.find_legal_help")}
          </Link>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={startNewConversation}
            disabled={loading}
          >
            {t("ux.chat.new_chat")}
          </button>
        </div>

        <label className="flex items-center gap-2 text-sm text-muted">
          <span className="font-medium text-ink">{t("legal.guide.language_label")}</span>
          <select
            value={language}
            onChange={(event) => setLanguage(event.target.value)}
            aria-label={t("legal.guide.language_label")}
            className="select w-auto min-w-[9.5rem] py-1.5 text-sm"
          >
            {LANGUAGES.map((code) => (
              <option key={code} value={code}>{t(`legal.guide.lang_${code}`)}</option>
            ))}
          </select>
        </label>
      </div>

      <Banner kind="info">
        <div className="flex items-start gap-2.5 text-sm text-muted">
          <LockIcon size={18} className="mt-0.5 flex-none text-ink" />
          <div className="space-y-1">
            <p>{t("legal.guide.ai_notice")}</p>
            <p>{t("legal.guide.privacy_note")}</p>
            <p className="text-xs">{t("legal.guide.language_limitation")}</p>
            <p className="text-xs">{t("legal.guide.question_language_note")}</p>
          </div>
        </div>
      </Banner>

      <section
        aria-label={t("legal.guide.title")}
        className="card flex min-h-[26rem] flex-col overflow-hidden"
      >
        <div className="max-h-[55vh] flex-1 overflow-y-auto">
          <ChatMessageList
            messages={chatMessages}
            loading={loading}
            t={t}
            renderMessage={(message) => (
              message.response
                ? <GuideAnswer message={message} t={t} />
                : <p className="whitespace-pre-wrap break-words">{message.text}</p>
            )}
          />
        </div>

        {!hasUserMessages && (
          <SuggestedPrompts
            promptKeys={TOPIC_PROMPTS}
            onPick={chooseTopicPrompt}
            disabled={loading}
            t={t}
          />
        )}

        {error && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 border-t border-line/20 bg-accent-soft px-4 py-3 text-sm text-ink"
          >
            <span>{error}</span>
            {retryable && consent && view?.session_id && draft.trim() && (
              <button
                type="button"
                className="btn btn-ghost text-xs"
                disabled={loading}
                onClick={() => sendQuestion(draft.trim())}
              >
                {t("ux.chat.retry")}
              </button>
            )}
          </div>
        )}

        <form onSubmit={submit} className="space-y-2 border-t border-line/20 bg-raised p-4">
          <div className="flex flex-col gap-2 sm:flex-row">
            <label htmlFor="legal-guide-question" className="sr-only">
              {t("ux.chat.input_label")}
            </label>
            <input
              id="legal-guide-question"
              type="text"
              autoComplete="off"
              maxLength={600}
              disabled={loading}
              value={draft}
              onChange={(event) => {
                setDraft(event.target.value);
                setError("");
                setRetryable(false);
              }}
              placeholder={t("ux.chat.placeholder")}
              aria-describedby="legal-guide-question-count"
              className="field flex-1"
            />
            <button type="submit" className="btn btn-primary shrink-0" disabled={loading}>
              <span>{loading ? t("ux.chat.loading") : t("ux.chat.send")}</span>
              <ArrowRightIcon size={16} />
            </button>
          </div>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <label className="flex items-start gap-2 text-sm text-muted">
              <input
                type="checkbox"
                checked={consent}
                onChange={(event) => {
                  setConsent(event.target.checked);
                  setRetryable(false);
                }}
                disabled={loading}
                className="mt-1 accent-current"
              />
              <span>{t("legal.guide.consent")}</span>
            </label>
            <span id="legal-guide-question-count" className="shrink-0 text-xs text-muted">
              {draft.length}/600
            </span>
          </div>
          {!consent && (
            <p className="text-xs text-muted">{t("legal.guide.consent_before_send")}</p>
          )}
        </form>
      </section>

      <section className="card p-4 sm:p-6" aria-labelledby="legal-guide-resources-title">
        <h3 id="legal-guide-resources-title" className="font-semibold text-ink">
          {t("legal.guide.official_resources")}
        </h3>
        <p className="mt-1 text-sm text-muted">{t("legal.guide.resource_note")}</p>
        {resourceError && !resources ? (
          <p className="mt-3 text-sm text-muted" role="status">{t("legal.guide.resources_unavailable")}</p>
        ) : !resources ? (
          <div className="mt-3 space-y-2" role="status" aria-label={t("ux.chat.loading")}>
            <div className="h-4 w-2/3 animate-pulse rounded bg-surface" />
            <div className="h-4 w-1/2 animate-pulse rounded bg-surface" />
          </div>
        ) : resources.length === 0 ? (
          <p className="mt-3 text-sm text-muted">{t("legal.guide.no_resources")}</p>
        ) : (
          <ul className="mt-3 space-y-3">
            {resources.map((resource) => (
              <li key={resource.id} className="legal-guide-resource">
                <a href={resource.url} target="_blank" rel="noreferrer" className="font-semibold underline">
                  {resource.title}
                </a>
                <p className="text-xs text-muted">{resource.issuer}</p>
                <p className="text-xs text-muted">
                  {t("legal.guide.checked_on")}: {resource.checked_on}
                </p>
                <p className="text-xs text-muted">
                  {t("legal.guide.document_date")}: {sourceDate(resource.document_date, t)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </section>
  );
}
