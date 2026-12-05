import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import { emergencyContact } from "./api";
import { EmergencyBanner } from "./components/Banner";
import { CheckIcon, CopyIcon, HeartIcon, Phone, Pin, Scales } from "./components/Icons";
import PageHeader from "./components/PageHeader";

export default function HelpingSomeone() {
  const { t } = useTirzah();
  const [verifiedContact, setVerifiedContact] = useState(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    emergencyContact()
      .then((row) => setVerifiedContact(row?.number ? row : null))
      .catch(() => setVerifiedContact(null));
  }, []);

  async function copyResources() {
    const summary = [
      "TIRZAH — " + t("slogan"),
      t("ux.helping.share_text"),
      window.location.origin,
    ].join("\n");
    try {
      await navigator.clipboard.writeText(summary);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <PageHeader
        t={t}
        title={t("ux.helping.title")}
        subtitle={t("ux.helping.subtitle")}
      />

      {/* How to listen without blaming */}
      <section className="card space-y-3 p-6">
        <div className="flex items-center gap-2 font-semibold text-ink">
          <HeartIcon size={18} />
          <h2 className="text-lg">{t("ux.helping.listen_title")}</h2>
        </div>
        <p className="text-sm leading-relaxed text-muted">{t("ux.helping.listen_body")}</p>
        <ul className="space-y-2 pt-1 text-sm text-ink">
          {[1, 2, 3].map((n) => (
            <li key={n} className="flex items-start gap-2.5">
              <CheckIcon size={16} className="mt-1 flex-none text-ink" />
              <span>{t(`ux.helping.listen_${n}`)}</span>
            </li>
          ))}
        </ul>
      </section>

      {/* What to do and what to avoid */}
      <div className="grid gap-5 sm:grid-cols-2">
        <section className="card space-y-3 p-6">
          <h2 className="text-base font-semibold text-ink">{t("ux.helping.do_title")}</h2>
          <ul className="space-y-2.5 text-sm text-muted">
            {[1, 2, 3, 4].map((n) => (
              <li key={n} className="flex items-start gap-2">
                <CheckIcon size={15} className="mt-1 flex-none text-ink" />
                <span>{t(`ux.helping.do_${n}`)}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="card card-muted space-y-3 p-6">
          <h2 className="text-base font-semibold text-ink">{t("ux.helping.avoid_title")}</h2>
          <ul className="space-y-2.5 text-sm text-muted">
            {[1, 2, 3, 4].map((n) => (
              <li key={n} className="flex items-start gap-2">
                <span aria-hidden="true" className="mt-0.5 font-semibold text-ink">—</span>
                <span>{t(`ux.helping.avoid_${n}`)}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      {/* Emergency & professional support */}
      <EmergencyBanner t={t} verifiedContact={verifiedContact} />

      <section className="card space-y-4 p-6">
        <h2 className="text-lg font-semibold text-ink">{t("ux.helping.share_title")}</h2>
        <p className="text-sm text-muted">{t("ux.helping.share_desc")}</p>
        <div className="flex flex-wrap gap-3">
          <Link to="/find" className="btn btn-primary">
            <Pin size={16} />
            <span>{t("ux.page.find_title")}</span>
          </Link>
          <Link to="/legal" className="btn btn-ghost">
            <Scales size={16} />
            <span>{t("flow.legal")}</span>
          </Link>
          <button type="button" className="btn btn-ghost" onClick={copyResources}>
            <CopyIcon size={16} />
            <span>{copied ? t("ux.helping.copied") : t("ux.helping.copy_btn")}</span>
          </button>
        </div>
      </section>
    </div>
  );
}
