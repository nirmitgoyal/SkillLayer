import {
  editableFolderFiles,
  readOnlyFolderFiles,
  requiredFolderFiles,
  submitBlockerCodes,
  type AuthContext,
  type EditableFolderFile,
  type RequiredFolderFile,
  type ReviewDetail,
  type ReviewState,
  type SubmitBlockerCode
} from "../../../../packages/contracts/src/index.js";
import type { LocalJsonStore } from "../store/local-json-store.js";
import type { ReviewCommentRecord, ReviewPackageRecord, ReviewVersionRecord, SeededUser } from "../store/types.js";
import { evaluateSubmitReadiness } from "../workflow/evaluate-submit-readiness.js";

const editableReviewStates = new Set<ReviewState>(["updated", "dev_draft", "changes_requested", "stale_after_update"]);
const editableFolderFileSet = new Set<RequiredFolderFile>(editableFolderFiles);
const submitBlockerCodeSet = new Set<string>(submitBlockerCodes);
const readOnlyReason = "Approval file is generated from validated review state.";

function hasRole(auth: AuthContext, role: AuthContext["roles"][number]): boolean {
  return auth.roles.includes(role);
}

function selectedFileFromChangedFiles(changedFiles: RequiredFolderFile[]): RequiredFolderFile {
  return changedFiles.find((file) => editableFolderFileSet.has(file)) ?? "README.md";
}

function displayNameFor(users: SeededUser[], userId: string): string {
  return users.find((user) => user.id === userId)?.displayName ?? "Unknown reviewer";
}

function sortComments(left: ReviewCommentRecord, right: ReviewCommentRecord): number {
  return left.createdAt.localeCompare(right.createdAt) || left.id.localeCompare(right.id);
}

function safeBlockerCodes(codes: string[]): SubmitBlockerCode[] {
  return codes.filter((code): code is SubmitBlockerCode => submitBlockerCodeSet.has(code));
}

function allowedActionsFor(auth: AuthContext, state: ReviewState): ReviewDetail["allowedActions"] {
  type AllowedAction = ReviewDetail["allowedActions"][number];
  const actions = new Set<AllowedAction>();
  const orderedActions: AllowedAction[] = [
    "save_draft",
    "submit",
    "comment",
    "approve",
    "request_changes",
    "export_approval_artifact",
    "manage_roles"
  ];

  if (hasRole(auth, "dev") && editableReviewStates.has(state)) {
    actions.add("save_draft");
    if (state === "dev_draft") {
      actions.add("submit");
    }
    actions.add("comment");
  }

  if (hasRole(auth, "manager") && state === "submitted") {
    actions.add("comment");
    actions.add("approve");
    actions.add("request_changes");
  }

  if ((hasRole(auth, "manager") || hasRole(auth, "admin")) && state === "approved") {
    actions.add("comment");
    actions.add("export_approval_artifact");
  }

  if (hasRole(auth, "admin")) {
    actions.add("comment");
    actions.add("manage_roles");
  }

  return orderedActions.filter((action) => actions.has(action));
}

async function approvalDecisionFor(
  store: LocalJsonStore,
  review: ReviewPackageRecord,
  version: ReviewVersionRecord,
  users: SeededUser[]
): Promise<ReviewDetail["approvalDecision"]> {
  if (review.state === "approved" && review.approvedBy && review.approvedAt && review.approvedVersionId) {
    const approvedVersion = await store.getVersion(review.approvedVersionId);
    return {
      state: "approved",
      decidedBy: displayNameFor(users, review.approvedBy),
      decidedAt: review.approvedAt,
      submittedVersionId: review.approvedVersionId,
      contentHash: approvedVersion?.contentHash ?? version.contentHash
    };
  }

  if (
    review.state === "changes_requested" &&
    review.changesRequestedBy &&
    review.changesRequestedAt &&
    review.submittedVersionId &&
    review.changesRequestedNote
  ) {
    return {
      state: "changes_requested",
      decidedBy: displayNameFor(users, review.changesRequestedBy),
      decidedAt: review.changesRequestedAt,
      submittedVersionId: review.submittedVersionId,
      note: review.changesRequestedNote
    };
  }

  return { state: "none" };
}

async function approvalArtifactFor(
  store: LocalJsonStore,
  review: ReviewPackageRecord
): Promise<ReviewDetail["approvalArtifact"]> {
  if (review.state !== "approved" || review.approvedVersionId === undefined) {
    return { available: false };
  }

  const artifacts = await store.listApprovalArtifacts({ reviewPackageId: review.id });
  const artifact = artifacts.find((candidate) => candidate.approvedVersionId === review.approvedVersionId);
  return artifact === undefined
    ? { available: true }
    : { available: true, artifactHash: artifact.artifactHash, exportedAt: artifact.exportedAt };
}

export async function buildReviewDetail(
  store: LocalJsonStore,
  auth: AuthContext,
  reviewId: string
): Promise<ReviewDetail | undefined> {
  const current = await store.getReviewWithCurrentVersion(auth.orgId, reviewId);

  if (current === undefined || current.version === undefined) {
    return undefined;
  }

  const users = await store.listUsers();
  const comments = await store.listComments(current.review.id);
  const submitReadiness = evaluateSubmitReadiness({
    auth,
    review: current.review,
    version: current.version
  });

  const detail: ReviewDetail = {
    reviewId: current.review.reviewId,
    folderLabel: "Lead_Qualification_Skill",
    state: current.review.state,
    currentVersionId: current.review.currentVersionId,
    versionNumber: current.version.versionNumber,
    contentHash: current.version.contentHash,
    selectedFile: selectedFileFromChangedFiles(current.review.packageSnapshot.changed_files),
    files: Object.fromEntries(requiredFolderFiles.map((file) => [file, current.version!.folderSnapshot[file]])) as ReviewDetail["files"],
    editableFiles: [...editableFolderFiles] as EditableFolderFile[],
    readOnlyFiles: readOnlyFolderFiles.map((file) => ({ file, reason: readOnlyReason })),
    diff: current.version.diffSnapshot,
    validation: {
      status: current.version.validationSnapshot.status,
      generatedAt: current.version.validationSnapshot.generatedAt,
      blockerCodes: safeBlockerCodes(current.version.validationSnapshot.blockerCodes)
    },
    submitReadiness,
    comments: comments.sort(sortComments).map((comment) => ({
      id: comment.id,
      authorName: displayNameFor(users, comment.authorUserId),
      body: comment.body,
      createdAt: comment.createdAt
    })),
    approvalDecision: await approvalDecisionFor(store, current.review, current.version, users),
    approvalArtifact: await approvalArtifactFor(store, current.review),
    allowedActions: allowedActionsFor(auth, current.review.state)
  };

  if (current.review.submittedVersionId !== undefined) {
    detail.submittedVersionId = current.review.submittedVersionId;
  }

  return detail;
}
