import type { CheckId, ErrorCode } from "./errors.js";

export type CheckStatus = "passed" | "failed" | "skipped";

export type ValidationCheck = {
  check_id: CheckId;
  status: CheckStatus;
  blocking: boolean;
  message: string;
};

export type ValidationError = {
  error_code: ErrorCode;
  check_id: CheckId;
  file?: string;
  path?: string;
  problem: string;
  why: string;
  fix: string;
  docs_url: string;
  blocking: boolean;
};

export type ValidationReport = {
  schema_version: "lead_qualification_validation_report.v0.1";
  generated_at: string;
  folder_path: string;
  status: "passed" | "failed";
  approval_blocked: boolean;
  truncated: boolean;
  checks: ValidationCheck[];
  errors: ValidationError[];
};

const maxErrors = 50;

export function createValidationError(error: ValidationError): ValidationError {
  return error;
}

export function buildValidationReport(input: {
  folderPath: string;
  checks: ValidationCheck[];
  errors: ValidationError[];
  generatedAt?: string;
}): ValidationReport {
  const truncated = input.errors.length > maxErrors;
  const visibleErrors = input.errors.slice(0, maxErrors);

  if (truncated) {
    visibleErrors.push({
      error_code: "ReportTruncated",
      check_id: "report_contract",
      problem: "Validation produced more than 50 errors.",
      why: "The report is capped so CLI output remains readable and automation-safe.",
      fix: "Fix the first 50 errors, then run validation again.",
      docs_url: "docs/validator.md#reporttruncated",
      blocking: true
    });
  }
  const approvalBlocked = visibleErrors.some((error) => error.blocking);
  const failedChecks = new Set(visibleErrors.filter((error) => error.blocking).map((error) => error.check_id));
  const checks = input.checks.map((check) =>
    failedChecks.has(check.check_id)
      ? {
          ...check,
          status: "failed" as const,
          blocking: true,
          message: `${check.check_id} failed.`
        }
      : check
  );

  return {
    schema_version: "lead_qualification_validation_report.v0.1",
    generated_at: input.generatedAt ?? new Date().toISOString(),
    folder_path: input.folderPath,
    status: approvalBlocked ? "failed" : "passed",
    approval_blocked: approvalBlocked,
    truncated,
    checks,
    errors: visibleErrors
  };
}

export function summarizeForHuman(report: ValidationReport): string {
  const blockingCount = report.errors.filter((error) => error.blocking).length;
  return `lead qualification validation ${report.status}: ${blockingCount} blocking error(s), ${report.checks.length} check(s)`;
}
