import path from "path";
import { fileURLToPath } from "url";
import type { CheckId, ErrorCode } from "./errors.js";

const __filename = fileURLToPath(import.meta.url);
// Walk up from src/lead-qualification/ to the repo root (2 levels up)
const projectRoot = path.resolve(path.dirname(__filename), '..', '..');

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
const sensitiveReportPatterns: Array<{ pattern: RegExp; replacement: string }> = [
  {
    pattern: /\b[A-Z0-9._%+-]{1,64}@[A-Z0-9.-]{1,190}\.[A-Z]{2,24}\b/gi,
    replacement: "[redacted-email]"
  },
  {
    pattern: /(?<![\p{L}\p{N}])(?=(?:[+()\s./-]*\d){10,15}[+()\s./-]*(?!\d))[+()]?\d[\d\s()./-]*\d(?![\p{L}\p{N}])/gu,
    replacement: "[redacted-phone]"
  },
  {
    pattern: /\b(?:crm|lead|contact)[_-]?[0-9a-z]{6,64}\b/gi,
    replacement: "[redacted-crm-id]"
  },
  {
    pattern: /\b(?:\d[ -]?){13,19}\b/g,
    replacement: "[redacted-payment]"
  }
];

export function createValidationError(error: ValidationError): ValidationError {
  return error;
}

function sanitizeReportText(value: string): string {
  return sensitiveReportPatterns.reduce((current, { pattern, replacement }) => current.replace(pattern, replacement), value);
}

function sanitizeValidationError(error: ValidationError): ValidationError {
  const sanitized: ValidationError = {
    ...error,
    problem: sanitizeReportText(error.problem),
    why: sanitizeReportText(error.why),
    fix: sanitizeReportText(error.fix),
    docs_url: sanitizeReportText(error.docs_url)
  };

  if (error.file !== undefined) {
    sanitized.file = sanitizeReportText(error.file);
  }
  if (error.path !== undefined) {
    sanitized.path = sanitizeReportText(error.path);
  }

  return sanitized;
}

function sanitizeFolderPath(folderPath: string): string {
  if (!folderPath) {
    return folderPath;
  }

  const normalized = path.resolve(folderPath);
  const fixturePrefix = path.resolve(projectRoot, 'fixtures', 'lead-qualification') + path.sep;
  if (normalized.startsWith(fixturePrefix)) {
    return normalized.slice(projectRoot.length + 1);
  }

  return "[redacted-folder-path]";
}

export function buildValidationReport(input: {
  folderPath: string;
  checks: ValidationCheck[];
  errors: ValidationError[];
  generatedAt?: string;
}): ValidationReport {
  const truncated = input.errors.length > maxErrors;
  const visibleErrors = input.errors.slice(0, truncated ? maxErrors - 1 : maxErrors).map((error) => sanitizeValidationError(error));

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
    folder_path: sanitizeFolderPath(input.folderPath),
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
