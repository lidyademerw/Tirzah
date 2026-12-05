import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import { content } from "./api";
import { FileTextIcon, Pin, Scales } from "./components/Icons";
import LegalGuide from "./components/LegalGuide";
import PageHeader from "./components/PageHeader";

const LEGAL_TOPICS = [
  { code: "what_information", contentId: "legal_card_what_information" },
  { code: "reporting_paths", contentId: "legal_card_reporting_paths" },
  { code: "protection_orders", contentId: "legal_card_protection_orders" },
  { code: "helper", contentId: "legal_card_helper" },
];

function cleanText(text) {
  return String(text || "")
    .replace(/TODO_[A-Z_]+/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export default function LegalSupport() {
  const { t, lang } = useTirzah();
  const [active, setActive] = useState("what_information");
  const [article, setArticle] = useState(null);
  const [section, setSection] = useState("guide");

  useEffect(() => {
    if (section !== "topics") return undefined;
    const topic = LEGAL_TOPICS.find((item) => item.code === active);
    if (!topic) return undefined;
    let gone = false;
    content(topic.contentId, lang)
      .then((res) => {
        if (!gone) setArticle(res);
      })
      .catch(() => {
        if (!gone) setArticle(null);
      });
    return () => {
      gone = true;
    };
  }, [active, lang, section]);

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <PageHeader
        t={t}
        title={t("flow.legal")}
        subtitle={t("ux.legal.subtitle")}
      />

      <div className="flex flex-wrap gap-2" role="tablist" aria-label={t("flow.legal")}>
        <button
          type="button"
          id="legal-guide-tab"
          role="tab"
          aria-selected={section === "guide"}
          aria-controls="legal-guide-panel"
          onClick={() => setSection("guide")}
          className={`rounded-xl border px-4 py-2.5 text-sm font-medium transition ${
            section === "guide" ? "border-ink bg-ink text-bg" : "border-line/30 bg-raised text-ink hover:bg-surface"
          }`}
        >
          {t("legal.guide.title")}
        </button>
        <button
          type="button"
          id="legal-topics-tab"
          role="tab"
          aria-selected={section === "topics"}
          aria-controls="legal-topics-panel"
          onClick={() => setSection("topics")}
          className={`rounded-xl border px-4 py-2.5 text-sm font-medium transition ${
            section === "topics" ? "border-ink bg-ink text-bg" : "border-line/30 bg-raised text-ink hover:bg-surface"
          }`}
        >
          {t("legal.guide.explore_topics")}
        </button>
      </div>

      {section === "guide" ? (
        <div id="legal-guide-panel" role="tabpanel" aria-labelledby="legal-guide-tab">
          <LegalGuide />
        </div>
      ) : (
        <div id="legal-topics-panel" role="tabpanel" aria-labelledby="legal-topics-tab" className="space-y-8">
          <div className="flex flex-wrap gap-2" role="tablist" aria-label={t("flow.legal")}>
            {LEGAL_TOPICS.map((topic) => (
              <button
                key={topic.code}
                type="button"
                role="tab"
                aria-selected={active === topic.code}
                onClick={() => setActive(topic.code)}
                className={`rounded-xl border px-4 py-2.5 text-sm font-medium transition ${
                  active === topic.code
                    ? "border-ink bg-ink text-bg"
                    : "border-line/30 bg-raised text-ink hover:bg-surface"
                }`}
              >
                {t(`legal_topic.${topic.code}`)}
              </button>
            ))}
          </div>

          <section className="card space-y-4 p-6">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2 font-semibold text-ink">
                <Scales size={18} />
                <h2 className="text-lg">{t(`legal_topic.${active}`)}</h2>
              </div>
              {article?.draft && <span className="seal seal-quiet">{t("banner.draft")}</span>}
            </div>
            <p className="text-sm leading-relaxed text-muted">
              {cleanText(article?.text || article?.content) || t("ux.legal.fallback")}
            </p>
            <p className="border-t border-line/15 pt-3 text-xs text-muted">{t("ux.legal.disclaimer")}</p>
          </section>

          <section className="flex flex-wrap gap-3">
            <Link to="/find?need=legal" className="btn btn-primary">
              <Pin size={16} />
              <span>{t("speed.legal_near")}</span>
            </Link>
            <Link to="/referral" className="btn btn-ghost">
              <FileTextIcon size={16} />
              <span>{t("flow.referral")}</span>
            </Link>
          </section>
        </div>
      )}
    </div>
  );
}
