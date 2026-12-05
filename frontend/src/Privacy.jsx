import { useTirzah } from "./App";

export default function Privacy() {
  const { t } = useTirzah();
  return (
    <div className="measure space-y-4">
      <h1 className="font-display text-5xl leading-none">{t("privacy.title")}</h1>
      <p>{t("limits.body")}</p>
      <p>{t("account.none")}</p>
      <p>{t("privacy.tiles")}</p>
      <p>{t("map.tiles_note")}</p>
      <p>{t("map.osm_attribution")}</p>
      <p>{t("wipe.note")}</p>
      <p>{t("quick_exit.note")}</p>
    </div>
  );
}
