import { useEffect, useState } from "react";
import QRCode from "qrcode";

const CODE = /^TZ-[A-Z2-9]{6}$/;

export function ReferralTicket({ code, expires, lines = [], t, onRevoke, fictional = true }) {
  const [markup, setMarkup] = useState("");

  useEffect(() => {
    if (!CODE.test(code || "")) {
      setMarkup("");
      return undefined;
    }
    let gone = false;
    QRCode.toString(code, {
      type: "svg",
      margin: 0,
      color: { dark: "#0A3323", light: "#00000000" },
    }).then((svg) => {
      if (gone) return;
      if (!svg.startsWith("<svg") || svg.includes("<script")) return;
      setMarkup(svg.replaceAll("#0A3323", "currentColor"));
    });
    return () => {
      gone = true;
    };
  }, [code]);

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[1.15fr_0.85fr]">
      <article className="ticket p-6">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <p className="meta">TIRZAH</p>
          {expires && (
            <p className="text-xs text-muted">
              {t("slip.expires")}: {expires}
            </p>
          )}
        </div>
        <h2 className="mt-2 font-display text-4xl leading-none sm:text-5xl">{code || t("ticket.pending")}</h2>

        <div className="ticket-perforation mt-5 grid grid-cols-[auto_1fr] items-center gap-4 pt-5">
          {markup ? (
            <div className="w-24 text-ink" aria-label={t("ticket.qr_label")} dangerouslySetInnerHTML={{ __html: markup }} />
          ) : (
            <div className="grid h-24 w-24 place-items-center rounded-lg border border-dashed border-line text-xs text-muted">
              {t("ticket.pending")}
            </div>
          )}
          <div className="space-y-1.5 text-sm text-muted">
            <p>{t("slip.only_selected")}</p>
            {fictional && <p className="text-xs">{t("slip.fictional")}</p>}
          </div>
        </div>

        {onRevoke && (
          <button type="button" className="btn btn-ghost mt-5" onClick={onRevoke}>
            {t("ticket.revoke")}
          </button>
        )}
      </article>

      <aside className="card p-6">
        <h3 className="text-lg font-semibold text-ink">{t("ticket.staff")}</h3>
        <p className="mt-1 text-sm text-muted">{t("ticket.staff_note")}</p>
        <dl className="mt-4 space-y-3 border-t border-line/20 pt-4 text-sm">
          {lines.map((line) => (
            <div key={line.label} className="flex justify-between gap-4">
              <dt className="text-muted">{line.label}</dt>
              <dd className="text-right font-medium text-ink">{line.value}</dd>
            </div>
          ))}
        </dl>
      </aside>
    </div>
  );
}
