import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useEffect, useState } from "react";
import { emergencyContact, quickExit, wipe } from "./api";
import { fill } from "./location/labels";
import { clearPlace } from "./location/placeMemory";
import { useTirzah } from "./App";
import { forgetTheme } from "./theme/ThemeProvider";
import SiteHeader from "./components/SiteHeader";
import FloatingAssistant from "./components/FloatingAssistant";
import { TibebBorder, TirzahEmblem } from "./components/Tibeb";

const ASSISTANT_ROUTES = new Set([
  "/home",
  "/online-abuse",
  "/helping-someone",
  "/legal",
  "/evidence",
  "/trusted-support",
  "/about",
  "/privacy",
]);

export default function Shell({ children }) {
  const { t, view, lang, strings, fresh, changeLanguage } = useTirzah();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [danger, setDanger] = useState(null);
  const assistantVisible = ASSISTANT_ROUTES.has(pathname);

  useEffect(() => {
    emergencyContact()
      .then((row) => setDanger(row?.number ? row : null))
      .catch(() => setDanger(null));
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
      // A failed request still drops the id held in this tab.
    }
    sessionStorage.removeItem("tirzah_session");
    sessionStorage.removeItem("tirzah_seeker_token");
    sessionStorage.removeItem("tirzah_connect_desk");
    sessionStorage.removeItem("tirzah_connect_admin");
    sessionStorage.removeItem("tirzah_volunteer_token");
    sessionStorage.removeItem("tirzah_vol_access");
    sessionStorage.removeItem("tirzah_vol_refresh");
    sessionStorage.removeItem("tirzah_adm_access");
    sessionStorage.removeItem("tirzah_adm_refresh");
    sessionStorage.removeItem("tirzah_role");
    sessionStorage.removeItem("tirzah_role_kind");
    clearPlace();
    forgetTheme();
    await fresh();
    navigate("/");
  }

  async function setLang(next) {
    await changeLanguage(next);
  }

  return (
    <div className="flex min-h-screen flex-col">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-2 focus:z-50 focus:rounded-lg focus:bg-raised focus:px-3 focus:py-2"
      >
        {t("action.continue")}
      </a>

      <SiteHeader
        t={t}
        lang={lang}
        setLang={setLang}
        onExit={() => quickExit(view?.session_id)}
        onWipe={onWipe}
      />

      {danger && (
        <p className="danger-strip">
          <a href={`tel:${danger.number}`} className="font-medium no-underline hover:underline">
            {fill(t("speed.danger"), { label: danger.label, number: danger.number })}
          </a>
        </p>
      )}

      <main id="content" className={`mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:px-6 sm:py-12 ${assistantVisible ? "has-assistant-fab" : ""}`}>
        {children || <Outlet />}
      </main>

      {assistantVisible && <FloatingAssistant t={t} lang={lang} strings={strings} />}

      <footer className="border-t border-line/20 bg-surface/60 text-sm text-muted">
        <TibebBorder />
        <div className="mx-auto grid max-w-5xl gap-8 px-4 py-10 sm:grid-cols-3 sm:px-6">
          <div className="space-y-2">
            <p className="flex items-center gap-2 font-display text-xl text-ink">
              <TirzahEmblem size={22} />
              <span>TIRZAH</span>
            </p>
            <p>{t("slogan")}</p>
            <p className="text-xs">{t("account.none")}</p>
            <label className="flex items-center gap-2 pt-2 text-xs">
              <span>{t("lang.choice")}</span>
              <select
                className="rounded-lg border border-line/30 bg-surface-raised px-2 py-1.5 text-ink"
                value={lang}
                onChange={(event) => setLang(event.target.value)}
                aria-label={t("lang.choice")}
              >
                {["am", "en", "ti", "om"].map((code) => (
                  <option key={code} value={code}>{t(`lang.${code}`)}</option>
                ))}
              </select>
            </label>
          </div>

          <div className="space-y-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-ink">{t("ux.footer.support")}</p>
            <ul className="space-y-1.5">
              <li><Link to="/assistant" className="no-underline hover:underline">{t("ux.chat.title")}</Link></li>
              <li><Link to="/find" className="no-underline hover:underline">{t("ux.page.find_title")}</Link></li>
              <li><Link to="/legal" className="no-underline hover:underline">{t("flow.legal")}</Link></li>
              <li><Link to="/evidence" className="no-underline hover:underline">{t("ux.page.evidence_title")}</Link></li>
              <li><Link to="/trusted-support" className="no-underline hover:underline">{t("ux.page.trusted_title")}</Link></li>
              <li><Link to="/referral" className="no-underline hover:underline">{t("flow.referral")}</Link></li>
            </ul>
          </div>

          <div className="space-y-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-ink">{t("ux.footer.more")}</p>
            <ul className="space-y-1.5">
              <li><Link to="/about" className="no-underline hover:underline">{t("nav.about")}</Link></li>
              <li><Link to="/privacy" className="no-underline hover:underline">{t("privacy.title")}</Link></li>
              <li><Link to="/connect" className="no-underline hover:underline">{t("connect.title")}</Link></li>
              <li><Link to="/channels" className="no-underline hover:underline">{t("channels.title")}</Link></li>
              <li><Link to="/home#choose-role" className="no-underline hover:underline">{t("enter.title")}</Link></li>
              <li>
                <button type="button" className="text-btn min-h-0 text-sm text-muted" onClick={onWipe}>
                  {t("action.clear")}
                </button>
              </li>
            </ul>
          </div>
        </div>
        <div className="mx-auto max-w-5xl border-t border-line/15 px-4 py-5 text-xs sm:px-6">
          <p>{t("quick_exit.note")}</p>
        </div>
      </footer>
    </div>
  );
}
