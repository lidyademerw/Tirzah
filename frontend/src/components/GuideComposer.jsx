import { useState } from "react";

const PATHS = ["help_now", "shield", "evidence", "legal", "services", "referral", "circle", "dignity"];
const WITH_MENU = new Set(["menu", "no_info", "limit", "danger", "self_harm", "minor", "fallback"]);

export default function GuideComposer({ t, onMenu, onSend, onOpen, result }) {
  const [draft, setDraft] = useState("");
  const [agreed, setAgreed] = useState(false);

  async function onSubmit(event) {
    event.preventDefault();
    const words = draft.trim();
    if (!words || !onSend) return;
    const next = await onSend(words, { consent: true });
    if (next && next.kind !== "consent") {
      setDraft("");
      setAgreed(true);
    }
  }

  const showPaths = result && WITH_MENU.has(result.kind);

  return (
    <form onSubmit={onSubmit} className="space-y-3">
      <p className="meta-latin text-muted">{t("guide.kicker")}</p>
      <label className="block font-display text-3xl leading-tight" htmlFor="guide-words">
        {t("guide.prompt")}
      </label>
      <p className="measure text-sm text-muted">{t("guide.ai_note")}</p>
      <p className="measure text-sm">{t("guide.consent")}</p>
      <textarea
        id="guide-words"
        className="area"
        rows={5}
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
      />
      <p className="measure text-sm text-muted">{t("guide.held")}</p>
      <div className="flex flex-wrap gap-3">
        <button type="submit" className="btn btn-primary">
          {t(agreed ? "guide.send" : "guide.consent_yes")}
        </button>
        <button type="button" className="text-btn" onClick={onMenu}>
          {t("guide.menu")}
        </button>
      </div>
      {result?.text ? (
        <p className="card max-w-xl p-4" aria-live="polite">
          {result.text}
        </p>
      ) : null}
      {result?.not_fault && result.text_key !== "guide.not_fault" ? <p>{t("guide.not_fault")}</p> : null}
      {result?.draft ? <p className="draft-line">{t("banner.draft")}</p> : null}
      {result?.answer ? <p className="card max-w-xl p-4">{result.answer}</p> : null}
      {result?.content ? <p className="measure whitespace-pre-wrap text-sm">{result.content}</p> : null}
      {result?.support?.length ? (
        <div className="space-y-2">
          <p className="text-sm">{t("guide.support")}</p>
          {result.support.map((item) => (
            <a key={item.number} className="text-btn" href={`tel:${item.number}`}>
              {item.label}
            </a>
          ))}
        </div>
      ) : null}
      {showPaths ? (
        <div>
          <p className="text-sm text-muted">{t("guide.closest")}</p>
          {PATHS.map((flow) => (
            <button
              key={flow}
              type="button"
              className="text-row"
              aria-current={result.highlight === flow ? "true" : undefined}
              onClick={() => onOpen(flow)}
            >
              {t(`flow.${flow}`)}
            </button>
          ))}
        </div>
      ) : null}
    </form>
  );
}
