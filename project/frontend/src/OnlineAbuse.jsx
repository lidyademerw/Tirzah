import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import { checkLink, content } from "./api";
import { Banner } from "./components/Banner";
import { Button } from "./components/Button";
import { ArrowRightIcon, CheckIcon, LockIcon, Scales, ShieldIcon } from "./components/Icons";
import PageHeader from "./components/PageHeader";

const CATEGORIES = [
  { id: "blackmail", contentId: "shield_sextortion" },
  { id: "sextortion", contentId: "shield_sextortion" },
  { id: "private_images", contentId: "shield_image_sharing" },
  { id: "harassment", contentId: "shield_harassment" },
  { id: "impersonation", contentId: "shield_impersonation" },
  { id: "scams", contentId: "scam_guidance" },
];

const EVIDENCE_CHECKS = ["screenshots", "urls", "dates", "messages", "no_reply"];

function cleanText(text) {
  return String(text || "")
    .replace(/TODO_[A-Z_]+/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export default function OnlineAbuse() {
  const { t, lang } = useTirzah();
  const [selected, setSelected] = useState(null);
  const [checked, setChecked] = useState([]);
  const [remoteContent, setRemoteContent] = useState(null);
  const [linkInput, setLinkInput] = useState("");
  const [linkResult, setLinkResult] = useState(null);

  useEffect(() => {
    if (!selected) {
      setRemoteContent(null);
      return;
    }
    let gone = false;
    content(selected.contentId, lang)
      .then((res) => {
        if (!gone) setRemoteContent(res);
      })
      .catch(() => {
        if (!gone) setRemoteContent(null);
      });
    setChecked([]);
    setLinkInput("");
    setLinkResult(null);
    return () => {
      gone = true;
    };
  }, [selected, lang]);

  function toggleCheck(id) {
    setChecked((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));
  }

  async function onCheckLink(event) {
    event.preventDefault();
    const url = linkInput.trim();
    if (!url) return;
    try {
      const result = await checkLink(url);
      const summary = await content(result.summary_content_id, lang);
      const note = await content(result.uncertainty_content_id, lang);
      setLinkResult({
        ...result,
        summary: cleanText(summary.text),
        note: cleanText(note.text),
      });
    } catch {
      setLinkResult(null);
    }
    setLinkInput("");
  }

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <PageHeader
        t={t}
        title={selected ? t(`ux.online.cat.${selected.id}`) : t("ux.online.title")}
        subtitle={selected ? t(`ux.online.explain.${selected.id}`) : t("ux.online.subtitle")}
        onBack={selected ? () => setSelected(null) : undefined}
        backLabel={selected ? t("ux.online.change_category") : undefined}
      />

      {!selected && (
        <div className="space-y-6">
          <div className="grid gap-3.5 sm:grid-cols-2">
            {CATEGORIES.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => setSelected(cat)}
                className="card-interactive flex items-center justify-between gap-3 p-5 text-left"
              >
                <div className="space-y-1">
                  <h2 className="text-base font-semibold text-ink">{t(`ux.online.cat.${cat.id}`)}</h2>
                  <p className="text-sm text-muted">{t(`ux.online.short.${cat.id}`)}</p>
                </div>
                <ArrowRightIcon size={16} className="flex-none text-muted" />
              </button>
            ))}
          </div>

          <Banner kind="info">
            <div className="flex items-start gap-2.5 text-sm text-muted">
              <LockIcon size={18} className="mt-0.5 flex-none text-ink" />
              <span>{t("ux.online.never_upload")}</span>
            </div>
          </Banner>
        </div>
      )}

      {selected && (
        <div className="space-y-6">
          {remoteContent?.draft && (
            <p className="draft-line">{t("banner.draft")}</p>
          )}

          {/* 1. Safety Guidance */}
          <section className="card space-y-3 p-6">
            <div className="flex items-center gap-2 font-semibold text-ink">
              <ShieldIcon size={18} />
              <h2 className="text-lg">{t("ux.online.safety_heading")}</h2>
            </div>
            <ul className="space-y-2 text-sm text-muted">
              {[1, 2, 3].map((n) => (
                <li key={n} className="flex items-start gap-2.5">
                  <CheckIcon size={16} className="mt-1 flex-none text-ink" />
                  <span>{t(`ux.online.safety.${selected.id}.${n}`)}</span>
                </li>
              ))}
            </ul>
            <p className="border-t border-line/15 pt-3 text-xs text-muted">
              {t("ux.online.never_upload")}
            </p>
          </section>

          {/* 2. Evidence-Preservation Checklist */}
          <section className="card space-y-4 p-6">
            <div className="space-y-1">
              <h2 className="text-lg font-semibold text-ink">{t("ux.online.evidence_heading")}</h2>
              <p className="text-sm text-muted">{t("checklist.kept_by_you")}</p>
            </div>
            <div className="space-y-2">
              {EVIDENCE_CHECKS.map((item) => (
                <label key={item} className="check-row text-sm">
                  <input
                    type="checkbox"
                    checked={checked.includes(item)}
                    onChange={() => toggleCheck(item)}
                  />
                  <span>{t(`ux.online.ev.${item}`)}</span>
                </label>
              ))}
            </div>
          </section>

          {/* 3. Platform Reporting Guidance */}
          <section className="card space-y-3 p-6">
            <h2 className="text-lg font-semibold text-ink">{t("ux.online.report_heading")}</h2>
            <p className="text-sm leading-relaxed text-muted">{t("ux.online.report_body")}</p>
            <ol className="list-decimal space-y-1.5 pl-5 text-sm text-muted">
              <li>{t("ux.online.report_step1")}</li>
              <li>{t("ux.online.report_step2")}</li>
              <li>{t("ux.online.report_step3")}</li>
            </ol>
          </section>

          {/* Optional Link Check for scams / blackmail / impersonation */}
          {(selected.id === "scams" || selected.id === "blackmail" || selected.id === "impersonation") && (
            <section className="card space-y-3 p-6">
              <h2 className="text-lg font-semibold text-ink">{t("step.guardian.link_check")}</h2>
              <p className="text-sm text-muted">{t("link.not_stored")}</p>
              <form onSubmit={onCheckLink} className="flex flex-col gap-2.5 sm:flex-row">
                <input
                  type="text"
                  inputMode="url"
                  autoComplete="off"
                  placeholder="https://..."
                  value={linkInput}
                  onChange={(e) => setLinkInput(e.target.value)}
                  className="field flex-1"
                  aria-label={t("link.prompt")}
                />
                <Button type="submit">{t("link.submit")}</Button>
              </form>
              {linkResult && (
                <div className="space-y-2 rounded-lg bg-surface p-4 text-sm">
                  <p className="font-medium text-ink">{linkResult.summary}</p>
                  <p className="text-muted">{linkResult.note}</p>
                  {linkResult.reason_codes?.length > 0 && (
                    <ul className="list-disc pl-5 text-muted">
                      {linkResult.reason_codes.map((code) => (
                        <li key={code}>{t(`link_reason.${code}`)}</li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </section>
          )}

          {/* 4. Legal & Professional Support */}
          <section className="card space-y-4 p-6">
            <div className="flex items-center gap-2 font-semibold text-ink">
              <Scales size={18} />
              <h2 className="text-lg">{t("ux.online.support_heading")}</h2>
            </div>
            <p className="text-sm text-muted">{t("ux.online.support_body")}</p>
            <div className="flex flex-wrap gap-3">
              <Link to="/find?need=legal" className="btn btn-primary">
                {t("speed.legal_near")}
              </Link>
              <Link to="/legal" className="btn btn-ghost">
                {t("flow.legal")}
              </Link>
              <Link to="/referral" className="btn btn-ghost">
                {t("flow.referral")}
              </Link>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
