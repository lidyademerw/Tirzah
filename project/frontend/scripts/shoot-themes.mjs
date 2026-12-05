import { mkdir } from "node:fs/promises";
import { chromium } from "playwright";

const themes = ["lotus", "moss", "blush", "pond", "midnight", "contrast-light", "contrast-dark"];

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
await page.goto("http://localhost:5173/", { waitUntil: "domcontentloaded" });
await page.getByRole("heading", { level: 1 }).waitFor();
await page.getByRole("button", { name: "English" }).click();
await page.getByRole("heading", { name: /You deserve/ }).waitFor();
await mkdir("design-shots", { recursive: true });

for (const theme of themes) {
  await page.evaluate((name) => {
    document.documentElement.dataset.theme = name;
    window.scrollTo(0, 0);
  }, theme);
  await page.waitForTimeout(300);
  await page.screenshot({ path: `design-shots/home-${theme}.png` });
}

await browser.close();
console.log("wrote design-shots");
