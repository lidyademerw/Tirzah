import { createContext, lazy, Suspense, useContext, useEffect, useMemo, useState } from "react";
import { Outlet, Route, Routes } from "react-router-dom";
import amLocal from "../../shared/locales/am.json";
import enLocal from "../../shared/locales/en.json";
import omLocal from "../../shared/locales/om.json";
import tiLocal from "../../shared/locales/ti.json";
import { act, createSession, locales, meta, readSession } from "./api";
import Home from "./Home";
import LandingPage from "./LandingPage";
import Shell from "./Shell";

const LOCAL_STRINGS = {
  am: amLocal,
  en: enLocal,
  ti: tiLocal,
  om: omLocal,
};

const AboutPage = lazy(() => import("./AboutPage"));
const AccessChannelsPage = lazy(() => import("./AccessChannelsPage"));
const ConnectDesk = lazy(() => import("./ConnectDesk"));
const ConnectChatPage = lazy(() => import("./ConnectChatPage"));
const ConnectVolunteerPage = lazy(() => import("./ConnectVolunteerPage"));
const ConnectAdminPage = lazy(() => import("./ConnectAdminPage"));
const EnterPage = lazy(() => import("./EnterPage"));
const RoleHome = lazy(() => import("./RoleHome"));
const ConnectPage = lazy(() => import("./ConnectPage"));
const DesignPage = lazy(() => import("./DesignPage"));
const EvidenceGuide = lazy(() => import("./EvidenceGuide"));
const FindHelp = lazy(() => import("./FindHelp"));
const Flow = lazy(() => import("./Flow"));
const HelpNow = lazy(() => import("./HelpNow"));
const HelpingSomeone = lazy(() => import("./HelpingSomeone"));
const LegalSupport = lazy(() => import("./LegalSupport"));
const OnlineAbuse = lazy(() => import("./OnlineAbuse"));
const ReferralPage = lazy(() => import("./ReferralPage"));
const Simulators = lazy(() => import("./Simulators"));
const StaffPage = lazy(() => import("./StaffPage"));
const TalkToTirzah = lazy(() => import("./TalkToTirzah"));
const TrustedSupport = lazy(() => import("./TrustedSupport"));

const TirzahContext = createContext(null);

// StrictMode runs effects twice. One shared boot keeps a single session.
let bootPromise = null;

function bootSession() {
  if (!bootPromise) {
    bootPromise = (async () => {
      const [am, en, ti, om, about] = await Promise.all([
        locales("am").catch(() => ({})),
        locales("en").catch(() => ({})),
        locales("ti").catch(() => ({})),
        locales("om").catch(() => ({})),
        meta().catch(() => null),
      ]);
      const existing = sessionStorage.getItem(SESSION_KEY);
      let next = null;
      if (existing) {
        try {
          next = await readSession(existing);
        } catch {
          sessionStorage.removeItem(SESSION_KEY);
        }
      }
      if (!next) {
        next = await createSession("am");
        sessionStorage.setItem(SESSION_KEY, next.session_id);
      }
      return { am, en, ti, om, about, next };
    })();
  }
  return bootPromise;
}

export function useTirzah() {
  return useContext(TirzahContext);
}

const SESSION_KEY = "tirzah_session";

export default function App() {
  const [strings, setStrings] = useState(LOCAL_STRINGS);
  const [info, setInfo] = useState(null);
  const [view, setView] = useState(null);
  const [error, setError] = useState("");
  const [languageOverride, setLanguageOverride] = useState(null);
  const [queuedLanguage, setQueuedLanguage] = useState(null);

  const lang = languageOverride || view?.lang || "am";

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    let gone = false;
    bootSession()
      .then(({ am, en, ti, om, about, next }) => {
        if (gone) return;
        setStrings({
          am: { ...amLocal, ...am },
          en: { ...enLocal, ...en },
          ti: { ...tiLocal, ...ti },
          om: { ...omLocal, ...om },
        });
        setInfo(about);
        setView(next);
      })
      .catch(() => {
        if (!gone) setError("error.generic");
      });
    return () => {
      gone = true;
    };
  }, []);

  useEffect(() => {
    if (!queuedLanguage || !view?.session_id) return undefined;
    const language = queuedLanguage;
    let active = true;

    if (view.lang === language) {
      setQueuedLanguage(null);
      setLanguageOverride((current) => (current === language ? null : current));
      return undefined;
    }

    act(view.session_id, { type: "set_lang", lang: language })
      .then((next) => {
        if (!active) return;
        setView(next);
        setQueuedLanguage(null);
        setLanguageOverride((current) => (current === language ? null : current));
      })
      .catch(() => {
        if (!active) return;
        setError("error.generic");
        setQueuedLanguage(null);
      });

    return () => {
      active = false;
    };
  }, [queuedLanguage, view?.lang, view?.session_id]);

  const api = useMemo(
    () => ({
      async send(action) {
        setError("");
        const id = view?.session_id || sessionStorage.getItem(SESSION_KEY);
        try {
          const next = await act(id, action);
          setView(next);
          return next;
        } catch {
          setError("error.generic");
          return null;
        }
      },
      async changeLanguage(nextLanguage) {
        setError("");
        setLanguageOverride(nextLanguage);
        if (!view?.session_id) {
          setQueuedLanguage(nextLanguage);
          return null;
        }

        setQueuedLanguage(null);
        try {
          const next = await act(view.session_id, { type: "set_lang", lang: nextLanguage });
          setView(next);
          setLanguageOverride((current) => (current === nextLanguage ? null : current));
          return next;
        } catch {
          setError("error.generic");
          return null;
        }
      },
      async fresh() {
        const next = await createSession(lang);
        sessionStorage.setItem(SESSION_KEY, next.session_id);
        setView(next);
        return next;
      },
      t(key) {
        return strings?.[lang]?.[key] || strings?.en?.[key] || strings?.am?.[key] || key;
      },
    }),
    [view, lang, strings],
  );

  const value = { strings, info, view, setView, lang, error, ...api };

  return (
    <TirzahContext.Provider value={value}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route
          element={
            <Shell>
              <Suspense fallback={null}>
                <Outlet />
              </Suspense>
            </Shell>
          }
        >
          <Route path="/home" element={<Home />} />
          <Route path="/help" element={<HelpNow />} />
            <Route path="/assistant" element={<TalkToTirzah />} />
            <Route path="/online-abuse" element={<OnlineAbuse />} />
            <Route path="/helping-someone" element={<HelpingSomeone />} />
            <Route path="/find" element={<FindHelp />} />
            <Route path="/legal" element={<LegalSupport />} />
            <Route path="/evidence" element={<EvidenceGuide />} />
            <Route path="/trusted-support" element={<TrustedSupport />} />
            <Route path="/referral" element={<ReferralPage />} />
            <Route path="/about" element={<AboutPage />} />
            <Route path="/privacy" element={<AboutPage />} />
            <Route path="/channels" element={<AccessChannelsPage />} />
            <Route path="/enter" element={<EnterPage />} />
            <Route path="/me" element={<RoleHome mode="user" />} />
            <Route path="/volunteer" element={<RoleHome mode="volunteer" />} />
            <Route path="/volunteer/apply" element={<RoleHome mode="apply" />} />
            <Route path="/volunteer/sign-in" element={<RoleHome mode="volunteer-sign-in" />} />
            <Route path="/admin" element={<RoleHome mode="admin" />} />
            <Route path="/connect" element={<ConnectPage />} />
            <Route path="/connect/chat/:id" element={<ConnectChatPage />} />
            <Route path="/connect/volunteer" element={<ConnectVolunteerPage />} />
            <Route path="/connect/admin" element={<ConnectAdminPage />} />
            <Route path="/connect/apply" element={<ConnectVolunteerPage />} />
            <Route path="/connect/desk" element={<ConnectDesk mode="desk" />} />
            <Route path="/connect/admin-legacy" element={<ConnectDesk mode="admin" />} />
            <Route path="/staff" element={<StaffPage />} />
            <Route path="/design" element={<DesignPage />} />
          <Route path="/flow" element={<Flow />} />
          <Route path="/ussd" element={<Simulators mode="ussd" />} />
          <Route path="/sms" element={<Simulators mode="sms" />} />
        </Route>
      </Routes>
    </TirzahContext.Provider>
  );
}
