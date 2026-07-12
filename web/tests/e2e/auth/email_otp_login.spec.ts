import { test, expect } from "@playwright/test";

// Email-OTP passwordless login happy path.
//
// Requires the backend under test to run with:
//   EMAIL_OTP_LOGIN_ENABLED=true DEV_MODE=true EMAIL_OTP_TEST_SEAM_ENABLED=true
// The double-gated test seam (GET /auth/otp/test/last-code) exposes the issued
// plaintext code out-of-band; it 404s unless both DEV_MODE and the seam flag are
// set, so it can never activate in production.

const OTP_EMAIL = "admin_user@example.com";

async function readTestOtpCode(
  request: import("@playwright/test").APIRequestContext,
  email: string
): Promise<string> {
  const res = await request.get(
    `/api/auth/otp/test/last-code?email=${encodeURIComponent(email)}`
  );
  expect(
    res.ok(),
    `OTP test seam returned ${res.status()}; is the backend running with ` +
      `DEV_MODE=true and EMAIL_OTP_TEST_SEAM_ENABLED=true?`
  ).toBeTruthy();
  const body = (await res.json()) as { code: string };
  return body.code;
}

test.describe("Email OTP login flow", () => {
  test("invited user signs in via email OTP", async ({ page }) => {
    await page.goto("/auth/login");
    await page.getByTestId("otp-email").fill(OTP_EMAIL);
    await page.getByRole("button", { name: "Email me a login code" }).click();
    await expect(page.getByTestId("otp-code")).toBeVisible();

    const code = await readTestOtpCode(page.request, OTP_EMAIL);
    await page.getByTestId("otp-code").fill(code);
    await page.getByRole("button", { name: "Sign In" }).click();
    await expect(page).toHaveURL(/\/app\/skills/);
  });
});
