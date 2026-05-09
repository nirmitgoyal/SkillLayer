import { describe, expect, it } from "vitest";
import { buildValidationReport, scanTextForUnsafeCustomerData } from "../../src/lead-qualification/index.js";

describe("unsafe customer data scanner", () => {
  it.each([
    ["email", "alice.student@example.com"],
    ["phone", "+44 7700 900123"],
    ["crm_id", "crm_abc123456"],
    ["payment", "4111 1111 1111 1111"],
    ["raw_transcript", "verbatim transcript from source summary"]
  ] as const)("reports %s without echoing the unsafe value", (_kind, unsafeValue) => {
    const errors = scanTextForUnsafeCustomerData("README.md", `Sanitized note includes ${unsafeValue}.`);
    const report = buildValidationReport({
      folderPath: "/private/path/Lead_Qualification_Skill",
      errors,
      checks: []
    });

    expect(errors.length).toBeGreaterThan(0);
    expect(errors[0]?.error_code).toBe("UnsafeCustomerData");
    expect(JSON.stringify(errors)).not.toContain(unsafeValue);
    expect(JSON.stringify(report)).not.toContain(unsafeValue);
  });

  it("does not treat ISO-style dates as phone numbers", () => {
    const errors = scanTextForUnsafeCustomerData("README.md", "Sanitized review completed on 2026-05-09.");

    expect(errors).toEqual([]);
  });
});
