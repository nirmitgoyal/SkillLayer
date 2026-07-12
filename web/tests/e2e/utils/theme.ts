import type { Page } from "@playwright/test";

// Light-only: the app is locked to light mode via `next-themes` forcedTheme="light"
// (see ThemeProvider). A "dark" iteration would render identically to "light",
// producing duplicate screenshots, so the matrix is collapsed to light alone.
export const THEMES = ["light"] as const;
export type Theme = (typeof THEMES)[number];

/**
 * Injects the given theme into localStorage via `addInitScript` so that
 * `next-themes` applies it on first render. Call this in `beforeEach`
 * **before** any `page.goto()`.
 */
export async function setThemeBeforeNavigation(
  page: Page,
  theme: Theme
): Promise<void> {
  await page.addInitScript((t: string) => {
    localStorage.setItem("theme", t);
  }, theme);
}
