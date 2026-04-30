import { expect, test } from "@playwright/test";

test("support ops lead syncs sources, resolves refund conflict, and approves v1", async ({
  page,
}) => {
  await page.goto("/");

  await expect(page.getByRole("main").getByText("SkillLayer")).toBeVisible();
  await expect(page.getByText("Turn company knowledge into AI-ready skills.")).toBeVisible();

  await page.getByRole("button", { name: "Sources" }).click();
  await expect(page.getByText("Slack", { exact: true })).toBeVisible();
  await expect(page.getByText("source_acl").first()).toBeVisible();
  await page.getByRole("button", { name: /Run incremental sync/ }).click();
  await expect(page.getByText(/Sync complete/)).toBeVisible();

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
