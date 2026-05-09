import { describe, expect, it } from "vitest";
import { buildValidationReport, checkIds, createValidationError, summarizeForHuman } from "../../src/lead-qualification/index.js";

describe("validation report", () => {
  it("builds stable JSON report objects with closed code values", () => {
    const report = buildValidationReport({
      folderPath: "/private/path/Lead_Qualification_Skill",
      errors: [
        createValidationError({
          error_code: "UnknownCanonicalReference",
          check_id: "canonical_references",
          file: "scenarios.json",
          path: "scenarios[0].expected.action_id",
          problem: "Unknown action reference.",
          why: "The scenario references action.missing, but skill_contract.json does not define it.",
          fix: "Add action.missing to skill_contract.json or change the scenario reference.",
          docs_url: "docs/validator.md#unknowncanonicalreference",
          blocking: true
        })
      ],
      checks: []
    });

    expect(report.schema_version).toBe("lead_qualification_validation_report.v0.1");
    expect(report.status).toBe("failed");
    expect(report.approval_blocked).toBe(true);
    expect(report.errors[0]?.error_code).toBe("UnknownCanonicalReference");
    expect(JSON.stringify(report)).not.toContain("action.missing@example.com");
  });

  it("keeps human output separate from JSON output", () => {
    const report = buildValidationReport({
      folderPath: "/private/path/Lead_Qualification_Skill",
      errors: [],
      checks: []
    });

    expect(summarizeForHuman(report)).toContain("passed");
  });

  it("caps visible errors and appends a blocking truncation error", () => {
    const report = buildValidationReport({
      folderPath: "/private/path/Lead_Qualification_Skill",
      errors: Array.from({ length: 51 }, (_item, index) =>
        createValidationError({
          error_code: "UnknownCanonicalReference",
          check_id: "canonical_references",
          file: "scenarios.json",
          path: `scenarios[${index}].expected.action_id`,
          problem: "Unknown action reference.",
          why: "A scenario references an ID that is not defined in skill_contract.json.",
          fix: "Add the ID to skill_contract.json or change the scenario reference.",
          docs_url: "docs/validator.md#unknowncanonicalreference",
          blocking: false
        })
      ),
      checks: checkIds.map((checkId) => ({
        check_id: checkId,
        status: "passed",
        blocking: false,
        message: `${checkId} passed.`
      }))
    });

    expect(report.truncated).toBe(true);
    expect(report.status).toBe("failed");
    expect(report.approval_blocked).toBe(true);
    expect(report.errors).toHaveLength(51);
    expect(report.errors.at(-1)?.error_code).toBe("ReportTruncated");
    expect(report.checks.find((check) => check.check_id === "report_contract")?.status).toBe("failed");
  });
});
