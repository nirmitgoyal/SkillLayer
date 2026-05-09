import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { validateLeadQualificationFolder } from "../../src/lead-qualification/index.js";

describe("lead qualification validator", () => {
  it("passes the committed synthetic fixture without mutating files", async () => {
    const before = readFileSync("fixtures/lead-qualification/valid/approval.md", "utf8");
    const report = await validateLeadQualificationFolder("fixtures/lead-qualification/valid");
    const after = readFileSync("fixtures/lead-qualification/valid/approval.md", "utf8");

    expect(report.status).toBe("passed");
    expect(report.errors).toEqual([]);
    expect(after).toBe(before);
  });

  it("does not echo unsafe values when reporting PII patterns", async () => {
    const report = await validateLeadQualificationFolder("fixtures/lead-qualification/invalid/pii");
    const serialized = JSON.stringify(report);

    expect(report.status).toBe("failed");
    expect(serialized).toContain("UnsafeCustomerData");
    expect(serialized).not.toContain("test.student@example.com");
  });

  it("does not echo unknown canonical IDs", async () => {
    const report = await validateLeadQualificationFolder("fixtures/lead-qualification/invalid/bad-reference");
    const serialized = JSON.stringify(report);

    expect(report.status).toBe("failed");
    expect(report.errors.some((error) => error.error_code === "UnknownCanonicalReference")).toBe(true);
    expect(serialized).not.toContain("action.missing");
  });
});
