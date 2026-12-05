import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { checkLink, content, wipe } from "./api";
import Directory from "./Directory";
import { useTirzah } from "./App";
import { Banner } from "./components/Banner";
import { Button } from "./components/Button";
import PageHeader from "./components/PageHeader";
import { ReferralTicket } from "./components/ReferralTicket";
import { forgetTheme } from "./theme/ThemeProvider";

function cleanText(text) {
  return String(text || "").replace(/TODO_[A-Z_]+/g, "").trim();
}

export default function Flow() {
  const { t, view, lang, send, error, fresh } = useTirzah();
  const navigate = useNavigate();
  const [blocks, setBlocks] = useState([]);
  const [picked, setPicked] = useState([]);
  const [link, setLink] = useState("");
  const [linkResult, setLinkResult] = useState(null);

  useEffect(() => {
    if (!view) return;
    const ids = [view.content_id, ...(view.extra_content_ids || [])].filter(Boolean);
    let gone = false;
    Promise.all(ids.map((id) => content(id, view.lang)))
      .then((items) => {
        if (!gone) setBlocks(items);
      })
      .catch(() => {
        if (!gone) setBlocks([]);
      });
    setPicked(view.choices?.[view.choice_key] || []);
    setLink("");
    setLinkResult(null);
    return () => {
      gone = true;
    };
  }, [view]);

  if (!view) return <p>{t("error.generic")}</p>;

  function toggle(code) {
    setPicked((current) => (current.includes(code) ? current.filter((item) => item !== code) : [...current, code]));
  }

  async function onAction(action) {
    const next = await send(action);
    if (next?.flow === "home") navigate("/home");
  }

  async function submitLink(event) {
    event.preventDefault();
    const url = link.trim();
    if (!url) return;
    try {
      const result = await checkLink(url);
      const summary = await content(result.summary_content_id, lang);
      const note = await content(result.uncertainty_content_id, lang);
      setLinkResult({ ...result, summary: cleanText(summary.text), note: cleanText(note.text), draft: summary.draft || note.draft });
    } catch {
      setLinkResult(null);
    }
    setLink("");
  }

  const selected = view.choices || {};

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader
        t={t}
        title={t(view.title_key)}
        onBack={view.can_back ? () => onAction({ type: "back" }) : undefined}
      />

      {(view.draft || blocks.some((item) => item.draft) || linkResult?.draft) && (
        <p className="draft-line">{t("banner.draft")}</p>
      )}

      {blocks.map((item) => (
        <p key={item.id || item.topic} className="measure whitespace-pre-wrap text-base leading-relaxed text-muted">
          {cleanText(item.text || item.content)}
        </p>
      ))}
      {error && <Banner kind="info">{t(error)}</Banner>}

      {view.view === "multi" && (
        <fieldset className="space-y-3">
          <legend className="sr-only">{t(view.title_key)}</legend>
          {view.options.map((option) => (
            <label key={option.code} className="check-row text-sm">
              <input
                type="checkbox"
                checked={picked.includes(option.code)}
                onChange={() => toggle(option.code)}
              />
              <span>{t(option.label_key)}</span>
            </label>
          ))}
          <Button
            disabled={picked.length < view.minimum}
            onClick={() => onAction({ type: "choose", key: view.choice_key, values: picked })}
          >
            {t("action.continue")}
          </Button>
        </fieldset>
      )}

      {view.view !== "multi" && (
        <div className="grid gap-2.5 sm:grid-cols-2">
          {view.options.map((option) => (
            <button
              key={option.code}
              type="button"
              className="card-interactive px-4 py-4 text-left text-sm font-medium text-ink"
              onClick={() => onAction(option.action)}
            >
              {t(option.label_key)}
            </button>
          ))}
        </div>
      )}

      {view.view === "result" && (
        <div className="card p-6">
          <h2 className="text-lg font-semibold text-ink">{t("result.heading")}</h2>
          <h3 className="mt-3 text-sm font-semibold text-muted">{t("triage.reasons")}</h3>
          {view.triage.reason_codes.length === 0 ? (
            <p className="mt-2 text-sm">{t("triage.none_selected")}</p>
          ) : (
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
              {view.triage.reason_codes.map((code) => (
                <li key={code}>{t(`indicator.${code}`)}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {view.view === "checklist_summary" && (
        <div className="card p-6">
          <p className="mb-2 text-sm text-muted">{t("checklist.kept_by_you")}</p>
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {(selected.items || []).map((code) => (
              <li key={code}>{t(`evidence_item.${code}`)}</li>
            ))}
          </ul>
          {(selected.items || []).length === 0 && <p className="text-sm">{t("triage.none_selected")}</p>}
        </div>
      )}

      {(view.view === "slip_preview" || view.view === "slip") && (
        <ReferralTicket
          code={view.slip?.code || ""}
          expires={view.slip?.expires_at}
          lines={Object.entries(view.view === "slip" && view.slip ? view.slip.selections : selected).map(([key, codes]) => ({
            label: key,
            value: codes.map((code) => t(labelFor(key, code))).join(", "),
          }))}
          t={t}
          fictional
          onRevoke={
            view.slip
              ? async () => {
                  if (view.session_id) await wipe(view.session_id);
                  sessionStorage.removeItem("tirzah_session");
                  forgetTheme();
                  await fresh();
                  navigate("/");
                }
              : undefined
          }
        />
      )}

      {view.view === "services" && <Directory t={t} lang={lang} />}

      {view.view === "link_check" && (
        <form onSubmit={submitLink} className="card space-y-3 p-6">
          <p className="text-sm text-muted">{t("link.not_stored")}</p>
          <label className="block text-sm font-medium" htmlFor="link">
            {t("link.prompt")}
          </label>
          <input
            id="link"
            type="text"
            inputMode="url"
            autoComplete="off"
            value={link}
            onChange={(event) => setLink(event.target.value)}
            className="field"
          />
          <Button type="submit">{t("link.submit")}</Button>
          {linkResult && (
            <div className="space-y-2 rounded-lg bg-surface p-4 text-sm">
              <p>{linkResult.summary}</p>
              <p className="text-muted">{linkResult.note}</p>
              <ul className="list-disc pl-5">
                {linkResult.reason_codes.map((code) => (
                  <li key={code}>{t(`link_reason.${code}`)}</li>
                ))}
              </ul>
            </div>
          )}
        </form>
      )}
    </div>
  );
}

function labelFor(key, code) {
  const prefix = {
    region: "region",
    needs: "need",
    timing: "timing",
    arrival: "arrival",
    lang: "lang",
    topic: "shield_topic",
    indicators: "indicator",
    items: "evidence_item",
    role: "circle_role",
    category: "category",
    pace: "pace",
  }[key];
  if (key === "lang") return `lang.${code}`;
  return prefix ? `${prefix}.${code}` : code;
}
