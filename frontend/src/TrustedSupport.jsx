import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import { content } from "./api";
import { CheckIcon, CopyIcon, HeartIcon, People, Pin } from "./components/Icons";
import PageHeader from "./components/PageHeader";

function cleanText(text) {
  return String(text || "")
    .replace(/TODO_[A-Z_]+/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export default function TrustedSupport() {
  const { t, lang } = useTirzah();
  const [circleText, setCircleText] = useState(null);
  const [copiedKey, setCopiedKey] = useState("");

  useEffect(() => {
    let gone = false;
    content("trusted_circle_guide", lang)
      .then((res) => {
        if (!gone) setCircleText(res);
      })
      .catch(() => {
        if (!gone) setCircleText(null);
      });
    return () => {
      gone = true;
    };
  }, [lang]);

  async function copyPrompt(key, text) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(""), 2200);
    } catch {
      setCopiedKey("");
    }
  }

  const starters = ["starter1", "starter2"];

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <PageHeader
        t={t}
        title={t("ux.page.trusted_title")}
        subtitle={t("ux.trusted.subtitle")}
      />

      <section className="card space-y-3 p-6">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <People size={18} />
            <h2 className="text-lg">{t("ux.trusted.who_title")}</h2>
          </div>
          {circleText?.draft && <span className="seal seal-quiet">{t("banner.draft")}</span>}
        </div>
        <ul className="space-y-2 text-sm text-muted">
          {[1, 2, 3].map((n) => (
            <li key={n} className="flex items-start gap-2.5">
              <CheckIcon size={16} className="mt-1 flex-none text-ink" />
              <span>{t(`ux.trusted.tip_${n}`)}</span>
            </li>
          ))}
        </ul>
        {circleText?.text && (
          <p className="border-t border-line/15 pt-3 text-sm text-muted">{cleanText(circleText.text)}</p>
        )}
      </section>

      <section className="card space-y-4 p-6">
        <div className="flex items-center gap-2 font-semibold text-ink">
          <HeartIcon size={18} />
          <h2 className="text-lg">{t("ux.trusted.words_title")}</h2>
        </div>
        <p className="text-sm text-muted">{t("ux.trusted.words_desc")}</p>
        <div className="space-y-3">
          {starters.map((key) => {
            const msg = t(`ux.trusted.${key}`);
            return (
              <div key={key} className="flex flex-col justify-between gap-3 rounded-xl border border-line/20 bg-surface/50 p-4 sm:flex-row sm:items-center">
                <p className="text-sm text-ink">"{msg}"</p>
                <button
                  type="button"
                  className="btn btn-ghost flex-none text-xs"
                  onClick={() => copyPrompt(key, msg)}
                >
                  <CopyIcon size={15} />
                  <span>{copiedKey === key ? t("ux.helping.copied") : t("ux.trusted.copy")}</span>
                </button>
              </div>
            );
          })}
        </div>
      </section>

      <section className="flex flex-wrap gap-3">
        <Link to="/find" className="btn btn-primary">
          <Pin size={16} />
          <span>{t("ux.page.find_title")}</span>
        </Link>
        <Link to="/helping-someone" className="btn btn-ghost">
          <span>{t("ux.home.card3_title")}</span>
        </Link>
      </section>
    </div>
  );
}
