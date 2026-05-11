import {
  editableFolderFiles,
  requiredFolderFiles,
  type AuthContext,
  type CommandFailureCode,
  type CommandResult,
  type FileSnapshot,
  type RequiredFolderFile,
  type ReviewAuditEvent,
  type ReviewState
} from "../../../../packages/contracts/src/index.js";
import { sha256NormalizedText } from "../../../../src/lead-qualification/hash.js";
import type { LocalJsonStore } from "../store/local-json-store.js";
import type { ReviewPackageRecord, ReviewVersionRecord } from "../store/types.js";
import { requireRole } from "./authz.js";
import { buildFolderDiff } from "./diff.js";
import { evaluateSubmitReadiness } from "./evaluate-submit-readiness.js";
import { validateStoredFileSnapshot } from "./validation.js";

type SaveDraftValue = { state: ReviewState; versionId: string; versionNumber: number };
type SubmitValue = { state: "submitted"; submittedVersionId: string };
type CommentValue = { commentId: string };

const requiredFolderFileSet = new Set<string>(requiredFolderFiles);
const editableFolderFileSet = new Set<string>(editableFolderFiles);
const maxCommandTextLength = 400_000;
const maxCommentLength = 4_000;

function nowIso(): string {
  return new Date().toISOString();
}

function safeIdPart(value: string): string {
  return value.replace(/[^a-zA-Z0-9_.:-]/g, "_");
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

function hashFolderSnapshot(snapshot: FileSnapshot): string {
  return sha256NormalizedText(requiredFolderFiles.map((file) => `${file}\n${snapshot[file]}`).join("\n"));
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

async function nextVersionNumber(store: LocalJsonStore, reviewPackageId: string): Promise<number> {
  const versions = await store.listVersions(reviewPackageId);
  return Math.max(0, ...versions.map((version) => version.versionNumber)) + 1;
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
      idSuffix: `save_draft.role.${safeIdPart(auth.userId)}`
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
      idSuffix: `save_draft.read_only.${safeIdPart(input.file)}`
    });
  }

  if (hasUnsafeTextShape(input.content)) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "UnsafeInput",
      message: "File content is outside accepted draft bounds.",
      summary: "Rejected unsafe draft content shape.",
      idSuffix: `save_draft.unsafe.${safeIdPart(input.file)}`
    });
  }

  const current = await getReviewWithCurrentVersion(store, auth, input.reviewId);
  if ("ok" in current) {
    return current;
  }

  const createdAt = nowIso();
  const versionNumber = await nextVersionNumber(store, current.review.id);
  const versionId = `review-version.${safeIdPart(current.review.reviewId)}.${versionNumber}`;
  const folderSnapshot: FileSnapshot = {
    ...current.version.folderSnapshot,
    [input.file]: input.content
  };
  const validationSnapshot = await validateStoredFileSnapshot(folderSnapshot);
  const nextVersion: ReviewVersionRecord = {
    id: versionId,
    reviewPackageId: current.review.id,
    versionNumber,
    createdBy: auth.userId,
    folderSnapshot,
    validationSnapshot,
    diffSnapshot: buildFolderDiff(current.version.folderSnapshot, folderSnapshot),
    contentHash: hashFolderSnapshot(folderSnapshot),
    createdAt
  };

  const updatedReview = await store.appendVersionAndUpdateReview(nextVersion, (review) => ({
    ...review,
    state: "dev_draft",
    currentVersionId: nextVersion.id,
    updatedAt: createdAt
  }));
  const auditEvent = buildAuditEvent({
    review: updatedReview,
    auth,
    action: "save_draft",
    summary: "Saved developer draft for review package.",
    idSuffix: String(versionNumber),
    createdAt
  });
  await insertAuditEvent(store, updatedReview, auditEvent);

  return {
    ok: true,
    value: {
      state: updatedReview.state,
      versionId,
      versionNumber
    },
    auditEvent
  };
}

export async function submitForManagerReview(
  store: LocalJsonStore,
  auth: AuthContext,
  input: { reviewId: string }
): Promise<CommandResult<SubmitValue>> {
  const roleCheck = requireRole(auth, "dev");
  if (!roleCheck.ok) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Forbidden",
      message: "Only developers can submit drafts.",
      summary: "Rejected submit command without required developer role.",
      idSuffix: `submit.role.${safeIdPart(auth.userId)}`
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
  const submittedReview = await store.updateReviewPackage({
    ...current.review,
    state: "submitted",
    submittedVersionId: current.version.id,
    submittedBy: auth.userId,
    submittedAt,
    updatedAt: submittedAt
  });
  const auditEvent = buildAuditEvent({
    review: submittedReview,
    auth,
    action: "submit",
    summary: "Submitted developer draft for manager review.",
    idSuffix: `${current.version.versionNumber}`,
    createdAt: submittedAt
  });
  await insertAuditEvent(store, submittedReview, auditEvent);

  return {
    ok: true,
    value: {
      state: "submitted",
      submittedVersionId: current.version.id
    },
    auditEvent
  };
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
      idSuffix: `comment.role.${safeIdPart(auth.userId)}`
    });
  }

  if (input.body.trim().length === 0 || input.body.length > maxCommentLength || input.body.includes("\0")) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "UnsafeInput",
      message: "Comment body is outside accepted bounds.",
      summary: "Rejected unsafe comment body shape.",
      idSuffix: `comment.unsafe.${safeIdPart(auth.userId)}`
    });
  }

  const current = await store.getReviewWithCurrentVersion(auth.orgId, input.reviewId);
  if (current === undefined) {
    return commandFailure("NotFound", "Review package was not found.");
  }

  const createdAt = nowIso();
  const commentNumber = (await store.listComments(current.review.id)).length + 1;
  const commentId = `comment.${safeIdPart(current.review.reviewId)}.${commentNumber}`;
  await store.insertComment({
    id: commentId,
    reviewPackageId: current.review.id,
    authorUserId: auth.userId,
    body: input.body,
    createdAt
  });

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
