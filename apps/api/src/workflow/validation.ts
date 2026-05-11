import { mkdtemp, realpath, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import {
  requiredFolderFiles,
  type FileSnapshot,
  type SubmitBlockerCode
} from "../../../../packages/contracts/src/index.js";
import { validateLeadQualificationFolder } from "../../../../src/lead-qualification/validator.js";
import type { ValidationReport } from "../../../../src/lead-qualification/report.js";

export type StoredValidationSnapshot = {
  status: "passed" | "failed";
  generatedAt: string;
  blockerCodes: SubmitBlockerCode[];
};

export type StoredValidationOptions = {
  validateFolder?: (folderPath: string) => Promise<ValidationReport>;
};

function blockerCodesFromReport(report: ValidationReport): SubmitBlockerCode[] {
  if (report.status === "passed") {
    return [];
  }

  const blockerCodes = new Set<SubmitBlockerCode>();
  let hasGenericValidationFailure = false;
  let hasOnlyContentHashFailure = false;

  for (const error of report.errors) {
    if (!error.blocking) {
      continue;
    }

    switch (error.error_code) {
      case "UnknownCanonicalReference":
        blockerCodes.add("UnknownReference");
        break;
      case "MissingScenarioClassCoverage":
      case "MissingParityPair":
        blockerCodes.add("MissingScenarioCoverage");
        break;
      case "UnsafeCustomerData":
        blockerCodes.add("UnsafeSourceSummary");
        break;
      case "ContentLockMissing":
      case "ContentLockMismatch":
        hasOnlyContentHashFailure = true;
        break;
      default:
        hasGenericValidationFailure = true;
        break;
    }
  }

  if (hasGenericValidationFailure) {
    blockerCodes.add("ValidationFailed");
  } else if (hasOnlyContentHashFailure && blockerCodes.size === 0) {
    blockerCodes.add("StaleContentHash");
  }

  if (blockerCodes.size === 0) {
    blockerCodes.add("ValidationFailed");
  }

  return [...blockerCodes];
}

export async function validateStoredFileSnapshotWithOptions(
  snapshot: FileSnapshot,
  options: StoredValidationOptions = {}
): Promise<StoredValidationSnapshot> {
  const tempFolder = await mkdtemp(join(await realpath(tmpdir()), "skilllayer-review-"));
  const validateFolder = options.validateFolder ?? validateLeadQualificationFolder;

  try {
    await Promise.all(requiredFolderFiles.map((file) => writeFile(join(tempFolder, file), snapshot[file], "utf8")));
    const report = await validateFolder(tempFolder);

    return {
      status: report.status,
      generatedAt: report.generated_at,
      blockerCodes: blockerCodesFromReport(report)
    };
  } finally {
    await rm(tempFolder, { recursive: true, force: true });
  }
}

export async function validateStoredFileSnapshot(snapshot: FileSnapshot): Promise<StoredValidationSnapshot> {
  return validateStoredFileSnapshotWithOptions(snapshot);
}
