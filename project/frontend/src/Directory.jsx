import { lazy, Suspense, useEffect, useState } from "react";
import { areaOutline, areas as loadAreas, reportListing, searchServices } from "./api";
import { Select, Switch } from "./components/Fields";
import { Pin } from "./components/Icons";
import { ServiceCard } from "./components/ServiceCard";
import { askOnce } from "./location/askPlace";
import { AREA_NAMES, areaLabel, fill } from "./location/labels";
import { onClearPlace } from "./location/placeMemory";
import { useTheme } from "./theme/ThemeProvider";

const MapPanel = lazy(() => import("./MapPanel"));

const CATEGORIES = [
  "one_stop_center",
  "hospital",
  "health_center",
  "pharmacy",
  "police_unit",
  "legal_aid",
  "shelter",
  "counseling",
  "university_office",
];

function summaryLine(t, result) {
  if (!result?.summary_key) return "";
  const values = { ...(result.summary_values || {}) };
  if (values.area) values.area = areaLabel(t, values.area);
  if (values.places) {
    values.places = String(values.places)
      .split(" and ")
      .map((part) => areaLabel(t, part.trim()))
      .filter(Boolean)
      .join(" · ");
  }
  return fill(t(result.summary_key), values);
}

export default function Directory({ t, lang = "am", initialNeed = "" }) {
  const theme = useTheme();
  const [names, setNames] = useState(AREA_NAMES);
  const [area, setArea] = useState("");
  const [here, setHere] = useState(null);
  const [picking, setPicking] = useState(false);
  const [notice, setNotice] = useState("");
  const [category, setCategory] = useState(initialNeed === "legal" ? "legal_aid" : "");
  const [need, setNeed] = useState(initialNeed);
  const [includeStale, setIncludeStale] = useState(false);
  const [widen, setWiden] = useState(null);
  const [result, setResult] = useState(null);
  const [outline, setOutline] = useState(null);
  const [selected, setSelected] = useState(null);
  const [noted, setNoted] = useState(null);
  const [listOnly, setListOnly] = useState(() => theme?.lite || false);
  const [tilesFailed, setTilesFailed] = useState(false);

  useEffect(() => {
    const nextNeed = initialNeed || "";
    setNeed(nextNeed);
    setCategory(nextNeed === "legal" ? "legal_aid" : "");
  }, [initialNeed]);

  useEffect(() => {
    let gone = false;
    loadAreas()
      .then((body) => {
        const loaded = (body.areas || []).map((item) => item.name).filter(Boolean);
        if (!gone && loaded.length) setNames(loaded);
      })
      .catch(() => {});
    return onClearPlace(() => {
      if (gone) return;
      setArea("");
      setHere(null);
      setPicking(false);
      setNotice("");
      setWiden(null);
      setResult(null);
      setOutline(null);
      setSelected(null);
    });
  }, []);

  useEffect(() => {
    if (!area) {
      setOutline(null);
      return undefined;
    }
    let gone = false;
    areaOutline(area)
      .then((feature) => {
        if (!gone) setOutline(feature);
      })
      .catch(() => {
        if (!gone) setOutline(null);
      });
    return () => {
      gone = true;
    };
  }, [area]);

  useEffect(() => {
    if (!here && !area) return undefined;
    let gone = false;
    const body = { lang };
    if (here) {
      body.lat = here.lat;
      body.lng = here.lng;
    } else {
      body.sub_city = area;
    }
    if (category) body.category = category;
    if (need) body.need = need;
    if (includeStale) body.include_stale = true;
    if (widen) body.widen = widen;
    searchServices(body)
      .then((payload) => {
        if (!gone) setResult(payload);
      })
      .catch(() => {
        if (!gone) setResult(null);
      });
    return () => {
      gone = true;
    };
  }, [here, area, category, need, includeStale, widen, lang]);

  async function onUseLocation() {
    const fix = await askOnce();
    if (!fix.ok) {
      setNotice(fix.reason === "accuracy" ? t("find.poor_accuracy") : t("find.location_failed"));
      setPicking(true);
      setHere(null);
      return;
    }
    setNotice("");
    setArea("");
    setWiden(null);
    setHere({ lat: fix.lat, lng: fix.lng });
    setPicking(false);
  }

  function onChooseArea(name) {
    setHere(null);
    setWiden(null);
    setNotice("");
    setArea(name);
    setPicking(false);
  }

  const rows = result?.services || [];
  const showMap = !listOnly && !tilesFailed;

  return (
    <section className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-2">
        <button type="button" className="card-interactive flex items-start gap-3 p-5 text-left" onClick={onUseLocation}>
          <span className="inline-flex h-10 w-10 flex-none items-center justify-center rounded-xl bg-surface text-ink">
            <Pin size={18} />
          </span>
          <span>
            <span className="block font-semibold text-ink">{t("find.use_location")}</span>
            <span className="mt-1 block text-xs text-muted">{t("find.use_location_note")}</span>
          </span>
        </button>

        <button
          type="button"
          className="card-interactive flex items-start gap-3 p-5 text-left"
          onClick={() => setPicking((v) => !v)}
        >
          <span className="inline-flex h-10 w-10 flex-none items-center justify-center rounded-xl bg-surface text-ink">
            <Pin size={18} />
          </span>
          <span>
            <span className="block font-semibold text-ink">{t("find.choose_area")}</span>
            <span className="mt-1 block text-xs text-muted">
              {area ? areaLabel(t, area) : t("find.prompt")}
            </span>
          </span>
        </button>
      </div>

      {notice && (
        <p role="status" className="banner">
          {notice}
        </p>
      )}

      {picking && (
        <div className="card p-4">
          <div className="flex flex-wrap gap-2" role="listbox" aria-label={t("find.choose_area")}>
            {names.map((name) => {
              const local = areaLabel(t, name);
              const active = area === name;
              return (
                <button
                  key={name}
                  type="button"
                  role="option"
                  aria-selected={active}
                  onClick={() => onChooseArea(name)}
                  className={`rounded-lg border px-3.5 py-2 text-sm font-medium transition ${
                    active
                      ? "border-ink bg-ink text-bg"
                      : "border-line/30 bg-bg text-ink hover:bg-surface"
                  }`}
                >
                  {local}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {(here || area) && (
        <div className="card space-y-4 p-5">
          <div className="grid gap-3 sm:grid-cols-2">
            <Select
              id="category"
              label={t("directory.category")}
              value={need === "legal" ? "legal_aid" : category}
              disabled={need === "legal"}
              onChange={(event) => setCategory(event.target.value)}
            >
              {need === "legal" ? (
                <option value="legal_aid">{t("directory.cat.legal_aid")}</option>
              ) : (
                <>
                  <option value="">{t("directory.all_categories")}</option>
                  {CATEGORIES.map((value) => (
                    <option key={value} value={value}>
                      {t(`directory.cat.${value}`)}
                    </option>
                  ))}
                </>
              )}
            </Select>
            <Select
              id="need"
              label={t("find.need")}
              value={need}
              onChange={(event) => {
                const nextNeed = event.target.value;
                setNeed(nextNeed);
                setCategory(nextNeed === "legal" ? "legal_aid" : "");
              }}
            >
              <option value="">{t("find.need.any")}</option>
              <option value="medical">{t("find.need.medical")}</option>
              <option value="legal">{t("find.need.legal")}</option>
              <option value="counselling">{t("find.need.counselling")}</option>
              <option value="emergency_contraception">{t("directory.need")}</option>
            </Select>
          </div>
          {need === "legal" && (
            <p className="text-xs text-muted">{t("find.legal_only_note")}</p>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line/15 pt-3">
            <Switch label={t("directory.include_stale")} checked={includeStale} onChange={(event) => setIncludeStale(event.target.checked)} />
            <button
              type="button"
              className="btn btn-ghost text-sm"
              onClick={() => {
                const showing = !listOnly && !tilesFailed;
                setTilesFailed(false);
                setListOnly(showing);
              }}
            >
              {showMap ? t("directory.list_only") : t("directory.show_map")}
            </button>
          </div>
        </div>
      )}

      {showMap ? (
        <div className="space-y-2">
          <Suspense fallback={<div className="card p-6 text-sm text-muted">{t("directory.list_only")}</div>}>
            <MapPanel
              points={rows}
              outline={outline}
              here={here}
              selectedId={selected}
              t={t}
              lang={lang}
              onTilesFailed={() => setTilesFailed(true)}
              onSelect={setSelected}
            />
          </Suspense>
          <p className="text-xs text-muted">
            {t("privacy.tiles")} {t("map.osm_attribution")}
          </p>
        </div>
      ) : (
        tilesFailed && (
          <p role="status" className="banner">
            {t("directory.tiles_failed")}
          </p>
        )
      )}

      <div className="space-y-4">
        {result && (
          <p role="status" className="text-sm font-medium text-ink">
            {summaryLine(t, result)}
          </p>
        )}

        {!rows.length && result?.emergency?.length > 0 && (
          <div className="card space-y-3 p-5">
            <p className="font-medium text-ink">{t("search.call_first")}</p>
            <div className="flex flex-wrap gap-2">
              {result.emergency.map((item) => (
                <a key={item.phone} className="btn btn-primary" href={`tel:${item.phone}`}>
                  {t(item.name_key)} {item.phone}
                </a>
              ))}
            </div>
          </div>
        )}

        {rows.length > 0 && (
          <ul className="space-y-3">
            {rows.map((row) => (
              <ServiceCard
                key={row.id}
                row={row}
                t={t}
                lang={lang}
                selected={selected === row.id}
                noted={noted === row.id}
                onSelect={() => setSelected(row.id)}
                onReport={async () => {
                  await reportListing(row.id);
                  setNoted(row.id);
                }}
              />
            ))}
          </ul>
        )}

        {result?.next_widen && (
          <button type="button" className="btn btn-ghost" onClick={() => setWiden(result.next_widen)}>
            {t("search.show_more")}
          </button>
        )}
      </div>
    </section>
  );
}
