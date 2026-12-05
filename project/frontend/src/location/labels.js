export const SUB_CITY_KEYS = {
  Bole: "sub_city.bole",
  Kirkos: "sub_city.kirkos",
  Yeka: "sub_city.yeka",
  Arada: "sub_city.arada",
  Lideta: "sub_city.lideta",
  "Nifas Silk-Lafto": "sub_city.nifas_silk_lafto",
  "Kolfe Keranio": "sub_city.kolfe_keranio",
  Gulele: "sub_city.gulele",
  Gullele: "sub_city.gullele",
  "Addis Ketema": "sub_city.addis_ketema",
  "Akaki Kaliti": "sub_city.akaki_kaliti",
  "Lemi Kura": "sub_city.lemi_kura",
};

export const AREA_NAMES = [
  "Addis Ketema",
  "Akaki Kaliti",
  "Arada",
  "Bole",
  "Gullele",
  "Kirkos",
  "Kolfe Keranio",
  "Lideta",
  "Nifas Silk-Lafto",
  "Yeka",
  "Lemi Kura",
];

export function areaLabel(t, name) {
  const key = SUB_CITY_KEYS[name];
  return key ? t(key) : name;
}

export function fill(template, values) {
  return String(template || "").replace(/\{(\w+)\}/g, (_, name) => {
    const value = values?.[name];
    return value == null ? "" : String(value);
  });
}
