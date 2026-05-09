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
          why: "The scenario references action.missing@example.com and +44 7700 900123, but skill_contract.json does not define it.",
          fix: "Add a sanitized action ID to skill_contract.json or change the scenario reference.",
          docs_url: "docs/validator.md#unknowncanonicalreference",
          blocking: true
        })
      ],
      checks: []
    });

    expect(report.schema_version).toBe("lead_qualification_validation_report.v0.1");
    expect(report.status).toBe("failed");
    expect(report.approval_blocked).toBe(true);
    expect(report.folder_path).toBe("[redacted-folder-path]");
    expect(report.errors[0]?.error_code).toBe("UnknownCanonicalReference");
    expect(JSON.stringify(report)).not.toContain("action.missing@example.com");
    expect(JSON.stringify(report)).not.toContain("+44 7700 900123");
  });

  it("redacts non-fixture folder paths from reports", () => {
    const report = buildValidationReport({
      folderPath: "/tmp/alice.student@example.com/Lead_Qualification_Skill",
      errors: [],
      checks: []
    });

    expect(report.folder_path).toBe("[redacted-folder-path]");
    expect(JSON.stringify(report)).not.toContain("alice.student@example.com");
  });

  it("keeps committed fixture paths repo-relative", () => {
    const report = buildValidationReport({
      folderPath: `${process.cwd()}/fixtures/lead-qualification/valid`,
      errors: [],
      checks: []
    });

    expect(report.folder_path).toBe("fixtures/lead-qualification/valid");
  });

  it("keeps human output separate from JSON output", () => {
    const report = buildValidationReport({
      folderPath: "/private/path/Lead_Qualification_Skill",
      errors: [],
      checks: []
    });

    expect(summarizeForHuman(report)).toContain("passed");
  });

  it("caps visible errors within the maximum and appends a blocking truncation error", () => {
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
    expect(report.errors).toHaveLength(50);
    expect(report.errors.at(-1)?.error_code).toBe("ReportTruncated");
    expect(report.checks.find((check) => check.check_id === "report_contract")?.status).toBe("failed");
  });
});
