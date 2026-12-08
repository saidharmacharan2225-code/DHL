// Captures documentation screenshots. Needs the API (:8100) and Vite (:5180) running.
// Usage: node e2e/screenshots.mjs
import { chromium } from "@playwright/test";
import { fileURLToPath } from "node:url";

const out = new URL("../../docs/screenshots/", import.meta.url);
const browser = await chromium.launch({ channel: process.env.E2E_BROWSER_CHANNEL ?? "msedge" });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
const shot = (name) => page.screenshot({ path: fileURLToPath(new URL(`${name}.png`, out)) });

await page.goto("http://localhost:5180/login");
await page.waitForTimeout(800);
await shot("01-login");
await page.getByLabel("Work email").fill("admin@sentinel.local");
await page.getByLabel("Password").fill("Admin#Sentinel2026");
await page.getByRole("button", { name: "Sign in" }).click();
await page.getByRole("heading", { name: "Network overview" }).waitFor();
await page.waitForTimeout(5000);
await shot("02-overview");

await page.goto("http://localhost:5180/shipments?risk_band=high,critical");
await page.locator("tbody tr").first().waitFor();
await shot("03-shipments");

const link = page.locator("tbody tr").first().locator("a").first();
await link.click();
await page.getByText("Recovery planner").waitFor();
await page.waitForTimeout(3000);
await shot("04-shipment-detail");
await page.getByText("Recovery planner").scrollIntoViewIfNeeded();
await page.waitForTimeout(800);
await shot("05-recovery-planner");

await page.goto("http://localhost:5180/exceptions");
await page.locator("tbody tr").first().waitFor();
await shot("06-exceptions");
await page.locator("tbody tr").first().locator("a").first().click();
await page.getByRole("heading", { name: /Case #/ }).waitFor();
await shot("07-exception-detail");

await page.goto("http://localhost:5180/disruptions");
await page.waitForTimeout(3000);
await shot("08-disruptions");

await page.goto("http://localhost:5180/analytics");
await page.waitForTimeout(3000);
await shot("09-analytics");

await page.goto("http://localhost:5180/models");
await page.waitForTimeout(2500);
await shot("10-risk-model");

await page.goto("http://localhost:5180/admin");
await page.waitForTimeout(2000);
await shot("11-admin");

await browser.close();
console.log("screenshots written");
