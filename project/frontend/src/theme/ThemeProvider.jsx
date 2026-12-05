import { useEffect, useMemo, useState } from "react";
import { createContext, useContext } from "react";
import { themes } from "./themes";
import { clearRemembered, readRemembered, writeRemembered } from "./themeStore";

const ThemeContext = createContext(null);

export function resolveChoice(choice) {
  if (choice !== "system") return themes[choice] ? choice : "winter-bloom";
  const dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  const more = window.matchMedia("(prefers-contrast: more)").matches;
  if (more) return dark ? "contrast-dark" : "contrast-light";
  return dark ? "pond" : "winter-bloom";
}

export function applyChoice(choice) {
  const resolved = resolveChoice(choice);
  document.documentElement.dataset.theme = resolved;
  document.documentElement.dataset.choice = choice;
  return resolved;
}

function connectionIsSlow() {
  const connection = navigator.connection;
  if (!connection) return false;
  return Boolean(connection.saveData || connection.effectiveType === "2g" || connection.effectiveType === "slow-2g");
}

export function installTheme() {
  applyChoice(readRemembered() || "winter-bloom");
  document.documentElement.dataset.text = document.documentElement.dataset.text || "m";
  document.documentElement.dataset.motion = "auto";
  if (connectionIsSlow()) document.documentElement.dataset.lite = "on";
}

export function useTheme() {
  return useContext(ThemeContext);
}

export function ThemeProvider({ children }) {
  const [choice, setChoice] = useState(() => document.documentElement.dataset.choice || "winter-bloom");
  const [remember, setRemember] = useState(() => Boolean(readRemembered()));
  const [text, setText] = useState("m");
  const [lite, setLite] = useState(() => document.documentElement.dataset.lite === "on");
  const [motion, setMotion] = useState("auto");

  useEffect(() => {
    applyChoice(choice);
    if (remember) writeRemembered(choice);
  }, [choice, remember]);

  useEffect(() => {
    document.documentElement.dataset.text = text;
  }, [text]);

  useEffect(() => {
    document.documentElement.dataset.lite = lite ? "on" : "off";
  }, [lite]);

  useEffect(() => {
    document.documentElement.dataset.motion = motion;
  }, [motion]);

  useEffect(() => {
    if (choice !== "system") return undefined;
    const scheme = window.matchMedia("(prefers-color-scheme: dark)");
    const contrast = window.matchMedia("(prefers-contrast: more)");
    const update = () => applyChoice("system");
    scheme.addEventListener("change", update);
    contrast.addEventListener("change", update);
    return () => {
      scheme.removeEventListener("change", update);
      contrast.removeEventListener("change", update);
    };
  }, [choice]);

  useEffect(() => {
    function onReset() {
      setRemember(false);
      setChoice("winter-bloom");
      clearRemembered();
    }
    window.addEventListener("tirzah-theme-reset", onReset);
    return () => window.removeEventListener("tirzah-theme-reset", onReset);
  }, []);

  const api = useMemo(
    () => ({
      choice,
      resolved: resolveChoice(choice),
      remember,
      text,
      lite,
      motion,
      themes,
      setChoice,
      setText,
      setLite,
      setMotion,
      setRemember(next) {
        setRemember(next);
        if (next) writeRemembered(choice);
        else clearRemembered();
      },
    }),
    [choice, remember, text, lite, motion],
  );

  return <ThemeContext.Provider value={api}>{children}</ThemeContext.Provider>;
}

export function forgetTheme() {
  clearRemembered();
  window.dispatchEvent(new Event("tirzah-theme-reset"));
}
