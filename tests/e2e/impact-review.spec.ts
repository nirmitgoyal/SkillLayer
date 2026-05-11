import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const apiBaseUrl = "http://127.0.0.1:4173";
const localDevAuth = { authorization: "Bearer local-dev" };
const reviewPackageName = /Lead_Qualification_Skill/;
const forbiddenUiCopy = /n8n|ElevenLabs|raw CRM|raw payload|sync to|write to workflow|assign owner|due date|verified live/i;

async function resetSyntheticReviewPackage(request: APIRequestContext) {
  const response = await request.post(`${apiBaseUrl}/api/reviews/import`, { headers: localDevAuth });
  expect(response.ok()).toBe(true);
}

async function openDevReview(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Dev" }).click();
  await page.getByRole("button", { name: reviewPackageName }).click();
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

test("Manager can inspect empty queue context without approve or reject controls", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Manager" }).click();

  await expect(page.getByText("No reviews need your action")).toBeVisible();
  await expect(page.getByRole("button", { name: /Approve/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Reject/ })).toHaveCount(0);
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
