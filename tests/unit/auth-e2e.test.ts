import { describe, expect, it } from "vitest";
import {
  e2eAuthEmailForRequest,
  e2eAuthorizedSessionUser,
} from "@/lib/auth/e2e";

describe("e2e auth helper", () => {
  it("returns a mocked email only when the e2e header is enabled outside production", () => {
    expect(
      e2eAuthEmailForRequest(
        {
          NODE_ENV: "development",
          SKILLLAYER_E2E_AUTH_EMAIL: "support-ops@example.com",
        },
        "1",
      ),
    ).toBe("support-ops@example.com");
  });

  it("does not enable mocked auth in production", () => {
    expect(
      e2eAuthEmailForRequest(
        {
          NODE_ENV: "production",
          SKILLLAYER_E2E_AUTH_EMAIL: "support-ops@example.com",
        },
        "1",
      ),
    ).toBeNull();
  });

  it("requires the mocked user to remain allowlisted", () => {
    const user = e2eAuthorizedSessionUser(
      {
        NODE_ENV: "development",
        SKILLLAYER_E2E_AUTH_EMAIL: "support-ops@example.com",
      },
      "support-ops@example.com",
      "support-ops@example.com",
    );

    expect(user?.email).toBe("support-ops@example.com");
  });
});
