import { useEffect, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { DisplayOptions } from "./DisplayOptions";
import {
  ArrowRightIcon,
  CloseIcon,
  FileTextIcon,
  HeartIcon,
  MenuIcon,
  MessageCircle,
  People,
  Phone,
  Pin,
  RippleMark,
  Scales,
  SwatchIcon,
} from "./Icons";
import { useOverlay } from "./Overlay";

const LANGS = [
  ["am", "lang.am"],
  ["en", "lang.en"],
  ["ti", "lang.ti"],
  ["om", "lang.om"],
];

const HELP_ITEMS = [
  { to: "/assistant", title: "ux.chat.nav", description: "ux.chat.subtitle", Icon: MessageCircle },
  { to: "/find", title: "ux.page.find_title", description: "ux.page.find_subtitle", Icon: Pin },
  { to: "/legal", title: "flow.legal", description: "ux.legal.subtitle", Icon: Scales },
  { to: "/evidence", title: "ux.page.evidence_title", description: "ux.evidence.subtitle", Icon: FileTextIcon },
  { to: "/trusted-support", title: "ux.page.trusted_title", description: "ux.trusted.subtitle", Icon: HeartIcon },
  { to: "/referral", title: "flow.referral", description: "ux.referral.intro_body", Icon: People },
];

export function LanguageControl({ t, lang, setLang }) {
  const [open, setOpen] = useState(false);
  const panel = useOverlay(open, () => setOpen(false));

  useEffect(() => {
    function onPointer(event) {
      const target = event.target;
      if (!(target instanceof Element)) return;
      if (!target.closest("[data-lang]")) setOpen(false);
    }
    document.addEventListener("mousedown", onPointer);
    return () => document.removeEventListener("mousedown", onPointer);
  }, []);

  function choose(code) {
    setLang(code);
    setOpen(false);
  }

  function onKey(event) {
    const index = LANGS.findIndex(([code]) => code === lang);
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      choose(LANGS[(index + step + LANGS.length) % LANGS.length][0]);
      setOpen(true);
    }
    if (event.key === "Escape") setOpen(false);
  }

  return (
    <div className="overlay-anchor" data-lang>
      <button
        type="button"
        className="lang-btn"
        data-overlay-trigger
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={t("lang.choice")}
        onClick={() => setOpen((value) => !value)}
        onKeyDown={onKey}
      >
        {t(`lang.${lang}_short`)}
      </button>
      {open && (
        <div
          ref={panel}
          className="header-pop lang-menu"
          role="listbox"
          aria-label={t("lang.choice")}
          data-overlay
          tabIndex={-1}
        >
          {LANGS.map(([code, key]) => (
            <button
              key={code}
              type="button"
              role="option"
              aria-selected={lang === code}
              onClick={() => choose(code)}
            >
              {t(key)}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function SiteHeader({ t, lang, setLang, onExit, onWipe }) {
  const [display, setDisplay] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [mobileHelpOpen, setMobileHelpOpen] = useState(false);
  const displayPanel = useOverlay(display, () => setDisplay(false));
  const helpPanel = useOverlay(helpOpen, () => setHelpOpen(false));
  const { pathname } = useLocation();
  const roleKind = sessionStorage.getItem("tirzah_role_kind");
  const staffArea = ["/admin", "/volunteer", "/volunteer/apply", "/connect/apply", "/connect/desk", "/connect/admin", "/staff"]
    .some((path) => pathname === path || pathname.startsWith(`${path}/`));
  const adminArea = roleKind === "admin" && (pathname.startsWith("/admin") || pathname === "/staff");

  useEffect(() => {
    setMenuOpen(false);
    setMobileHelpOpen(false);
    setDisplay(false);
    setHelpOpen(false);
  }, [pathname]);

  useEffect(() => {
    function onPointer(event) {
      const target = event.target;
      if (!(target instanceof Element)) return;
      if (!target.closest("[data-overlay], [data-overlay-trigger]")) {
        setDisplay(false);
      }
      if (!target.closest("[data-help-menu]")) {
        setHelpOpen(false);
      }
    }
    document.addEventListener("mousedown", onPointer);
    return () => document.removeEventListener("mousedown", onPointer);
  }, []);

  const navItems = adminArea
    ? [
        { to: "/admin", label: t("admin.nav_overview"), end: true },
        { to: "/staff", label: t("nav.staff") },
      ]
    : [
        { to: "/home", label: t("action.home"), end: true },
        { to: "/help", label: t("nav.help") },
        { to: "/find", label: t("nav.support") },
        { to: "/assistant", label: t("ux.chat.nav") },
        { to: "/about", label: t("nav.about") },
      ]

  let headerAction = { to: "/home#choose-role", label: t("enter.title") };
  if (staffArea) {
    if (pathname.startsWith("/admin")) {
      headerAction = { to: "/admin", label: t("nav.dashboard") };
    } else if (pathname.startsWith("/volunteer")) {
      headerAction = { to: "/volunteer", label: t("nav.dashboard") };
    } else if (pathname.startsWith("/connect/admin")) {
      headerAction = { to: "/connect/admin", label: t("nav.dashboard") };
    } else if (pathname.startsWith("/connect/desk")) {
      headerAction = { to: "/connect/desk", label: t("nav.dashboard") };
    } else if (pathname.startsWith("/connect/apply")) {
      headerAction = { to: "/connect", label: t("connect.title") };
    } else if (pathname.startsWith("/staff")) {
      headerAction = { to: "/admin", label: t("nav.dashboard") };
    }
  } else if (roleKind === "user") {
    headerAction = { to: "/me", label: t("nav.dashboard") };
  } else if (roleKind === "volunteer") {
    headerAction = { to: "/volunteer", label: t("nav.dashboard") };
  } else if (roleKind === "admin") {
    headerAction = { to: "/admin", label: t("nav.dashboard") };
  }

  return (
    <header className="site-header">
      <div className="site-bar">
        <div className="flex items-center gap-4">
          <Link to="/" className="wordmark">
            <RippleMark size={24} />
            <span>TIRZAH</span>
          </Link>

          <nav className="site-nav" aria-label={t("nav.main")}>
            {adminArea ? (
              navItems.map((item) => (
                <NavLink key={item.to} to={item.to} end={item.end} className="nav-link">
                  {item.label}
                </NavLink>
              ))
            ) : staffArea ? (
              navItems.map((item) => (
                <NavLink key={item.to} to={item.to} end={item.end} className="nav-link">
                  {item.label}
                </NavLink>
              ))
            ) : (
              <>
                <NavLink to="/home" end className="nav-link">{t("action.home")}</NavLink>
                <button
                  type="button"
                  className={`nav-link get-help-trigger ${pathname === "/help" || pathname === "/channels" || HELP_ITEMS.some((item) => pathname === item.to || pathname.startsWith(`${item.to}/`)) ? "get-help-active" : ""}`}
                  aria-haspopup="dialog"
                  aria-expanded={helpOpen}
                  aria-label={t("nav.help")}
                  onClick={() => setHelpOpen((open) => !open)}
                  data-help-menu
                >
                  <span>{t("nav.help")}</span>
                  <ArrowRightIcon size={13} className="get-help-chevron" />
                </button>
                {helpOpen && (
                  <div
                    ref={helpPanel}
                    className="header-pop get-help-pop"
                    role="dialog"
                    aria-label={t("nav.help")}
                    tabIndex={-1}
                    data-help-menu
                  >
                    <Link to="/help" className="get-help-urgent">
                      <span className="get-help-urgent-icon"><Phone size={19} /></span>
                      <span className="get-help-urgent-copy">
                        <strong>{t("flow.help_now")}</strong>
                        <span>{t("emergency.body")}</span>
                      </span>
                      <ArrowRightIcon size={16} />
                    </Link>
                    <div className="get-help-grid">
                      {HELP_ITEMS.map(({ to, title, description, Icon }) => (
                        <NavLink key={to} to={to} className="get-help-item">
                          <span className="get-help-item-icon"><Icon size={18} /></span>
                          <span className="get-help-item-copy">
                            <strong>{t(title)}</strong>
                            <span>{t(description)}</span>
                          </span>
                        </NavLink>
                      ))}
                    </div>
                    <div className="get-help-channels">
                      <Link to="/channels">
                        {t("channels.title")}
                        <ArrowRightIcon size={14} />
                      </Link>
                    </div>
                  </div>
                )}
                <NavLink to="/connect" className="nav-link">{t("connect.title")}</NavLink>
                <NavLink to="/about" className="nav-link">{t("nav.about")}</NavLink>
              </>
            )}
          </nav>
        </div>

        <div className="header-actions">
          <LanguageControl t={t} lang={lang} setLang={setLang} />

          <div className="overlay-anchor hidden sm:block">
            <button
              type="button"
              className="icon-btn"
              data-overlay-trigger
              aria-label={t("settings.title")}
              title={t("settings.title")}
              aria-expanded={display}
              aria-haspopup="dialog"
              onClick={() => setDisplay((open) => !open)}
            >
              <SwatchIcon />
            </button>
            {display && (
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
            onClick={onExit}
            title={t("quick_exit.note")}
          >
            {t("action.quick_exit")}
          </button>

          <Link to={headerAction.to} className="header-cta hidden sm:inline-flex">
            {headerAction.label}
          </Link>

          <button
            type="button"
            className="mobile-menu-btn"
            aria-label={menuOpen ? t("settings.close") : t("nav.menu")}
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
          >
            {menuOpen ? <CloseIcon /> : <MenuIcon />}
          </button>
        </div>
      </div>

      {/* Dedicated mobile quick-action row so both buttons fit cleanly with zero overflow */}
      <div className="grid grid-cols-2 gap-2 border-t border-line/15 px-3 py-2 sm:hidden">
        <button
          type="button"
          className="exit-btn w-full"
          onClick={onExit}
          title={t("quick_exit.note")}
        >
          {t("action.quick_exit")}
        </button>
        <Link to={headerAction.to} className="header-cta w-full">
          {headerAction.label}
        </Link>
      </div>

      {menuOpen && (
        <div className="mobile-drawer">
          {staffArea ? (
            <nav className="mobile-drawer-links" aria-label={t("nav.main")}>
              {navItems.map((item) => (
                <NavLink key={item.to} to={item.to} end={item.end}>{item.label}</NavLink>
              ))}
            </nav>
          ) : (
            <>
              <nav className="mobile-drawer-links" aria-label={t("nav.main")}>
                <NavLink to="/home" end>{t("action.home")}</NavLink>
                <button
                  type="button"
                  className="mobile-get-help-trigger"
                  aria-expanded={mobileHelpOpen}
                  aria-controls="mobile-get-help-menu"
                  onClick={() => setMobileHelpOpen((open) => !open)}
                >
                  <span>{t("nav.help")}</span>
                  <ArrowRightIcon size={15} className={mobileHelpOpen ? "rotate-90" : ""} />
                </button>
                <NavLink to="/connect">{t("connect.title")}</NavLink>
                <NavLink to="/about">{t("nav.about")}</NavLink>
              </nav>
              {mobileHelpOpen && (
                <section id="mobile-get-help-menu" className="mobile-get-help-menu" aria-label={t("nav.help")}>
                  <Link to="/help" className="get-help-urgent">
                    <span className="get-help-urgent-icon"><Phone size={18} /></span>
                    <span className="get-help-urgent-copy">
                      <strong>{t("flow.help_now")}</strong>
                      <span>{t("emergency.body")}</span>
                    </span>
                    <ArrowRightIcon size={15} />
                  </Link>
                  <nav className="mobile-get-help-items" aria-label={t("nav.help")}>
                    {HELP_ITEMS.map(({ to, title, description, Icon }) => (
                      <NavLink key={to} to={to}>
                        <Icon size={17} />
                        <span><strong>{t(title)}</strong><small>{t(description)}</small></span>
                      </NavLink>
                    ))}
                  </nav>
                  <Link to="/channels" className="mobile-channels-link">{t("channels.title")}</Link>
                </section>
              )}
            </>
          )}

          <div className="mt-4 border-t border-line/20 pt-4">
            <DisplayOptions t={t} />
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-line/20 pt-3">
              <button type="button" className="text-btn text-sm" onClick={onWipe}>
                {t("action.clear")}
              </button>
              <p className="text-xs text-muted">{t("account.none")}</p>
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
