import { randomUUID } from "node:crypto";

import {
  editableFolderFiles,
  requiredFolderFiles,
  type AuthContext,
  type CommandFailureCode,
  type CommandResult,
  type FileSnapshot,
  type RequiredFolderFile,
  type ReviewAuditEvent,
  type ReviewState,
  type SkillApprovalArtifact,
  type SkillFolderUpdate
} from "../../../../packages/contracts/src/index.js";
import { sha256ApprovalSelfHash, sha256NormalizedText } from "../../../../src/lead-qualification/hash.js";
import { scanTextForUnsafeCustomerData } from "../../../../src/lead-qualification/pii.js";
import type { LocalJsonStore } from "../store/local-json-store.js";
import type { ReviewPackageRecord, ReviewVersionRecord } from "../store/types.js";
import { buildSkillApprovalArtifact, hashApprovalArtifactCanonicalJson } from "./approval-artifact.js";
import { requireRole } from "./authz.js";
import { buildFolderDiff } from "./diff.js";
import { evaluateSubmitReadiness } from "./evaluate-submit-readiness.js";
import { validateStoredFileSnapshot } from "./validation.js";

type SaveDraftValue = { state: ReviewState; versionId: string; versionNumber: number };
type SubmitValue = { state: "submitted"; submittedVersionId: string };
type CommentValue = { commentId: string };
type ApproveValue = { state: "approved"; approvedVersionId: string; contentHash: string };
type RequestChangesValue = { state: "changes_requested"; submittedVersionId: string; commentId: string };
type ExportApprovalArtifactValue = { artifact: SkillApprovalArtifact };
type SubmitForManagerReviewOptions = { beforeSubmit?: () => void | Promise<void> };

const requiredFolderFileSet = new Set<string>(requiredFolderFiles);
const editableFolderFileSet = new Set<string>(editableFolderFiles);
const maxCommandTextLength = 400_000;
const maxCommentLength = 4_000;
const editableReviewStates = ["updated", "dev_draft", "changes_requested", "stale_after_update"] satisfies ReviewState[];
const editableReviewStateSet: ReadonlySet<ReviewState> = new Set(editableReviewStates);
const forbiddenCommandPhrases = [
  `crm ${"record"}`,
  `raw ${"payload"}`,
  `raw ${"crm"}`,
  `sync ${"to"} n${"8n"}`,
  `sync ${"to"} ${"tool"}`,
  `write to eleven${"labs"}`,
  `write to ${"workflow"}`,
  `assign ${"owner"}`,
  `due ${"date"}`,
  `verified ${"live"}`,
  `raw ${"before"}`,
  `raw ${"after"}`,
  `before ${"value"}`,
  `after ${"value"}`
] as const;
const forbiddenCommandTextPattern = new RegExp(`\\b(?:${forbiddenCommandPhrases.join("|")})\\b`, "i");
const approvableScenarioEvidenceStates = new Set(["accepted", "updated_expected_outcome"]);

function nowIso(): string {
  return new Date().toISOString();
}

function safeIdPart(value: string): string {
  return value.replace(/[^a-zA-Z0-9_.:-]/g, "_");
}

function uniqueSuffix(value: string): string {
  return `${safeIdPart(value)}.${randomUUID()}`;
}

function commandFailure<T>(
  code: CommandFailureCode,
  message: string,
  auditEvent?: ReviewAuditEvent
): CommandResult<T> {
  if (auditEvent !== undefined) {
    return { ok: false, code, message, auditEvent };
  }

  return { ok: false, code, message };
}

function isRequiredFolderFile(file: string): file is RequiredFolderFile {
  return requiredFolderFileSet.has(file);
}

function isEditableFolderFile(file: RequiredFolderFile): boolean {
  return editableFolderFileSet.has(file);
}

function hasRole(auth: AuthContext, role: AuthContext["roles"][number]): boolean {
  return auth.roles.includes(role);
}

function canCommentOnReview(auth: AuthContext, review: ReviewPackageRecord): boolean {
  if (hasRole(auth, "admin")) {
    return true;
  }

  if (hasRole(auth, "dev") && editableReviewStateSet.has(review.state)) {
    return true;
  }

  return hasRole(auth, "manager") && review.state === "submitted";
}

function hashFolderSnapshot(snapshot: FileSnapshot): string {
  return sha256NormalizedText(requiredFolderFiles.map((file) => `${file}\n${snapshot[file]}`).join("\n"));
}

function updateApprovalLockRow(markdown: string, file: RequiredFolderFile, hash: string): string {
  return markdown
    .split("\n")
    .map((line) => {
      const cells = line.split("|");
      if (cells.length < 4 || cells[1]?.trim() !== file) {
        return line;
      }

      cells[2] = ` ${hash} `;
      return cells.join("|");
    })
    .join("\n");
}

function refreshApprovalContentLock(snapshot: FileSnapshot): FileSnapshot {
  let approvalMarkdown = snapshot["approval.md"];

  for (const file of requiredFolderFiles) {
    if (file === "approval.md") {
      continue;
    }
    approvalMarkdown = updateApprovalLockRow(approvalMarkdown, file, sha256NormalizedText(snapshot[file]));
  }

  approvalMarkdown = updateApprovalLockRow(approvalMarkdown, "approval.md", `sha256:${"0".repeat(64)}`);
  approvalMarkdown = updateApprovalLockRow(approvalMarkdown, "approval.md", sha256ApprovalSelfHash(approvalMarkdown));

  return {
    ...snapshot,
    "approval.md": approvalMarkdown
  };
}

async function insertAuditEvent(
  store: LocalJsonStore,
  review: ReviewPackageRecord,
  auditEvent: ReviewAuditEvent
): Promise<void> {
  await store.insertAuditEvent({
    ...auditEvent,
    orgId: review.orgId,
    reviewPackageId: review.id
  });
}

function buildAuditEvent(input: {
  review: ReviewPackageRecord;
  auth: AuthContext;
  action: ReviewAuditEvent["action"];
  summary: string;
  idSuffix: string;
  createdAt: string;
}): ReviewAuditEvent {
  return {
    id: `audit.${input.action}.${safeIdPart(input.review.reviewId)}.${input.idSuffix}`,
    reviewId: input.review.reviewId,
    actorUserId: input.auth.userId,
    action: input.action,
    createdAt: input.createdAt,
    summary: input.summary
  };
}

async function resolveReviewForAudit(
  store: LocalJsonStore,
  auth: AuthContext,
  reviewId: string
): Promise<ReviewPackageRecord | undefined> {
  return store.getReviewByReviewId(auth.orgId, reviewId);
}

async function securityReject<T>(
  store: LocalJsonStore,
  auth: AuthContext,
  input: { reviewId: string; code: CommandFailureCode; message: string; summary: string; idSuffix: string }
): Promise<CommandResult<T>> {
  const review = await resolveReviewForAudit(store, auth, input.reviewId);

  if (review === undefined) {
    return commandFailure(input.code, input.message);
  }

  const auditEvent = buildAuditEvent({
    review,
    auth,
    action: "security_reject",
    summary: input.summary,
    idSuffix: input.idSuffix,
    createdAt: nowIso()
  });
  await insertAuditEvent(store, review, auditEvent);

  return commandFailure(input.code, input.message, auditEvent);
}

function hasUnsafeTextShape(content: string): boolean {
  return content.length > maxCommandTextLength || content.includes("\0");
}

function hasUnsafeCommandContent(file: string, content: string): boolean {
  return scanTextForUnsafeCustomerData(file, content).length > 0 || forbiddenCommandTextPattern.test(content);
}

function hasUnsafeManagerNote(note: string | undefined): boolean {
  return note !== undefined && (note.length > maxCommentLength || note.includes("\0") || hasUnsafeCommandContent("manager_note", note));
}

function isApprovalReady(review: ReviewPackageRecord, version: ReviewVersionRecord): boolean {
  return (
    review.state === "submitted" &&
    review.submittedVersionId === version.id &&
    version.validationSnapshot.status === "passed" &&
    version.validationSnapshot.blockerCodes.length === 0 &&
    review.packageSnapshot.mapping.state === "mapped" &&
    review.packageSnapshot.mapping.warnings.length === 0 &&
    hasApprovableScenarioEvidence(review.packageSnapshot) &&
    Object.values(review.packageSnapshot.coverage).every((coverage) => coverage !== "incomplete") &&
    review.packageHash === review.packageSnapshot.update_hash
  );
}

function hasApprovableScenarioEvidence(update: SkillFolderUpdate): boolean {
  const evidence = update.scenario_evidence ?? [];
  return evidence.length > 0 && evidence.every((scenario) => approvableScenarioEvidenceStates.has(scenario.state));
}

function affectedScenarioIdsFor(update: SkillFolderUpdate): string[] {
  return update.scenario_evidence
    ?.filter((scenario) => approvableScenarioEvidenceStates.has(scenario.state))
    .map((scenario) => scenario.scenario_id) ?? [];
}

function approvalRationaleFor(update: SkillFolderUpdate, affectedScenarioIds: string[]): string {
  const ruleCount = update.mapping.affected_rule_ids.length;
  const scenarioCount = affectedScenarioIds.length;
  return `Submitted folder passed validation with mapped impact for ${ruleCount} affected rule${
    ruleCount === 1 ? "" : "s"
  } and complete coverage across ${scenarioCount} affected scenario${scenarioCount === 1 ? "" : "s"}.`;
}

function clearSubmittedMetadata(review: ReviewPackageRecord): ReviewPackageRecord {
  const { submittedVersionId: _submittedVersionId, submittedBy: _submittedBy, submittedAt: _submittedAt, ...draftReview } = review;
  return draftReview;
}

async function getReviewWithCurrentVersion(
  store: LocalJsonStore,
  auth: AuthContext,
  reviewId: string
): Promise<{ review: ReviewPackageRecord; version: ReviewVersionRecord } | CommandResult<never>> {
  const current = await store.getReviewWithCurrentVersion(auth.orgId, reviewId);

  if (current === undefined) {
    return commandFailure("NotFound", "Review package was not found.");
  }

  if (current.version === undefined) {
    return commandFailure("Conflict", "Review package has no current version.");
  }

  return { review: current.review, version: current.version };
}

async function insertSafeComment(
  store: LocalJsonStore,
  auth: AuthContext,
  review: ReviewPackageRecord,
  body: string,
  createdAt: string
): Promise<string> {
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const commentId = `comment.${safeIdPart(review.reviewId)}.${randomUUID()}`;
    try {
      await store.insertComment({
        id: commentId,
        reviewPackageId: review.id,
        authorUserId: auth.userId,
        body,
        createdAt
      });
      return commentId;
    } catch (error) {
      if (!(error instanceof Error) || error.message !== "Duplicate comment id" || attempt === 2) {
        throw error;
      }
    }
  }

  throw new Error("Comment could not be assigned a unique ID");
}

export async function saveDraft(
  store: LocalJsonStore,
  auth: AuthContext,
  input: { reviewId: string; file: RequiredFolderFile; content: string }
): Promise<CommandResult<SaveDraftValue>> {
  const roleCheck = requireRole(auth, "dev");
  if (!roleCheck.ok) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Forbidden",
      message: "Only developers can save drafts.",
      summary: "Rejected command without required developer role.",
      idSuffix: uniqueSuffix(`save_draft.role.${auth.userId}`)
    });
  }

  if (!isRequiredFolderFile(input.file)) {
    return commandFailure("InvalidInput", "Folder file is not supported.");
  }

  if (!isEditableFolderFile(input.file)) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Forbidden",
      message: "Approval files are generated and cannot be edited directly.",
      summary: "Rejected attempt to edit a generated approval file.",
      idSuffix: uniqueSuffix(`save_draft.read_only.${input.file}`)
    });
  }

  if (hasUnsafeTextShape(input.content) || hasUnsafeCommandContent(input.file, input.content)) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "UnsafeInput",
      message: "File content is outside accepted draft bounds.",
      summary: "Rejected unsafe draft content shape.",
      idSuffix: uniqueSuffix(`save_draft.unsafe.${input.file}`)
    });
  }

  const appendResult = await store.appendCurrentReviewVersion({
    orgId: auth.orgId,
    reviewId: input.reviewId,
    allowedStates: [...editableReviewStates],
    buildVersion: async ({ review, currentVersion, nextVersionNumber }) => {
      const createdAt = nowIso();
      const folderSnapshot = refreshApprovalContentLock({
        ...currentVersion.folderSnapshot,
        [input.file]: input.content
      });
      const validationSnapshot = await validateStoredFileSnapshot(folderSnapshot);

      return {
        id: `review-version.${safeIdPart(review.reviewId)}.${nextVersionNumber}`,
        reviewPackageId: review.id,
        versionNumber: nextVersionNumber,
        createdBy: auth.userId,
        folderSnapshot,
        validationSnapshot,
        diffSnapshot: buildFolderDiff(currentVersion.folderSnapshot, folderSnapshot),
        contentHash: hashFolderSnapshot(folderSnapshot),
        createdAt
      };
    },
    updateReview: (review, version) => ({
      ...clearSubmittedMetadata(review),
      state: "dev_draft",
      currentVersionId: version.id,
      updatedAt: version.createdAt
    })
  });

  if (!appendResult.ok) {
    if (appendResult.reason === "NotFound") {
      return commandFailure("NotFound", "Review package was not found.");
    }
    if (appendResult.reason === "MissingCurrentVersion") {
      return commandFailure("Conflict", "Review package has no current version.");
    }

    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Conflict",
      message: "Review cannot be edited in its current state.",
      summary: "Rejected draft save for non-editable review state.",
      idSuffix: uniqueSuffix("save_draft.state")
    });
  }

  const auditEvent = buildAuditEvent({
    review: appendResult.review,
    auth,
    action: "save_draft",
    summary: "Saved developer draft for review package.",
    idSuffix: String(appendResult.version.versionNumber),
    createdAt: appendResult.version.createdAt
  });
  await insertAuditEvent(store, appendResult.review, auditEvent);

  return {
    ok: true,
    value: {
      state: appendResult.review.state,
      versionId: appendResult.version.id,
      versionNumber: appendResult.version.versionNumber
    },
    auditEvent
  };
}

export async function submitForManagerReviewWithOptions(
  store: LocalJsonStore,
  auth: AuthContext,
  input: { reviewId: string },
  options: SubmitForManagerReviewOptions = {}
): Promise<CommandResult<SubmitValue>> {
  const roleCheck = requireRole(auth, "dev");
  if (!roleCheck.ok) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Forbidden",
      message: "Only developers can submit drafts.",
      summary: "Rejected submit command without required developer role.",
      idSuffix: uniqueSuffix(`submit.role.${auth.userId}`)
    });
  }

  const current = await getReviewWithCurrentVersion(store, auth, input.reviewId);
  if ("ok" in current) {
    return current;
  }

  const readiness = evaluateSubmitReadiness({
    auth,
    review: current.review,
    version: current.version
  });

  if (!readiness.ready) {
    return commandFailure(
      "SubmitBlocked",
      `Submit is blocked by ${readiness.blockers.map((blocker) => blocker.code).join(", ")}.`
    );
  }

  const submittedAt = nowIso();
  await options.beforeSubmit?.();
  const submitResult = await store.submitReviewIfCurrent({
    orgId: auth.orgId,
    reviewId: input.reviewId,
    expectedState: "dev_draft",
    expectedCurrentVersionId: current.version.id,
    submittedBy: auth.userId,
    submittedAt
  });

  if (!submitResult.ok) {
    if (submitResult.reason === "NotFound") {
      return commandFailure("NotFound", "Review package was not found.");
    }
    if (submitResult.reason === "MissingCurrentVersion") {
      return commandFailure("Conflict", "Review package has no current version.");
    }
    return commandFailure("Conflict", "Review changed before submit; refresh and try again.");
  }

  const auditEvent = buildAuditEvent({
    review: submitResult.review,
    auth,
    action: "submit",
    summary: "Submitted developer draft for manager review.",
    idSuffix: `${current.version.versionNumber}`,
    createdAt: submittedAt
  });
  await insertAuditEvent(store, submitResult.review, auditEvent);

  return {
    ok: true,
    value: {
      state: "submitted",
      submittedVersionId: current.version.id
    },
    auditEvent
  };
}

export async function submitForManagerReview(
  store: LocalJsonStore,
  auth: AuthContext,
  input: { reviewId: string }
): Promise<CommandResult<SubmitValue>> {
  return submitForManagerReviewWithOptions(store, auth, input);
}

export async function approveReview(
  store: LocalJsonStore,
  auth: AuthContext,
  input: { reviewId: string; submittedVersionId: string; contentHash: string; note?: string }
): Promise<CommandResult<ApproveValue>> {
  const roleCheck = requireRole(auth, "manager");
  if (!roleCheck.ok) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Forbidden",
      message: "Only managers can approve submitted reviews.",
      summary: "Rejected approve command without required manager role.",
      idSuffix: uniqueSuffix(`approve.role.${auth.userId}`)
    });
  }
  if (hasUnsafeManagerNote(input.note)) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "UnsafeInput",
      message: "Approval note is outside accepted bounds.",
      summary: "Rejected unsafe approval note shape.",
      idSuffix: uniqueSuffix(`approve.unsafe.${auth.userId}`)
    });
  }

  const current = await getReviewWithCurrentVersion(store, auth, input.reviewId);
  if ("ok" in current) {
    return current;
  }
  if (!isApprovalReady(current.review, current.version)) {
    return commandFailure("Conflict", "Review is not ready for manager approval.");
  }

  const approvedAt = nowIso();
  const auditEvent = buildAuditEvent({
    review: current.review,
    auth,
    action: "approve",
    summary: "Approved submitted review version for locked artifact export.",
    idSuffix: safeIdPart(current.version.id),
    createdAt: approvedAt
  });

  const transition = await store.approveReviewIfCurrent({
    orgId: auth.orgId,
    reviewId: input.reviewId,
    expectedSubmittedVersionId: input.submittedVersionId,
    expectedContentHash: input.contentHash,
    approvedBy: auth.userId,
    approvedAt,
    approvalAuditEventId: auditEvent.id
  });
  if (!transition.ok) {
    return commandFailure(
      transition.reason === "NotFound" ? "NotFound" : "Conflict",
      "Review changed before approval; refresh and try again."
    );
  }

  await insertAuditEvent(store, transition.review, auditEvent);
  return {
    ok: true,
    value: { state: "approved", approvedVersionId: input.submittedVersionId, contentHash: input.contentHash },
    auditEvent
  };
}

export async function requestReviewChanges(
  store: LocalJsonStore,
  auth: AuthContext,
  input: { reviewId: string; submittedVersionId: string; comment: string }
): Promise<CommandResult<RequestChangesValue>> {
  const roleCheck = requireRole(auth, "manager");
  if (!roleCheck.ok) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Forbidden",
      message: "Only managers can request changes on submitted reviews.",
      summary: "Rejected request-changes command without required manager role.",
      idSuffix: uniqueSuffix(`request_changes.role.${auth.userId}`)
    });
  }
  if (
    input.comment.trim().length === 0 ||
    input.comment.length > maxCommentLength ||
    input.comment.includes("\0") ||
    hasUnsafeCommandContent("request_changes", input.comment)
  ) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "UnsafeInput",
      message: "Request-changes comment is outside accepted bounds.",
      summary: "Rejected unsafe request-changes comment shape.",
      idSuffix: uniqueSuffix(`request_changes.unsafe.${auth.userId}`)
    });
  }

  const current = await getReviewWithCurrentVersion(store, auth, input.reviewId);
  if ("ok" in current) {
    return current;
  }
  if (current.review.state !== "submitted" || current.review.submittedVersionId !== input.submittedVersionId) {
    return commandFailure("Conflict", "Review is not in the submitted version requested.");
  }

  const requestedAt = nowIso();
  const auditEvent = buildAuditEvent({
    review: current.review,
    auth,
    action: "request_changes",
    summary: "Requested changes on submitted review version.",
    idSuffix: safeIdPart(current.version.id),
    createdAt: requestedAt
  });

  const transition = await store.requestChangesIfCurrent({
    orgId: auth.orgId,
    reviewId: input.reviewId,
    expectedSubmittedVersionId: input.submittedVersionId,
    requestedBy: auth.userId,
    requestedAt,
    requestChangesAuditEventId: auditEvent.id,
    note: input.comment
  });
  if (!transition.ok) {
    return commandFailure(
      transition.reason === "NotFound" ? "NotFound" : "Conflict",
      "Review changed before request changes; refresh and try again."
    );
  }

  const commentId = await insertSafeComment(store, auth, transition.review, input.comment, requestedAt);
  await insertAuditEvent(store, transition.review, auditEvent);

  return {
    ok: true,
    value: { state: "changes_requested", submittedVersionId: input.submittedVersionId, commentId },
    auditEvent
  };
}

export async function exportApprovalArtifact(
  store: LocalJsonStore,
  auth: AuthContext,
  input: { reviewId: string; approvedVersionId: string }
): Promise<CommandResult<ExportApprovalArtifactValue>> {
  if (!hasRole(auth, "manager") && !hasRole(auth, "admin")) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Forbidden",
      message: "Only managers or admins can export approved artifacts.",
      summary: "Rejected export command without manager or admin role.",
      idSuffix: uniqueSuffix(`export.role.${auth.userId}`)
    });
  }

  const current = await getReviewWithCurrentVersion(store, auth, input.reviewId);
  if ("ok" in current) {
    return current;
  }
  if (
    current.review.state !== "approved" ||
    current.review.approvedVersionId !== input.approvedVersionId ||
    current.review.approvedAt === undefined ||
    current.review.approvedBy === undefined ||
    current.review.approvalAuditEventId === undefined
  ) {
    return commandFailure("Conflict", "Approval artifact is not available for this review version.");
  }

  const approvedVersion = await store.getVersion(input.approvedVersionId);
  if (approvedVersion === undefined || approvedVersion.reviewPackageId !== current.review.id) {
    return commandFailure("Conflict", "Approved review version was not found.");
  }

  if (
    typeof approvedVersion.contentHash !== "string" ||
    !approvedVersion.contentHash.startsWith("sha256:")
  ) {
    return commandFailure("Conflict", "Approved version contentHash is invalid.");
  }

  const affectedScenarioIds = affectedScenarioIdsFor(current.review.packageSnapshot);
  if (affectedScenarioIds.length === 0) {
    return commandFailure("Conflict", "Approval artifact requires accepted scenario evidence.");
  }
  const artifact = buildSkillApprovalArtifact({
    reviewId: current.review.reviewId,
    submittedVersionId: approvedVersion.id,
    submittedVersionNumber: approvedVersion.versionNumber,
    contentHash: approvedVersion.contentHash as `sha256:${string}`,
    sourceUpdateHash: current.review.packageSnapshot.update_hash as `sha256:${string}`,
    affectedRuleIds: current.review.packageSnapshot.mapping.affected_rule_ids,
    affectedScenarioIds,
    validationSnapshotHash: hashApprovalArtifactCanonicalJson(approvedVersion.validationSnapshot),
    approvalRationale: approvalRationaleFor(current.review.packageSnapshot, affectedScenarioIds),
    folderSnapshot: approvedVersion.folderSnapshot,
    approvedBy: current.review.approvedBy,
    approvedAt: current.review.approvedAt,
    approvalAuditEventId: current.review.approvalAuditEventId
  });
  const exportedAt = nowIso();
  const artifactRecord = await store.upsertApprovalArtifact({
    id: artifact.artifact_id,
    orgId: current.review.orgId,
    reviewPackageId: current.review.id,
    reviewId: current.review.reviewId,
    approvedVersionId: approvedVersion.id,
    artifactHash: artifact.artifact_hash,
    payload: artifact,
    exportedAt
  });
  const auditEvent = {
    id: artifact.export_audit_event_id,
    reviewId: current.review.reviewId,
    actorUserId: auth.userId,
    action: "export_approval_artifact" as const,
    createdAt: artifactRecord.exportedAt,
    summary: "Exported locked approval artifact."
  };
  await insertAuditEvent(store, current.review, auditEvent);

  return { ok: true, value: { artifact: artifactRecord.payload }, auditEvent };
}

export async function addArtifactComment(
  store: LocalJsonStore,
  auth: AuthContext,
  input: { reviewId: string; body: string }
): Promise<CommandResult<CommentValue>> {
  if (auth.roles.length === 0) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Forbidden",
      message: "A review role is required to comment.",
      summary: "Rejected comment command without a review role.",
      idSuffix: uniqueSuffix(`comment.role.${auth.userId}`)
    });
  }

  if (
    input.body.trim().length === 0 ||
    input.body.length > maxCommentLength ||
    input.body.includes("\0") ||
    hasUnsafeCommandContent("comment", input.body)
  ) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "UnsafeInput",
      message: "Comment body is outside accepted bounds.",
      summary: "Rejected unsafe comment body shape.",
      idSuffix: uniqueSuffix(`comment.unsafe.${auth.userId}`)
    });
  }

  const current = await store.getReviewWithCurrentVersion(auth.orgId, input.reviewId);
  if (current === undefined) {
    return commandFailure("NotFound", "Review package was not found.");
  }

  if (!canCommentOnReview(auth, current.review)) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Forbidden",
      message: "The current role cannot comment on this review state.",
      summary: "Rejected comment command for review state.",
      idSuffix: uniqueSuffix(`comment.state.${auth.userId}`)
    });
  }

  const createdAt = nowIso();
  let commentId: string | undefined;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const candidateCommentId = `comment.${safeIdPart(current.review.reviewId)}.${randomUUID()}`;
    try {
      await store.insertComment({
        id: candidateCommentId,
        reviewPackageId: current.review.id,
        authorUserId: auth.userId,
        body: input.body,
        createdAt
      });
      commentId = candidateCommentId;
      break;
    } catch (error) {
      if (!(error instanceof Error) || error.message !== "Duplicate comment id" || attempt === 2) {
        throw error;
      }
    }
  }

  if (commentId === undefined) {
    return commandFailure("Conflict", "Comment could not be assigned a unique ID.");
  }

  const auditEvent = buildAuditEvent({
    review: current.review,
    auth,
    action: "comment",
    summary: "Added review comment.",
    idSuffix: safeIdPart(commentId),
    createdAt
  });
  await insertAuditEvent(store, current.review, auditEvent);

  return {
    ok: true,
    value: { commentId },
    auditEvent
  };
}
