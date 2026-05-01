import { describe, expect, it } from "vitest";
import { loadNeonAuthServerConfig, requiredAllowedEmails } from "@/lib/auth/config";
import { RuntimeConfigurationError } from "@/lib/domain/errors";

describe("Neon auth runtime config", () => {
  it("loads the Next.js Neon Auth settings", () => {
    const config = loadNeonAuthServerConfig({
      NEON_AUTH_BASE_URL: "https://ep.example.neonauth.us-east-1.aws.neon.tech/neondb/auth",
      NEON_AUTH_COOKIE_SECRET: "12345678901234567890123456789012",
    });

    expect(config).toEqual({
      baseUrl: "https://ep.example.neonauth.us-east-1.aws.neon.tech/neondb/auth",
      cookieSecret: "12345678901234567890123456789012",
    });
  });

  it("rejects missing allowed email configuration", () => {
    expect(() => requiredAllowedEmails({})).toThrow(RuntimeConfigurationError);
  });

  it("rejects short cookie secrets", () => {
    expect(() =>
      loadNeonAuthServerConfig({
        NEON_AUTH_BASE_URL: "https://ep.example.neonauth.us-east-1.aws.neon.tech/neondb/auth",
        NEON_AUTH_COOKIE_SECRET: "too-short",
      }),
    ).toThrow(RuntimeConfigurationError);
  });
});
