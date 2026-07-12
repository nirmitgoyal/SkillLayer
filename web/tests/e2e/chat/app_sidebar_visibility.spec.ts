import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

test.use({ storageState: "admin_auth.json" });

async function expectAgentsNavigationHidden(page: Page) {
  const sidebar = page.locator('[class*="group/SidebarWrapper"]').first();
  await expect(sidebar).toBeVisible({ timeout: 10000 });

  await expect(page.getByTestId("AppSidebar/more-agents")).toHaveCount(0);
  await expect(sidebar.locator('a[href="/app/agents"]')).toHaveCount(0);
  await expect(sidebar.getByText("Agents", { exact: true })).toHaveCount(0);
  await expect(
    sidebar.getByText("Explore Agents", { exact: true })
  ).toHaveCount(0);
  await expect(sidebar.getByText("More Agents", { exact: true })).toHaveCount(
    0
  );
}

test("app sidebar omits agents navigation in expanded and folded states", async ({
  page,
}) => {
  await page.goto("/app");
  await expect(page.getByTestId("AppSidebar/new-session")).toBeVisible({
    timeout: 10000,
  });
  await expectAgentsNavigationHidden(page);

  await page.evaluate(() => {
    localStorage.setItem("sidebarIsToggled", "true");
    document.cookie = "sidebarIsToggled=true; path=/";
  });

  await page.reload();
  await expect(page.getByTestId("AppSidebar/new-session")).toBeVisible({
    timeout: 10000,
  });
  await expectAgentsNavigationHidden(page);
});
