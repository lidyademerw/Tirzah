import assert from "node:assert/strict";
import { chromium } from "playwright";

const base = process.env.E2E_BASE_URL || "http://127.0.0.1:5173";

async function switchToEnglish(page) {
  await page.locator(".lang-btn").click();
  await page.getByRole("option", { name: "English" }).first().click();
}

const browser = await chromium.launch({ channel: "chrome", headless: true });

try {
  // 1. Landing -> Match -> Request contact -> Consent -> Reveal in <=4 taps + minor safeguarding + no exposed contact upfront
  {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    await page.goto(base + "/connect", { waitUntil: "networkidle" });
    await switchToEnglish(page);
    await page.getByRole("heading", { name: "You don't have to handle this alone." }).waitFor();
    await page.getByText("No account needed. We don't ask for your name, phone or email.").waitFor();
    await page.getByRole("button", { name: "Quick exit" }).first().waitFor();

    // Ensure no file upload inputs exist anywhere on Connect pages
    assert.equal(await page.locator('input[type="file"]').count(), 0);
    const bodyBeforeConsent = await page.locator("body").innerText();
    assert.equal(bodyBeforeConsent.includes("+251 90 000 0102"), false);
    assert.equal(bodyBeforeConsent.includes("Tigest S."), false);
    assert.equal(bodyBeforeConsent.includes("Meron A."), false);

    // Tap 1: Need + Match me
    await page.locator("#connect-need").selectOption("legal_information");
    await page.getByRole("button", { name: "Match me" }).click();
    await page.getByRole("heading", { name: /Dawit M\./ }).waitFor();

    // Tap 2: Request contact
    await page
      .locator("article")
      .filter({ hasText: "Dawit M." })
      .getByRole("button", { name: "Request contact" })
      .click();

    // Tap 3: Confirm consent -> Contact Reveal Screen
    await page.getByRole("button", { name: "Confirm & request contact" }).click();
    await page.getByRole("region", { name: "Revealed contact details" }).waitFor();
    await page.getByText("+251 90 000 0102 (Demo)").first().waitFor();
    await page.getByText("Use a safe device and number. Quick exit is available.").waitFor();

    // Under-18 safeguarding filter restricts to safeguarding-trained volunteers only
    await page.getByLabel(/under 18/i).check();
    await page.getByText(/Safeguarding notice:/i).waitFor();
    await page.getByRole("heading", { name: /Rahel T\./ }).waitFor();
    assert.equal(await page.locator("article").filter({ hasText: "Dawit M." }).count(), 0);

    await page.close();
    console.log("ok connect_4tap_reveal_and_safeguarding");
  }

  // 2. Two-tab real-time WebSocket chat between Seeker & Volunteer + crisis banner + delete conversation
  {
    const seekerCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const volunteerCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } });

    const seekerPage = await seekerCtx.newPage();
    await seekerPage.goto(base + "/connect", { waitUntil: "networkidle" });
    await switchToEnglish(seekerPage);
    await seekerPage
      .locator("article")
      .filter({ hasText: "Rahel T." })
      .getByRole("button", { name: "Message in TIRZAH" })
      .click();
    await seekerPage.waitForURL(/\/connect\/chat\/.+/);
    const chatUrl = new URL(seekerPage.url());
    const convId = chatUrl.pathname.split("/").pop();

    // Volunteer signs in on tab 2 with Password + Mandatory 2FA and opens same chat
    const volPage = await volunteerCtx.newPage();
    await volPage.goto(base + "/connect/volunteer", { waitUntil: "networkidle" });
    await switchToEnglish(volPage);
    await volPage.getByLabel("Volunteer email or phone").fill("rahel@demo.tirzah.local");
    await volPage.getByLabel("Volunteer password").fill("TirzahDemo#2026");
    await volPage.getByRole("button", { name: "Continue to 2FA" }).click();
    await volPage.getByLabel("6-digit 2FA code").fill("123456");
    await volPage.getByRole("button", { name: "Verify 2FA code" }).click();
    await volPage.getByText(convId).waitFor();
    await volPage.goto(`${base}/connect/chat/${convId}?role=volunteer`, { waitUntil: "networkidle" });
    await volPage.getByRole("button", { name: "Quick exit" }).first().waitFor();

    // Confirm no file input in chat
    assert.equal(await seekerPage.locator('input[type="file"]').count(), 0);

    // Seeker sends crisis message -> appears live on Volunteer tab + 991 alert on both
    await seekerPage.getByLabel("Message text").fill("Hello from seeker, I am afraid I might hurt myself");
    await seekerPage.getByRole("button", { name: "Send" }).click();
    await volPage.getByText("Hello from seeker, I am afraid I might hurt myself").waitFor();
    await seekerPage.getByRole("link", { name: /Call 991/ }).waitFor();
    await volPage.getByRole("link", { name: /Call 991/ }).waitFor();

    // Volunteer sends real-time reply -> appears on Seeker tab
    await volPage.getByLabel("Message text").fill("I am listening calmly. Help on 991 is available.");
    await volPage.getByRole("button", { name: "Send" }).click();
    await seekerPage.getByText("I am listening calmly. Help on 991 is available.").waitFor();

    // Seeker generates 4-word resume code -> second device resumes same conversation -> End and delete
    await seekerPage.getByRole("button", { name: "Save my chat to another device" }).click();
    const resumeCode = await seekerPage.locator("p.font-mono.font-bold").innerText();
    assert.equal(resumeCode.trim().split("-").length, 4);

    const device2Ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const device2Page = await device2Ctx.newPage();
    await device2Page.goto(base + "/connect", { waitUntil: "networkidle" });
    await switchToEnglish(device2Page);
    await device2Page.getByRole("button", { name: "Resume a saved chat" }).click();
    await device2Page.getByLabel("4-word resume code").fill(resumeCode.trim());
    await device2Page.getByRole("button", { name: "Resume chat" }).click();
    await device2Page.getByRole("link", { name: /Open chat with Rahel T\./ }).first().click();
    await device2Page.getByText("I am listening calmly. Help on 991 is available.").waitFor();

    await device2Page.getByRole("button", { name: "End and delete this conversation" }).click();
    await device2Page.waitForURL(/\/connect$/);

    await device2Ctx.close();
    await seekerCtx.close();
    await volunteerCtx.close();
    console.log("ok connect_realtime_two_tab_chat_2fa_resume_and_delete");
  }
} finally {
  await browser.close();
}
