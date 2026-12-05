import { Switch } from "./Fields";
import { ThemeChoices } from "./ThemeChoices";
import { useTheme } from "../theme/ThemeProvider";

export function DisplayOptions({ t }) {
  const theme = useTheme();
  const motionOn = theme.motion === "reduce" || (theme.motion === "auto" && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  return (
    <div className="display-options">
      <p className="display-label">{t("theme.label")}</p>
      <ThemeChoices t={t} />
      <fieldset className="display-size">
        <legend className="display-label">{t("settings.text")}</legend>
        <div role="radiogroup" aria-label={t("settings.text")} className="segment">
          {["s", "m", "l"].map((size) => (
            <button
              key={size}
              type="button"
              role="radio"
              aria-checked={theme.text === size}
              onClick={() => theme.setText(size)}
            >
              {t(`settings.text_${size}`)}
            </button>
          ))}
        </div>
      </fieldset>
      <Switch label={t("settings.lite")} note={t("settings.lite_note")} checked={theme.lite} onChange={(event) => theme.setLite(event.target.checked)} />
      <Switch
        label={t("settings.motion")}
        note={t("settings.motion_note")}
        checked={motionOn}
        onChange={(event) => theme.setMotion(event.target.checked ? "reduce" : "full")}
      />
      <Switch
        label={t("theme.remember")}
        note={t("theme.remember_note")}
        checked={theme.remember}
        onChange={(event) => theme.setRemember(event.target.checked)}
      />
    </div>
  );
}
