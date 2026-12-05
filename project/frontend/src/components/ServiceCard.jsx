import { Button, ButtonLink } from "./Button";
import { Seal } from "./Badge";
import { Phone } from "./Icons";
import { SUB_CITY_KEYS, fill } from "../location/labels";
import { destinationLink, narrowScreen } from "../location/mapLink";

function dialable(contact) {
  const digits = String(contact || "").replace(/\D/g, "");
  return digits.length >= 6 ? digits : "";
}

export function ServiceCard({ row, t, lang = "am", selected = false, noted = false, onSelect, onReport }) {
  const verified = row.verification_status === "verified";
  const muted = row.stale || !verified;
  const subKey = SUB_CITY_KEYS[row.sub_city];
  const title = (lang === "am" && row.name_am) || (lang === "en" && row.name_en) || row.name;
  const phone = dialable(row.contact);

  return (
    <li className={`card p-5 ${muted ? "card-muted" : ""} ${selected ? "ring-2 ring-ink" : ""}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <button type="button" className="text-left" onClick={onSelect}>
          <h3 className="text-lg font-semibold leading-snug text-ink">{title}</h3>
        </button>
        <Seal status={row.verification_status} date={row.last_verified_at} t={t} />
      </div>

      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
        <span>{t(`directory.cat.${row.category}`)}</span>
        {row.sub_city && <span>{subKey ? t(subKey) : row.sub_city}</span>}
        {row.distance_km != null && <span>{fill(t("speed.away"), { km: row.distance_km })}</span>}
        {verified && row.open_now === true && <span className="font-medium text-ink">{t("directory.open")}</span>}
        {verified && row.open_now === false && <span>{t("directory.closed")}</span>}
        {row.reason_key === "search.open_24h" && <span>{t("search.open_24h")}</span>}
      </div>

      {row.address_text && <p className="mt-2 text-sm text-muted">{row.address_text}</p>}

      {!verified && (
        <p className="mt-2 text-xs text-muted">
          {row.is_fictional ? t("map.badge") : t("directory.unverified_label")}
        </p>
      )}
      {row.stale && <p className="mt-1 text-xs text-muted">{t("directory.stale_label")}</p>}

      <div className="mt-4 flex flex-wrap items-center gap-2.5">
        {phone ? (
          <ButtonLink variant="primary" href={`tel:${row.contact}`}>
            <Phone size={16} />
            <span>{t("directory.call")}</span>
          </ButtonLink>
        ) : (
          <Button variant="ghost" disabled>
            {t("directory.call_unavailable")}
          </Button>
        )}
        {row.latitude != null && row.longitude != null && (
          <ButtonLink variant="ghost" href={destinationLink(row.latitude, row.longitude, narrowScreen())}>
            {t("search.maps")}
          </ButtonLink>
        )}
        {onReport && (
          <button
            type="button"
            className="text-btn ml-auto text-xs text-muted"
            onClick={onReport}
          >
            {noted ? t("search.report_noted") : t("search.report")}
          </button>
        )}
      </div>
    </li>
  );
}
