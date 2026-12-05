import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { areaOutline, areas as loadAreas, reportListing, searchServices, services as fetchServices } from "./api";
import { Select, Switch } from "./components/Fields";
import { Pin } from "./components/Icons";
import { ServiceCard } from "./components/ServiceCard";
import { askOnce } from "./location/askPlace";
import { AREA_NAMES, areaLabel, fill } from "./location/labels";
import { onClearPlace } from "./location/placeMemory";
import { useTheme } from "./theme/ThemeProvider";

const MapPanel = lazy(() => import("./MapPanel"));

const SUPPORT_CATEGORIES = [
  "legal_assistance",
  "womens_support",
  "counseling_psychosocial",
  "healthcare",
  "emergency_protection",
  "child_family_support",
  "digital_safety",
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
  const mapSectionRef = useRef(null);
  const searchInputRef = useRef(null);
  const [names, setNames] = useState(AREA_NAMES);
  const [area, setArea] = useState("");
  const [searchDraft, setSearchDraft] = useState("");
  const [manualQuery, setManualQuery] = useState("");
  const [here, setHere] = useState(null);
  const [picking, setPicking] = useState(false);
  const [askPerm, setAskPerm] = useState(false);
  const [locating, setLocating] = useState(false);
  const [notice, setNotice] = useState("");
  const [supportCategory, setSupportCategory] = useState(
    initialNeed === "legal" ? "legal_assistance" : "all",
  );
  const [need, setNeed] = useState(initialNeed);
  const [includeStale, setIncludeStale] = useState(false);
  const [widen, setWiden] = useState(null);
  const [result, setResult] = useState(null);
  const [availableCategories, setAvailableCategories] = useState(null);
  const [loading, setLoading] = useState(false);
  const [outline, setOutline] = useState(null);
  const [selected, setSelected] = useState(null);
  const [noted, setNoted] = useState(null);
  const [listOnly, setListOnly] = useState(() => theme?.lite || false);
  const [tilesWarning, setTilesWarning] = useState(false);

  useEffect(() => {
    const nextNeed = initialNeed || "";
    setNeed(nextNeed);
    if (nextNeed === "legal") setSupportCategory("legal_assistance");
    else if (nextNeed === "medical" || nextNeed === "emergency_contraception") setSupportCategory("healthcare");
    else if (nextNeed === "counselling") setSupportCategory("counseling_psychosocial");
    else setSupportCategory("all");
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
      setSearchDraft("");
      setManualQuery("");
      setHere(null);
      setPicking(false);
      setAskPerm(false);
      setNotice("");
      setWiden(null);
      setSupportCategory("all");
      setNeed("");
      setResult(null);
      setOutline(null);
      setSelected(null);
    });
  }, []);

  useEffect(() => {
    const areaName = area || result?.area || "";
    if (!areaName) {
      setOutline(null);
      return undefined;
    }
    let gone = false;
    areaOutline(areaName)
      .then((feature) => {
        if (!gone) setOutline(feature);
      })
      .catch(() => {
        if (!gone) setOutline(null);
      });
    return () => {
      gone = true;
    };
  }, [area, result?.area]);

  useEffect(() => {
    let gone = false;
    setLoading(true);
    const hasSearchCriteria = Boolean(here || area || manualQuery);

    if (!hasSearchCriteria) {
      const params = {};
      if (supportCategory && supportCategory !== "all") params.support_category = supportCategory;
      if (need) params.need = need;
      if (includeStale) params.include_stale = true;
      fetchServices(params)
        .then((payload) => {
          if (gone) return;
          if (Array.isArray(payload.available_support_categories)) {
            setAvailableCategories(payload.available_support_categories);
          }
          setResult({
            services: payload.services || [],
            emergency: (payload.services || []).length ? [] : [{ name_key: "emergency.number_name", phone: "991" }],
            summary_key: "",
            fallback_level: (payload.services || []).length ? "all" : "none",
          });
        })
        .catch(() => {
          if (!gone) setResult(null);
        })
        .finally(() => {
          if (!gone) setLoading(false);
        });
      return () => {
        gone = true;
      };
    }

    const body = { lang };
    if (here) {
      body.lat = here.lat;
      body.lng = here.lng;
    } else if (area) {
      body.sub_city = area;
    } else if (manualQuery) {
      body.query = manualQuery;
    }
    if (supportCategory && supportCategory !== "all") body.support_category = supportCategory;
    if (need) body.need = need;
    if (includeStale) body.include_stale = true;
    if (widen) body.widen = widen;

    searchServices(body)
      .then((payload) => {
        if (gone) return;
        if (Array.isArray(payload.available_support_categories)) {
          setAvailableCategories(payload.available_support_categories);
        }
        setResult(payload);
      })
      .catch(() => {
        if (!gone) setResult(null);
      })
      .finally(() => {
        if (!gone) setLoading(false);
      });

    return () => {
      gone = true;
    };
  }, [here, area, manualQuery, supportCategory, need, includeStale, widen, lang]);

  function onRequestLocation() {
    if (locating) return;
    setNotice("");
    setAskPerm(true);
  }

  function onCancelLocation() {
    setAskPerm(false);
    setPicking(true);
    setTimeout(() => searchInputRef.current?.focus(), 20);
  }

  async function onUseLocation() {
    if (locating) return;
    setAskPerm(false);
    setLocating(true);
    setNotice("");
    const fix = await askOnce();
    setLocating(false);
    if (!fix.ok) {
      if (fix.reason === "denied") setNotice(t("find.location_denied"));
      else if (fix.reason === "timeout") setNotice(t("find.location_timeout"));
      else if (fix.reason === "accuracy") setNotice(t("find.poor_accuracy"));
      else setNotice(t("find.location_unavailable"));
      setPicking(true);
      setHere(null);
      return;
    }
    setNotice("");
    setArea("");
    setManualQuery("");
    setSearchDraft("");
    setWiden(null);
    setHere({ lat: fix.lat, lng: fix.lng });
    setPicking(false);
  }

  function onChooseArea(name) {
    setHere(null);
    setManualQuery("");
    setSearchDraft(name);
    setWiden(null);
    setNotice("");
    setAskPerm(false);
    setArea(name);
    setPicking(false);
  }

  function onSubmitManualSearch(event) {
    event.preventDefault();
    const cleaned = searchDraft.trim();
    setHere(null);
    setArea("");
    setWiden(null);
    setNotice("");
    setAskPerm(false);
    setManualQuery(cleaned);
    setPicking(false);
  }

  function onResetAll() {
    setSupportCategory("all");
    setNeed("");
    setArea("");
    setManualQuery("");
    setSearchDraft("");
    setHere(null);
    setWiden(null);
    setIncludeStale(false);
    setAskPerm(false);
    setNotice("");
    setSelected(null);
  }

  function handleViewOnMap(id) {
    setSelected(id);
    if (listOnly) setListOnly(false);
    setTimeout(() => {
      mapSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }, 60);
  }

  const rows = result?.services || [];
  const showMap = !listOnly;
  const hasActiveFilter =
    supportCategory !== "all" || Boolean(need || area || manualQuery || here || includeStale);
  const availSet = availableCategories ? new Set(availableCategories) : null;

  return (
    <section className="space-y-6">
      {/* Help Category + Two Discovery Modes (Winter Bloom Discovery Panel) */}
      <div className="card space-y-5 border-[var(--hairline)] bg-raised p-5 sm:p-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1">
            <Select
              id="support-category"
              label={t("find.support_question")}
              value={supportCategory}
              onChange={(event) => {
                setSupportCategory(event.target.value);
                setNeed("");
                setSelected(null);
              }}
            >
              <option value="all">{t("find.support_all")}</option>
              {SUPPORT_CATEGORIES.map((cat) => {
                const empty = availSet !== null && !availSet.has(cat);
                return (
                  <option key={cat} value={cat} disabled={empty}>
                    {t(`find.support.${cat}`)}
                    {empty ? ` (${t("find.no_services_category")})` : ""}
                  </option>
                );
              })}
            </Select>
          </div>
          {hasActiveFilter && (
            <button type="button" className="btn btn-ghost shrink-0 text-sm" onClick={onResetAll}>
              {t("find.reset_filter")}
            </button>
          )}
        </div>

        {/* Option A (Use my location) + Option B (Search manually) */}
        <div className="grid gap-3 md:grid-cols-12">
          <button
            type="button"
            disabled={locating}
            onClick={onRequestLocation}
            aria-expanded={askPerm}
            className="card-interactive flex items-start gap-3 border border-line/25 bg-[var(--accent-soft)]/35 p-4 text-left md:col-span-5"
          >
            <span className="inline-flex h-10 w-10 flex-none items-center justify-center rounded-xl bg-[var(--accent)] text-[var(--accent-contrast)]">
              <Pin size={18} />
            </span>
            <span>
              <span className="block font-semibold text-ink">
                {locating ? t("ux.chat.loading") : t("find.use_location")}
              </span>
              <span className="mt-1 block text-xs text-muted">{t("find.use_location_note")}</span>
            </span>
          </button>

          <div className="rounded-2xl border border-line/25 bg-surface/55 p-4 md:col-span-7">
            <form onSubmit={onSubmitManualSearch} className="space-y-2">
              <label htmlFor="manual-area-search" className="block text-sm font-semibold text-ink">
                {t("find.search_label")}
              </label>
              <div className="flex flex-col gap-2 sm:flex-row">
                <input
                  ref={searchInputRef}
                  id="manual-area-search"
                  type="text"
                  maxLength={80}
                  value={searchDraft}
                  onChange={(e) => setSearchDraft(e.target.value)}
                  placeholder={t("find.search_placeholder")}
                  className="field flex-1"
                />
                <div className="flex gap-2">
                  <button type="submit" className="btn btn-primary shrink-0">
                    {t("find.search_button")}
                  </button>
                  {(searchDraft || manualQuery || area) && (
                    <button
                      type="button"
                      className="btn btn-ghost shrink-0"
                      onClick={() => {
                        setSearchDraft("");
                        setManualQuery("");
                        setArea("");
                        setWiden(null);
                      }}
                    >
                      {t("find.clear_search")}
                    </button>
                  )}
                </div>
              </div>
            </form>

            <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                className="text-btn text-xs font-semibold text-link underline"
                onClick={() => setPicking((v) => !v)}
              >
                {t("find.choose_area")}
                {area ? `: ${areaLabel(t, area)}` : ""}
              </button>
              <span className="text-xs text-muted">{t("find.prompt")}</span>
            </div>
          </div>
        </div>

        {askPerm && (
          <div
            role="dialog"
            aria-labelledby="location-perm-title"
            className="rounded-2xl border border-[var(--accent)]/40 bg-[var(--accent-soft)]/25 p-4 space-y-3"
          >
            <h2 id="location-perm-title" className="text-sm font-semibold text-ink">
              {t("find.perm_title")}
            </h2>
            <p className="text-sm text-muted">{t("find.perm_body")}</p>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="btn btn-primary"
                onClick={onUseLocation}
                disabled={locating}
              >
                {t("find.perm_allow")}
              </button>
              <button type="button" className="btn btn-ghost" onClick={onCancelLocation}>
                {t("find.perm_cancel")}
              </button>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line/15 pt-3">
          <Switch
            label={t("directory.include_stale")}
            checked={includeStale}
            onChange={(event) => setIncludeStale(event.target.checked)}
          />
          <button
            type="button"
            className="btn btn-ghost text-sm"
            onClick={() => setListOnly((prev) => !prev)}
          >
            {showMap ? t("directory.list_only") : t("directory.show_map")}
          </button>
        </div>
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

      {showMap && (
        <div ref={mapSectionRef} className="space-y-2">
          <Suspense fallback={<div className="card p-6 text-sm text-muted">{t("directory.list_only")}</div>}>
            <MapPanel
              points={rows}
              outline={outline}
              here={here}
              selectedId={selected}
              t={t}
              lang={lang}
              onTilesWarning={setTilesWarning}
              onSelect={setSelected}
            />
          </Suspense>
          {tilesWarning && (
            <p role="status" className="banner">
              {t("find.tiles_warning")}
            </p>
          )}
          <p className="text-xs text-muted">
            {t("privacy.tiles")} {t("map.osm_attribution")}
          </p>
        </div>
      )}

      <div className="space-y-4">
        {result && summaryLine(t, result) && (
          <p role="status" className="text-sm font-medium text-ink">
            {summaryLine(t, result)}
          </p>
        )}

        {!loading && !rows.length && (
          <div className="card space-y-3 border-[var(--hairline)] bg-surface/65 p-5">
            <h3 className="font-semibold text-ink">{t("find.empty_title")}</h3>
            <p className="text-sm leading-relaxed text-muted">{t("find.empty_body")}</p>
            <div className="flex flex-wrap items-center gap-2.5">
              <a className="btn btn-primary" href="tel:991">
                {t("emergency.number_name")} 991
              </a>
              {hasActiveFilter && (
                <button type="button" className="btn btn-ghost" onClick={onResetAll}>
                  {t("find.reset_filter")}
                </button>
              )}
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
                onViewOnMap={handleViewOnMap}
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
