import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";
import { loginAs, loginAsRandomUser, apiLogin } from "@tests/e2e/utils/auth";
import { OnyxApiClient } from "@tests/e2e/utils/onyxApiClient";
import { expectElementScreenshot } from "@tests/e2e/utils/visualRegression";

/**
 * Onboarding Flow E2E Tests
 *
 * Tests the 4 main user scenarios:
 * 1. Admin WITHOUT LLM providers -> Full onboarding, chat disabled
 * 2. Admin WITH LLM providers -> No full onboarding, chat enabled
 * 3. Non-admin WITHOUT LLM providers -> No onboarding prompt, chat disabled
 * 4. Non-admin WITH LLM providers -> No onboarding prompt, chat enabled
 *
 * Marked @exclusive because scenarios 1 & 3 delete all Playwright-owned LLM providers.
 */

const ALLOW_DESTRUCTIVE_PROVIDER_DELETE =
  process.env.ONYX_E2E_ALLOW_DELETE_ALL_LLM_PROVIDERS === "true";

function isPlaywrightOwnedProvider(provider: {
  name?: string | null;
}): boolean {
  return provider.name?.startsWith("PW ") ?? false;
}

async function deleteAllProviders(client: OnyxApiClient): Promise<void> {
  const providers = await client.listLlmProviders();
  const realProviders = providers.filter(
    (provider) => !isPlaywrightOwnedProvider(provider)
  );

  if (realProviders.length > 0 && !ALLOW_DESTRUCTIVE_PROVIDER_DELETE) {
    const providerNames = realProviders
      .map((provider) => provider.name ?? `provider ${provider.id}`)
      .join(", ");
    throw new Error(
      "Refusing to delete non-Playwright LLM providers during onboarding E2E " +
        `setup: ${providerNames}. Use a clean E2E database or set ` +
        "ONYX_E2E_ALLOW_DELETE_ALL_LLM_PROVIDERS=true for an intentional " +
        "destructive run."
    );
  }

  for (const provider of providers) {
    try {
      await client.deleteProvider(provider.id, { force: true });
    } catch (error) {
      console.warn(
        `Failed to delete provider ${provider.id}: ${String(error)}`
      );
    }
  }
}

async function createFreshAdmin(
  page: Page
): Promise<{ email: string; password: string }> {
  // First, log in as the existing admin so we can promote the new user
  await page.context().clearCookies();
  const { email, password } = await loginAsRandomUser(page);

  // Now promote the new user to admin via the existing admin
  await page.context().clearCookies();
  await loginAs(page, "admin");
  const adminClient = new OnyxApiClient(page.request);
  await adminClient.setUserRole(email, "admin");

  // Log back in as the new admin
  await page.context().clearCookies();
  await apiLogin(page, email, password);

  return { email, password };
}

async function createFreshUser(
  page: Page
): Promise<{ email: string; password: string }> {
  await page.context().clearCookies();
  return await loginAsRandomUser(page);
}

test.describe("Onboarding Flow @exclusive", () => {
  test.describe("Scenario 1: Admin WITHOUT LLM providers", () => {
    test.beforeEach(async ({ page }) => {
      // Delete all providers first (as existing admin)
      await page.context().clearCookies();
      await loginAs(page, "admin");
      const adminClient = new OnyxApiClient(page.request);
      await deleteAllProviders(adminClient);

      // Create a fresh admin user (no chat history)
      await createFreshAdmin(page);
    });

    test.afterEach(async ({ page }) => {
      // Restore providers
      await page.context().clearCookies();
      await loginAs(page, "admin");
      const adminClient = new OnyxApiClient(page.request);
      await adminClient.ensurePublicProvider();
    });

    test("shows full onboarding flow with Welcome step", async ({ page }) => {
      await page.goto("/app");
      await page.waitForLoadState("networkidle");

      const onboardingFlow = page.locator('[aria-label="onboarding-flow"]');
      await expect(onboardingFlow).toBeVisible({ timeout: 15000 });

      const header = page.locator('[data-label="onboarding-header"]');
      await expect(header).toBeVisible();
      await expect(
        header.getByRole("button", { name: "Let's Go" })
      ).toBeVisible();

      await expectElementScreenshot(header, {
        name: "onboarding-welcome-step",
      });
    });

    test("chat input bar is disabled during onboarding", async ({ page }) => {
      await page.goto("/app");
      await page.waitForLoadState("networkidle");

      await expect(page.locator('[aria-label="onboarding-flow"]')).toBeVisible({
        timeout: 15000,
      });

      const chatInput = page.locator("#onyx-chat-input");
      await expect(chatInput).toBeVisible();
      // Disabled wrapper is the parent div with data-opal-disabled
      const disabledWrapper = chatInput.locator("..");
      await expect(disabledWrapper).toHaveAttribute(
        "data-opal-disabled",
        "true"
      );

      await expectElementScreenshot(chatInput, {
        name: "onboarding-chat-disabled",
      });
    });

    test("can progress through onboarding steps", async ({ page }) => {
      await page.goto("/app");
      await page.waitForLoadState("networkidle");

      const header = page.locator('[data-label="onboarding-header"]');
      await expect(header).toBeVisible({ timeout: 15000 });
      await header.getByRole("button", { name: "Let's Go" }).click();

      const nameStep = page.locator('[aria-label="onboarding-name-step"]');
      await expect(nameStep).toBeVisible({ timeout: 10000 });
      await nameStep.getByPlaceholder("Your name").fill("Test Admin");

      await expectElementScreenshot(nameStep, {
        name: "onboarding-name-step",
      });

      const nextButton = header.getByRole("button", { name: "Next" });
      await expect(nextButton).toBeEnabled({ timeout: 10000 });
      await nextButton.click();

      const llmStep = page.locator('[aria-label="onboarding-llm-step"]');
      await expect(llmStep).toBeVisible({ timeout: 10000 });

      await expectElementScreenshot(llmStep, {
        name: "onboarding-llm-step",
      });
    });
  });

  test.describe("Scenario 2: Admin WITH LLM providers", () => {
    test.beforeEach(async ({ page }) => {
      // Ensure provider exists
      await page.context().clearCookies();
      await loginAs(page, "admin");
      const adminClient = new OnyxApiClient(page.request);
      await adminClient.ensurePublicProvider();

      // Create a fresh admin user
      await createFreshAdmin(page);
    });

    test("does not show full onboarding flow", async ({ page }) => {
      await page.goto("/app");
      await page.waitForLoadState("networkidle");

      await expect(
        page.locator('[aria-label="onboarding-flow"]')
      ).not.toBeVisible({ timeout: 5000 });
    });

    test("does not show standalone name prompt when name not set", async ({
      page,
    }) => {
      await page.goto("/app");
      await page.waitForLoadState("networkidle");

      const namePrompt = page.locator('[aria-label="non-admin-name-prompt"]');
      await expect(namePrompt).not.toBeVisible({ timeout: 5000 });
    });

    test("chat input bar is enabled", async ({ page }) => {
      await page.goto("/app");
      await page.waitForLoadState("networkidle");

      await expect(page.locator("#onyx-chat-input")).toBeVisible({
        timeout: 15000,
      });

      const chatInput = page.locator("#onyx-chat-input");
      const chatInputParent = chatInput.locator("..");
      await expect(chatInputParent).not.toHaveAttribute(
        "aria-disabled",
        "true"
      );
    });
  });

  test.describe("Scenario 3: Non-admin WITHOUT LLM providers", () => {
    test.beforeEach(async ({ page }) => {
      // Delete all providers (as existing admin)
      await page.context().clearCookies();
      await loginAs(page, "admin");
      const adminClient = new OnyxApiClient(page.request);
      await deleteAllProviders(adminClient);

      // Create a fresh non-admin user
      await createFreshUser(page);
    });

    test.afterEach(async ({ page }) => {
      // Restore providers
      await page.context().clearCookies();
      await loginAs(page, "admin");
      const adminClient = new OnyxApiClient(page.request);
      await adminClient.ensurePublicProvider();
    });

    test("does not show standalone name prompt", async ({ page }) => {
      // loginAsRandomUser already navigates to /app
      const namePrompt = page.locator('[aria-label="non-admin-name-prompt"]');
      await expect(namePrompt).not.toBeVisible({ timeout: 5000 });
    });

    test("does NOT show full onboarding flow", async ({ page }) => {
      await expect(
        page.locator('[aria-label="onboarding-flow"]')
      ).not.toBeVisible({ timeout: 5000 });
      await expect(
        page.locator('[aria-label="onboarding-llm-step"]')
      ).not.toBeVisible();
    });

    test("chat input bar is disabled", async ({ page }) => {
      await expect(page.locator("#onyx-chat-input")).toBeVisible({
        timeout: 15000,
      });

      const chatInput = page.locator("#onyx-chat-input");
      // Disabled wrapper is the parent div with data-opal-disabled
      const disabledWrapper = chatInput.locator("..");
      await expect(disabledWrapper).toHaveAttribute(
        "data-opal-disabled",
        "true"
      );
    });
  });

  test.describe("Scenario 4: Non-admin WITH LLM providers", () => {
    test.beforeEach(async ({ page }) => {
      // Ensure provider exists
      await page.context().clearCookies();
      await loginAs(page, "admin");
      const adminClient = new OnyxApiClient(page.request);
      await adminClient.ensurePublicProvider();

      // Create a fresh non-admin user
      await createFreshUser(page);
    });

    test("does not show standalone name prompt when name not set", async ({
      page,
    }) => {
      // loginAsRandomUser already navigates to /app
      const namePrompt = page.locator('[aria-label="non-admin-name-prompt"]');
      await expect(namePrompt).not.toBeVisible({ timeout: 5000 });
    });

    test("chat input bar is enabled", async ({ page }) => {
      await expect(page.locator("#onyx-chat-input")).toBeVisible({
        timeout: 15000,
      });

      const chatInput = page.locator("#onyx-chat-input");
      const chatInputParent = chatInput.locator("..");
      await expect(chatInputParent).not.toHaveAttribute(
        "aria-disabled",
        "true"
      );
    });

    test("does not show onboarding UI", async ({ page }) => {
      const namePrompt = page.locator('[aria-label="non-admin-name-prompt"]');
      await expect(namePrompt).not.toBeVisible({ timeout: 5000 });
      await expect(
        page.locator('[aria-label="onboarding-flow"]')
      ).not.toBeVisible();
    });
  });
});
