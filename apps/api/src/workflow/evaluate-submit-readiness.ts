import {
  submitBlockerCodes,
  type AuthContext,
  type SubmitBlocker,
  type SubmitBlockerCode
} from "../../../../packages/contracts/src/index.js";
import type { ReviewPackageRecord, ReviewVersionRecord } from "../store/types.js";
import { hasRole } from "./authz.js";

const submitBlockerCodeSet = new Set<string>(submitBlockerCodes);

const blockerMessages = {
  MissingSavedDraft: "Save a developer draft before submitting for manager review.",
  ValidationFailed: "Validation must pass before submission.",
  MissingScenarioCoverage: "Scenario coverage is incomplete.",
  MappingAmbiguous: "Affected rule mapping must be resolved before submission.",
  MappingUnmapped: "Affected rule mapping is missing.",
  StaleContentHash: "The saved draft is stale against the current package update.",
  UnsafeSourceSummary: "Source summary requires sanitized review before submission.",
  UnknownReference: "Unknown references must be resolved before submission.",
  WrongRole: "Only developers can submit this review.",
  WrongState: "Only developer drafts can be submitted."
} satisfies Record<SubmitBlockerCode, string>;

function hasStoredBlocker(version: ReviewVersionRecord | undefined, code: SubmitBlockerCode): boolean {
  return version?.validationSnapshot.blockerCodes.includes(code) ?? false;
}

function hasLegacyStoredBlocker(version: ReviewVersionRecord | undefined, code: string): boolean {
  return version?.validationSnapshot.blockerCodes.includes(code) ?? false;
}

function sourceSummaryLooksUnsafe(review: ReviewPackageRecord): boolean {
  const reason = review.packageSnapshot.source_summary.sanitized_reason;
  return /\b(raw transcript|verbatim transcript|call recording|raw before|raw after|before value|after value)\b/i.test(
    reason
  );
}

function addBlocker(blockers: Map<SubmitBlockerCode, SubmitBlocker>, code: SubmitBlockerCode): void {
  blockers.set(code, {
    code,
    message: blockerMessages[code]
  });
}

export function evaluateSubmitReadiness(input: {
  auth: AuthContext;
  review: ReviewPackageRecord;
  version: ReviewVersionRecord | undefined;
}): { ready: boolean; blockers: SubmitBlocker[] } {
  const blockers = new Map<SubmitBlockerCode, SubmitBlocker>();

  if (!hasRole(input.auth, "dev")) {
    addBlocker(blockers, "WrongRole");
  }

  if (input.version === undefined || input.version.versionNumber <= 1) {
    addBlocker(blockers, "MissingSavedDraft");
  }

  if (input.review.state !== "dev_draft") {
    addBlocker(blockers, "WrongState");
  }

  if (input.version?.validationSnapshot.status === "failed" || hasStoredBlocker(input.version, "ValidationFailed")) {
    addBlocker(blockers, "ValidationFailed");
  }

  if (input.review.packageSnapshot.mapping.state === "ambiguous") {
    addBlocker(blockers, "MappingAmbiguous");
  }

  if (input.review.packageSnapshot.mapping.state === "unmapped") {
    addBlocker(blockers, "MappingUnmapped");
  }

  if (
    hasStoredBlocker(input.version, "MissingScenarioCoverage") ||
    Object.values(input.review.packageSnapshot.coverage).some((coverage) => coverage === "incomplete")
  ) {
    addBlocker(blockers, "MissingScenarioCoverage");
  }

  if (
    hasStoredBlocker(input.version, "StaleContentHash") ||
    input.review.packageHash !== input.review.packageSnapshot.update_hash
  ) {
    addBlocker(blockers, "StaleContentHash");
  }

  if (
    hasStoredBlocker(input.version, "UnsafeSourceSummary") ||
    hasLegacyStoredBlocker(input.version, "UnsafeCustomerData") ||
    sourceSummaryLooksUnsafe(input.review)
  ) {
    addBlocker(blockers, "UnsafeSourceSummary");
  }

  if (
    hasStoredBlocker(input.version, "UnknownReference") ||
    hasLegacyStoredBlocker(input.version, "UnknownCanonicalReference")
  ) {
    addBlocker(blockers, "UnknownReference");
  }

  for (const blockerCode of input.version?.validationSnapshot.blockerCodes ?? []) {
    if (submitBlockerCodeSet.has(blockerCode)) {
      addBlocker(blockers, blockerCode as SubmitBlockerCode);
    }
  }

  const blockerList = [...blockers.values()];
  return {
    ready: blockerList.length === 0,
    blockers: blockerList
  };
}
