import assert from "node:assert/strict";
import { chromium } from "playwright";

const base = process.env.E2E_BASE_URL || "http://127.0.0.1:5173";
const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage();
page.setDefaultTimeout(20000);

await page.goto(base + "/connect", { waitUntil: "networkidle" });
await page.locator(".lang-btn").click();
await page.getByRole("option", { name: "English" }).click();
await page.getByRole("heading", { name: "TIRZAH Connect" }).waitFor();
await page.getByRole("heading", { name: "Maya Bekele (fictional)" }).waitFor();
await page.getByRole("button", { name: "Trained volunteer" }).click();
await page.getByRole("heading", { name: "Hana Worku (fictional)" }).waitFor();
assert.equal(await page.getByRole("heading", { name: "Maya Bekele (fictional)" }).count(), 0);
await page.getByText("A volunteer can offer listening.").waitFor();
await page.getByText("Fictional demo profile.").first().waitFor();

await browser.close();
console.log("ok connect");
