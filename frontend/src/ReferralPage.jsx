import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { wipe } from "./api";
import { useTirzah } from "./App";
import { Button } from "./components/Button";
import PageHeader from "./components/PageHeader";
import { ReferralTicket } from "./components/ReferralTicket";
import { forgetTheme } from "./theme/ThemeProvider";

function linesFrom(view, t) {
  const source = view?.slip?.selections || view?.choices || {};
  return Object.entries(source).map(([key, codes]) => ({
    label: key,
    value: (codes || []).map((code) => t(labelFor(key, code))).join(", "),
  }));
}

function labelFor(key, code) {
  const prefix = {
    region: "region",
    needs: "need",
    timing: "timing",
    arrival: "arrival",
    lang: "lang",
  }[key];
  if (key === "lang") return `lang.${code}`;
  return prefix ? `${prefix}.${code}` : code;
}

export default function ReferralPage() {
  const { t, view, send, fresh } = useTirzah();
  const navigate = useNavigate();
  const [pickedNeeds, setPickedNeeds] = useState([]);

  const inReferral = view?.flow === "referral";
  const slip = view?.slip;

  useEffect(() => {
    if (inReferral && view?.view === "multi") {
      setPickedNeeds(view.choices?.needs || []);
    }
  }, [inReferral, view]);

  async function start() {
    await send({ type: "open", flow: "referral" });
  }

  async function revoke() {
    const id = view?.session_id;
    try {
      if (id) await wipe(id);
    } catch {
      // Drop local session either way.
    }
    sessionStorage.removeItem("tirzah_session");
    forgetTheme();
    await fresh();
    navigate("/");
  }

  function toggleNeed(code) {
    setPickedNeeds((curr) => (curr.includes(code) ? curr.filter((x) => x !== code) : [...curr, code]));
  }

  const stepIndex = {
    region: 1,
    needs: 2,
    timing: 3,
    arrival: 4,
    review: 5,
    issued: 6,
  }[view?.step] || 0;

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <PageHeader
        t={t}
        title={t("flow.referral")}
        subtitle={t("slip.only_selected")}
        onBack={inReferral && view?.can_back ? () => send({ type: "back" }) : undefined}
      />

      {slip ? (
        <ReferralTicket
          code={slip.code}
          expires={slip.expires_at}
          lines={linesFrom(view, t)}
          t={t}
          onRevoke={revoke}
        />
      ) : !inReferral ? (
        <section className="card space-y-5 p-6">
          <div className="space-y-2">
            <h2 className="text-lg font-semibold text-ink">{t("ux.referral.intro_title")}</h2>
            <p className="text-sm leading-relaxed text-muted">{t("ux.referral.intro_body")}</p>
          </div>
          <Button onClick={start}>{t("ux.referral.start_btn")}</Button>
        </section>
      ) : (
        <section className="card space-y-5 p-6">
          <div className="flex items-center justify-between text-xs font-medium text-muted">
            <span>{t(view.title_key)}</span>
            {stepIndex > 0 && stepIndex <= 5 && <span>{stepIndex} / 5</span>}
          </div>

          {view.view === "choose" && (
            <div className="grid gap-2.5 sm:grid-cols-2">
              {view.options.map((option) => (
                <button
                  key={option.code}
                  type="button"
                  onClick={() => send(option.action)}
                  className="card-interactive p-4 text-left text-sm font-medium text-ink"
                >
                  {t(option.label_key)}
                </button>
              ))}
            </div>
          )}

          {view.view === "multi" && (
            <div className="space-y-4">
              <div className="space-y-2">
                {view.options.map((option) => (
                  <label key={option.code} className="check-row text-sm">
                    <input
                      type="checkbox"
                      checked={pickedNeeds.includes(option.code)}
                      onChange={() => toggleNeed(option.code)}
                    />
                    <span>{t(option.label_key)}</span>
                  </label>
                ))}
              </div>
              <Button
                disabled={pickedNeeds.length < (view.minimum || 1)}
                onClick={() => send({ type: "choose", key: view.choice_key, values: pickedNeeds })}
              >
                {t("action.continue")}
              </Button>
            </div>
          )}

          {view.view === "slip_preview" && (
            <div className="space-y-5">
              <ReferralTicket
                code=""
                lines={linesFrom(view, t)}
                t={t}
                fictional
              />
              <Button onClick={() => send({ type: "issue" })}>{t("action.issue")}</Button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
