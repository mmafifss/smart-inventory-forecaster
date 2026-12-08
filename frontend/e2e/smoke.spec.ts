import { expect, test } from "@playwright/test";

test("SDIFE core flows: dashboard, theme, i18n, navigation, and alerts", async ({ page }) => {
  await page.goto("/");

  // Dashboard loads KPIs and Restock table
  await expect(page.locator("h1")).toContainText(/Smart Demand|SDIFE/i);
  await expect(page.locator("table").last()).toBeVisible();

  // Theme toggle cycles cleanly
  const themeBtn = page.getByRole("button", { name: "Toggle theme" });
  await themeBtn.click();

  // EN | ID switcher translates headings
  await page.getByRole("button", { name: "id", exact: true }).click();
  await expect(page.getByRole("button", { name: "Laporan" })).toBeVisible();
  await page.getByRole("button", { name: "en", exact: true }).click();
  await expect(page.getByRole("button", { name: "Reports" })).toBeVisible();

  // PR Planner drawer: strategy toggle & destination warehouse selector
  await page.getByRole("button", { name: "Plan with budget" }).click();
  await expect(page.locator("#pr-strategy-select")).toBeVisible();
  await expect(page.locator("#pr-wh-select")).toBeVisible();
  await page.locator("#pr-strategy-select").selectOption("VALUE_PER_DOLLAR");
  await page.getByRole("button", { name: "Close PR planner" }).click();

  // Purchase Orders: New Purchase Order modal opens cleanly
  await page.getByRole("button", { name: /Purchase Orders/i }).click();
  await page.getByRole("button", { name: "New Purchase Order" }).click();
  await expect(page.getByRole("heading", { name: "New Purchase Order" })).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).last().click();

  // Navigate to Reports
  await page.getByRole("button", { name: "Reports" }).click();
  await expect(page.getByText("Executive Inventory & Supplier Report")).toBeVisible();

  // Navigate to Master Data -> Promo Calendar, Warehouses, Sourcing
  await page.getByRole("button", { name: "Master Data" }).click();
  await page.getByRole("button", { name: "Promo Calendar" }).click();
  await expect(page.getByText("Year-End Mega Sale")).toBeVisible();
  await page.getByRole("button", { name: "Warehouses" }).click();
  await expect(page.getByText("WH-CTR")).toBeVisible();
  await page.getByRole("button", { name: "Sourcing" }).click();
  await expect(page.getByText("Add / Update Offer")).toBeVisible();
  await page.getByRole("button", { name: "CSV Import" }).click();
  await expect(page.getByRole("button", { name: "Smart Import Wizard" })).toBeVisible();
  await page.getByRole("button", { name: "Data Health" }).click();
  await expect(page.getByText("Store & Warehouse Closure Calendar")).toBeVisible();

  // Navigate to Transfers & Expiry -> FEFO Batch Expiry & Consume modal
  await page.getByRole("button", { name: "Transfers & Expiry" }).click();
  await expect(page.getByText("Rebalancing Recommendations")).toBeVisible();
  await page.getByRole("button", { name: "FEFO Batch Expiry" }).click();
  await expect(page.getByText("Capital at Expiry Risk")).toBeVisible();
  await page.getByRole("button", { name: "Consume" }).first().click();
  await expect(page.getByText(/Consume Batch Units/i)).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).last().click();

  // Open Alerts Drawer
  await page.getByRole("button", { name: "Alert Center" }).click();
  await expect(page.getByRole("heading", { name: "Alert Center" })).toBeVisible();
});
