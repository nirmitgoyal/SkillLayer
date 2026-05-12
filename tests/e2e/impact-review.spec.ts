import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const apiBaseUrl = process.env.VITE_API_BASE_URL ?? "http://127.0.0.1:4173";
const localDevAuth = { authorization: "Bearer local-dev" };
const reviewId = "review.budget.2026-05-11";
const reviewPackageName = /Lead_Qualification_Skill/;
const forbiddenUiCopy = /n8n|ElevenLabs|raw CRM|raw payload|sync to|write to workflow|assign owner|due date|verified live/i;

test.describe.skip("retired review workspace entry path", () => {
async function resetSyntheticReviewPackage(request: APIRequestContext) {
  const response = await request.post(`${apiBaseUrl}/api/reviews/import`, { headers: localDevAuth });
  expect(response.ok()).toBe(true);
}

async function openDevReview(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Dev", exact: true }).click();
  await page.getByRole("button", { name: reviewPackageName }).click();
}

async function createReadySubmittedReview(request: APIRequestContext) {
  await resetSyntheticReviewPackage(request);
  const readyResponse = await request.post(`${apiBaseUrl}/api/test-only/ready-draft`, { headers: localDevAuth });
  expect(readyResponse.ok()).toBe(true);
  const submitResponse = await request.post(`${apiBaseUrl}/api/reviews/${reviewId}/submit`, { headers: localDevAuth });
  expect(submitResponse.ok()).toBe(true);
}

test.beforeEach(async ({ request }) => {
  await resetSyntheticReviewPackage(request);
});

test("Dev can inspect, edit, save, and see submit blockers", async ({ page }, testInfo) => {
  await openDevReview(page);

  const stateStrip = page.locator(".state-strip");
  await expect(page.getByRole("heading", { name: "skill_contract.json" })).toBeVisible();
  await expect(stateStrip).toContainText("Version 1");
  await expect(stateStrip).toContainText("Scenario coverage is incomplete.");

  await page.getByRole("button", { name: "README.md" }).click();
  await page.getByLabel("File content").fill("# Lead Qualification\n\nSynthetic draft edit.\n");
  await page.getByRole("button", { name: "Save draft" }).click();

  await expect(stateStrip).toContainText("Version 2");
  await expect(stateStrip).toContainText("Scenario coverage is incomplete.");

  const submitButton = page.getByRole("button", { name: "Submit" });
  if (testInfo.project.name === "desktop") {
    await expect(submitButton).toBeDisabled();
  } else {
    await expect(stateStrip).toContainText("Scenario coverage is incomplete.");
  }
});

test("Manager can approve a submitted review and export the locked artifact", async ({ page }) => {
  await createReadySubmittedReview(page.request);

  await page.goto("/");
  await page.getByRole("button", { name: "Manager", exact: true }).click();
  await page.getByRole("button", { name: reviewPackageName }).click();

  await expect(page.locator(".state-strip")).toContainText(/Submitted/);
  await page.getByRole("button", { name: "Approve" }).click();

  await expect(page.locator(".state-strip")).toContainText(/Approved/);
  await expect(page.getByRole("button", { name: "Export approved artifact" })).toBeVisible();

  await page.getByRole("button", { name: "Export approved artifact" }).click();
  await expect(page.getByText("skill_approval_artifact.v0")).toBeVisible();
  await expect(page.getByText(/sha256:[a-f0-9]{64}/)).toBeVisible();
  await expect(page.getByText(/Affected scenarios: scenario\.invalid_budget\.chat, scenario\.invalid_budget\.voice/)).toBeVisible();
  await expect(page.getByText(/Approval rationale: Submitted folder passed validation/)).toBeVisible();
  await expect(page.locator("body")).not.toContainText(forbiddenUiCopy);
  await expect(page.getByRole("button", { name: "Save draft" })).toHaveCount(0);
});

test("Manager requests changes and Dev can revise the returned review", async ({ page }) => {
  await createReadySubmittedReview(page.request);

  await page.goto("/");
  await page.getByRole("button", { name: "Manager", exact: true }).click();
  await page.getByRole("button", { name: reviewPackageName }).click();
  await page.getByLabel("Request changes comment").fill("Please add the budget edge case before approval.");
  await page.getByRole("button", { name: "Request changes" }).click();
  await expect(page.locator(".state-strip")).toContainText(/Changes Requested/);

  await page.getByRole("button", { name: "Dev", exact: true }).click();
  await page.getByRole("button", { name: reviewPackageName }).click();
  await expect(page.locator(".state-strip")).toContainText(/Changes Requested/);
  await page.getByRole("button", { name: "README.md" }).click();
  await page.getByLabel("File content").fill("# Lead Qualification\n\nRevision after Manager request.\n");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.locator(".state-strip")).toContainText("Version 3");
  await expect(page.getByRole("button", { name: "Submit" })).toBeEnabled();
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.locator(".state-strip")).toContainText(/Submitted/);
});

test("UI does not render forbidden raw or downstream-tool copy", async ({ page }) => {
  await openDevReview(page);

  await expect(page.locator("body")).not.toContainText(forbiddenUiCopy);
});

test("approval readiness stays visible on mobile tabs", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "mobile", "Mobile tab pinning only applies below the mobile breakpoint.");

  await openDevReview(page);

  const pinnedReadiness = page.locator(".approval-summary-mobile");
  await expect(pinnedReadiness).toBeVisible();
  await expect(pinnedReadiness).toContainText("Approval readiness");

  await page.getByRole("button", { name: "Diff" }).click();
  await expect(pinnedReadiness).toBeVisible();
  await expect(pinnedReadiness).toContainText("Approval readiness");

  await page.getByRole("button", { name: "Blockers" }).click();
  await expect(pinnedReadiness).toBeVisible();
  await expect(pinnedReadiness).toContainText("Approval readiness");

  await page.getByRole("button", { name: "Comments" }).click();
  await expect(pinnedReadiness).toBeVisible();
  await expect(pinnedReadiness).toContainText("Approval readiness");

  await page.getByRole("button", { name: "Handoff" }).click();
  await expect(pinnedReadiness).toBeVisible();
  await expect(pinnedReadiness).toContainText("Approval readiness");
});
});
