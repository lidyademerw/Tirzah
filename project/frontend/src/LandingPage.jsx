import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import heroLilyImg from "./assets/hero-lily.jpg";
import { useTirzah } from "./App";
import { quickExit, wipe } from "./api";
import { DisplayOptions } from "./components/DisplayOptions";
import { ArrowRightIcon, SwatchIcon } from "./components/Icons";
import { useOverlay } from "./components/Overlay";
import { LanguageControl } from "./components/SiteHeader";
import { TibebBorder, TibebDivider, TibebFrame, TirzahEmblem } from "./components/Tibeb";
import { clearPlace } from "./location/placeMemory";
import { forgetTheme } from "./theme/ThemeProvider";

export default function LandingPage() {
  const { t, view, lang, fresh, changeLanguage } = useTirzah();
  const navigate = useNavigate();
  const [displayOpen, setDisplayOpen] = useState(false);
  const displayPanel = useOverlay(displayOpen, () => setDisplayOpen(false));

  useEffect(() => {
    function onPointer(event) {
      const target = event.target;
      if (!(target instanceof Element)) return;
      if (!target.closest("[data-overlay], [data-overlay-trigger]")) {
        setDisplayOpen(false);
      }
    }
    document.addEventListener("mousedown", onPointer);
    return () => document.removeEventListener("mousedown", onPointer);
  }, []);

  useEffect(() => {
    let last = 0;
    function onKey(event) {
      if (event.key !== "Escape") return;
      if (document.querySelector("[data-overlay], [role='dialog'], [role='listbox']")) {
        last = 0;
        return;
      }
      const now = Date.now();
      if (now - last < 800) quickExit(view?.session_id);
      last = now;
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [view]);

  async function onWipe() {
    const id = view?.session_id;
    try {
      if (id) await wipe(id);
    } catch {
      // A failed request still drops the session id in this tab.
    }
    sessionStorage.removeItem("tirzah_session");
    sessionStorage.removeItem("tirzah_connect_desk");
    sessionStorage.removeItem("tirzah_connect_admin");
    sessionStorage.removeItem("tirzah_role");
    sessionStorage.removeItem("tirzah_role_kind");
    clearPlace();
    forgetTheme();
    setDisplayOpen(false);
    await fresh();
    navigate("/");
  }

  async function setLang(next) {
    await changeLanguage(next);
  }

  const pillars = [
    {
      num: "01",
      title: t("pillar.protection"),
      desc: t("ux.pillar.protection_short"),
    },
    {
      num: "02",
      title: t("pillar.justice"),
      desc: t("ux.pillar.justice_short"),
    },
    {
      num: "03",
      title: t("pillar.recovery"),
      desc: t("ux.pillar.recovery_short"),
    },
  ];

  const identityFacts = [
    {
      label: t("ux.landing.fact_langs_label"),
      value: t("ux.landing.fact_langs_value"),
    },
    {
      label: t("ux.landing.fact_privacy_label"),
      value: t("ux.landing.fact_privacy_value"),
    },
    {
      label: t("ux.landing.fact_safety_label"),
      value: t("ux.landing.fact_safety_value"),
    },
  ];

  return (
    <div className="landing-page flex min-h-screen flex-col">
      <a
        href="#landing-main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-2 focus:z-50 focus:rounded-lg focus:bg-raised focus:px-3 focus:py-2"
      >
        {t("action.continue")}
      </a>

      {/* Minimal Formal Header */}
      <header className="landing-header sticky top-0 z-30 border-b border-line/15 bg-raised">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
          <div className="flex items-center gap-8">
            <Link to="/" className="wordmark">
              <TirzahEmblem size={26} />
              <span>TIRZAH</span>
            </Link>

            <nav className="hidden items-center gap-6 text-sm md:flex" aria-label={t("nav.main")}>
              <a href="#support" className="text-muted no-underline transition-colors hover:text-ink">
                {t("ux.landing.nav_support")}
              </a>
              <a href="#safety" className="text-muted no-underline transition-colors hover:text-ink">
                {t("ux.landing.nav_safety")}
              </a>
              <Link to="/help" className="text-muted no-underline transition-colors hover:text-ink">
                {t("flow.help_now")}
              </Link>
              <Link to="/about" className="text-muted no-underline transition-colors hover:text-ink">
                {t("nav.about")}
              </Link>
            </nav>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            <LanguageControl t={t} lang={lang} setLang={setLang} />

            <div className="overlay-anchor">
              <button
                type="button"
                className="icon-btn"
                data-overlay-trigger
                aria-label={t("settings.title")}
                title={t("settings.title")}
                aria-expanded={displayOpen}
                aria-haspopup="dialog"
                onClick={() => setDisplayOpen((open) => !open)}
              >
                <SwatchIcon />
              </button>
              {displayOpen && (
                <div
                  ref={displayPanel}
                  className="header-pop"
                  role="dialog"
                  aria-label={t("settings.title")}
                  data-overlay
                  tabIndex={-1}
                >
                  <DisplayOptions t={t} />
                  <div className="mt-4 border-t border-line/20 pt-3">
                    <button type="button" className="text-btn text-sm" onClick={onWipe}>
                      {t("action.clear")}
                    </button>
                  </div>
                </div>
              )}
            </div>

            <button
              type="button"
              className="exit-btn hidden sm:inline-flex"
              onClick={() => quickExit(view?.session_id)}
              title={t("quick_exit.note")}
            >
              {t("action.quick_exit")}
            </button>

            <Link to="/home" className="header-cta hidden sm:inline-flex">
              {t("ux.landing.enter")}
            </Link>
          </div>
        </div>

        {/* Mobile safety & platform entry bar */}
        <div className="grid grid-cols-2 gap-2 border-t border-line/15 px-4 py-2 sm:hidden">
          <button
            type="button"
            className="exit-btn w-full"
            onClick={() => quickExit(view?.session_id)}
            title={t("quick_exit.note")}
          >
            {t("action.quick_exit")}
          </button>
          <Link to="/home" className="header-cta w-full">
            {t("ux.landing.enter")}
          </Link>
        </div>
      </header>

      <main id="landing-main" className="flex-1">
        {/* SECTION A — HERO */}
        <section className="mx-auto max-w-6xl px-5 pb-16 pt-10 sm:px-8 sm:pb-24 sm:pt-14 lg:pb-28 lg:pt-16">
          <div className="grid items-center gap-12 lg:min-h-[74vh] lg:grid-cols-12 lg:gap-14">
            <div className="space-y-7 lg:col-span-6">
              <div className="flex items-center gap-3.5">
                <TibebBorder className="w-12 shrink-0" />
                <p className="text-xs font-medium uppercase tracking-[0.2em] text-muted">
                  {t("ux.landing.kicker")}
                </p>
              </div>

              <h1 className="landing-hero-title">
                {t("ux.landing.hero_title")}
              </h1>

              <p className="max-w-lg text-lg leading-relaxed text-muted sm:text-xl">
                {t("ux.landing.hero_body")}
              </p>

              <div className="flex flex-wrap items-center gap-4 pt-1">
                <Link to="/home" className="btn btn-primary gap-2.5 px-7 py-3.5 text-base">
                  <span>{t("ux.landing.enter")}</span>
                  <ArrowRightIcon size={17} />
                </Link>
                <Link to="/about" className="btn btn-ghost px-6 py-3.5 text-base">
                  {t("ux.landing.learn")}
                </Link>
              </div>

              <div className="flex flex-wrap items-center gap-x-5 gap-y-2 pt-2 text-xs tracking-wide text-muted">
                <span>{t("home.trust")}</span>
                <Link to="/help" className="font-medium text-link underline underline-offset-4">
                  {t("flow.help_now")}
                </Link>
              </div>
            </div>

            <div className="lg:col-span-6">
              <div className="landing-photo-halo mx-auto max-w-md lg:max-w-lg">
                <div className="landing-lily-stage aspect-[4/5]">
                  <img
                    src={heroLilyImg}
                    alt={t("ux.landing.hero_img_alt")}
                    loading="eager"
                    decoding="async"
                    className="landing-lily-img object-center"
                  />
                </div>
              </div>
            </div>
          </div>
        </section>

        <div className="mx-auto max-w-6xl px-5 sm:px-8">
          <TibebDivider />
        </div>

        {/* SECTION B — BRAND STATEMENT & PILLARS */}
        <section id="support" className="mx-auto max-w-6xl px-5 py-16 sm:px-8 sm:py-24 lg:py-28">
          <div className="max-w-3xl space-y-4">
            <p className="text-xs font-medium uppercase tracking-[0.2em] text-muted">
              {t("ux.pillars.heading")}
            </p>
            <h2 className="landing-section-title">
              {t("ux.landing.statement_title")}
            </h2>
          </div>

          <div className="mt-12 grid gap-10 border-t border-line/20 pt-10 md:grid-cols-3 md:gap-12">
            {pillars.map((pillar) => (
              <article key={pillar.num} className="space-y-3">
                <p className="font-display text-2xl text-muted" aria-hidden="true">
                  {pillar.num}
                </p>
                <h3 className="font-display text-2xl text-ink sm:text-[1.75rem]">
                  {pillar.title}
                </h3>
                <p className="text-sm leading-relaxed text-muted sm:text-base">
                  {pillar.desc}
                </p>
              </article>
            ))}
          </div>
        </section>

        <div className="mx-auto max-w-6xl px-5 sm:px-8">
          <TibebDivider />
        </div>

        {/* SECTION C — THE ETHIOPIAN IDENTITY (SURVIVOR-CENTERED & PRIVATE) */}
        <section id="safety" className="mx-auto max-w-6xl px-5 py-16 sm:px-8 sm:py-24 lg:py-28">
          <div className="grid items-start gap-12 lg:grid-cols-12 lg:gap-16">
            <div className="space-y-6 lg:col-span-6">
              <div className="flex items-center gap-3">
                <TirzahEmblem size={24} className="shrink-0 text-ink" />
                <p className="text-xs font-medium uppercase tracking-[0.2em] text-muted">
                  {t("ux.landing.identity_kicker")}
                </p>
              </div>

              <h2 className="landing-section-title">
                {t("ux.landing.identity_title")}
              </h2>

              <p className="text-base leading-relaxed text-ink/90 sm:text-lg">
                {t("ux.landing.identity_body")}
              </p>

              <p className="text-sm leading-relaxed text-muted sm:text-base">
                {t("ux.landing.identity_detail")}
              </p>
            </div>

            <div className="grid gap-4 sm:grid-cols-2 lg:col-span-6">
              {identityFacts.map((fact) => (
                <article key={fact.label} className="card space-y-2 p-6">
                  <h3 className="text-base font-semibold text-ink">{fact.label}</h3>
                  <p className="text-sm leading-relaxed text-muted">{fact.value}</p>
                </article>
              ))}
              <Link to="/about" className="card-interactive flex flex-col justify-between p-6 text-ink no-underline">
                <div className="space-y-2">
                  <h3 className="text-base font-semibold text-ink">{t("privacy.title")}</h3>
                  <p className="text-sm leading-relaxed text-muted">{t("home.trust")}</p>
                </div>
                <span className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-link">
                  <span>{t("ux.landing.learn")}</span>
                  <ArrowRightIcon size={15} />
                </span>
              </Link>
            </div>
          </div>
        </section>

        {/* SECTION D — ENTER TIRZAH */}
        <section className="mx-auto max-w-6xl px-5 pb-20 sm:px-8 sm:pb-28">
          <TibebFrame className="landing-welcome-card">
            <div className="mx-auto max-w-2xl space-y-6 py-4 text-center sm:py-8">
              <p className="text-xs font-medium uppercase tracking-[0.2em] text-muted">
                {t("ux.landing.invite_kicker")}
              </p>

              <h2 className="landing-section-title">
                {t("ux.landing.invite_title")}
              </h2>

              <p className="text-base leading-relaxed text-muted sm:text-lg">
                {t("ux.landing.invite_body")}
              </p>

              <div className="flex flex-wrap items-center justify-center gap-4 pt-2">
                <Link to="/home" className="btn btn-primary gap-2.5 px-8 py-3.5 text-base">
                  <span>{t("ux.landing.enter")}</span>
                  <ArrowRightIcon size={17} />
                </Link>
                <Link to="/help" className="btn btn-ghost px-6 py-3.5 text-base">
                  {t("flow.help_now")}
                </Link>
              </div>
            </div>
          </TibebFrame>
        </section>
      </main>

      {/* SECTION E — FOOTER */}
      <footer className="border-t border-line/20 bg-surface text-sm text-muted">
        <TibebBorder />
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-12 sm:grid-cols-3 sm:px-8">
          <div className="space-y-2.5">
            <p className="flex items-center gap-2.5 font-display text-xl text-ink">
              <TirzahEmblem size={22} />
              <span>TIRZAH</span>
            </p>
            <p>{t("slogan")}</p>
            <p className="text-xs">{t("account.none")}</p>
          </div>

          <div className="space-y-2.5">
            <p className="text-xs font-semibold uppercase tracking-wider text-ink">
              {t("nav.main")}
            </p>
            <ul className="space-y-1.5">
              <li>
                <Link to="/home" className="no-underline hover:underline">
                  {t("ux.landing.enter")}
                </Link>
              </li>
              <li>
                <Link to="/help" className="no-underline hover:underline">
                  {t("flow.help_now")}
                </Link>
              </li>
              <li>
                <Link to="/find" className="no-underline hover:underline">
                  {t("ux.page.find_title")}
                </Link>
              </li>
              <li>
                <Link to="/assistant" className="no-underline hover:underline">
                  {t("ux.chat.title")}
                </Link>
              </li>
              <li>
                <Link to="/about" className="no-underline hover:underline">
                  {t("nav.about")}
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-3">
            <label className="flex flex-col gap-1.5 text-xs">
              <span className="font-semibold uppercase tracking-wider text-ink">
                {t("lang.choice")}
              </span>
              <select
                className="w-fit rounded-lg border border-line/30 bg-surface-raised px-2.5 py-1.5 text-sm text-ink"
                value={lang}
                onChange={(event) => setLang(event.target.value)}
                aria-label={t("lang.choice")}
              >
                {["am", "en", "ti", "om"].map((code) => (
                  <option key={code} value={code}>
                    {t(`lang.${code}`)}
                  </option>
                ))}
              </select>
            </label>
            <div className="pt-1">
              <button
                type="button"
                className="text-btn min-h-0 text-sm text-muted"
                onClick={onWipe}
              >
                {t("action.clear")}
              </button>
            </div>
          </div>
        </div>

        <div className="mx-auto max-w-6xl border-t border-line/15 px-5 py-5 text-xs sm:px-8">
          <p>{t("quick_exit.note")}</p>
        </div>
      </footer>
    </div>
  );
}
