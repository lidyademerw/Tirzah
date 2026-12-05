import { Phone } from "./Icons";

export function Banner({ kind = "info", children }) {
  const role = kind === "info" ? "status" : "note";
  return (
    <div role={role} className={kind === "emergency" ? "banner-emergency" : "banner"}>
      {children}
    </div>
  );
}

export function EmergencyBanner({ t, verifiedContact = null }) {
  return (
    <div className="banner-emergency space-y-3" role="note">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <p className="flex items-center gap-2 font-semibold text-ink">
            <Phone size={18} />
            <span>{t("emergency.title")}</span>
          </p>
          <p className="text-sm text-muted">{t("emergency.body")}</p>
        </div>
        <a
          href="tel:991"
          className="btn btn-primary whitespace-nowrap"
        >
          <Phone size={16} />
          <span>{t("emergency.number_name")} {t("emergency.number")}</span>
        </a>
      </div>
      {verifiedContact?.number && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line/30 pt-3">
          <div className="text-sm">
            <span className="font-semibold">{verifiedContact.label}</span>
            <span className="ml-2 text-xs text-muted">({t("verify.verified")})</span>
          </div>
          <a href={`tel:${verifiedContact.number}`} className="btn btn-ghost">
            <Phone size={16} />
            <span>{verifiedContact.number}</span>
          </a>
        </div>
      )}
    </div>
  );
}
