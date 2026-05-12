import { expect, test } from "@playwright/test";

const apiBaseUrl = process.env.VITE_API_BASE_URL ?? "http://127.0.0.1:4173";
const localDevAuth = { authorization: "Bearer local-dev" };

test.beforeEach(async ({ request }) => {
  const response = await request.post(`${apiBaseUrl}/api/reviews/import`, { headers: localDevAuth });
  expect(response.ok()).toBe(true);
});

test("Skills tab shell does not expose legacy persona controls", async ({ page }) => {
  // Regression: ISSUE-001 - stale Dev/Manager/Admin controls leaked the old approval workspace shell.
  // Found by /qa on 2026-05-12
  // Report: .gstack/qa-reports/qa-report-127-0-0-1-2026-05-12.md
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Skills", exact: true })).toBeVisible();
  await expect(page.locator(".app-topbar")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^(Dev|Manager|Admin)$/ })).toHaveCount(0);
  await expect(page.locator("body")).not.toContainText(/Dev Reviewer|Manager Reviewer|Admin Reviewer|Persona changed/i);
});
