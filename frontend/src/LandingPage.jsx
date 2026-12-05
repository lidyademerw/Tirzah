import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import heroLilyImg from "./assets/hero-lily.jpg";
import { useTirzah } from "./App";
import { quickExit, wipe } from "./api";
import { DisplayOptions } from "./components/DisplayOptions";
import FloatingAssistant from "./components/FloatingAssistant";
import {
  ArrowRightIcon,
  HeartIcon,
  LockIcon,
  MessageCircle,
  People,
  Phone,
  Pin,
  Scales,
  ShieldIcon,
  SwatchIcon,
  TelegramIcon,
} from "./components/Icons";
import { useOverlay } from "./components/Overlay";
import { LanguageControl } from "./components/SiteHeader";
import { TibebBorder, TibebDivider, TibebFrame, TirzahEmblem } from "./components/Tibeb";
import { clearPlace } from "./location/placeMemory";
import { forgetTheme } from "./theme/ThemeProvider";

export default function LandingPage() {
  const { t, view, lang, strings, fresh, changeLanguage } = useTirzah();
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

  const fastPaths = [
    {
      key: "connect",
      to: "/connect",
      icon: People,
      title: t("connect.title"),
      desc: t("connect.subtitle"),
      tag: t("action.continue"),
    },
    {
      key: "find",
      to: "/find",
      icon: Pin,
      title: t("ux.page.find_title"),
      desc: t("pathway.find"),
      tag: t("nav.support"),
    },
    {
      key: "assistant",
      to: "/assistant",
      icon: MessageCircle,
      title: t("ux.chat.title"),
      desc: t("ux.chat.subtitle"),
      tag: t("ux.chat.nav"),
    },
    {
      key: "telegram",
      href: "https://t.me/tirzahher_bot",
      icon: TelegramIcon,
      title: "@tirzahher_bot",
      desc: t("channels.telegram_body"),
      tag: "Telegram",
    },
  ];

  const pillars = [
    {
      num: "01",
      icon: ShieldIcon,
      title: t("pillar.protection"),
      desc: t("ux.pillar.protection_short"),
      to: "/find",
      cta: t("ux.page.find_title"),
    },
    {
      num: "02",
      icon: Scales,
      title: t("pillar.justice"),
      desc: t("ux.pillar.justice_short"),
      to: "/legal",
      cta: t("flow.legal"),
    },
    {
      num: "03",
      icon: HeartIcon,
      title: t("pillar.recovery"),
      desc: t("ux.pillar.recovery_short"),
      to: "/connect",
      cta: t("connect.title"),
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
    <div className="landing-page has-assistant-fab flex min-h-screen flex-col overflow-x-clip">
      <a
        href="#landing-main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-2 focus:z-50 focus:rounded-lg focus:bg-raised focus:px-3 focus:py-2"
      >
        {t("action.continue")}
      </a>

      {/* Focused Editorial Header */}
      <header className="landing-header sticky top-0 z-30 border-b border-line/15 bg-raised">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
          <div className="flex items-center gap-8">
            <Link to="/" className="wordmark">
              <TirzahEmblem size={26} />
              <span>TIRZAH</span>
            </Link>

            <nav className="hidden items-center gap-6 text-sm md:flex" aria-label={t("nav.main")}>
              <Link to="/help" className="text-muted no-underline transition-colors hover:text-ink">
                {t("flow.help_now")}
              </Link>
              <Link to="/find" className="text-muted no-underline transition-colors hover:text-ink">
                {t("ux.page.find_title")}
              </Link>
              <Link to="/connect" className="text-muted no-underline transition-colors hover:text-ink">
                {t("connect.title")}
              </Link>
              <Link to="/legal" className="text-muted no-underline transition-colors hover:text-ink">
                {t("flow.legal")}
              </Link>
              <Link to="/about" className="text-muted no-underline transition-colors hover:text-ink">
                {t("nav.about")}
              </Link>
            </nav>
          </div>

          <div className="flex items-center gap-2 sm:gap-2.5">
            <Link
              to="/ussd"
              className="icon-btn hidden sm:inline-flex"
              aria-label="Open USSD *333#"
              title="USSD *333#"
            >
              <Phone size={17} />
            </Link>

            <a
              href="https://t.me/tirzahher_bot"
              target="_blank"
              rel="noopener noreferrer"
              className="icon-btn hidden sm:inline-flex"
              aria-label="Open @tirzahher_bot on Telegram"
              title="@tirzahher_bot"
            >
              <TelegramIcon size={17} />
            </a>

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
        {/* SECTION A — HERO & DIRECT ACCESS GRID */}
        <section className="mx-auto max-w-6xl px-5 pb-14 pt-8 sm:px-8 sm:pb-20 sm:pt-12">
          <div className="grid items-center gap-10 lg:grid-cols-12 lg:gap-12">
            <div className="space-y-6 lg:col-span-7">
              <div className="flex items-center gap-3.5">
                <TibebBorder className="w-12 shrink-0" />
                <p className="text-xs font-medium uppercase tracking-[0.2em] text-muted">
                  {t("ux.landing.kicker")}
                </p>
              </div>

              <h1 className="landing-hero-title">
                {t("ux.landing.hero_title")}
              </h1>

              <p className="max-w-xl text-base leading-relaxed text-muted sm:text-lg">
                {t("ux.landing.hero_body")}
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Link to="/help" className="btn btn-primary gap-2 px-6 py-3 text-base">
                  <Phone size={17} />
                  <span>{t("flow.help_now")}</span>
                </Link>
                <Link to="/connect" className="btn btn-ghost gap-2 px-6 py-3 text-base">
                  <People size={17} />
                  <span>{t("connect.title")}</span>
                </Link>
                <a
                  href="https://t.me/tirzahher_bot"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn btn-ghost gap-2 px-5 py-3 text-base"
                >
                  <TelegramIcon size={17} />
                  <span>@tirzahher_bot</span>
                </a>
              </div>

              <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted">
                <span className="inline-flex items-center gap-1.5">
                  <LockIcon size={13} />
                  <span>{t("home.trust")}</span>
                </span>
                <span aria-hidden="true">·</span>
                <Link to="/home" className="font-semibold text-link underline underline-offset-4">
                  {t("ux.landing.enter")}
                </Link>
              </div>
            </div>

            <div className="lg:col-span-5">
              <div className="landing-photo-halo mx-auto max-w-md lg:max-w-none">
                <div className="landing-lily-stage aspect-[4/4.3]">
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

          {/* Four essential paths directly visible on first visit */}
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {fastPaths.map((item) => {
              const Icon = item.icon;
              const inner = (
                <>
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex h-10 w-10 items-center justify-center rounded-[10px] bg-surface text-ink">
                      <Icon size={19} />
                    </span>
                    <span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-muted">
                      {item.tag}
                    </span>
                  </div>
                  <div className="mt-4 space-y-1.5">
                    <h2 className="font-display text-xl text-ink">{item.title}</h2>
                    <p className="text-xs leading-relaxed text-muted sm:text-sm">{item.desc}</p>
                  </div>
                  <div className="mt-4 flex items-center gap-1.5 text-xs font-semibold text-link">
                    <span>{t("action.continue")}</span>
                    <ArrowRightIcon size={14} className="transition-transform group-hover:translate-x-0.5" />
                  </div>
                </>
              );

              if (item.href) {
                return (
                  <a
                    key={item.key}
                    href={item.href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="card-interactive group flex flex-col justify-between p-5 text-ink no-underline"
                  >
                    {inner}
                  </a>
                );
              }

              return (
                <Link
                  key={item.key}
                  to={item.to}
                  className="card-interactive group flex flex-col justify-between p-5 text-ink no-underline"
                >
                  {inner}
                </Link>
              );
            })}
          </div>
        </section>

        <div className="mx-auto max-w-6xl px-5 sm:px-8">
          <TibebDivider />
        </div>

        {/* SECTION B — PROTECTION, JUSTICE & RECOVERY */}
        <section id="support" className="mx-auto max-w-6xl px-5 py-14 sm:px-8 sm:py-20">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="max-w-2xl space-y-3">
              <p className="text-xs font-medium uppercase tracking-[0.2em] text-muted">
                {t("ux.pillars.heading")}
              </p>
              <h2 className="landing-section-title">
                {t("ux.landing.statement_title")}
              </h2>
            </div>
            <Link to="/home" className="btn btn-ghost text-sm">
              <span>{t("ux.landing.enter")}</span>
              <ArrowRightIcon size={15} />
            </Link>
          </div>

          <div className="mt-10 grid gap-5 md:grid-cols-3">
            {pillars.map((pillar) => {
              const Icon = pillar.icon;
              return (
                <Link
                  key={pillar.num}
                  to={pillar.to}
                  className="card-interactive group flex flex-col justify-between p-6 text-ink no-underline"
                >
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="inline-flex h-10 w-10 items-center justify-center rounded-[10px] bg-surface text-ink">
                        <Icon size={19} />
                      </span>
                      <span className="font-display text-2xl text-muted" aria-hidden="true">
                        {pillar.num}
                      </span>
                    </div>
                    <h3 className="font-display text-2xl text-ink">
                      {pillar.title}
                    </h3>
                    <p className="text-sm leading-relaxed text-muted">
                      {pillar.desc}
                    </p>
                  </div>
                  <div className="mt-5 flex items-center gap-1.5 border-t border-line/15 pt-4 text-sm font-semibold text-link">
                    <span>{pillar.cta}</span>
                    <ArrowRightIcon size={15} className="transition-transform group-hover:translate-x-0.5" />
                  </div>
                </Link>
              );
            })}
          </div>
        </section>

        <div className="mx-auto max-w-6xl px-5 sm:px-8">
          <TibebDivider />
        </div>

        {/* SECTION C — SURVIVOR-CENTERED DESIGN & PRIVATE ACCESS */}
        <section id="safety" className="mx-auto max-w-6xl px-5 py-14 sm:px-8 sm:py-20">
          <div className="grid items-start gap-10 lg:grid-cols-12 lg:gap-14">
            <div className="space-y-5 lg:col-span-5">
              <div className="flex items-center gap-3">
                <TirzahEmblem size={24} className="shrink-0 text-ink" />
                <p className="text-xs font-medium uppercase tracking-[0.2em] text-muted">
                  {t("ux.landing.identity_kicker")}
                </p>
              </div>

              <h2 className="landing-section-title">
                {t("ux.landing.identity_title")}
              </h2>

              <p className="text-base leading-relaxed text-ink/90">
                {t("ux.landing.identity_body")}
              </p>

              <p className="text-sm leading-relaxed text-muted">
                {t("ux.landing.identity_detail")}
              </p>
            </div>

            <div className="grid gap-4 sm:grid-cols-2 lg:col-span-7">
              {identityFacts.map((fact) => (
                <article key={fact.label} className="card space-y-2 p-5">
                  <h3 className="text-base font-semibold text-ink">{fact.label}</h3>
                  <p className="text-sm leading-relaxed text-muted">{fact.value}</p>
                </article>
              ))}
              <a
                href="https://t.me/tirzahher_bot"
                target="_blank"
                rel="noopener noreferrer"
                className="card-interactive flex flex-col justify-between p-5 text-ink no-underline"
              >
                <div className="space-y-2">
                  <div className="flex items-center gap-2 text-ink">
                    <TelegramIcon size={18} />
                    <h3 className="text-base font-semibold">@tirzahher_bot</h3>
                  </div>
                  <p className="text-sm leading-relaxed text-muted">{t("channels.telegram_body")}</p>
                </div>
                <span className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-link">
                  <span>Telegram</span>
                  <ArrowRightIcon size={15} />
                </span>
              </a>
            </div>
          </div>
        </section>

        {/* SECTION D — START NOW */}
        <section className="mx-auto max-w-6xl px-5 pb-16 sm:px-8 sm:pb-24">
          <TibebFrame className="landing-welcome-card">
            <div className="mx-auto max-w-2xl space-y-5 py-4 text-center sm:py-7">
              <p className="text-xs font-medium uppercase tracking-[0.2em] text-muted">
                {t("ux.landing.invite_kicker")}
              </p>

              <h2 className="landing-section-title">
                {t("ux.landing.invite_title")}
              </h2>

              <p className="text-base leading-relaxed text-muted">
                {t("ux.landing.invite_body")}
              </p>

              <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
                <Link to="/home" className="btn btn-primary gap-2 px-7 py-3 text-base">
                  <span>{t("ux.landing.enter")}</span>
                  <ArrowRightIcon size={17} />
                </Link>
                <Link to="/connect" className="btn btn-ghost px-6 py-3 text-base">
                  {t("connect.title")}
                </Link>
                <a
                  href="https://t.me/tirzahher_bot"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn btn-ghost inline-flex items-center gap-2 px-5 py-3 text-base"
                >
                  <TelegramIcon size={17} />
                  <span>@tirzahher_bot</span>
                </a>
              </div>
            </div>
          </TibebFrame>
        </section>
      </main>

      {/* SECTION E — FOOTER */}
      <footer className="border-t border-line/20 bg-surface text-sm text-muted">
        <TibebBorder />
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-10 sm:grid-cols-3 sm:px-8">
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
                <Link to="/help" className="no-underline hover:underline">
                  {t("flow.help_now")}
                </Link>
              </li>
              <li>
                <Link to="/connect" className="no-underline hover:underline">
                  {t("connect.title")}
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
                <Link to="/legal" className="no-underline hover:underline">
                  {t("flow.legal")}
                </Link>
              </li>
              <li>
                <a
                  href="https://t.me/tirzahher_bot"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="no-underline hover:underline"
                >
                  Telegram @tirzahher_bot
                </a>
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

      <FloatingAssistant t={t} lang={lang} strings={strings} />
    </div>
  );
}
