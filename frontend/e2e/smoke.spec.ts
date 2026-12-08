import { expect, test } from "@playwright/test";

test("SDIFE core flows: dashboard, theme, i18n, navigation, and alerts", async ({ page }) => {
  await page.goto("/");

  // Dashboard loads KPIs and Restock table
  await expect(page.locator("h1")).toContainText(/Smart Demand|SDIFE/i);
  await expect(page.locator("table")).toBeVisible();

  // Theme toggle cycles cleanly
  const themeBtn = page.getByRole("button", { name: "Toggle theme" });
  await themeBtn.click();

  // EN | ID switcher translates headings
  await page.getByRole("button", { name: "id", exact: true }).click();
  await expect(page.getByRole("button", { name: "Laporan" })).toBeVisible();
  await page.getByRole("button", { name: "en", exact: true }).click();
  await expect(page.getByRole("button", { name: "Reports" })).toBeVisible();

  // Navigate to Reports
  await page.getByRole("button", { name: "Reports" }).click();
  await expect(page.getByText("Executive Inventory & Supplier Report")).toBeVisible();

  // Navigate to Master Data -> Promo Calendar & Warehouses
  await page.getByRole("button", { name: "Master Data" }).click();
  await page.getByRole("button", { name: "Promo Calendar" }).click();
  await expect(page.getByText("Year-End Mega Sale")).toBeVisible();
  await page.getByRole("button", { name: "Warehouses" }).click();
  await expect(page.getByText("WH-CTR")).toBeVisible();
  await page.getByRole("button", { name: "Sourcing" }).click();
  await expect(page.getByText("Add / Update Offer")).toBeVisible();

  // Navigate to Transfers & Expiry
  await page.getByRole("button", { name: "Transfers & Expiry" }).click();
  await expect(page.getByText("Rebalancing Recommendations")).toBeVisible();
  await page.getByRole("button", { name: "FEFO Batch Expiry" }).click();
  await expect(page.getByText("Capital at Expiry Risk")).toBeVisible();

  // Open Alerts Drawer
  await page.getByRole("button", { name: "Alert Center" }).click();
  await expect(page.getByRole("heading", { name: "Alert Center" })).toBeVisible();
});
