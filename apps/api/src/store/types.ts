import type {
  RoleName,
  ReviewAuditEvent,
  ReviewState,
  SkillApprovalArtifact
} from "../../../../packages/contracts/src/index.js";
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
  approvedVersionId?: string;
  approvedBy?: string;
  approvedAt?: string;
  approvalAuditEventId?: string;
  changesRequestedBy?: string;
  changesRequestedAt?: string;
  changesRequestedNote?: string;
  requestChangesAuditEventId?: string;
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

export type ApprovalArtifactRecord = {
  id: string;
  orgId: string;
  reviewPackageId: string;
  reviewId: string;
  approvedVersionId: string;
  artifactHash: string;
  payload: SkillApprovalArtifact;
  exportedAt: string;
};

export interface CompanySkillRepoConfig {
  companyId: string;
  repoProvider: "github";
  repoFullName: string;
  defaultBranch: string;
  skillsRoot: "skills";
  installationId?: string;
  active: boolean;
}

export interface SkillUpdateRecord {
  updateId: string;
  companyId: string;
  status:
    | "validation_failed"
    | "pr_create_failed"
    | "pr_created"
    | "pr_updated"
    | "pr_merged"
    | "pr_closed"
    | "sync_failed";
  changedSkills: Array<{
    displayName: string;
    agentSkillName: string;
    relativePath: string;
  }>;
  validationSummaryHash: string;
  repoFullName?: string;
  prNumber?: number;
  prUrl?: string;
  branchName?: string;
  headSha?: string;
  latestObservedPrHeadSha?: string;
  createdAt: string;
  updatedAt: string;
  lastSyncedAt?: string;
}

export interface GithubWebhookDelivery {
  deliveryId: string;
  event: "pull_request";
  repoFullName: string;
  prNumber: number;
  action: string;
  headSha: string;
  prState: "open" | "closed" | "merged";
  receivedAt: string;
}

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
    | "approvedVersionId"
    | "approvedBy"
    | "approvedAt"
    | "approvalAuditEventId"
    | "changesRequestedBy"
    | "changesRequestedAt"
    | "changesRequestedNote"
    | "requestChangesAuditEventId"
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
  approvalArtifacts: ApprovalArtifactRecord[];
  companyRepoConfigs: CompanySkillRepoConfig[];
  skillUpdates: SkillUpdateRecord[];
  githubWebhookDeliveries: GithubWebhookDelivery[];
};
