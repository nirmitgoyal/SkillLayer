import type { RoleName, ReviewAuditEvent, ReviewState } from "../../../../packages/contracts/src/index.js";
import type { SkillFolderUpdate } from "../../../../packages/contracts/src/skill-folder-update.js";
import type { RequiredFolderFile } from "../../../../packages/contracts/src/folder-files.js";

export type SeededUser = { id: string; email: string; displayName: string };
export type RoleMembership = { userId: string; orgId: string; role: RoleName };

export type ReviewPackageRecord = {
  id: string;
  orgId: string;
  reviewId: string;
  state: ReviewState;
  packageHash: string;
  packageSnapshot: SkillFolderUpdate;
  currentVersionId: string;
  submittedVersionId?: string;
  submittedBy?: string;
  submittedAt?: string;
  updatedAt: string;
};

export type ReviewVersionRecord = {
  id: string;
  reviewPackageId: string;
  versionNumber: number;
  createdBy: string;
  folderSnapshot: Record<RequiredFolderFile, string>;
  validationSnapshot: { status: "passed" | "failed"; generatedAt: string; blockerCodes: string[] };
  diffSnapshot: Array<{ file: RequiredFolderFile; added: number; removed: number; changed: boolean }>;
  contentHash: string;
  createdAt: string;
};

export type ReviewCommentRecord = {
  id: string;
  reviewPackageId: string;
  authorUserId: string;
  body: string;
  createdAt: string;
};

export type ScopedReviewAuditEvent = ReviewAuditEvent & {
  orgId: string;
  reviewPackageId: string;
};

export type ReviewAuditEventInput = ReviewAuditEvent & {
  orgId?: string;
  reviewPackageId?: string;
};

export type ReviewAuditEventQuery = string | { orgId: string; reviewId: string } | { reviewPackageId: string };

export type ReviewWithCurrentVersion = {
  review: ReviewPackageRecord;
  version: ReviewVersionRecord | undefined;
};

export type ReviewPackageUpdate = Partial<
  Pick<
    ReviewPackageRecord,
    | "state"
    | "packageHash"
    | "packageSnapshot"
    | "currentVersionId"
    | "submittedVersionId"
    | "submittedBy"
    | "submittedAt"
    | "updatedAt"
  >
>;

export type ReviewPackageUpdater = ReviewPackageUpdate | ((review: ReviewPackageRecord) => ReviewPackageRecord);

export type StoreData = {
  users: SeededUser[];
  roles: RoleMembership[];
  reviews: ReviewPackageRecord[];
  versions: ReviewVersionRecord[];
  comments: ReviewCommentRecord[];
  auditEvents: ScopedReviewAuditEvent[];
};
