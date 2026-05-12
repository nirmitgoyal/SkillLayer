import { createHmac } from "node:crypto";
import { resolve } from "node:path";

import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const apiBaseUrl = process.env.VITE_API_BASE_URL ?? "http://127.0.0.1:4173";
const localDevAuth = { authorization: "Bearer local-dev" };
const webhookSecret = process.env.SKILLLAYER_GITHUB_WEBHOOK_SECRET ?? "local-dev-synthetic-webhook-secret";
const skillName = "Lead_Qualification_Skill";
const forbiddenUiCopy =
  /SKILL\.md|skill_contract\.json|approval\.md|Diff|File content|Approve|Request changes|Export approved artifact|raw CRM|raw payload/i;

async function resetSyntheticState(request: APIRequestContext) {
  const response = await request.post(`${apiBaseUrl}/api/reviews/import`, { headers: localDevAuth });
  expect(response.ok()).toBe(true);
}

async function createPrOpenSkillUpdate(request: APIRequestContext, updateId: string) {
  const response = await request.post(`${apiBaseUrl}/api/skill-updates`, {
    headers: localDevAuth,
    data: {
      updateId,
      changedSkills: [
        {
          displayName: skillName,
          agentSkillName: "lead-qualification-skill",
          relativePath: "skills/lead-qualification-skill"
        }
      ],
      packagePath: resolve(process.cwd(), "fixtures", "agent-skills", "valid", "lead-qualification-skill"),
      packageMetadata: { revision: updateId.replaceAll(".", "-") }
    }
  });

  expect(response.ok()).toBe(true);
  return (await response.json()) as { result: { repoFullName: string; prNumber: number } };
}

async function sendPullRequestWebhook(request: APIRequestContext, input: { repoFullName: string; prNumber: number; headSha: string }) {
  const payload = {
    action: "synchronize",
    repository: { full_name: input.repoFullName },
    pull_request: {
      number: input.prNumber,
      head: { sha: input.headSha }
    }
  };
  const signature = `sha256=${createHmac("sha256", webhookSecret).update(JSON.stringify(payload)).digest("hex")}`;
  const response = await request.post(`${apiBaseUrl}/api/github/webhooks`, {
    headers: {
      "x-github-event": "pull_request",
      "x-github-delivery": `delivery.e2e.${input.prNumber}.${input.headSha}`,
      "x-hub-signature-256": signature
    },
    data: payload
  });

  expect(response.ok()).toBe(true);
}

async function openSkillsTab(page: Page) {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Skills", exact: true })).toBeVisible();
}

test.beforeEach(async ({ request }) => {
  await resetSyntheticState(request);
});

test("Skills tab shows names-only rows without review workspace controls", async ({ page }) => {
  await openSkillsTab(page);

  await expect(page.getByText(skillName).first()).toBeVisible();
  await expect(page.locator("body")).not.toContainText(forbiddenUiCopy);
  await expect(page.locator("textarea")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /approve|request changes|export approved artifact/i })).toHaveCount(0);
});

test("Skills tab polls PR status from PR open to Updated from PR", async ({ page, request }) => {
  const update = await createPrOpenSkillUpdate(request, "update.e2e.skills-tab");

  await openSkillsTab(page);

  const row = page.locator(".skills-row").filter({ hasText: `PR #${update.result.prNumber}` });
  await expect(row).toContainText(skillName);
  await expect(row).toContainText("PR open");

  await sendPullRequestWebhook(request, {
    repoFullName: update.result.repoFullName,
    prNumber: update.result.prNumber,
    headSha: "4444444444444444444444444444444444444444"
  });

  await expect(row).toContainText("Updated from PR", { timeout: 6_000 });
});

test("mobile keeps skill name and status visible without horizontal scrolling", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "mobile", "Mobile layout check only applies below the mobile breakpoint.");

  await openSkillsTab(page);

  await expect(page.getByText(skillName).first()).toBeVisible();
  await expect(page.getByText("Updated from PR").first()).toBeVisible();

  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
  expect(overflow).toBe(false);
});
