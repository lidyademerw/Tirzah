import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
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

export function ThemePicker({ t, labelledBy }) {
  const { choice, setChoice, themes } = useTheme();
  const [open, setOpen] = useState(false);
  const [cursor, setCursor] = useState(0);
  const [box, setBox] = useState(null);
  const root = useRef(null);
  const menu = useRef(null);
  const listId = useId();

  useEffect(() => {
    if (!open) return undefined;
    function place() {
      const rect = root.current?.getBoundingClientRect();
      if (!rect) return;
      const width = Math.min(320, window.innerWidth - 16);
      const left = Math.max(8, Math.min(rect.right - width, window.innerWidth - width - 8));
      const roomBelow = window.innerHeight - rect.bottom;
      const top = roomBelow > 240 ? rect.bottom + 8 : Math.max(8, rect.top - 320);
      setBox({ top, left, width });
    }
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return undefined;
    function onPointer(event) {
      const target = event.target;
      if (root.current?.contains(target) || menu.current?.contains(target)) return;
      setOpen(false);
    }
    function onKey(event) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  function onListKey(event) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setCursor((value) => (value + 1) % THEME_IDS.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setCursor((value) => (value - 1 + THEME_IDS.length) % THEME_IDS.length);
    } else if (event.key === "Home") {
      event.preventDefault();
      setCursor(0);
    } else if (event.key === "End") {
      event.preventDefault();
      setCursor(THEME_IDS.length - 1);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      setChoice(THEME_IDS[cursor]);
      setOpen(false);
    }
  }

  const active = THEME_IDS[cursor] || choice;
  const swatchFor = (id) => (id === "system" ? ["#F7F5F2", "#071E16", "#75889C"] : themes[id].swatch);

  return (
    <div className="relative" ref={root}>
      <button
        type="button"
        className="btn btn-ghost"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => {
          setCursor(Math.max(0, THEME_IDS.indexOf(choice)));
          setOpen((value) => !value);
        }}
      >
        <span className="mr-2 flex gap-1" aria-hidden="true">
          {swatchFor(choice).map((color) => (
            <span key={color} className="swatch" style={{ background: color }} />
          ))}
        </span>
        {t(NAMES[choice])}
      </button>
      {open &&
        box &&
        createPortal(
        <div
          ref={menu}
          className="popover"
          style={{ position: "fixed", top: box.top, left: box.left, width: box.width, right: "auto", zIndex: 80, maxHeight: "20rem", overflow: "auto" }}
          onKeyDown={onListKey}
        >
          <ul id={listId} role="listbox" aria-labelledby={labelledBy} aria-activedescendant={`${listId}-${active}`} tabIndex={0} autoFocus className="space-y-1 outline-none">
            {THEME_IDS.map((id) => {
              const kind = id === "system" ? "" : themes[id].kind;
              return (
                <li key={id} id={`${listId}-${id}`} role="option" aria-selected={choice === id}>
                  <button
                    type="button"
                    className="flex min-h-11 w-full items-center gap-3 rounded-ctl px-2 py-2 text-left hover:bg-surface"
                    onClick={() => {
                      setChoice(id);
                      setOpen(false);
                    }}
                  >
                    <span className="flex gap-1" aria-hidden="true">
                      {swatchFor(id).map((color) => (
                        <span key={color} className="swatch" style={{ background: color }} />
                      ))}
                    </span>
                    <span className="flex-1">{t(NAMES[id])}</span>
                    {kind && <span className="meta-latin text-muted">{t(kind === "dark" ? "theme.dark" : "theme.light")}</span>}
                  </button>
                </li>
              );
            })}
          </ul>
        </div>,
        document.body,
        )}
    </div>
  );
}
