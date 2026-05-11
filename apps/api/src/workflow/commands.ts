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
  type ReviewState
} from "../../../../packages/contracts/src/index.js";
import { sha256NormalizedText } from "../../../../src/lead-qualification/hash.js";
import { scanTextForUnsafeCustomerData } from "../../../../src/lead-qualification/pii.js";
import type { LocalJsonStore } from "../store/local-json-store.js";
import type { ReviewPackageRecord, ReviewVersionRecord } from "../store/types.js";
import { requireRole } from "./authz.js";
import { buildFolderDiff } from "./diff.js";
import { evaluateSubmitReadiness } from "./evaluate-submit-readiness.js";
import { validateStoredFileSnapshot } from "./validation.js";

type SaveDraftValue = { state: ReviewState; versionId: string; versionNumber: number };
type SubmitValue = { state: "submitted"; submittedVersionId: string };
type CommentValue = { commentId: string };
type SubmitForManagerReviewOptions = { beforeSubmit?: () => void | Promise<void> };

const requiredFolderFileSet = new Set<string>(requiredFolderFiles);
const editableFolderFileSet = new Set<string>(editableFolderFiles);
const maxCommandTextLength = 400_000;
const maxCommentLength = 4_000;
const editableReviewStates = ["updated", "dev_draft", "changes_requested", "stale_after_update"] satisfies ReviewState[];
const editableReviewStateSet: ReadonlySet<ReviewState> = new Set(editableReviewStates);
const forbiddenCommandTextPattern =
  /\b(?:crm record|raw payload|raw crm|sync to n8n|sync to tool|write to elevenlabs|write to workflow|assign owner|due date|verified live|raw before|raw after|before value|after value)\b/i;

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
      const folderSnapshot: FileSnapshot = {
        ...currentVersion.folderSnapshot,
        [input.file]: input.content
      };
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
