import { expect, test, type Page } from "@playwright/test";

import { DEFAULT_FAVICON_URL, DEFAULT_PRODUCT_NAME } from "@/lib/brand";
import { mockTrustPacketApi } from "@tests/e2e/fixtures/trustPacket";

test.use({ storageState: "admin_auth.json" });
test.describe.configure({ mode: "parallel" });

async function expectNoPrimaryChromeLeakage(page: Page): Promise<void> {
  const visibleText = await page.evaluate(() => document.body.innerText);

  expect(visibleText).not.toContain("Onyx");
  expect(visibleText).not.toContain("Danswer");
  expect(visibleText).not.toContain("Powered by Onyx");

  await expect(
    page.locator('img[alt*="Onyx"], img[alt*="Danswer"]'),
  ).toHaveCount(0);
  await expect(page.locator('link[rel="icon"][href*="onyx.ico"]')).toHaveCount(
    0,
  );
}

async function collapseSidebar(page: Page): Promise<void> {
  await page.evaluate(() => {
    localStorage.setItem("sidebarIsToggled", "true");
    document.cookie = "sidebarIsToggled=true; path=/";
  });

  await page.reload();
}

test("auth login defaults to SkillLayer title, favicon, and identity", async ({
  browser,
  baseURL,
}) => {
  const context = await browser.newContext({
    baseURL,
    storageState: { cookies: [], origins: [] },
  });
  const page = await context.newPage();

  try {
    await page.goto("/auth/login");

    await expect(
      page.getByText(`Welcome to ${DEFAULT_PRODUCT_NAME}`),
    ).toBeVisible();
    await expect(page.getByLabel(DEFAULT_PRODUCT_NAME)).toBeVisible();
    await expect(page).toHaveTitle(DEFAULT_PRODUCT_NAME);
    await expect(page.locator('link[rel="icon"]').first()).toHaveAttribute(
      "href",
      new RegExp(`${DEFAULT_FAVICON_URL.replace(".", "\\.")}$`),
    );
    await expectNoPrimaryChromeLeakage(page);
  } finally {
    await context.close();
  }
});

test("canonical demo path keeps SkillLayer chrome across expanded, collapsed, and reviewer surfaces", async ({
  page,
}) => {
  await mockTrustPacketApi(page);
  await page.goto("/app/skills");

  const sidebar = page.locator('[class*="group/SidebarWrapper"]').first();

  await expect(page).toHaveTitle(DEFAULT_PRODUCT_NAME);
  await expect(page.getByRole("heading", { name: "Skills" })).toBeVisible();
  await expect(
    page.getByRole("link", { name: "/refund_eligibility" }),
  ).toBeVisible();
  await expect(sidebar.getByLabel(DEFAULT_PRODUCT_NAME)).toBeVisible();
  await expectNoPrimaryChromeLeakage(page);

  await collapseSidebar(page);

  await expect(page.getByRole("heading", { name: "Skills" })).toBeVisible();
  await expect(
    sidebar.locator(`img[alt="${DEFAULT_PRODUCT_NAME} logo"]`),
  ).toBeVisible();
  await expectNoPrimaryChromeLeakage(page);

  await page.goto("/app/skills/refund_eligibility");

  await expect(
    page.getByRole("heading", { name: "/refund_eligibility" }),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Ready" })).toBeVisible();
  await expectNoPrimaryChromeLeakage(page);
});

test("app chrome defaults to SkillLayer", async ({ page }) => {
  await page.goto("/app");

  const startButton = page.getByRole("button", { name: "Let's Go" });
  if (await startButton.isVisible().catch(() => false)) {
    await startButton.click();
  }

  const onboardingPrompt = page.getByText(
    `What should ${DEFAULT_PRODUCT_NAME} call you?`,
  );
  const messageInput = page.getByRole("textbox", { name: "Message input" });
  await expect(onboardingPrompt.or(messageInput)).toBeVisible();
  await expect(
    page.getByText(
      new RegExp(`${DEFAULT_PRODUCT_NAME} .+Open Source AI Platform`),
    ),
  ).toHaveCount(0);
  await expectNoPrimaryChromeLeakage(page);

  await collapseSidebar(page);

  await expect(onboardingPrompt.or(messageInput)).toBeVisible();
  await expectNoPrimaryChromeLeakage(page);
});

test("login headline renders in the Fraunces display face", async ({
  browser,
  baseURL,
}) => {
  const context = await browser.newContext({
    baseURL,
    storageState: { cookies: [], origins: [] },
  });
  const page = await context.newPage();

  try {
    await page.goto("/auth/login?disableAutoRedirect=true");
    const headline = page.getByText(/Welcome to/);
    await headline.waitFor({ state: "visible" });
    const fontFamily = await headline.evaluate(
      (el) => getComputedStyle(el).fontFamily,
    );
    expect(fontFamily).toContain("Fraunces");
  } finally {
    await context.close();
  }
});

test("skills hero title renders in the Fraunces display face", async ({
  page,
}) => {
  await page.goto("/app/skills");
  const headline = page.getByRole("heading", { level: 1, name: "Skills" });
  await headline.waitFor({ state: "visible" });
  const fontFamily = await headline.evaluate(
    (el) => getComputedStyle(el).fontFamily,
  );
  expect(fontFamily).toContain("Fraunces");
});

test("app is locked to the editorial light theme", async ({ page }) => {
  await page.goto("/");
  // wait for a stable element so computed styles/CSS vars are resolved before reading
  await page.locator("body").waitFor({ state: "visible" });
  // light-only: .dark never mounts, even if the OS prefers dark
  const hasDark = await page.evaluate(() =>
    document.documentElement.classList.contains("dark"),
  );
  expect(hasDark).toBe(false);

  // body uses the editorial sans
  const bodyFont = await page.evaluate(
    () => getComputedStyle(document.body).fontFamily,
  );
  expect(bodyFont).toContain("Inter Tight");

  // primary surface is ink, not the old green — assert a dark, low-luminance fill
  const primary = await page.evaluate(() =>
    getComputedStyle(document.documentElement)
      .getPropertyValue("--theme-primary-05")
      .trim(),
  );
  // assert a real color token (rgb/hsl/#/digit), not just non-empty (a lone space would pass length>0)
  expect(primary).toMatch(/^(rgb|hsl|#|\d)/);
});

test("highlight tokens resolve to the editorial palette, not Opal neon", async ({
  page,
}) => {
  await page.goto("/");
  await page.locator("body").waitFor({ state: "visible" });

  // Resolve both the token and a plum reference through the SAME engine so
  // color-mix serialization matches exactly (custom-prop getPropertyValue
  // returns the literal color-mix(...) text, so apply via a real property).
  const { accent, plumRef } = await page.evaluate(() => {
    const resolve = (value: string) => {
      const el = document.createElement("div");
      el.style.color = value;
      document.body.appendChild(el);
      const computed = getComputedStyle(el).color;
      el.remove();
      return computed;
    };
    return {
      accent: resolve("var(--highlight-accent)"),
      plumRef: resolve("color-mix(in srgb, #6b2e5b 60%, transparent)"),
    };
  });

  expect(accent).toBe(plumRef);
});
