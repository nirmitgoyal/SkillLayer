export const errorCodes = [
  "MissingFolderPath",
  "FolderNotFound",
  "FolderNotDirectory",
  "FolderPathSymlink",
  "FolderPathNotReadable",
  "FolderPathInsideTrackedRepo",
  "FolderPathEscapesRealpath",
  "MissingRequiredFile",
  "UnexpectedFilePresent",
  "NonRegularFile",
  "FileSymlinkRejected",
  "HardlinkRejected",
  "FileTooLarge",
  "MalformedJson",
  "InvalidSkillContract",
  "InvalidScenarios",
  "DuplicateCanonicalId",
  "DuplicateScenarioId",
  "UnknownCanonicalReference",
  "MissingScenarioClassCoverage",
  "MissingParityPair",
  "UnsafeCustomerData",
  "ContentLockMissing",
  "ContentLockMismatch",
  "ApprovalStateBlocked",
  "ReportTruncated",
  "InternalValidationError"
] as const;

export type ErrorCode = (typeof errorCodes)[number];

export const checkIds = [
  "folder_path",
  "required_files",
  "allowed_files",
  "file_size",
  "json_parse",
  "contract_schema",
  "scenario_schema",
  "canonical_references",
  "scenario_matrix",
  "parity_pairs",
  "pii_scan",
  "content_lock",
  "approval_state",
  "report_contract"
] as const;

export type CheckId = (typeof checkIds)[number];

export const exitCodes = {
  passed: 0,
  validationFailed: 1,
  usageError: 2,
  internalError: 3
} as const;

export type ExitCode = (typeof exitCodes)[keyof typeof exitCodes];
