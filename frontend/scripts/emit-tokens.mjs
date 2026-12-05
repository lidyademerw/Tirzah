import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { themes } from "../src/theme/themes.js";

function block(selector, tokens) {
  const lines = Object.entries(tokens).map(([key, value]) => `  --${key}: ${value};`);
  return `${selector} {\n${lines.join("\n")}\n}\n`;
}

const parts = [
  "/* Generated from src/theme/themes.js. Solid pairs are checked by scripts/contrast.mjs. */\n",
  block(":root", themes.lotus.tokens),
];
for (const [name, theme] of Object.entries(themes)) {
  parts.push(block(`[data-theme="${name}"]`, theme.tokens));
}

const target = join(dirname(fileURLToPath(import.meta.url)), "../src/theme/tokens.css");
writeFileSync(target, parts.join("\n"));
