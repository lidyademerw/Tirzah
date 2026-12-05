import assert from "node:assert/strict";
import { chromium } from "playwright";

const base = process.env.E2E_BASE_URL || "http://127.0.0.1:5173";

const SAMPLE_SERVICES = [
  {
    id: 101,
    name: "Verified Bole One-Stop",
    name_en: "Verified Bole One-Stop",
    name_am: "ቦሌ አንድ ማዕከል",
    category: "one_stop_center",
    support_categories: ["emergency_protection", "healthcare", "counseling_psychosocial", "womens_support"],
    sub_city: "Bole",
    latitude: 8.998,
    longitude: 38.804,
    coordinates_valid: true,
    address_text: "Bole Medhanialem",
    contact: "+251115550101",
    services: ["listening", "post_exposure_medication"],
    hours: { is_24h: true, mon: { open: "00:00", close: "23:59" } },
    female_provider_available: true,
    verification_status: "verified",
    verified_real: true,
    verification_method: "phone",
    last_verified_at: "2026-12-01T10:00:00+00:00",
    source: "Phone verification by TIRZAH team",
    is_fictional: false,
    fictional_label: null,
    open_now: true,
    stale: false,
    stale_label: null,
    partner_label: null,
    unverified_label: null,
    distance_km: 0.5,
  },
  {
    id: 102,
    name: "FICTIONAL Kirkos Legal Desk",
    name_en: "FICTIONAL Kirkos Legal Desk",
    name_am: "ልብ ወለድ የሕግ ዴስክ",
    category: "legal_aid",
    support_categories: ["legal_assistance"],
    sub_city: "Kirkos",
    latitude: 9.008,
    longitude: 38.768,
    coordinates_valid: true,
    address_text: "Kirkos",
    contact: "DEMO-NOT-A-REAL-LINE",
    services: ["information"],
    hours: {},
    female_provider_available: true,
    verification_status: "verified",
    verified_real: false,
    verification_method: "demo_record_check",
    last_verified_at: "2026-12-01T10:00:00+00:00",
    source: "fictional_demo_seed",
    is_fictional: true,
    fictional_label: "Fictional demo record — not a real organization.",
    open_now: null,
    stale: false,
    stale_label: null,
    partner_label: null,
    unverified_label: null,
    distance_km: 3.5,
  },
];

const AVAILABLE_CATS = [
  "legal_assistance",
  "womens_support",
  "counseling_psychosocial",
  "healthcare",
  "emergency_protection",
];

async function switchToEnglish(page) {
  await page.locator(".lang-btn").click();
  await page.getByRole("option", { name: "English" }).first().click();
}

const browser = await chromium.launch({ channel: "chrome", headless: true });

try {
  // 1. Live seeded Find Help & Leaflet container dimensions + sub-city + permission prompt check (unmocked backend)
  {
    const context = await browser.newContext({
      viewport: { width: 1280, height: 800 },
      permissions: ["geolocation"],
      geolocation: { latitude: 9.005, longitude: 38.79 },
    });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (err) => errors.push(err.message));

    await page.goto(base + "/find", { waitUntil: "networkidle" });
    await switchToEnglish(page);
    await page.getByLabel("What kind of support are you looking for?").waitFor();
    await page.getByRole("heading", { name: /Gandhi Memorial Hospital/i }).waitFor();
    assert.equal(await page.getByText(/fictional/i).count(), 0, "live DB must not show fictional centers");

    const mapMetrics = await page.evaluate(() => {
      const container = document.querySelector(".leaflet-container");
      const rect = container?.getBoundingClientRect();
      return {
        hasContainer: Boolean(container),
        width: rect?.width || 0,
        height: rect?.height || 0,
        markers: document.querySelectorAll(".leaflet-marker-icon").length,
      };
    });
    assert.equal(mapMetrics.hasContainer, true);
    assert.ok(mapMetrics.width > 300, `expected map width > 300, got ${mapMetrics.width}`);
    assert.ok(mapMetrics.height >= 300, `expected map height >= 300, got ${mapMetrics.height}`);
    assert.ok(mapMetrics.markers >= 8, `expected real verified markers >= 8, got ${mapMetrics.markers}`);

    // Pick a sub-city ("Kirkos") -> shows real verified support centers around Kirkos
    await page.getByRole("button", { name: /Choose my area/i }).click();
    await page.getByRole("option", { name: "Kirkos", exact: true }).click();
    await page.getByRole("heading", { name: /Gandhi Memorial Hospital/i }).waitFor();

    // Click "Use my location" -> asks explicit permission first -> Allow location -> shows nearest centers + user pin
    await page.getByRole("button", { name: /Use my location/i }).click();
    await page.getByRole("heading", { name: "Allow one-time location access?" }).waitFor();
    await page.getByRole("button", { name: "Allow location" }).click();
    await page.getByText(/km away/i).first().waitFor();

    // Non-existent manual query -> shows honest empty state without fake pins
    await page.getByLabel("Search by city, neighborhood, or area").fill("zzzzznonexistent");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.getByRole("heading", { name: "No matching support locations are listed yet" }).waitFor();
    await page.getByRole("link", { name: /991/ }).waitFor();
    assert.equal(await page.locator(".leaflet-marker-icon").count(), 0, "must not invent fake markers when empty");

    assert.deepEqual(errors, []);
    await context.close();
    console.log("ok find_live_seeded_subcity_and_location");
  }

  // 2. Category dropdown filtering, manual search, View on map, and GPS permission flows (mobile 390x844)
  {
    const context = await browser.newContext({
      viewport: { width: 390, height: 844 },
      permissions: ["geolocation"],
      geolocation: { latitude: 9.0, longitude: 38.8 },
    });
    const page = await context.newPage();

    await page.route(/\/api\/services(\/search)?(\?.*)?$/, async (route) => {
      const url = new URL(route.request().url());
      if (url.pathname === "/api/services" && route.request().method() === "GET") {
        const supCat = url.searchParams.get("support_category");
        const filtered = (supCat && supCat !== "all"
          ? SAMPLE_SERVICES.filter((s) => s.support_categories.includes(supCat))
          : SAMPLE_SERVICES
        ).map((s) => ({ ...s, distance_km: null }));
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            services: filtered,
            available_support_categories: AVAILABLE_CATS,
          }),
        });
      }
      if (url.pathname === "/api/services/search" && route.request().method() === "POST") {
        const body = route.request().postDataJSON() || {};
        let filtered = [...SAMPLE_SERVICES];
        if (body.support_category && body.support_category !== "all") {
          filtered = filtered.filter((s) => s.support_categories.includes(body.support_category));
        }
        if (body.query) {
          const q = body.query.toLowerCase();
          filtered = filtered.filter(
            (s) =>
              s.name.toLowerCase().includes(q) ||
              s.sub_city.toLowerCase().includes(q) ||
              s.address_text.toLowerCase().includes(q),
          );
        }
        if (body.sub_city) {
          filtered = filtered.filter((s) => s.sub_city.toLowerCase() === body.sub_city.toLowerCase());
        }
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            fallback_level: filtered.length ? "sub_city" : "none",
            summary_key: filtered.length ? "search.summary.near" : "search.summary.none",
            summary_values: { count: filtered.length, area: body.sub_city || body.query || "Bole" },
            area: body.sub_city || "Bole",
            outside: false,
            available_support_categories: AVAILABLE_CATS,
            services: filtered.map((s) => ({
              ...s,
              distance_km: body.lat != null ? s.distance_km : null,
            })),
            emergency: filtered.length ? [] : [{ name_key: "emergency.number_name", phone: "991" }],
          }),
        });
      }
      return route.continue();
    });

    await page.goto(base + "/find", { waitUntil: "networkidle" });
    await switchToEnglish(page);

    // Both markers & cards load initially; fictional row is clearly badged fictional, not verified
    await page.getByRole("heading", { name: "Verified Bole One-Stop" }).waitFor();
    await page.getByRole("heading", { name: "FICTIONAL Kirkos Legal Desk" }).waitFor();
    await page.getByText("Fictional demo record").first().waitFor();
    assert.equal(await page.locator(".leaflet-marker-icon").count(), 2);

    // Empty categories are disabled in dropdown
    const digitalOptionDisabled = await page
      .locator('#support-category option[value="digital_safety"]')
      .evaluate((opt) => opt.disabled);
    assert.equal(digitalOptionDisabled, true);

    // Filter by Legal assistance -> filters both list and map markers to 1
    await page.getByLabel("What kind of support are you looking for?").selectOption("legal_assistance");
    await page.getByRole("heading", { name: "Verified Bole One-Stop" }).waitFor({ state: "detached" });
    await page.getByRole("heading", { name: "FICTIONAL Kirkos Legal Desk" }).waitFor();
    assert.equal(await page.locator(".leaflet-marker-icon").count(), 1);

    // Reset filter -> restores both
    await page.getByRole("button", { name: "Reset filter" }).click();
    await page.getByRole("heading", { name: "Verified Bole One-Stop" }).waitFor();
    assert.equal(await page.locator(".leaflet-marker-icon").count(), 2);

    // Option B: Manual search without location permission
    await page.getByLabel("Search by city, neighborhood, or area").fill("Bole Medhanialem");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.getByRole("heading", { name: "FICTIONAL Kirkos Legal Desk" }).waitFor({ state: "detached" });
    await page.getByRole("heading", { name: "Verified Bole One-Stop" }).waitFor();

    // View on map opens marker preview popup
    await page.getByRole("button", { name: "View on map" }).first().click();
    await page.locator(".leaflet-popup-content").getByText("Verified Bole One-Stop").waitFor();

    // Option A: Use my location asks permission first, cancel switches to manual search, allow shows user marker + services sorted by distance
    await page.getByRole("button", { name: /Use my location/i }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Search manually instead" }).click();
    assert.equal(await page.getByRole("dialog").count(), 0);

    await page.getByRole("button", { name: /Use my location/i }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Allow location" }).click();
    await page.getByText(/0\.5 km away/i).waitFor();
    assert.equal(await page.locator(".leaflet-marker-icon").count(), 3); // 2 services + 1 user pin

    // Mobile horizontal overflow check
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    assert.equal(overflow, false, "mobile horizontal overflow detected");
    await context.close();
    console.log("ok find_filters_search_location_popup_mobile");
  }

  // 3. Denied geolocation permission handled gracefully
  {
    const context = await browser.newContext({
      viewport: { width: 390, height: 844 },
      permissions: [],
    });
    const page = await context.newPage();
    await page.addInitScript(() => {
      navigator.geolocation.getCurrentPosition = (_ok, err) => {
        err({ code: 1, message: "Permission denied" });
      };
    });
    await page.goto(base + "/find", { waitUntil: "networkidle" });
    await switchToEnglish(page);
    await page.getByRole("button", { name: /Use my location/i }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Allow location" }).click();
    await page.getByText(/Location permission was declined/i).waitFor();
    await context.close();
    console.log("ok find_location_denied_graceful");
  }
} finally {
  await browser.close();
}
