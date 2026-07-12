import { expect, test, type Page } from "@playwright/test";

import {
  STALE_PROJECTION_RESPONSE,
  UNSAFE_PR_PROJECTION_RESPONSE,
  mockTrustPacketApi,
} from "@tests/e2e/fixtures/trustPacket";
import { test as eeTest } from "@tests/e2e/fixtures/eeFeatures";
import {
  THEMES,
  setThemeBeforeNavigation,
  type Theme,
} from "@tests/e2e/utils/theme";
import {
  expectElementScreenshot,
  expectScreenshot,
} from "@tests/e2e/utils/visualRegression";

test.use({ storageState: "admin_auth.json" });
test.describe.configure({ mode: "parallel" });
eeTest.use({ storageState: "admin_auth.json" });

const NON_EXISTENT_CHAT_ID = "00000000-0000-0000-0000-000000000000";

async function collapseSidebar(page: Page): Promise<void> {
  await page.evaluate(() => {
    localStorage.setItem("sidebarIsToggled", "true");
    document.cookie = "sidebarIsToggled=true; path=/";
  });

  await page.reload();
}

async function dismissConsentDialogIfPresent(page: Page): Promise<void> {
  const dialog = page.getByRole("dialog");
  if (!(await dialog.isVisible().catch(() => false))) {
    return;
  }

  const consentCheckbox = dialog.getByLabel("Consent checkbox");
  if (await consentCheckbox.isVisible().catch(() => false)) {
    await consentCheckbox.click();
  }

  const startButton = dialog.getByRole("button", { name: "Start" });
  if (await startButton.isVisible().catch(() => false)) {
    await startButton.click();
    await expect(dialog).not.toBeVisible({ timeout: 10_000 });
  }
}

async function dismissFirstRunCtaIfPresent(page: Page): Promise<void> {
  const letsGoButton = page.getByRole("button", { name: "Let's Go" });
  if (await letsGoButton.isVisible().catch(() => false)) {
    await letsGoButton.click();
  }
}

async function prepareTheme(page: Page, theme: Theme): Promise<void> {
  await setThemeBeforeNavigation(page, theme);
}

for (const theme of THEMES) {
  test.describe(`SkillLayer visual matrix (${theme})`, () => {
    test.beforeEach(async ({ page }) => {
      await prepareTheme(page, theme);
    });

    test("captures login and canonical app shell states", async ({
      browser,
      baseURL,
      page,
    }) => {
      const loginContext = await browser.newContext({
        baseURL,
        storageState: { cookies: [], origins: [] },
      });
      const loginPage = await loginContext.newPage();

      try {
        await prepareTheme(loginPage, theme);
        await loginPage.goto("/auth/login");
        await expect(
          loginPage.getByText("Welcome to SkillLayer")
        ).toBeVisible();

        await expectScreenshot(loginPage, {
          name: `skilllayer-brand-login-auth-${theme}`,
        });
      } finally {
        await loginContext.close();
      }

      await mockTrustPacketApi(page);
      await page.goto("/app/skills");
      await expect(page.getByRole("heading", { name: "Skills" })).toBeVisible();
      await expect(
        page.getByTestId("AppSidebar/skilllayer-skills")
      ).toBeVisible();

      const sidebar = page.locator('[class*="group/SidebarWrapper"]').first();
      await expect(sidebar).toBeVisible();

      await expectElementScreenshot(sidebar, {
        name: `skilllayer-brand-app-shell-expanded-${theme}`,
      });

      await expectScreenshot(page, {
        name: `skilllayer-brand-skills-index-${theme}`,
        fullPage: true,
      });

      await collapseSidebar(page);
      await expect(page.getByRole("heading", { name: "Skills" })).toBeVisible();

      await expectElementScreenshot(sidebar, {
        name: `skilllayer-brand-app-shell-collapsed-${theme}`,
        maxDiffPixelRatio: 0.025,
      });
    });

    test("captures skill detail ready, blocked, and stale states", async ({
      page,
    }) => {
      await mockTrustPacketApi(page);
      await page.goto("/app/skills/refund_eligibility");
      await expect(
        page.getByRole("heading", { name: "/refund_eligibility" })
      ).toBeVisible();
      await expect(page.getByRole("heading", { name: "Ready" })).toBeVisible();

      await expectScreenshot(page, {
        name: `skilllayer-brand-skill-detail-ready-${theme}`,
        fullPage: true,
      });

      await mockTrustPacketApi(page, UNSAFE_PR_PROJECTION_RESPONSE);
      await page.goto("/app/skills/refund_eligibility");
      await expect(
        page.getByRole("heading", { name: "Blocked" })
      ).toBeVisible();

      await expectScreenshot(page, {
        name: `skilllayer-brand-skill-detail-blocked-${theme}`,
        fullPage: true,
      });

      await mockTrustPacketApi(page, STALE_PROJECTION_RESPONSE);
      await page.goto("/app/skills/refund_eligibility");
      await expect(page.getByRole("heading", { name: "Stale" })).toBeVisible();

      await expectScreenshot(page, {
        name: `skilllayer-brand-skill-detail-stale-${theme}`,
        fullPage: true,
      });
    });

    test("captures admin add connector and empty state", async ({ page }) => {
      await page.goto("/admin/add-connector");
      await expect(page.locator('[aria-label="admin-page-title"]')).toBeVisible(
        { timeout: 10_000 }
      );

      await expectScreenshot(page, {
        name: `skilllayer-brand-admin-add-connector-${theme}`,
        fullPage: true,
      });

      await page.goto(`/app?chatId=${NON_EXISTENT_CHAT_ID}`);
      await expect(page.getByText("Chat not found")).toBeVisible({
        timeout: 10_000,
      });
      await dismissConsentDialogIfPresent(page);
      await dismissFirstRunCtaIfPresent(page);

      const mainContainer = page.locator("[data-main-container]");
      await expect(mainContainer).toBeVisible();

      await expectElementScreenshot(mainContainer, {
        name: `skilllayer-brand-empty-state-chat-not-found-${theme}`,
      });
    });
  });

  eeTest.describe(`SkillLayer admin theme preview (${theme})`, () => {
    eeTest.beforeEach(async ({ page, eeEnabled }) => {
      await prepareTheme(page, theme);
      eeTest.skip(
        !eeEnabled,
        `/admin/theme is unavailable in this environment; cannot capture required admin theme preview screenshot for ${theme} mode.`
      );
    });

    eeTest("captures admin theme preview", async ({ page }) => {
      await page.goto("/admin/theme");
      await expect(page.locator('[aria-label="admin-page-title"]')).toBeVisible(
        { timeout: 10_000 }
      );
      await expect(page.getByText("Appearance")).toBeVisible();

      await expectScreenshot(page, {
        name: `skilllayer-brand-admin-theme-preview-${theme}`,
        fullPage: true,
      });
    });
  });
}
