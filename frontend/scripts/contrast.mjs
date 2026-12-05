import { pairs, themes } from "../src/theme/themes.js";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const minimum = { text: 4.5, large: 3, ui: 3 };

function channel(value) {
  const scaled = value / 255;
  return scaled <= 0.04045 ? scaled / 12.92 : ((scaled + 0.055) / 1.055) ** 2.4;
}

function luminance(hex) {
  const raw = hex.replace("#", "");
  const red = parseInt(raw.slice(0, 2), 16);
  const green = parseInt(raw.slice(2, 4), 16);
  const blue = parseInt(raw.slice(4, 6), 16);
  return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue);
}

export function contrast(foreground, background) {
  const lighter = Math.max(luminance(foreground), luminance(background));
  const darker = Math.min(luminance(foreground), luminance(background));
  return (lighter + 0.05) / (darker + 0.05);
}

const failures = [];
for (const [name, theme] of Object.entries(themes)) {
  for (const [level, list] of Object.entries(pairs)) {
    for (const [front, back] of list) {
      const foreground = theme.tokens[front];
      const background = theme.tokens[back];
      if (!foreground?.startsWith("#") || !background?.startsWith("#")) {
        failures.push(`${name} ${front} on ${back} is not a solid hex pair`);
        continue;
      }
      const ratio = contrast(foreground, background);
      if (ratio + 1e-6 < minimum[level]) {
        failures.push(
          `${name} ${level} ${front} on ${back} is ${ratio.toFixed(2)}:1 (needs ${minimum[level]}:1)`,
        );
      }
    }
  }
}

const cssPath = join(dirname(fileURLToPath(import.meta.url)), "../src/theme/tokens.css");
const css = readFileSync(cssPath, "utf8");
for (const [name, theme] of Object.entries(themes)) {
  if (!css.includes(`[data-theme="${name}"]`)) failures.push(`tokens.css is missing ${name}`);
  for (const [token, value] of Object.entries(theme.tokens)) {
    if (value.startsWith("#") && !css.toLowerCase().includes(value.toLowerCase())) {
      failures.push(`tokens.css is missing ${name} --${token} ${value}`);
    }
  }
}

if (failures.length) {
  console.error(failures.join("\n"));
  process.exit(1);
}

console.log(`Contrast passed for ${Object.keys(themes).length} themes.`);
