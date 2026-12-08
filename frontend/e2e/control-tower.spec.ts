import { expect, test, type Page } from "@playwright/test";

// Seeded demo accounts (see backend/.env.example and README).
const CONTROLLER = { email: "controller@sentinel.local", password: "Control#Tower2026" };
const ANALYST = { email: "analyst@sentinel.local", password: "Analyst#Insight2026" };

async function signIn(page: Page, who: { email: string; password: string }) {
  await page.goto("/login");
  await page.getByLabel("Work email").fill(who.email);
  await page.getByLabel("Password").fill(who.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Network overview" })).toBeVisible();
}

test("rejects a wrong password", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Work email").fill(CONTROLLER.email);
  await page.getByLabel("Password").fill("not-the-password-1");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toContainText("Invalid email or password");
});

test("overview shows live KPIs and connects to the event stream", async ({ page }) => {
  await signIn(page, CONTROLLER);
  await expect(page.getByText("Active shipments")).toBeVisible();
  await expect(page.getByText("Live", { exact: true })).toBeVisible({ timeout: 20_000 });
  await expect(page.locator(".leaflet-container").first()).toBeVisible();
});

test("search finds a shipment and the detail page explains its risk", async ({ page }) => {
  await signIn(page, CONTROLLER);
  await page.getByRole("link", { name: "Shipments" }).click();
  const first = page.locator("tbody tr").first().locator("a").first();
  const tracking = (await first.textContent())!.trim();
  await page.getByLabel("Search by tracking number or customer").fill(tracking.slice(-6));
  await expect(page.locator("tbody tr").first()).toContainText(tracking);
  await page.getByRole("link", { name: tracking }).first().click();
  await expect(page.getByRole("heading", { name: tracking })).toBeVisible();
  await expect(page.getByText("Delay risk")).toBeVisible();
  await expect(page.getByText("Recovery planner")).toBeVisible();
});

test("controller assigns an exception and adds a note", async ({ page }) => {
  await signIn(page, CONTROLLER);
  await page.goto("/exceptions?status=active");
  await page.locator("tbody tr").first().locator("a").first().click();
  await expect(page.getByRole("heading", { name: /Case #\d+/ })).toBeVisible();
  await page.getByLabel("Owner").selectOption({ label: "Priya Raman (you)" });
  await expect(page.getByLabel("Owner")).toHaveValue(/\d+/);
  const note = `E2E check ${Date.now()}`;
  await page.getByLabel("Add a note").fill(note);
  await page.getByRole("button", { name: "Add note" }).click();
  await expect(page.getByText(note)).toBeVisible();
});

test("analyst can read but not act", async ({ page }) => {
  await signIn(page, ANALYST);
  await page.goto("/disruptions");
  await expect(page.getByText("Controllers and admins can inject what-if disruptions.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Administration" })).toHaveCount(0);
});
