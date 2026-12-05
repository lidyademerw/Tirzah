import assert from "node:assert/strict";
import { chromium } from "playwright";

const base = process.env.E2E_BASE_URL || "http://127.0.0.1:5173";

async function start(page) {
  await page.goto(base + "/", { waitUntil: "networkidle" });
  await page.locator(".lang-btn").click();
  await page.getByRole("option", { name: "English" }).click();
  await page.getByRole("heading", { name: "You deserve safety. You deserve support." }).waitFor();
}

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
page.setDefaultTimeout(20000);
const failures = [];

async function check(name, fn) {
  try {
    await fn();
    console.log("ok", name);
  } catch (error) {
    failures.push(name + ": " + error.message.split("\n")[0]);
    console.log("fail", name, error.message.split("\n")[0]);
  }
}

await check("home_mobile", async () => {
  await start(page);
  await page.getByRole("heading", { name: "I Need Help Now" }).waitFor();
  await page.getByRole("heading", { name: "I'm Experiencing Online Abuse" }).waitFor();
  await page.getByRole("heading", { name: "I'm Helping Someone" }).waitFor();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  assert.equal(overflow, false, "mobile horizontal overflow");
});

await check("help_now_urgent_and_safe", async () => {
  await start(page);
  await page.getByRole("link", { name: /Get help now/i }).first().click();
  await page.getByRole("button", { name: /Yes, I need urgent help now/i }).click();
  await page.getByRole("link", { name: /991/ }).waitFor();
  await page.getByRole("button", { name: "Back" }).click();
  await page.getByRole("button", { name: /No, I am safer right now/i }).click();
  await page.getByRole("button", { name: "Choose my area" }).click();
  await page.getByRole("button", { name: "Bole", exact: true }).click();
  await page.getByText(/places|Call first/i).first().waitFor();
});

await check("online_abuse_categories", async () => {
  await start(page);
  await page.getByRole("link", { name: /Explore options/i }).click();
  await page.getByRole("button", { name: /Sextortion/i }).click();
  await page.getByRole("heading", { name: "Safety guidance" }).waitFor();
  await page.getByRole("heading", { name: "Evidence-preservation checklist" }).waitFor();
  await page.getByRole("button", { name: "All categories" }).click();
  await page.getByRole("button", { name: /Suspicious messages or scams/i }).click();
  await page.getByPlaceholder("https://...").fill("https://bit.ly/test-check");
  await page.getByRole("button", { name: "Check", exact: true }).click();
  await page.getByText(/shortened|suspicious/i).first().waitFor();
});

await check("helping_someone", async () => {
  await start(page);
  await page.getByRole("link", { name: /See how to help/i }).click();
  await page.getByRole("heading", { name: "How to listen without blaming" }).waitFor();
  await page.getByRole("heading", { name: "What to do" }).waitFor();
  await page.getByRole("heading", { name: "What to avoid" }).waitFor();
});

await browser.close();
if (failures.length) {
  console.log(failures.join("\n"));
  process.exit(1);
}
