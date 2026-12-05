import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import { content } from "./api";
import { Banner } from "./components/Banner";
import { FileTextIcon, LockIcon, Scales } from "./components/Icons";
import PageHeader from "./components/PageHeader";

const ITEMS = [
  "own_notes",
  "device_messages",
  "screen_record_kept_offline",
  "witness_contacts_kept_offline",
  "health_visit",
  "clothing_kept",
];

function cleanText(text) {
  return String(text || "")
    .replace(/TODO_[A-Z_]+/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export default function EvidenceGuide() {
  const { t, lang } = useTirzah();
  const [checked, setChecked] = useState([]);
  const [guideNote, setGuideNote] = useState(null);

  useEffect(() => {
    let gone = false;
    content("evidence_checklist_general", lang)
      .then((res) => {
        if (!gone) setGuideNote(res);
      })
      .catch(() => {
        if (!gone) setGuideNote(null);
      });
    return () => {
      gone = true;
    };
  }, [lang]);

  function toggle(code) {
    setChecked((prev) => (prev.includes(code) ? prev.filter((item) => item !== code) : [...prev, code]));
  }

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <PageHeader
        t={t}
        title={t("ux.page.evidence_title")}
        subtitle={t("ux.evidence.subtitle")}
      />

      <Banner kind="info">
        <div className="flex items-start gap-2.5 text-sm text-muted">
          <LockIcon size={18} className="mt-0.5 flex-none text-ink" />
          <span>{t("checklist.kept_by_you")}</span>
        </div>
      </Banner>

      <section className="card space-y-4 p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold text-ink">{t("step.evidence.checklist")}</h2>
          {guideNote?.draft && <span className="seal seal-quiet">{t("banner.draft")}</span>}
        </div>
        {guideNote?.text && (
          <p className="text-sm leading-relaxed text-muted">{cleanText(guideNote.text)}</p>
        )}
        <div className="space-y-2.5 pt-1">
          {ITEMS.map((code) => (
            <label key={code} className="check-row text-sm">
              <input
                type="checkbox"
                checked={checked.includes(code)}
                onChange={() => toggle(code)}
              />
              <span>{t(`evidence_item.${code}`)}</span>
            </label>
          ))}
        </div>
        <p className="border-t border-line/15 pt-3 text-xs text-muted">{t("ux.evidence.safety_note")}</p>
      </section>

      <section className="flex flex-wrap gap-3">
        <Link to="/legal" className="btn btn-primary">
          <Scales size={16} />
          <span>{t("flow.legal")}</span>
        </Link>
        <Link to="/referral" className="btn btn-ghost">
          <FileTextIcon size={16} />
          <span>{t("flow.referral")}</span>
        </Link>
      </section>
    </div>
  );
}
