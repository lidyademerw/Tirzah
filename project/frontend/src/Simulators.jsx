import { useEffect, useRef, useState } from "react";
import { sms, ussd } from "./api";
import { useTirzah } from "./App";
import { Banner } from "./components/Banner";
import PageHeader from "./components/PageHeader";

const SMS_WORDS = ["MENU", "HELP", "SHIELD", "MAP", "EVIDENCE", "LEGAL", "SLIP", "CIRCLE", "DIGNITY", "GUARDIAN", "WIPE", "AM", "EN"];

export default function Simulators({ mode }) {
  const { t, lang } = useTirzah();
  const [ref] = useState(() => crypto.randomUUID());
  const [screen, setScreen] = useState("");
  const [ended, setEnded] = useState(false);
  const initRef = useRef(null);

  useEffect(() => {
    if (mode !== "ussd") return undefined;
    const key = `${ref}:${lang}`;
    if (!initRef.current || initRef.current.key !== key) {
      initRef.current = {
        key,
        promise: ussd(ref, "", lang).catch(() => null),
      };
    }
    let gone = false;
    initRef.current.promise.then((body) => {
      if (!gone && body?.text) setScreen(body.text);
    });
    return () => {
      gone = true;
    };
  }, [mode, ref, lang]);

  async function press(digit) {
    if (ended) return;
    try {
      const body = await ussd(ref, digit, lang);
      setScreen(body.text);
      setEnded(Boolean(body.end));
    } catch {
      setScreen(t("error.generic"));
    }
  }

  async function keyword(word) {
    try {
      const body = await sms(ref, word, lang);
      setScreen(body.text);
      setEnded(Boolean(body.end));
    } catch {
      setScreen(t("error.generic"));
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-6">
      <PageHeader
        t={t}
        title={mode === "ussd" ? t("channel.ussd") : t("channel.sms")}
        subtitle={t("banner.fictional")}
      />
      <Banner kind="info">{t("quick_exit.note")}</Banner>
      <div className="rounded-3xl border-4 border-ink bg-ink p-4 text-paper">
        <div className="min-h-64 whitespace-pre-wrap rounded-2xl bg-paper p-4 text-sm leading-relaxed text-ink">
          {screen || "…"}
        </div>
        {mode === "ussd" ? (
          <div className="mt-3 grid grid-cols-3 gap-2">
            {["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"].map((digit) => (
              <button
                key={digit}
                type="button"
                className="rounded-xl bg-paper py-2.5 text-base font-medium text-ink"
                onClick={() => press(digit)}
              >
                {digit}
              </button>
            ))}
          </div>
        ) : (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {SMS_WORDS.map((word) => (
              <button
                key={word}
                type="button"
                className="rounded-lg bg-paper px-2.5 py-1.5 text-xs font-medium text-ink"
                onClick={() => keyword(word)}
              >
                {word}
              </button>
            ))}
          </div>
        )}
      </div>
      <p className="text-xs text-muted">{mode === "sms" ? t("sms.hint") : t("ussd.prompt")}</p>
    </div>
  );
}
