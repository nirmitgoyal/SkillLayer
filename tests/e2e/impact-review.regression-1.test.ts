import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const apiBaseUrl = process.env.VITE_API_BASE_URL ?? "http://127.0.0.1:4173";
const localDevAuth = { authorization: "Bearer local-dev" };
const reviewId = "review.budget.2026-05-11";
const reviewPackageName = /Lead_Qualification_Skill/;

test.describe.skip("retired review workspace entry path", () => {
async function resetSyntheticReviewPackage(request: APIRequestContext) {
  const response = await request.post(`${apiBaseUrl}/api/reviews/import`, { headers: localDevAuth });
  expect(response.ok()).toBe(true);
}

async function createReadySubmittedReview(request: APIRequestContext) {
  await resetSyntheticReviewPackage(request);
  const readyResponse = await request.post(`${apiBaseUrl}/api/test-only/ready-draft`, { headers: localDevAuth });
  expect(readyResponse.ok()).toBe(true);
  const submitResponse = await request.post(`${apiBaseUrl}/api/reviews/${reviewId}/submit`, { headers: localDevAuth });
  expect(submitResponse.ok()).toBe(true);
}

async function openDevReview(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Dev", exact: true }).click();
  await page.getByRole("button", { name: reviewPackageName }).click();
}

async function openManagerReview(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Manager", exact: true }).click();
  await page.getByRole("button", { name: reviewPackageName }).click();
}

test("unsafe Manager request-changes text is cleared and replaced with a safe visible error", async ({ page }) => {
  // Regression: ISSUE-001 — unsafe Manager rejection kept raw source text in the textarea.
  // Found by /qa on 2026-05-11
  // Report: .gstack/qa-reports/qa-report-127-0-0-1-2026-05-11.md
  await createReadySubmittedReview(page.request);
  await openManagerReview(page);

  let requestChangesCallCount = 0;
  await page.route(`**/api/reviews/${reviewId}/request-changes`, (route) => {
    requestChangesCallCount++;
    route.abort();
  });

  const unsafeComment = "raw CRM payload: lead email test@example.com";
  await page.getByLabel("Request changes comment").fill(unsafeComment);
  await page.getByRole("button", { name: "Request changes" }).click();

  await expect(page.getByRole("alert")).toHaveText("Request changes rejected. Remove customer data or raw source details and try again.");
  await expect(page.getByLabel("Request changes comment")).toHaveValue("");
  await expect(page.locator("body")).not.toContainText(unsafeComment);
  await expect(page.locator(".state-strip")).toContainText(/Submitted/);
  expect(requestChangesCallCount).toBe(0);
});

test("mobile review tabs fit all labels without clipping", async ({ page }, testInfo) => {
  // Regression: ISSUE-002 — the 390px tab bar clipped the Comments label.
  // Found by /qa on 2026-05-11
  // Report: .gstack/qa-reports/qa-report-127-0-0-1-2026-05-11.md
  test.skip(testInfo.project.name !== "mobile", "Mobile tab clipping only applies below the mobile breakpoint.");

  await resetSyntheticReviewPackage(page.request);
  await openDevReview(page);

  const tabLabels = ["Files", "Diff", "Blockers", "Comments", "Handoff"];
  for (const label of tabLabels) {
    await expect(page.getByRole("button", { name: label, exact: true })).toBeVisible();
  }

  const clippedLabels = await page.locator(".mobile-tabs__button").evaluateAll((buttons) =>
    buttons
      .filter((button) => button.scrollWidth > button.clientWidth + 1)
      .map((button) => button.textContent?.trim() ?? "")
  );
  expect(clippedLabels).toEqual([]);
});
});
