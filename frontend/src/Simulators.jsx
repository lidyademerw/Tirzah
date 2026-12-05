import { useCallback, useEffect, useRef, useState } from "react";
import { ussd } from "./api";
import { useTirzah } from "./App";
import { Banner } from "./components/Banner";
import { Phone } from "./components/Icons";
import PageHeader from "./components/PageHeader";

const KEYPAD = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"];

function extractDialableNumber(text) {
  if (!text) return "";
  const lines = String(text).split("\n");
  for (const line of lines) {
    const clean = line.trim();
    if (/^\+?\d[\d\s-]{2,16}$/.test(clean) && !clean.startsWith("*")) {
      return clean.replace(/[\s-]+/g, "");
    }
  }
  return "";
}

function extractValidDigits(text) {
  const digits = new Set();
  for (const line of String(text || "").split("\n")) {
    const match = line.trim().match(/^([0-9])\s+/);
    if (match) digits.add(match[1]);
  }
  return digits;
}

export default function Simulators() {
  const { t, lang } = useTirzah();
  const [ref, setRef] = useState(() => crypto.randomUUID());
  const [screen, setScreen] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [ended, setEnded] = useState(false);
  const initRef = useRef(null);

  const loadInitial = useCallback(async (sessionRef, activeLang) => {
    setBusy(true);
    setNotice("");
    try {
      const body = await ussd(sessionRef, "", activeLang);
      if (body?.text) {
        setScreen(body.text);
        setEnded(Boolean(body.end));
      }
    } catch {
      setScreen(t("error.generic"));
    } finally {
      setBusy(false);
    }
  }, [t]);

  useEffect(() => {
    const key = `${ref}:${lang}`;
    if (!initRef.current || initRef.current.key !== key) {
      initRef.current = { key };
      loadInitial(ref, lang);
    }
  }, [ref, lang, loadInitial]);

  const press = useCallback(async (key) => {
    if (busy) return;
    if (key === "*" || key === "#") {
      if (key === "#") {
        setEnded(false);
        const nextRef = crypto.randomUUID();
        initRef.current = null;
        setRef(nextRef);
      }
      return;
    }
    if (ended) {
      setNotice("Session ended. Tap New USSD session or # to redial *333#.");
      return;
    }
    const valid = extractValidDigits(screen);
    if (valid.size > 0 && !valid.has(key)) {
      setNotice(`Choose one of the listed options (${[...valid].join(", ")}).`);
      return;
    }
    setBusy(true);
    setNotice("");
    try {
      const body = await ussd(ref, key, lang);
      setScreen(body.text);
      setEnded(Boolean(body.end));
    } catch (err) {
      if (err?.status === 400) {
        setNotice("Choose one of the numbered options shown on the USSD screen.");
      } else {
        setNotice(t("error.generic"));
      }
    } finally {
      setBusy(false);
    }
  }, [busy, ended, screen, ref, lang, t]);

  function restart() {
    setEnded(false);
    setNotice("");
    initRef.current = null;
    setRef(crypto.randomUUID());
  }

  useEffect(() => {
    function onKeyDown(event) {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      if (event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement || event.target instanceof HTMLSelectElement) {
        return;
      }
      if (/^[0-9]$/.test(event.key)) {
        event.preventDefault();
        press(event.key);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [press]);

  const dialable = extractDialableNumber(screen);

  return (
    <div className="mx-auto max-w-md space-y-6">
      <PageHeader
        t={t}
        title={t("channel.ussd")}
        subtitle={t("channels.ussd_description")}
      />
      <Banner kind="info">{t("quick_exit.note")}</Banner>

      <div className="rounded-3xl border-4 border-ink bg-ink p-4 text-paper shadow-lg">
        <div className="mb-3 flex items-center justify-between text-xs text-paper/80">
          <span className="font-mono font-semibold tracking-wider">*333# · TIRZAH USSD</span>
          <span>{busy ? "Loading…" : ended ? "Ended" : "Live"}</span>
        </div>

        <div
          data-ussd-screen
          className="min-h-60 whitespace-pre-wrap rounded-2xl bg-paper p-4 font-mono text-sm leading-relaxed text-ink"
          role="status"
          aria-live="polite"
        >
          {screen || "Connecting to *333#…"}
        </div>

        {notice && (
          <p className="mt-2 rounded-xl bg-paper/15 px-3 py-1.5 text-xs text-paper" role="alert">
            {notice}
          </p>
        )}

        {dialable && !ended && (
          <a
            href={`tel:${dialable}`}
            className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white no-underline"
          >
            <Phone size={15} />
            <span>Call {dialable}</span>
          </a>
        )}

        <div className="mt-3 grid grid-cols-3 gap-2">
          {KEYPAD.map((digit) => (
            <button
              key={digit}
              type="button"
              disabled={busy}
              onClick={() => press(digit)}
              aria-label={digit === "#" ? "Redial *333#" : `Key ${digit}`}
              className="rounded-xl bg-paper py-2.5 text-base font-semibold text-ink transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              {digit}
            </button>
          ))}
        </div>

        <div className="mt-3 flex items-center justify-between gap-2">
          <button
            type="button"
            onClick={restart}
            className="w-full rounded-xl border border-paper/30 px-3 py-2 text-xs font-semibold text-paper hover:bg-paper/10"
          >
            {ended ? "New USSD session (*333#)" : "Reset *333#"}
          </button>
        </div>
      </div>

      <p className="text-xs text-muted">{t("ussd.prompt")}</p>
    </div>
  );
}
