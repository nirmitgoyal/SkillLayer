import { expect, test, type APIRequestContext } from "@playwright/test";

const apiBaseUrl = process.env.VITE_API_BASE_URL ?? "http://127.0.0.1:4173";
const localDevAuth = { authorization: "Bearer local-dev" };
const reviewPackageName = /Lead_Qualification_Skill/;

test.describe.skip("retired review workspace entry path", () => {
async function resetSyntheticReviewPackage(request: APIRequestContext) {
  const response = await request.post(`${apiBaseUrl}/api/reviews/import`, { headers: localDevAuth });
  expect(response.ok()).toBe(true);
}

test.beforeEach(async ({ request }) => {
  await resetSyntheticReviewPackage(request);
});

test("saving a non-default file keeps that file selected", async ({ page }) => {
  // Regression: ISSUE-001 - saving README.md jumped the editor back to skill_contract.json.
  // Found by /qa on 2026-05-12
  // Report: .gstack/qa-reports/qa-report-localhost-5173-2026-05-12.md
  await page.goto("/");
  await page.getByRole("button", { name: "Dev", exact: true }).click();
  await page.getByRole("button", { name: reviewPackageName }).click();

  await page.getByRole("button", { name: "README.md" }).click();
  await expect(page.getByRole("heading", { name: "README.md" })).toBeVisible();

  const readmeEdit = "# Lead Qualification\n\nRegression edit should keep README.md selected.\n";
  await page.getByLabel("File content").fill(readmeEdit);
  await page.getByRole("button", { name: "Save draft" }).click();

  await expect(page.locator(".state-strip")).toContainText("Version 2");
  await expect(page.getByRole("button", { name: "README.md" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("heading", { name: "README.md" })).toBeVisible();
  await expect(page.getByLabel("File content")).toHaveValue(readmeEdit);
});
});
