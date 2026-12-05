import { useEffect } from "react";
import { Circle, GeoJSON, MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import L from "leaflet";
import iconUrl from "leaflet/dist/images/marker-icon.png";
import iconRetinaUrl from "leaflet/dist/images/marker-icon-2x.png";
import shadowUrl from "leaflet/dist/images/marker-shadow.png";

const icon = L.icon({
  iconUrl,
  iconRetinaUrl,
  shadowUrl,
  iconSize: [25, 41],
  iconAnchor: [12, 41],
  popupAnchor: [1, -34],
});

const selectedIcon = L.icon({
  iconUrl,
  iconRetinaUrl,
  shadowUrl,
  iconSize: [32, 52],
  iconAnchor: [16, 52],
  popupAnchor: [1, -40],
});

function pointName(point, lang) {
  if (point.name && typeof point.name === "object") return point.name[lang] || point.name.am;
  return point.name;
}

function position(point) {
  return [point.latitude ?? point.lat, point.longitude ?? point.lng];
}

function Frame({ points, outline, here }) {
  const map = useMap();
  useEffect(() => {
    const bounds = L.latLngBounds([]);
    points.forEach((point) => {
      const spot = position(point);
      if (Number.isFinite(spot[0]) && Number.isFinite(spot[1])) bounds.extend(spot);
    });
    if (outline) {
      const layer = L.geoJSON(outline);
      if (layer.getBounds().isValid()) bounds.extend(layer.getBounds());
    }
    if (here && Number.isFinite(here.lat) && Number.isFinite(here.lng)) {
      bounds.extend([here.lat, here.lng]);
    }
    if (bounds.isValid()) map.fitBounds(bounds.pad(0.3));
    else map.setView([9.03, 38.76], 11);
  }, [map, points, outline, here]);
  return null;
}

export default function MapPanel({ points, outline, here, selectedId, t, lang, onTilesFailed, onSelect }) {
  return (
    <div className="map-frame">
      <MapContainer center={[9.03, 38.76]} zoom={11} scrollWheelZoom={false}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          eventHandlers={onTilesFailed ? { tileerror: () => onTilesFailed() } : undefined}
        />
        <Frame points={points} outline={outline} here={here} />
        {outline && (
          <GeoJSON
            key={outline.properties?.name || "area"}
            data={outline}
            style={{ color: "#6b4f3a", weight: 2, fillOpacity: 0.08 }}
          />
        )}
        {here && (
          <Circle
            center={[here.lat, here.lng]}
            radius={700}
            pathOptions={{ color: "#6b4f3a", weight: 1, fillOpacity: 0.18 }}
          />
        )}
        {points.map((point) => (
          <Marker
            key={point.id}
            position={position(point)}
            icon={point.id === selectedId ? selectedIcon : icon}
            zIndexOffset={point.id === selectedId ? 1000 : 0}
            eventHandlers={onSelect ? { click: () => onSelect(point.id) } : undefined}
          >
            <Popup>
              <strong>{pointName(point, lang)}</strong>
              {(point.is_fictional || point.unverified_label) && (
                <>
                  <br />
                  {point.is_fictional ? t("map.badge") : t("directory.unverified_label")}
                </>
              )}
            </Popup>
          </Marker>
        ))}
      </MapContainer>
    </div>
  );
}
