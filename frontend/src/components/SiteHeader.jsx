import { useEffect, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { DisplayOptions } from "./DisplayOptions";
import {
  ArrowRightIcon,
  CloseIcon,
  HeartIcon,
  MenuIcon,
  MessageCircle,
  People,
  Phone,
  Pin,
  RippleMark,
  Scales,
  ShieldIcon,
  SwatchIcon,
  TelegramIcon,
} from "./Icons";
import { useOverlay } from "./Overlay";

const LANGS = [
  ["am", "lang.am"],
  ["en", "lang.en"],
  ["ti", "lang.ti"],
  ["om", "lang.om"],
];

const HELP_ITEMS = [
  { to: "/connect", title: "connect.title", description: "connect.subtitle", Icon: People },
  { to: "/assistant", title: "ux.chat.nav", description: "ux.chat.subtitle", Icon: MessageCircle },
  { to: "/find", title: "ux.page.find_title", description: "ux.page.find_subtitle", Icon: Pin },
  { to: "/legal", title: "flow.legal", description: "ux.legal.subtitle", Icon: Scales },
  { to: "/online-abuse", title: "ux.online.title", description: "ux.online.subtitle", Icon: ShieldIcon },
  { to: "/trusted-support", title: "ux.page.trusted_title", description: "ux.trusted.subtitle", Icon: HeartIcon },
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
  const headerAction = { to: "/assistant", label: t("ux.chat.title") };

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

  return (
    <header className="site-header">
      <div className="site-bar">
        <div className="flex items-center gap-4">
          <Link to="/" className="wordmark">
            <RippleMark size={24} />
            <span>TIRZAH</span>
          </Link>

          <nav className="site-nav" aria-label={t("nav.main")}>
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
            <NavLink to="/find" className="nav-link">{t("ux.page.find_title")}</NavLink>
            <NavLink to="/connect" className="nav-link">{t("connect.title")}</NavLink>
            <NavLink to="/about" className="nav-link">{t("nav.about")}</NavLink>
          </nav>
        </div>

        <div className="header-actions">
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
            aria-label="Telegram @tirzahher_bot"
            title="Telegram @tirzahher_bot"
          >
            <TelegramIcon size={17} />
          </a>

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
            <NavLink to="/find">{t("ux.page.find_title")}</NavLink>
            <NavLink to="/connect">{t("connect.title")}</NavLink>
            <NavLink to="/about">{t("nav.about")}</NavLink>
            <a
              href="https://t.me/tirzahher_bot"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 py-2 text-ink no-underline"
            >
              <TelegramIcon size={16} />
              <span>@tirzahher_bot</span>
            </a>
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
