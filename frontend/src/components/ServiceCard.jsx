import { Button, ButtonLink } from "./Button";
import { Badge, Seal } from "./Badge";
import { Phone, Pin } from "./Icons";
import { SUB_CITY_KEYS, fill } from "../location/labels";
import { destinationLink, narrowScreen } from "../location/mapLink";

function dialable(contact) {
  const digits = String(contact || "").replace(/\D/g, "");
  return digits.length >= 6 ? digits : "";
}

function formatOperatingHours(hours, t) {
  if (!hours || typeof hours !== "object") return "";
  if (hours.is_24h) return t("find.hours_24h");
  const mon = hours.mon;
  if (mon && mon.open && mon.close) {
    return `${mon.open}–${mon.close}`;
  }
  return "";
}

export function ServiceCard({
  row,
  t,
  lang = "am",
  selected = false,
  noted = false,
  onSelect,
  onViewOnMap,
  onReport,
}) {
  const verifiedReal = row.verification_status === "verified" && !row.is_fictional;
  const muted = row.stale || !verifiedReal;
  const subKey = SUB_CITY_KEYS[row.sub_city];
  const title = (lang === "am" && row.name_am) || (lang === "en" && row.name_en) || row.name;
  const phone = dialable(row.contact);
  const supportCategories = Array.isArray(row.support_categories) ? row.support_categories : [];
  const hasCoords =
    row.coordinates_valid !== false && row.latitude != null && row.longitude != null;
  const hoursSummary = verifiedReal ? formatOperatingHours(row.hours, t) : "";
  const serviceTags = verifiedReal && Array.isArray(row.services) ? row.services : [];

  return (
    <li
      className={`card p-5 transition ${muted ? "card-muted" : ""} ${
        selected ? "ring-2 ring-[var(--accent)] border-[var(--accent)]" : ""
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <button type="button" className="text-left" onClick={onSelect}>
          <h3 className="text-lg font-semibold leading-snug text-ink">{title}</h3>
        </button>

        {row.is_fictional ? (
          <Badge quiet>{t("verify.fictional")}</Badge>
        ) : verifiedReal ? (
          <Seal status="verified" date={row.last_verified_at} t={t} />
        ) : (
          <Seal status={row.verification_status} date={row.last_verified_at} t={t} />
        )}
      </div>

      {supportCategories.length > 0 ? (
        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {supportCategories.map((cat) => (
            <span
              key={cat}
              className="rounded-full border border-line/25 bg-[var(--accent-soft)]/55 px-2.5 py-0.5 text-xs font-medium text-ink"
            >
              {t(`find.support.${cat}`)}
            </span>
          ))}
        </div>
      ) : (
        <p className="mt-2 text-xs text-muted">{t(`directory.cat.${row.category}`)}</p>
      )}

      <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
        {row.sub_city && <span>{subKey ? t(subKey) : row.sub_city}</span>}
        {row.address_text && <span>{row.address_text}</span>}
        {row.distance_km != null && <span>{fill(t("speed.away"), { km: row.distance_km })}</span>}
        {verifiedReal && row.open_now === true && (
          <span className="font-medium text-ink">{t("directory.open")}</span>
        )}
        {verifiedReal && row.open_now === false && <span>{t("directory.closed")}</span>}
        {hoursSummary && (
          <span>
            {t("find.hours_label")}: {hoursSummary}
          </span>
        )}
      </div>

      {serviceTags.length > 0 && (
        <p className="mt-2 text-xs text-muted">
          <span className="font-medium text-ink">{t("find.services_label")}:</span>{" "}
          {serviceTags.map((s) => s.replace(/_/g, " ")).join(" · ")}
        </p>
      )}

      {row.contact && !phone && (
        <p className="mt-2 text-xs text-muted">{row.contact}</p>
      )}

      {row.is_fictional ? (
        <p className="mt-2 text-xs text-muted">{t("map.badge")}</p>
      ) : (
        !verifiedReal && (
          <p className="mt-2 text-xs text-muted">{t("directory.unverified_label")}</p>
        )
      )}
      {row.stale && <p className="mt-1 text-xs text-muted">{t("directory.stale_label")}</p>}
      {!hasCoords && <p className="mt-1 text-xs text-muted">{t("find.coords_missing")}</p>}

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

        {hasCoords && onViewOnMap && (
          <Button
            variant="ghost"
            type="button"
            onClick={() => onViewOnMap(row.id)}
          >
            <Pin size={15} />
            <span>{t("find.view_on_map")}</span>
          </Button>
        )}

        {hasCoords && (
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
