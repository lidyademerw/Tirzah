import { useTheme } from "../theme/ThemeProvider";
import { THEME_IDS } from "../theme/themes";

const NAMES = {
  system: "theme.system",
  "winter-bloom": "theme.winter_bloom",
  ivory: "theme.ivory",
  lotus: "theme.lotus",
  moss: "theme.moss",
  blush: "theme.blush",
  pond: "theme.pond",
  midnight: "theme.midnight",
  "contrast-light": "theme.contrast_light",
  "contrast-dark": "theme.contrast_dark",
};

export function ThemeChoices({ t }) {
  const { choice, setChoice, themes } = useTheme();
  const swatchFor = (id) => (id === "system" ? ["#F7F5F2", "#071E16", "#75889C"] : themes[id].swatch);

  return (
    <ul className="theme-choices" role="listbox" aria-label={t("theme.label")}>
      {THEME_IDS.map((id) => (
        <li key={id}>
          <button
            type="button"
            role="option"
            aria-selected={choice === id}
            className="theme-choice"
            onClick={() => setChoice(id)}
          >
            <span className="flex gap-1" aria-hidden="true">
              {swatchFor(id).map((color) => (
                <span key={color} className="swatch" style={{ background: color }} />
              ))}
            </span>
            <span>{t(NAMES[id])}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
