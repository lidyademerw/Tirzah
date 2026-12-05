import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTirzah } from "./App";
import { emergencyContact, guide, searchServices } from "./api";
import { EmergencyBanner } from "./components/Banner";
import { ArrowRightIcon, CheckIcon, FileTextIcon, Phone, Pin, ShieldIcon } from "./components/Icons";
import PageHeader from "./components/PageHeader";
import GuideComposer from "./components/GuideComposer";
import { ServiceCard } from "./components/ServiceCard";
import { askOnce } from "./location/askPlace";
import { AREA_NAMES, areaLabel, fill } from "./location/labels";

function NearbyResults({ servicesResult, services, t, lang }) {
  if (!servicesResult) return null;
  const summaryValues = { ...(servicesResult.summary_values || {}) };
  if (summaryValues.area) summaryValues.area = areaLabel(t, summaryValues.area);
  const summaryText = servicesResult.summary_key ? fill(t(servicesResult.summary_key), summaryValues) : "";

  return (
    <div className="space-y-3 border-t border-line/15 pt-4">
      {summaryText && (
        <p role="status" className="text-sm font-medium text-ink">
          {summaryText}
        </p>
      )}
      {services.length > 0 ? (
        <ul className="space-y-3">
          {services.map((row) => (
            <ServiceCard key={row.id} row={row} t={t} lang={lang} />
          ))}
        </ul>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-surface p-4">
          <p className="text-sm font-medium text-ink">{t("search.call_first")}</p>
          <a className="btn btn-primary" href="tel:991">
            {t("emergency.number_name")} 991
          </a>
        </div>
      )}
    </div>
  );
}

export default function HelpNow() {
  const { t, lang, view, setView, send } = useTirzah();
  const navigate = useNavigate();

  const [dangerChoice, setDangerChoice] = useState(null); // null | "urgent" | "safe"
  const [verifiedContact, setVerifiedContact] = useState(null);
  const [servicesResult, setServicesResult] = useState(null);
  const [areaPicker, setAreaPicker] = useState(false);
  const [locationNotice, setLocationNotice] = useState("");
  const [loadingServices, setLoadingServices] = useState(false);
  const [guideOpen, setGuideOpen] = useState(false);
  const [guideResult, setGuideResult] = useState(null);

  useEffect(() => {
    emergencyContact()
      .then((row) => setVerifiedContact(row?.number ? row : null))
      .catch(() => setVerifiedContact(null));
  }, []);

  async function findByLocation() {
    setLocationNotice("");
    setLoadingServices(true);
    const fix = await askOnce();
    if (!fix.ok) {
      setLocationNotice(t(fix.reason === "accuracy" ? "find.poor_accuracy" : "find.location_failed"));
      setAreaPicker(true);
      setLoadingServices(false);
      return;
    }
    try {
      const found = await searchServices({ lat: fix.lat, lng: fix.lng, need: "medical", lang });
      setServicesResult(found);
      setAreaPicker(false);
    } catch {
      setServicesResult(null);
    } finally {
      setLoadingServices(false);
    }
  }

  async function findByArea(subCity) {
    setLocationNotice("");
    setLoadingServices(true);
    try {
      const found = await searchServices({ sub_city: subCity, need: "medical", lang });
      setServicesResult(found);
      setAreaPicker(false);
    } catch {
      setServicesResult(null);
    } finally {
      setLoadingServices(false);
    }
  }

  async function useMenu() {
    const id = view?.session_id;
    if (id) {
      try {
        await guide(id, { text: "", menu_only: true });
      } catch {
        // Guide is optional.
      }
    }
    const next = await send({ type: "open", flow: "help_now" });
    if (next) navigate("/flow");
  }

  async function sendGuide(words, extra = {}) {
    const id = view?.session_id;
    if (!id) return null;
    try {
      const body = await guide(id, { text: words, menu_only: false, ...extra });
      setGuideResult(body);
      if (body.kind === "route" && body.screen) {
        setView(body.screen);
        navigate("/flow");
      }
      return body;
    } catch {
      setGuideResult({ kind: "menu", text: t("guide.fallback"), text_key: "guide.fallback", highlight: null });
      return { kind: "menu" };
    }
  }

  async function openPath(flow) {
    const next = await send({ type: "open", flow });
    if (next) navigate("/flow");
  }

  const services = servicesResult?.services?.slice(0, 3) || [];

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <PageHeader
        t={t}
        title={t("ux.help.title")}
        subtitle={t("ux.help.subtitle")}
        onBack={dangerChoice ? () => setDangerChoice(null) : undefined}
      />

      {!dangerChoice && (
        <section className="space-y-4">
          <h2 className="text-xl font-semibold text-ink">{t("ux.help.danger_question")}</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <button
              type="button"
              onClick={() => setDangerChoice("urgent")}
              className="card-interactive flex flex-col items-start justify-between p-6 text-left"
            >
              <div className="space-y-2">
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-accent-soft text-ink">
                  <Phone size={20} />
                </span>
                <h3 className="text-lg font-semibold text-ink">{t("ux.help.danger_yes")}</h3>
                <p className="text-sm text-muted">{t("ux.help.danger_yes_desc")}</p>
              </div>
              <span className="mt-5 inline-flex items-center gap-1.5 text-sm font-semibold text-ink">
                <span>{t("ux.help.danger_yes_cta")}</span>
                <ArrowRightIcon size={15} />
              </span>
            </button>

            <button
              type="button"
              onClick={() => setDangerChoice("safe")}
              className="card-interactive flex flex-col items-start justify-between p-6 text-left"
            >
              <div className="space-y-2">
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-surface text-ink">
                  <ShieldIcon size={20} />
                </span>
                <h3 className="text-lg font-semibold text-ink">{t("ux.help.danger_no")}</h3>
                <p className="text-sm text-muted">{t("ux.help.danger_no_desc")}</p>
              </div>
              <span className="mt-5 inline-flex items-center gap-1.5 text-sm font-semibold text-ink">
                <span>{t("ux.help.danger_no_cta")}</span>
                <ArrowRightIcon size={15} />
              </span>
            </button>
          </div>
        </section>
      )}

      {dangerChoice === "urgent" && (
        <div className="space-y-6">
          <EmergencyBanner t={t} verifiedContact={verifiedContact} />

          <section className="card space-y-3 p-6">
            <h2 className="text-lg font-semibold text-ink">{t("ux.help.immediate_steps_title")}</h2>
            <ul className="space-y-2 text-sm text-muted">
              <li className="flex items-start gap-2.5">
                <CheckIcon size={16} className="mt-1 flex-none text-ink" />
                <span>{t("ux.help.immediate_step1")}</span>
              </li>
              <li className="flex items-start gap-2.5">
                <CheckIcon size={16} className="mt-1 flex-none text-ink" />
                <span>{t("ux.help.immediate_step2")}</span>
              </li>
              <li className="flex items-start gap-2.5">
                <CheckIcon size={16} className="mt-1 flex-none text-ink" />
                <span>{t("ux.help.immediate_step3")}</span>
              </li>
            </ul>
          </section>

          <section className="card space-y-4 p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-ink">{t("ux.help.nearby_title")}</h2>
                <p className="text-sm text-muted">{t("ux.help.nearby_desc")}</p>
              </div>
              <Link to="/find" className="btn btn-primary">
                <Pin size={16} />
                <span>{t("ux.page.find_title")}</span>
              </Link>
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn btn-ghost" onClick={findByLocation} disabled={loadingServices}>
                {t("find.use_location")}
              </button>
              <button type="button" className="btn btn-ghost" onClick={() => setAreaPicker((v) => !v)}>
                {t("find.choose_area")}
              </button>
            </div>
            {locationNotice && <p className="text-sm text-muted">{locationNotice}</p>}
            {areaPicker && (
              <div className="flex flex-wrap gap-2 border-t border-line/15 pt-3">
                {AREA_NAMES.map((name) => (
                  <button
                    key={name}
                    type="button"
                    className="rounded-lg border border-line/30 px-3 py-1.5 text-sm hover:bg-surface"
                    onClick={() => findByArea(name)}
                  >
                    {areaLabel(t, name)}
                  </button>
                ))}
              </div>
            )}
            <NearbyResults servicesResult={servicesResult} services={services} t={t} lang={lang} />
          </section>

          <section className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line/20 bg-surface/60 p-5">
            <div className="space-y-1">
              <p className="font-semibold text-ink">{t("ux.help.referral_prompt")}</p>
              <p className="text-sm text-muted">{t("ux.help.referral_desc")}</p>
            </div>
            <Link to="/referral" className="btn btn-ghost">
              <FileTextIcon size={16} />
              <span>{t("ux.help.referral_cta")}</span>
            </Link>
          </section>
        </div>
      )}

      {dangerChoice === "safe" && (
        <div className="space-y-6">
          <section className="card space-y-4 p-6">
            <div className="space-y-1">
              <h2 className="text-lg font-semibold text-ink">{t("ux.help.find_support_title")}</h2>
              <p className="text-sm text-muted">{t("ux.help.find_support_desc")}</p>
            </div>
            <div className="flex flex-wrap gap-2.5">
              <button type="button" className="btn btn-primary" onClick={findByLocation} disabled={loadingServices}>
                <Pin size={16} />
                <span>{t("find.use_location")}</span>
              </button>
              <button type="button" className="btn btn-ghost" onClick={() => setAreaPicker((v) => !v)}>
                {t("find.choose_area")}
              </button>
              <Link to="/find" className="btn btn-ghost">
                {t("ux.help.open_full_map")}
              </Link>
            </div>
            {locationNotice && <p className="text-sm text-muted">{locationNotice}</p>}
            {areaPicker && (
              <div className="flex flex-wrap gap-2 border-t border-line/15 pt-3">
                {AREA_NAMES.map((name) => (
                  <button
                    key={name}
                    type="button"
                    className="rounded-lg border border-line/30 px-3 py-1.5 text-sm hover:bg-surface"
                    onClick={() => findByArea(name)}
                  >
                    {areaLabel(t, name)}
                  </button>
                ))}
              </div>
            )}
            <NearbyResults servicesResult={servicesResult} services={services} t={t} lang={lang} />
          </section>

          <div className="grid gap-4 sm:grid-cols-2">
            <Link to="/referral" className="card-interactive flex flex-col justify-between p-5 no-underline">
              <div className="space-y-1.5">
                <h3 className="font-semibold text-ink">{t("ux.help.referral_cta")}</h3>
                <p className="text-sm text-muted">{t("ux.help.referral_desc")}</p>
              </div>
              <span className="mt-4 inline-flex items-center gap-1 text-sm font-semibold text-ink">
                <span>{t("action.continue")}</span>
                <ArrowRightIcon size={15} />
              </span>
            </Link>

            <Link to="/trusted-support" className="card-interactive flex flex-col justify-between p-5 no-underline">
              <div className="space-y-1.5">
                <h3 className="font-semibold text-ink">{t("ux.page.trusted_title")}</h3>
                <p className="text-sm text-muted">{t("ux.help.trusted_desc")}</p>
              </div>
              <span className="mt-4 inline-flex items-center gap-1 text-sm font-semibold text-ink">
                <span>{t("action.continue")}</span>
                <ArrowRightIcon size={15} />
              </span>
            </Link>

            <Link to="/evidence" className="card-interactive flex flex-col justify-between p-5 no-underline">
              <div className="space-y-1.5">
                <h3 className="font-semibold text-ink">{t("ux.page.evidence_title")}</h3>
                <p className="text-sm text-muted">{t("ux.help.evidence_desc")}</p>
              </div>
              <span className="mt-4 inline-flex items-center gap-1 text-sm font-semibold text-ink">
                <span>{t("action.continue")}</span>
                <ArrowRightIcon size={15} />
              </span>
            </Link>

            <Link to="/legal" className="card-interactive flex flex-col justify-between p-5 no-underline">
              <div className="space-y-1.5">
                <h3 className="font-semibold text-ink">{t("flow.legal")}</h3>
                <p className="text-sm text-muted">{t("ux.help.legal_desc")}</p>
              </div>
              <span className="mt-4 inline-flex items-center gap-1 text-sm font-semibold text-ink">
                <span>{t("action.continue")}</span>
                <ArrowRightIcon size={15} />
              </span>
            </Link>
          </div>

          <EmergencyBanner t={t} verifiedContact={verifiedContact} />
        </div>
      )}

      <nav className="help-resource-index" aria-label={t("ux.footer.support")}>
        <h2 className="text-sm font-semibold text-ink">{t("ux.footer.support")}</h2>
        <ul>
          {[
            ["/assistant", "ux.chat.title"],
            ["/find", "ux.page.find_title"],
            ["/legal", "flow.legal"],
            ["/evidence", "ux.page.evidence_title"],
            ["/trusted-support", "ux.page.trusted_title"],
            ["/referral", "flow.referral"],
            ["/online-abuse", "ux.nav.online"],
            ["/helping-someone", "ux.nav.helping"],
          ].map(([to, key]) => (
            <li key={to}><Link to={to}>{t(key)}</Link></li>
          ))}
        </ul>
      </nav>

      {/* Optional AI guide preserved in a calm disclosure */}
      <div className="border-t border-line/15 pt-6">
        <button
          type="button"
          className="text-btn text-sm text-muted"
          aria-expanded={guideOpen}
          onClick={() => setGuideOpen((v) => !v)}
        >
          {guideOpen ? t("settings.close") : t("ux.help.guide_toggle")}
        </button>
        {guideOpen && (
          <div className="card mt-4 p-6">
            <GuideComposer t={t} onMenu={useMenu} onSend={sendGuide} onOpen={openPath} result={guideResult} />
          </div>
        )}
      </div>
    </div>
  );
}
