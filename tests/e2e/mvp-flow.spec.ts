import { expect, test, type Page } from "@playwright/test";

const authenticatedHomePath = "/?e2e_auth=1";

test("unauthenticated visitors are redirected to Google sign-in", async ({ page }) => {
  await page.goto("/");

  await expect(page).toHaveURL(/\/auth\/sign-in/);
  await expect(page.getByRole("heading", { name: "Welcome to SkillLayer" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue with Google" })).toBeVisible();
});

test("support ops lead can connect the first source from the empty state", async ({
  page,
}) => {
  await page.route("**/api/sources", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({ json: { sources: [] } });
      return;
    }
    await route.fallback();
  });
  await page.goto(authenticatedHomePath);

  await page.getByRole("button", { name: "Sources" }).click();
  await expect(page.getByRole("heading", { name: "Sources & Ingestion" })).toBeVisible();
  await expect(page.getByText("No sources connected.")).toHaveCount(0);
  await expect(page.getByRole("article", { name: "Slack source" }).getByRole("button", { name: "Connect" })).toBeVisible();
  await expect(page.getByRole("article", { name: "Notion source" }).getByRole("button", { name: "Connect" })).toBeVisible();
  await expect(page.getByRole("article", { name: "Linear source" }).getByRole("button", { name: "Connect" })).toBeVisible();
});

test("support ops lead can restart a source connection from the card", async ({
  page,
}) => {
  let startRequested = false;
  let releaseStartResponse: () => void = () => {
    throw new Error("Connector start route was not requested.");
  };
  const startResponseReleased = new Promise<void>((resolve): void => {
    releaseStartResponse = resolve;
  });

  await page.route("**/api/connectors/slack/start", async (route) => {
    startRequested = true;
    await startResponseReleased;
    await route.fulfill({
      json: {
        authorizationUrl:
          "http://127.0.0.1:3100/oauth/slack/start?state=state_slack_restart&session_id=session_slack_restart",
        sessionId: "session_slack_restart",
        state: "state_slack_restart",
      },
    });
  });
  await page.route("**/api/sources", async (route) => {
    if (route.request().method() !== "GET") {
      await route.fallback();
      return;
    }
    await route.fulfill({
      json: {
        sources: [
          {
            id: "src_slack_support",
            type: "slack",
            displayName: "Slack",
            status: "connected",
            scope: ["#support"],
            objectCount: 312,
            permissionsMode: "source_acl",
            lastSyncAt: "2026-04-29T09:42:00Z",
            rateLimitedUntil: null,
          },
        ],
      },
    });
  });
  await page.goto(authenticatedHomePath);

  await page.getByRole("button", { name: "Sources" }).click();
  const popupPromise = page.waitForEvent("popup");
  await page.getByRole("article", { name: "Slack source" }).getByRole("button", { name: "Re-connect" }).click();
  const authPage: Page = await popupPromise;
  await expect.poll(() => startRequested).toBe(true);
  expect(authPage.url()).toBe("about:blank");

  releaseStartResponse();
  await expect(authPage).toHaveURL(/\/oauth\/slack\/start/);
  await expect(page.getByRole("button", { name: "Check Slack" })).toBeVisible();
});

test("support ops lead syncs sources, resolves refund conflict, and approves v1", async ({
  page,
}) => {
  await page.goto(authenticatedHomePath);

  await expect(page.getByRole("main").getByText("SkillLayer")).toBeVisible();
  await expect(page.getByText("Turn company knowledge into AI-ready skills.")).toBeVisible();

  await page.getByRole("button", { name: "Sources" }).click();
  await expect(page.getByRole("heading", { name: "Sources & Ingestion" })).toBeVisible();
  await expect(page.getByText("source_acl").first()).toBeVisible();
  await page.getByRole("button", { name: /Sync Data Manually/ }).first().click();
  await expect
    .poll(async () => {
      if (await page.getByText(/Sync complete/).isVisible()) {
        return "completed";
      }
      if (await page.getByText("Sync in-progress").first().isVisible()) {
        return "started";
      }
      return "pending";
    })
    .not.toBe("pending");

  await page.getByRole("button", { name: /Review Skills/ }).click();
  await expect(page.getByText("No citation, no approval.").last()).toBeVisible();
  await page.getByRole("button", { name: /Open review/ }).click();

  await expect(page.getByRole("button", { name: /Approve v1/ })).toBeDisabled();
  await page.getByRole("button", { name: /Keep doc rule/ }).click();
  await expect(page.getByText("Conflict resolved · Docs override Slack.")).toBeVisible();

  await page.getByRole("button", { name: /Approve v1/ }).click();
  await expect(
    page.getByText("Approved skill v1 is now available to agents."),
  ).toBeVisible();
  await page.getByRole("button", { name: "View in Skill Registry" }).click();

  await expect(page.getByText("Drafts are not retrievable by agents.").first()).toBeVisible();
  await expect(page.getByText("customer_ops.refunds.handle_refund_request")).toBeVisible();
  await expect(page.getByText("Approved").first()).toBeVisible();
});
