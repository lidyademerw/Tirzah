import { useEffect, useMemo, useRef } from "react";
import { Circle, GeoJSON, MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import L from "leaflet";

const CATEGORY_COLORS = {
  legal_assistance: { bg: "#75889C", fg: "#FFFFFF", glyph: "L" },
  womens_support: { bg: "#BAA49F", fg: "#1E2630", glyph: "W" },
  counseling_psychosocial: { bg: "#6E4540", fg: "#FFFFFF", glyph: "C" },
  healthcare: { bg: "#2D423A", fg: "#FFFFFF", glyph: "H" },
  emergency_protection: { bg: "#5A697A", fg: "#FFFFFF", glyph: "E" },
  child_family_support: { bg: "#B6C6D4", fg: "#1E2630", glyph: "F" },
  digital_safety: { bg: "#1E2630", fg: "#FFFFFF", glyph: "D" },
};

const DEFAULT_STYLE = { bg: "#75889C", fg: "#FFFFFF", glyph: "•" };

function primarySupportCategory(point) {
  if (Array.isArray(point.support_categories) && point.support_categories.length > 0) {
    return point.support_categories[0];
  }
  const raw = point.category;
  if (raw === "legal_aid") return "legal_assistance";
  if (raw === "counseling" || raw === "university_office") return "counseling_psychosocial";
  if (raw === "hospital" || raw === "health_center" || raw === "pharmacy") return "healthcare";
  if (raw === "police_unit" || raw === "shelter" || raw === "one_stop_center") return "emergency_protection";
  return "";
}

function makeCategoryIcon(supportCat, isSelected) {
  const style = CATEGORY_COLORS[supportCat] || DEFAULT_STYLE;
  const size = isSelected ? 34 : 28;
  const anchor = isSelected ? 17 : 14;
  return L.divIcon({
    className: "tirzah-pin-wrapper",
    html: `<div class="tirzah-pin${isSelected ? " tirzah-pin-selected" : ""}" style="background:${style.bg};color:${style.fg}"><span>${style.glyph}</span></div>`,
    iconSize: [size, size],
    iconAnchor: [anchor, size],
    popupAnchor: [0, -size + 4],
  });
}

const USER_PIN_ICON = L.divIcon({
  className: "tirzah-pin-wrapper",
  html: '<div class="tirzah-user-pin"></div>',
  iconSize: [18, 18],
  iconAnchor: [9, 9],
  popupAnchor: [0, -10],
});

function pointName(point, lang) {
  if (lang === "am" && point.name_am) return point.name_am;
  if (lang === "en" && point.name_en) return point.name_en;
  if (point.name && typeof point.name === "object") return point.name[lang] || point.name.am || point.name.en;
  return point.name;
}

export function hasValidCoords(point) {
  if (!point) return false;
  const lat = Number(point.latitude ?? point.lat);
  const lng = Number(point.longitude ?? point.lng);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return false;
  if (lat < -90 || lat > 90 || lng < -180 || lng > 180) return false;
  if (lat === 0 && lng === 0) return false;
  return true;
}

function position(point) {
  return [Number(point.latitude ?? point.lat), Number(point.longitude ?? point.lng)];
}

function MapLifecycle({ validPoints, outline, here, selectedId, markerRefs, containerRef }) {
  const map = useMap();

  // Keep Leaflet dimensions synchronized across Suspense mounts, layout shifts, and resizes.
  useEffect(() => {
    const refresh = () => map.invalidateSize({ animate: false });
    const rafId = requestAnimationFrame(refresh);
    const timerId = setTimeout(refresh, 160);
    window.addEventListener("resize", refresh);
    let observer = null;
    if (typeof ResizeObserver !== "undefined" && containerRef?.current) {
      observer = new ResizeObserver(refresh);
      observer.observe(containerRef.current);
    }
    return () => {
      cancelAnimationFrame(rafId);
      clearTimeout(timerId);
      window.removeEventListener("resize", refresh);
      observer?.disconnect();
    };
  }, [map, containerRef, validPoints.length, Boolean(outline), Boolean(here)]);

  // Recenter when points, area outline, or user coordinates change.
  useEffect(() => {
    const bounds = L.latLngBounds([]);
    validPoints.forEach((point) => bounds.extend(position(point)));
    if (outline) {
      const layer = L.geoJSON(outline);
      if (layer.getBounds().isValid()) bounds.extend(layer.getBounds());
    }
    if (here && hasValidCoords(here)) {
      bounds.extend([here.lat, here.lng]);
    }
    if (bounds.isValid()) {
      map.fitBounds(bounds.pad(0.25), { maxZoom: 15 });
    } else {
      map.setView([9.03, 38.76], 12);
    }
  }, [map, validPoints, outline, here]);

  // Fly to selected marker and open its preview popup.
  useEffect(() => {
    if (selectedId == null) return;
    const match = validPoints.find((p) => p.id === selectedId);
    if (!match) return;
    const [lat, lng] = position(match);
    map.flyTo([lat, lng], Math.max(map.getZoom(), 14), { duration: 0.35 });
    const marker = markerRefs.current[selectedId];
    if (marker && typeof marker.openPopup === "function") {
      setTimeout(() => marker.openPopup(), 180);
    }
  }, [map, selectedId, validPoints, markerRefs]);

  return null;
}

export default function MapPanel({
  points = [],
  outline = null,
  here = null,
  selectedId = null,
  t,
  lang = "am",
  onTilesWarning,
  onSelect,
}) {
  const containerRef = useRef(null);
  const markerRefs = useRef({});
  const tileStatsRef = useRef({ loaded: 0, errors: 0 });

  const validPoints = useMemo(() => (points || []).filter(hasValidCoords), [points]);

  return (
    <div ref={containerRef} className="map-frame">
      <MapContainer center={[9.03, 38.76]} zoom={12} scrollWheelZoom={true}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          eventHandlers={{
            tileload: () => {
              tileStatsRef.current.loaded += 1;
              if (onTilesWarning) onTilesWarning(false);
            },
            tileerror: () => {
              tileStatsRef.current.errors += 1;
              if (
                onTilesWarning &&
                tileStatsRef.current.errors >= 4 &&
                tileStatsRef.current.loaded === 0
              ) {
                onTilesWarning(true);
              }
            },
          }}
        />
        <MapLifecycle
          validPoints={validPoints}
          outline={outline}
          here={here}
          selectedId={selectedId}
          markerRefs={markerRefs}
          containerRef={containerRef}
        />
        {outline && (
          <GeoJSON
            key={outline.properties?.name || "area"}
            data={outline}
            style={{ color: "#75889C", weight: 2, fillColor: "#B6C6D4", fillOpacity: 0.16 }}
          />
        )}
        {here && hasValidCoords(here) && (
          <>
            <Circle
              center={[here.lat, here.lng]}
              radius={700}
              pathOptions={{ color: "#75889C", weight: 1.5, fillColor: "#B6C6D4", fillOpacity: 0.25 }}
            />
            <Marker position={[here.lat, here.lng]} icon={USER_PIN_ICON}>
              <Popup>
                <strong>{t("find.you_are_here")}</strong>
              </Popup>
            </Marker>
          </>
        )}
        {validPoints.map((point) => {
          const isSelected = point.id === selectedId;
          const primaryCat = primarySupportCategory(point);
          const supportLabels = (point.support_categories || (primaryCat ? [primaryCat] : []))
            .map((cat) => t(`find.support.${cat}`))
            .join(", ");
          const verifiedReal = point.verification_status === "verified" && !point.is_fictional;
          return (
            <Marker
              key={point.id}
              position={position(point)}
              icon={makeCategoryIcon(primaryCat, isSelected)}
              zIndexOffset={isSelected ? 1000 : 0}
              ref={(el) => {
                if (el) markerRefs.current[point.id] = el;
                else delete markerRefs.current[point.id];
              }}
              eventHandlers={onSelect ? { click: () => onSelect(point.id) } : undefined}
            >
              <Popup>
                <div className="space-y-1 text-xs">
                  <p className="font-semibold text-sm">{pointName(point, lang)}</p>
                  {supportLabels && <p className="text-muted">{supportLabels}</p>}
                  {(point.address_text || point.sub_city) && (
                    <p className="text-muted">
                      {[point.address_text, point.sub_city].filter(Boolean).join(" · ")}
                    </p>
                  )}
                  {point.contact && <p>{point.contact}</p>}
                  <p className="font-medium">
                    {point.is_fictional
                      ? t("verify.fictional")
                      : verifiedReal
                        ? t("verify.verified")
                        : t("directory.unverified_label")}
                  </p>
                </div>
              </Popup>
            </Marker>
          );
        })}
      </MapContainer>
    </div>
  );
}
