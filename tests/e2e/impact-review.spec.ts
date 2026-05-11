import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const apiBaseUrl = "http://127.0.0.1:4173";
const localDevAuth = { authorization: "Bearer local-dev" };
const reviewId = "review.budget.2026-05-11";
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

async function mockSubmittedManagerContext(page: Page) {
  const headers = {
    "access-control-allow-origin": "http://127.0.0.1:5173",
    "content-type": "application/json"
  };
  const files = {
    "README.md": "# Lead Qualification\n\nSubmitted manager review context.\n",
    "current_flow_audit.md": "# Current Flow Audit\n\nSynthetic submitted review evidence.\n",
    "skill_contract.json": "{\n  \"schema_version\": \"lead_qualification_skill_contract.v0.1\"\n}\n",
    "scenarios.json": "[\n  { \"id\": \"scenario.budget.accepted\", \"status\": \"accepted\" }\n]\n",
    "approval.md": "# Approval\n\nApproval state: submitted\n"
  };

  await page.route(`${apiBaseUrl}/api/**`, async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const auth = request.headers().authorization;

    if (auth !== "Bearer local-manager") {
      await route.continue();
      return;
    }

    if (url.pathname === "/api/me") {
      await route.fulfill({
        headers,
        json: {
          user: {
            id: "user.manager",
            orgId: "org.synthetic",
            roles: ["manager"],
            displayName: "Manager Reviewer",
            email: "manager@skilllayer.local"
          }
        }
      });
      return;
    }

    if (url.pathname === "/api/reviews") {
      await route.fulfill({
        headers,
        json: {
          items: [
            {
              reviewId,
              folderLabel: "Lead_Qualification_Skill",
              state: "submitted",
              blockerSummary: "Ready for manager review",
              updatedAt: "2026-05-11T05:01:00.000Z",
              roleAction: "inspect_submitted",
              downstreamSurfaces: [
                { id: "chat_surface", label: "Chat surface", coverage: "complete" },
                { id: "voice_surface", label: "Voice surface", coverage: "complete" }
              ]
            }
          ]
        }
      });
      return;
    }

    if (url.pathname === `/api/reviews/${reviewId}`) {
      await route.fulfill({
        headers,
        json: {
          review: {
            reviewId,
            folderLabel: "Lead_Qualification_Skill",
            state: "submitted",
            currentVersionId: "review-version.submitted.2",
            versionNumber: 2,
            selectedFile: "README.md",
            files,
            editableFiles: ["README.md", "current_flow_audit.md", "skill_contract.json", "scenarios.json"],
            readOnlyFiles: [{ file: "approval.md", reason: "Approval file is generated from validated review state." }],
            diff: [
              { file: "README.md", added: 1, removed: 0, changed: true },
              { file: "current_flow_audit.md", added: 0, removed: 0, changed: false },
              { file: "skill_contract.json", added: 0, removed: 0, changed: false },
              { file: "scenarios.json", added: 0, removed: 0, changed: false },
              { file: "approval.md", added: 0, removed: 0, changed: false }
            ],
            validation: {
              status: "passed",
              generatedAt: "2026-05-11T05:00:00.000Z",
              blockerCodes: []
            },
            submitReadiness: {
              ready: false,
              blockers: [{ code: "WrongRole", message: "Only developers can submit this review." }]
            },
            comments: [],
            allowedActions: ["comment"]
          }
        }
      });
      return;
    }

    await route.continue();
  });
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

test("Manager can inspect submitted context without approve or reject controls", async ({ page }, testInfo) => {
  await mockSubmittedManagerContext(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Manager" }).click();
  await page.getByRole("button", { name: reviewPackageName }).click();

  await expect(page.locator(".state-strip")).toContainText("submitted");
  await expect(page.locator(".state-strip")).toContainText("Version 2");
  if (testInfo.project.name === "mobile") {
    await expect(page.locator(".approval-summary-mobile")).toContainText("Approval readiness");
    await expect(page.locator(".approval-summary-mobile")).toContainText("Only developers can submit this review.");
  } else {
    await expect(page.locator(".context-rail")).toContainText("Approval readiness");
    await expect(page.locator(".context-rail")).toContainText("Only developers can submit this review.");
  }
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
