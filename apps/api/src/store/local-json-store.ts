import { randomUUID } from "node:crypto";
import { mkdir, readFile, rename, rm, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";

import { requiredFolderFiles } from "../../../../packages/contracts/src/folder-files.js";
import type { ReviewState } from "../../../../packages/contracts/src/workflow.js";
import { sha256NormalizedText } from "../../../../src/lead-qualification/hash.js";
import { buildSyntheticSkillFolderUpdate } from "../seed/synthetic-review-package.js";
import type {
  ApprovalArtifactRecord,
  CompanySkillRepoConfig,
  GithubWebhookDelivery,
  ReviewAuditEventInput,
  ReviewAuditEventQuery,
  ReviewCommentRecord,
  ReviewPackageRecord,
  ReviewPackageUpdater,
  ReviewVersionRecord,
  ReviewWithCurrentVersion,
  SkillUpdateRecord,
  StoreData
} from "./types.js";

export type AppendCurrentReviewVersionResult =
  | { ok: true; review: ReviewPackageRecord; version: ReviewVersionRecord }
  | { ok: false; reason: "NotFound" | "MissingCurrentVersion" | "WrongState" };

export type SubmitReviewIfCurrentResult =
  | { ok: true; review: ReviewPackageRecord }
  | { ok: false; reason: "NotFound" | "MissingCurrentVersion" | "Conflict" };

export type ManagerTransitionResult =
  | { ok: true; review: ReviewPackageRecord }
  | { ok: false; reason: "NotFound" | "MissingCurrentVersion" | "WrongState" | "Conflict" };

export type LocalJsonStore = {
  listUsers(): Promise<StoreData["users"]>;
  listRoles(): Promise<StoreData["roles"]>;
  listRolesForUser(orgId: string, userId: string): Promise<StoreData["roles"]>;
  listReviews(orgId: string): Promise<ReviewPackageRecord[]>;
  getReviewByReviewId(orgId: string, reviewId: string): Promise<ReviewPackageRecord | undefined>;
  getReviewWithCurrentVersion(orgId: string, reviewId: string): Promise<ReviewWithCurrentVersion | undefined>;
  updateReviewPackage(review: ReviewPackageRecord): Promise<ReviewPackageRecord>;
  insertReviewPackage(review: ReviewPackageRecord): Promise<void>;
  getVersion(versionId: string): Promise<ReviewVersionRecord | undefined>;
  listVersions(reviewPackageId: string): Promise<ReviewVersionRecord[]>;
  insertVersion(version: ReviewVersionRecord): Promise<void>;
  appendVersionAndUpdateReview(
    version: ReviewVersionRecord,
    reviewPatchOrReviewUpdater: ReviewPackageUpdater
  ): Promise<ReviewPackageRecord>;
  appendCurrentReviewVersion(input: {
    orgId: string;
    reviewId: string;
    allowedStates: ReviewState[];
    buildVersion(context: {
      review: ReviewPackageRecord;
      currentVersion: ReviewVersionRecord;
      nextVersionNumber: number;
    }): ReviewVersionRecord | Promise<ReviewVersionRecord>;
    updateReview(review: ReviewPackageRecord, version: ReviewVersionRecord): ReviewPackageRecord;
  }): Promise<AppendCurrentReviewVersionResult>;
  submitReviewIfCurrent(input: {
    orgId: string;
    reviewId: string;
    expectedState: ReviewState;
    expectedCurrentVersionId: string;
    submittedBy: string;
    submittedAt: string;
  }): Promise<SubmitReviewIfCurrentResult>;
  approveReviewIfCurrent(input: {
    orgId: string;
    reviewId: string;
    expectedSubmittedVersionId: string;
    expectedContentHash: string;
    approvedBy: string;
    approvedAt: string;
    approvalAuditEventId: string;
  }): Promise<ManagerTransitionResult>;
  requestChangesIfCurrent(input: {
    orgId: string;
    reviewId: string;
    expectedSubmittedVersionId: string;
    requestedBy: string;
    requestedAt: string;
    requestChangesAuditEventId: string;
    note: string;
  }): Promise<ManagerTransitionResult>;
  upsertApprovalArtifact(artifact: ApprovalArtifactRecord): Promise<ApprovalArtifactRecord>;
  listApprovalArtifacts(query: { reviewPackageId: string }): Promise<ApprovalArtifactRecord[]>;
  listCompanyRepoConfigs(companyId?: string): Promise<CompanySkillRepoConfig[]>;
  getCompanyRepoConfig(companyId: string): Promise<CompanySkillRepoConfig | undefined>;
  upsertCompanyRepoConfig(config: CompanySkillRepoConfig): Promise<CompanySkillRepoConfig>;
  listSkillUpdateRecords(companyId: string): Promise<SkillUpdateRecord[]>;
  getSkillUpdateRecord(companyId: string, updateId: string): Promise<SkillUpdateRecord | undefined>;
  upsertSkillUpdateRecord(record: SkillUpdateRecord): Promise<SkillUpdateRecord>;
  getGithubWebhookDelivery(deliveryId: string): Promise<GithubWebhookDelivery | undefined>;
  recordGithubWebhookDelivery(delivery: GithubWebhookDelivery): Promise<{
    created: boolean;
    delivery: GithubWebhookDelivery;
  }>;
  recordGithubWebhookDeliveryAndUpdateSkillRecord(input: {
    delivery: GithubWebhookDelivery;
    record: SkillUpdateRecord;
  }): Promise<{
    created: boolean;
    delivery: GithubWebhookDelivery;
    record: SkillUpdateRecord;
  }>;
  updateVersion(versionId: string, version: ReviewVersionRecord): Promise<void>;
  insertAuditEvent(event: ReviewAuditEventInput): Promise<void>;
  listAuditEvents(query?: ReviewAuditEventQuery): Promise<StoreData["auditEvents"]>;
  insertComment(comment: ReviewCommentRecord): Promise<void>;
  listComments(reviewPackageId: string): Promise<ReviewCommentRecord[]>;
};

const resetStoreData = new WeakMap<LocalJsonStore, (data: StoreData) => Promise<void>>();

type StoreRuntime = {
  cachedData: StoreData | undefined;
  mutationQueue: Promise<void>;
  refCount: number;
};

const storeRuntimes = new Map<string, StoreRuntime>();

function getStoreRuntime(storePath: string): StoreRuntime {
  const existingRuntime = storeRuntimes.get(storePath);

  if (existingRuntime !== undefined) {
    existingRuntime.refCount += 1;
    return existingRuntime;
  }

  const runtime: StoreRuntime = {
    cachedData: undefined,
    mutationQueue: Promise.resolve(),
    refCount: 1
  };
  storeRuntimes.set(storePath, runtime);
  return runtime;
}

function disposeStoreRuntime(storePath: string): void {
  const runtime = storeRuntimes.get(storePath);
  if (runtime === undefined) {
    return;
  }

  runtime.refCount -= 1;
  if (runtime.refCount <= 0) {
    storeRuntimes.delete(storePath);
  }
}

function emptyStoreData(): StoreData {
  return {
    users: [],
    roles: [],
    reviews: [],
    versions: [],
    comments: [],
    auditEvents: [],
    approvalArtifacts: [],
    companyRepoConfigs: [],
    skillUpdates: [],
    githubWebhookDeliveries: []
  };
}

function clone<T>(value: T): T {
  return structuredClone(value);
}

function isMissingFileError(error: unknown): boolean {
  return typeof error === "object" && error !== null && "code" in error && error.code === "ENOENT";
}

async function readStoreFile(storePath: string): Promise<StoreData> {
  try {
    return { ...emptyStoreData(), ...(JSON.parse(await readFile(storePath, "utf8")) as Partial<StoreData>) };
  } catch (error) {
    if (isMissingFileError(error)) {
      return emptyStoreData();
    }
    throw error;
  }
}

async function writeStoreFile(root: string, storePath: string, data: StoreData): Promise<void> {
  await mkdir(root, { recursive: true });
  const tempPath = `${storePath}.${process.pid}.${randomUUID()}.tmp`;

  try {
    await writeFile(tempPath, `${JSON.stringify(data, null, 2)}\n`, "utf8");
    await rename(tempPath, storePath);
  } catch (error) {
    await rm(tempPath, { force: true }).catch(() => undefined);
    throw error;
  }
}

function sortedVersions(versions: ReviewVersionRecord[]): ReviewVersionRecord[] {
  return [...versions].sort((left, right) => left.versionNumber - right.versionNumber || left.id.localeCompare(right.id));
}

function assertReviewPackageExists(data: StoreData, reviewPackageId: string): void {
  if (!data.reviews.some((review) => review.id === reviewPackageId)) {
    throw new Error("Review package not found");
  }
}

function assertApprovalArtifactReviewExists(data: StoreData, artifact: ApprovalArtifactRecord): ReviewPackageRecord {
  const review = data.reviews.find(
    (candidate) =>
      candidate.id === artifact.reviewPackageId &&
      candidate.orgId === artifact.orgId &&
      candidate.reviewId === artifact.reviewId
  );
  if (review === undefined) {
    throw new Error("Review package not found");
  }
  if (review.state !== "approved") {
    throw new Error("Review not approved");
  }
  if (review.approvedVersionId !== artifact.approvedVersionId) {
    throw new Error("approvedVersionId mismatch");
  }
  return review;
}

function assertNoDuplicateVersion(data: StoreData, version: ReviewVersionRecord): void {
  if (data.versions.some((existing) => existing.id === version.id)) {
    throw new Error("Duplicate version_id");
  }

  if (
    data.versions.some(
      (existing) =>
        existing.reviewPackageId === version.reviewPackageId && existing.versionNumber === version.versionNumber
    )
  ) {
    throw new Error("Duplicate version_number");
  }
}

function assertNoDuplicateComment(data: StoreData, comment: ReviewCommentRecord): void {
  if (data.comments.some((existing) => existing.id === comment.id)) {
    throw new Error("Duplicate comment id");
  }
}

function assertReviewCurrentVersionExists(data: StoreData, review: ReviewPackageRecord): void {
  if (!data.versions.some((version) => version.id === review.currentVersionId && version.reviewPackageId === review.id)) {
    throw new Error("Current review version not found");
  }
}

function assertReviewIdentityUnchanged(original: ReviewPackageRecord, updated: ReviewPackageRecord): void {
  if (updated.id !== original.id || updated.orgId !== original.orgId || updated.reviewId !== original.reviewId) {
    throw new Error("Review identity cannot change");
  }
}

function assertCompanyRepoConfigIdentityUnchanged(
  original: CompanySkillRepoConfig,
  updated: CompanySkillRepoConfig
): void {
  if (updated.companyId !== original.companyId || updated.repoProvider !== original.repoProvider) {
    throw new Error("Company repo config identity cannot change");
  }
}

function assertSkillUpdateIdentityUnchanged(original: SkillUpdateRecord, updated: SkillUpdateRecord): void {
  if (updated.updateId !== original.updateId || updated.companyId !== original.companyId) {
    throw new Error("Skill update identity cannot change");
  }
}

function applyReviewUpdater(review: ReviewPackageRecord, updater: ReviewPackageUpdater): ReviewPackageRecord {
  if (typeof updater === "function") {
    return clone(updater(clone(review)));
  }

  return clone({ ...review, ...updater });
}

function resolveUniqueReviewByReviewId(data: StoreData, reviewId: string): ReviewPackageRecord {
  const matches = data.reviews.filter((review) => review.reviewId === reviewId);

  if (matches.length === 0) {
    throw new Error("Review package not found");
  }

  if (matches.length > 1) {
    throw new Error("Ambiguous review_id");
  }

  return matches[0]!;
}

function resolveAuditReview(data: StoreData, event: ReviewAuditEventInput): ReviewPackageRecord {
  if (event.reviewPackageId !== undefined) {
    const review = data.reviews.find((candidate) => candidate.id === event.reviewPackageId);

    if (
      review === undefined ||
      review.reviewId !== event.reviewId ||
      (event.orgId !== undefined && review.orgId !== event.orgId)
    ) {
      throw new Error("Review package not found");
    }

    return review;
  }

  if (event.orgId !== undefined) {
    const review = data.reviews.find(
      (candidate) => candidate.orgId === event.orgId && candidate.reviewId === event.reviewId
    );

    if (review === undefined) {
      throw new Error("Review package not found");
    }

    return review;
  }

  return resolveUniqueReviewByReviewId(data, event.reviewId);
}

export function createLocalJsonStore({ root }: { root: string }): LocalJsonStore {
  const storePath = resolve(root, "store.json");
  const storeRoot = dirname(storePath);

  const store: LocalJsonStore = {} as LocalJsonStore;
  const runtime = getStoreRuntime(storePath);

  async function load(): Promise<StoreData> {
    runtime.cachedData ??= await readStoreFile(storePath);
    return runtime.cachedData;
  }

  async function persist(data: StoreData): Promise<void> {
    const nextData = clone(data);
    await writeStoreFile(storeRoot, storePath, nextData);
    runtime.cachedData = nextData;
  }

  async function mutate<T>(mutation: (data: StoreData) => { data: StoreData; result: T } | Promise<{ data: StoreData; result: T }>): Promise<T> {
    const operation = runtime.mutationQueue.then(async () => {
      const currentData = clone(await load());
      const { data, result } = await mutation(currentData);
      await persist(data);
      return result;
    });

    runtime.mutationQueue = operation.then(
      () => undefined,
      () => undefined
    );

    return operation;
  }

  async function replaceData(data: StoreData): Promise<void> {
    await mutate(() => ({ data: clone(data), result: undefined }));
  }

  Object.assign(store, {
    async listUsers() {
      return clone((await load()).users);
    },

    async listRoles() {
      return clone((await load()).roles);
    },

    async listRolesForUser(orgId: string, userId: string) {
      return clone((await load()).roles.filter((role) => role.orgId === orgId && role.userId === userId));
    },

    async listReviews(orgId: string) {
      return clone((await load()).reviews.filter((review) => review.orgId === orgId));
    },

    async getReviewByReviewId(orgId: string, reviewId: string) {
      return clone((await load()).reviews.find((review) => review.orgId === orgId && review.reviewId === reviewId));
    },

    async getReviewWithCurrentVersion(orgId: string, reviewId: string) {
      const data = await load();
      const review = data.reviews.find((candidate) => candidate.orgId === orgId && candidate.reviewId === reviewId);

      if (review === undefined) {
        return undefined;
      }

      const version = data.versions.find(
        (candidate) => candidate.id === review.currentVersionId && candidate.reviewPackageId === review.id
      );

      if (!version) {
        return undefined;
      }

      return clone({ review, version });
    },

    async updateReviewPackage(review: ReviewPackageRecord) {
      return mutate((data) => {
        const index = data.reviews.findIndex((candidate) => candidate.id === review.id);

        if (index === -1) {
          throw new Error("Review package not found");
        }

        const existing = data.reviews[index]!;
        assertReviewIdentityUnchanged(existing, review);
        assertReviewCurrentVersionExists(data, review);

        const reviews = [...data.reviews];
        reviews[index] = clone(review);

        return {
          data: {
            ...data,
            reviews
          },
          result: clone(review)
        };
      });
    },

    async insertReviewPackage(review: ReviewPackageRecord) {
      await mutate((data) => {
        if (data.reviews.some((existing) => existing.orgId === review.orgId && existing.reviewId === review.reviewId)) {
          throw new Error("Duplicate review_id");
        }

        if (data.reviews.some((existing) => existing.id === review.id)) {
          throw new Error("Duplicate review package id");
        }

        return {
          data: {
            ...data,
            reviews: [...data.reviews, clone(review)]
          },
          result: undefined
        };
      });
    },

    async getVersion(versionId: string) {
      return clone((await load()).versions.find((version) => version.id === versionId));
    },

    async listVersions(reviewPackageId: string) {
      return clone(sortedVersions((await load()).versions.filter((version) => version.reviewPackageId === reviewPackageId)));
    },

    async insertVersion(version: ReviewVersionRecord) {
      await mutate((data) => {
        assertReviewPackageExists(data, version.reviewPackageId);
        assertNoDuplicateVersion(data, version);

        return {
          data: {
            ...data,
            versions: [...data.versions, clone(version)]
          },
          result: undefined
        };
      });
    },

    async appendVersionAndUpdateReview(version: ReviewVersionRecord, reviewPatchOrReviewUpdater: ReviewPackageUpdater) {
      return mutate((data) => {
        const index = data.reviews.findIndex((review) => review.id === version.reviewPackageId);

        if (index === -1) {
          throw new Error("Review package not found");
        }

        assertNoDuplicateVersion(data, version);

        const existingReview = data.reviews[index]!;
        const nextVersions = [...data.versions, clone(version)];
        const updatedReview = applyReviewUpdater(existingReview, reviewPatchOrReviewUpdater);
        const nextData = {
          ...data,
          versions: nextVersions,
          reviews: data.reviews.map((review, reviewIndex) =>
            reviewIndex === index ? clone(updatedReview) : clone(review)
          )
        };

        assertReviewIdentityUnchanged(existingReview, updatedReview);
        if (updatedReview.currentVersionId !== version.id) {
          throw new Error("Appended version must become current review version");
        }
        assertReviewCurrentVersionExists(nextData, updatedReview);

        return {
          data: nextData,
          result: clone(updatedReview)
        };
      });
    },

    async appendCurrentReviewVersion(input: Parameters<LocalJsonStore["appendCurrentReviewVersion"]>[0]) {
      return mutate<AppendCurrentReviewVersionResult>(async (data) => {
        const index = data.reviews.findIndex(
          (review) => review.orgId === input.orgId && review.reviewId === input.reviewId
        );

        if (index === -1) {
          return { data, result: { ok: false, reason: "NotFound" as const } };
        }

        const existingReview = data.reviews[index]!;
        if (!input.allowedStates.includes(existingReview.state)) {
          return { data, result: { ok: false, reason: "WrongState" as const } };
        }

        const currentVersion = data.versions.find(
          (version) => version.id === existingReview.currentVersionId && version.reviewPackageId === existingReview.id
        );
        if (currentVersion === undefined) {
          return { data, result: { ok: false, reason: "MissingCurrentVersion" as const } };
        }

        const nextVersionNumber =
          Math.max(
            0,
            ...data.versions
              .filter((version) => version.reviewPackageId === existingReview.id)
              .map((version) => version.versionNumber)
          ) + 1;
        const version = clone(
          await input.buildVersion({
            review: clone(existingReview),
            currentVersion: clone(currentVersion),
            nextVersionNumber
          })
        );

        if (version.reviewPackageId !== existingReview.id || version.versionNumber !== nextVersionNumber) {
          throw new Error("Appended version identity does not match current review");
        }
        assertNoDuplicateVersion(data, version);

        const updatedReview = clone(input.updateReview(clone(existingReview), clone(version)));
        const nextData = {
          ...data,
          versions: [...data.versions, clone(version)],
          reviews: data.reviews.map((review, reviewIndex) =>
            reviewIndex === index ? clone(updatedReview) : clone(review)
          )
        };

        assertReviewIdentityUnchanged(existingReview, updatedReview);
        if (updatedReview.currentVersionId !== version.id) {
          throw new Error("Appended version must become current review version");
        }
        assertReviewCurrentVersionExists(nextData, updatedReview);

        return {
          data: nextData,
          result: { ok: true as const, review: clone(updatedReview), version: clone(version) }
        };
      });
    },

    async submitReviewIfCurrent(input: Parameters<LocalJsonStore["submitReviewIfCurrent"]>[0]) {
      return mutate<SubmitReviewIfCurrentResult>((data) => {
        const index = data.reviews.findIndex(
          (review) => review.orgId === input.orgId && review.reviewId === input.reviewId
        );

        if (index === -1) {
          return { data, result: { ok: false, reason: "NotFound" as const } };
        }

        const existingReview = data.reviews[index]!;
        const currentVersion = data.versions.find(
          (version) => version.id === existingReview.currentVersionId && version.reviewPackageId === existingReview.id
        );
        if (currentVersion === undefined) {
          return { data, result: { ok: false, reason: "MissingCurrentVersion" as const } };
        }

        if (
          existingReview.state !== input.expectedState ||
          existingReview.currentVersionId !== input.expectedCurrentVersionId
        ) {
          return { data, result: { ok: false, reason: "Conflict" as const } };
        }

        const updatedReview: ReviewPackageRecord = {
          ...existingReview,
          state: "submitted",
          submittedVersionId: input.expectedCurrentVersionId,
          submittedBy: input.submittedBy,
          submittedAt: input.submittedAt,
          updatedAt: input.submittedAt
        };
        const reviews = [...data.reviews];
        reviews[index] = clone(updatedReview);

        return {
          data: {
            ...data,
            reviews
          },
          result: { ok: true as const, review: clone(updatedReview) }
        };
      });
    },

    async approveReviewIfCurrent(input: Parameters<LocalJsonStore["approveReviewIfCurrent"]>[0]) {
      return mutate<ManagerTransitionResult>((data) => {
        const index = data.reviews.findIndex(
          (review) => review.orgId === input.orgId && review.reviewId === input.reviewId
        );
        if (index === -1) {
          return { data, result: { ok: false, reason: "NotFound" as const } };
        }

        const existingReview = data.reviews[index]!;
        const currentVersion = data.versions.find(
          (version) => version.id === existingReview.currentVersionId && version.reviewPackageId === existingReview.id
        );
        if (currentVersion === undefined) {
          return { data, result: { ok: false, reason: "MissingCurrentVersion" as const } };
        }
        if (existingReview.state !== "submitted") {
          return { data, result: { ok: false, reason: "WrongState" as const } };
        }
        if (
          existingReview.submittedVersionId !== input.expectedSubmittedVersionId ||
          existingReview.currentVersionId !== input.expectedSubmittedVersionId ||
          currentVersion.contentHash !== input.expectedContentHash
        ) {
          return { data, result: { ok: false, reason: "Conflict" as const } };
        }

        const {
          changesRequestedBy: _changesRequestedBy,
          changesRequestedAt: _changesRequestedAt,
          changesRequestedNote: _changesRequestedNote,
          requestChangesAuditEventId: _requestChangesAuditEventId,
          ...reviewWithoutChangeRequest
        } = existingReview;
        const updatedReview: ReviewPackageRecord = {
          ...reviewWithoutChangeRequest,
          state: "approved",
          approvedVersionId: input.expectedSubmittedVersionId,
          approvedBy: input.approvedBy,
          approvedAt: input.approvedAt,
          approvalAuditEventId: input.approvalAuditEventId,
          updatedAt: input.approvedAt
        };
        const reviews = [...data.reviews];
        reviews[index] = clone(updatedReview);

        return {
          data: { ...data, reviews },
          result: { ok: true as const, review: clone(updatedReview) }
        };
      });
    },

    async requestChangesIfCurrent(input: Parameters<LocalJsonStore["requestChangesIfCurrent"]>[0]) {
      return mutate<ManagerTransitionResult>((data) => {
        const index = data.reviews.findIndex(
          (review) => review.orgId === input.orgId && review.reviewId === input.reviewId
        );
        if (index === -1) {
          return { data, result: { ok: false, reason: "NotFound" as const } };
        }

        const existingReview = data.reviews[index]!;
        const currentVersion = data.versions.find(
          (version) => version.id === existingReview.currentVersionId && version.reviewPackageId === existingReview.id
        );
        if (currentVersion === undefined) {
          return { data, result: { ok: false, reason: "MissingCurrentVersion" as const } };
        }
        if (existingReview.state !== "submitted") {
          return { data, result: { ok: false, reason: "WrongState" as const } };
        }
        if (
          existingReview.submittedVersionId !== input.expectedSubmittedVersionId ||
          existingReview.currentVersionId !== input.expectedSubmittedVersionId
        ) {
          return { data, result: { ok: false, reason: "Conflict" as const } };
        }

        const {
          approvedVersionId: _approvedVersionId,
          approvedBy: _approvedBy,
          approvedAt: _approvedAt,
          approvalAuditEventId: _approvalAuditEventId,
          ...reviewWithoutApproval
        } = existingReview;
        const updatedReview: ReviewPackageRecord = {
          ...reviewWithoutApproval,
          state: "changes_requested",
          changesRequestedBy: input.requestedBy,
          changesRequestedAt: input.requestedAt,
          changesRequestedNote: input.note,
          requestChangesAuditEventId: input.requestChangesAuditEventId,
          updatedAt: input.requestedAt
        };
        const reviews = [...data.reviews];
        reviews[index] = clone(updatedReview);

        return {
          data: { ...data, reviews },
          result: { ok: true as const, review: clone(updatedReview) }
        };
      });
    },

    async upsertApprovalArtifact(artifact: ApprovalArtifactRecord) {
      return mutate((data) => {
        assertApprovalArtifactReviewExists(data, artifact);
        const existing = data.approvalArtifacts.find(
          (candidate) =>
            candidate.id === artifact.id &&
            candidate.orgId === artifact.orgId &&
            candidate.reviewId === artifact.reviewId &&
            candidate.approvedVersionId === artifact.approvedVersionId
        );
        if (existing !== undefined) {
          return { data, result: clone(existing) };
        }

        return {
          data: { ...data, approvalArtifacts: [...data.approvalArtifacts, clone(artifact)] },
          result: clone(artifact)
        };
      });
    },

    async listApprovalArtifacts(query: { reviewPackageId: string }) {
      return clone((await load()).approvalArtifacts.filter((artifact) => artifact.reviewPackageId === query.reviewPackageId));
    },

    async listCompanyRepoConfigs(companyId?: string) {
      const configs = (await load()).companyRepoConfigs;
      return clone(companyId === undefined ? configs : configs.filter((config) => config.companyId === companyId));
    },

    async getCompanyRepoConfig(companyId: string) {
      return clone((await load()).companyRepoConfigs.find((config) => config.companyId === companyId));
    },

    async upsertCompanyRepoConfig(config: CompanySkillRepoConfig) {
      return mutate((data) => {
        const index = data.companyRepoConfigs.findIndex((candidate) => candidate.companyId === config.companyId);
        const nextConfig = clone(config);

        if (index === -1) {
          return {
            data: {
              ...data,
              companyRepoConfigs: [...data.companyRepoConfigs, nextConfig]
            },
            result: clone(nextConfig)
          };
        }

        assertCompanyRepoConfigIdentityUnchanged(data.companyRepoConfigs[index]!, nextConfig);
        const companyRepoConfigs = [...data.companyRepoConfigs];
        companyRepoConfigs[index] = nextConfig;

        return {
          data: {
            ...data,
            companyRepoConfigs
          },
          result: clone(nextConfig)
        };
      });
    },

    async listSkillUpdateRecords(companyId: string) {
      return clone((await load()).skillUpdates.filter((record) => record.companyId === companyId));
    },

    async getSkillUpdateRecord(companyId: string, updateId: string) {
      return clone((await load()).skillUpdates.find((record) => record.companyId === companyId && record.updateId === updateId));
    },

    async upsertSkillUpdateRecord(record: SkillUpdateRecord) {
      return mutate((data) => {
        const index = data.skillUpdates.findIndex(
          (candidate) => candidate.companyId === record.companyId && candidate.updateId === record.updateId
        );
        const nextRecord = clone(record);

        if (index === -1) {
          return {
            data: {
              ...data,
              skillUpdates: [...data.skillUpdates, nextRecord]
            },
            result: clone(nextRecord)
          };
        }

        assertSkillUpdateIdentityUnchanged(data.skillUpdates[index]!, nextRecord);
        const skillUpdates = [...data.skillUpdates];
        skillUpdates[index] = nextRecord;

        return {
          data: {
            ...data,
            skillUpdates
          },
          result: clone(nextRecord)
        };
      });
    },

    async getGithubWebhookDelivery(deliveryId: string) {
      return clone((await load()).githubWebhookDeliveries.find((delivery) => delivery.deliveryId === deliveryId));
    },

    async recordGithubWebhookDelivery(delivery: GithubWebhookDelivery) {
      return mutate((data) => {
        const existing = data.githubWebhookDeliveries.find(
          (candidate) => candidate.deliveryId === delivery.deliveryId
        );

        if (existing !== undefined) {
          return {
            data,
            result: { created: false, delivery: clone(existing) }
          };
        }

        const nextDelivery = clone(delivery);
        return {
          data: {
            ...data,
            githubWebhookDeliveries: [...data.githubWebhookDeliveries, nextDelivery]
          },
          result: { created: true, delivery: clone(nextDelivery) }
        };
      });
    },

    async recordGithubWebhookDeliveryAndUpdateSkillRecord(input: { delivery: GithubWebhookDelivery; record: SkillUpdateRecord }) {
      return mutate((data) => {
        const existingDelivery = data.githubWebhookDeliveries.find(
          (candidate) => candidate.deliveryId === input.delivery.deliveryId
        );
        const recordIndex = data.skillUpdates.findIndex(
          (candidate) => candidate.companyId === input.record.companyId && candidate.updateId === input.record.updateId
        );

        if (recordIndex === -1) {
          throw new Error("Skill update record not found");
        }

        if (existingDelivery !== undefined) {
          return {
            data,
            result: {
              created: false,
              delivery: clone(existingDelivery),
              record: clone(data.skillUpdates[recordIndex]!)
            }
          };
        }

        const existingRecord = data.skillUpdates[recordIndex]!;
        const nextRecord = clone(input.record);
        assertSkillUpdateIdentityUnchanged(existingRecord, nextRecord);

        const skillUpdates = [...data.skillUpdates];
        skillUpdates[recordIndex] = nextRecord;
        const nextDelivery = clone(input.delivery);

        return {
          data: {
            ...data,
            skillUpdates,
            githubWebhookDeliveries: [...data.githubWebhookDeliveries, nextDelivery]
          },
          result: {
            created: true,
            delivery: clone(nextDelivery),
            record: clone(nextRecord)
          }
        };
      });
    },

    async updateVersion(_versionId: string, _version: ReviewVersionRecord) {
      throw new Error("Review versions are immutable");
    },

    async insertAuditEvent(event: ReviewAuditEventInput) {
      await mutate((data) => {
        const review = resolveAuditReview(data, event);

        // Make idempotent: skip if audit event with same ID already exists
        const existingEvent = data.auditEvents.find((existing) => existing.id === event.id);
        if (existingEvent !== undefined) {
          return { data, result: undefined };
        }

        return {
          data: {
            ...data,
            auditEvents: [
              ...data.auditEvents,
              {
                ...clone(event),
                orgId: review.orgId,
                reviewPackageId: review.id
              }
            ]
          },
          result: undefined
        };
      });
    },

    async listAuditEvents(query?: ReviewAuditEventQuery) {
      const data = await load();

      if (query === undefined) {
        return clone(data.auditEvents);
      }

      if (typeof query === "string") {
        const review = resolveUniqueReviewByReviewId(data, query);
        return clone(data.auditEvents.filter((event) => event.reviewPackageId === review.id));
      }

      if ("reviewPackageId" in query) {
        return clone(data.auditEvents.filter((event) => event.reviewPackageId === query.reviewPackageId));
      }

      return clone(
        data.auditEvents.filter((event) => event.orgId === query.orgId && event.reviewId === query.reviewId)
      );
    },

    async insertComment(comment: ReviewCommentRecord) {
      await mutate((data) => {
        assertReviewPackageExists(data, comment.reviewPackageId);
        assertNoDuplicateComment(data, comment);

        return {
          data: {
            ...data,
            comments: [...data.comments, clone(comment)]
          },
          result: undefined
        };
      });
    },

    async listComments(reviewPackageId: string) {
      return clone((await load()).comments.filter((comment) => comment.reviewPackageId === reviewPackageId));
    }
  });

  resetStoreData.set(store, replaceData);

  return store;
}

function countLines(value: string): number {
  if (value.length === 0) {
    return 0;
  }
  const parts = value.split(/\r\n|\r|\n/);
  // If the last element is empty (due to trailing newline), don't count it
  if (parts.length > 0 && parts[parts.length - 1] === "") {
    return parts.length - 1;
  }
  return parts.length;
}

export async function resetLocalJsonStore(store: LocalJsonStore): Promise<string> {
  const replaceData = resetStoreData.get(store);

  if (replaceData === undefined) {
    throw new Error("Local JSON store reset requires a store created by createLocalJsonStore");
  }

  const packageSnapshot = buildSyntheticSkillFolderUpdate();
  const createdAt = "2026-05-11T04:00:00.000Z";
  const reviewPackageId = "review-package.budget.2026-05-11";
  const versionId = "review-version.budget.2026-05-11.1";
  const folderSnapshot = { ...packageSnapshot.files };
  const changedFiles = new Set(packageSnapshot.changed_files);

  await replaceData({
    users: [
      { id: "user.dev", email: "dev@skilllayer.local", displayName: "Dev Reviewer" },
      { id: "user.manager", email: "manager@skilllayer.local", displayName: "Manager Reviewer" },
      { id: "user.admin", email: "admin@skilllayer.local", displayName: "Admin Reviewer" }
    ],
    roles: [
      { userId: "user.dev", orgId: "org.synthetic", role: "dev" },
      { userId: "user.manager", orgId: "org.synthetic", role: "manager" },
      { userId: "user.admin", orgId: "org.synthetic", role: "admin" }
    ],
    reviews: [
      {
        id: reviewPackageId,
        orgId: packageSnapshot.org_id,
        reviewId: packageSnapshot.review_id,
        state: "updated",
        packageHash: packageSnapshot.update_hash,
        packageSnapshot,
        currentVersionId: versionId,
        updatedAt: createdAt
      }
    ],
    versions: [
      {
        id: versionId,
        reviewPackageId,
        versionNumber: 1,
        createdBy: "system.seed",
        folderSnapshot,
        validationSnapshot: {
          status: "failed",
          generatedAt: createdAt,
          blockerCodes: ["MissingScenarioCoverage"]
        },
        diffSnapshot: requiredFolderFiles.map((file) => ({
          file,
          added: changedFiles.has(file) ? countLines(folderSnapshot[file]) : 0,
          removed: 0,
          changed: changedFiles.has(file)
        })),
        contentHash: sha256NormalizedText(requiredFolderFiles.map((file) => `${file}\n${folderSnapshot[file]}`).join("\n")),
        createdAt
      }
    ],
    comments: [],
    approvalArtifacts: [],
    companyRepoConfigs: [
      {
        companyId: packageSnapshot.org_id,
        repoProvider: "github",
        repoFullName: "skilllayer-synthetic/private-skills",
        defaultBranch: "main",
        skillsRoot: "skills",
        installationId: "installation.synthetic.skilllayer",
        active: true
      }
    ],
    skillUpdates: [
      {
        updateId: "update.budget.2026-05-11",
        companyId: packageSnapshot.org_id,
        status: "pr_created",
        changedSkills: [
          {
            displayName: "Lead_Qualification_Skill",
            agentSkillName: "lead-qualification-skill",
            relativePath: "skills/lead-qualification-skill"
          }
        ],
        validationSummaryHash: sha256NormalizedText(
          "org.synthetic:lead-qualification-skill:budget.monthly_gbp:validation_failed"
        ),
        repoFullName: "skilllayer-synthetic/private-skills",
        prNumber: 42,
        prUrl: "https://github.com/skilllayer-synthetic/private-skills/pull/42",
        branchName: "skilllayer/update-budget-2026-05-11",
        headSha: "1111111111111111111111111111111111111111",
        latestObservedPrHeadSha: "2222222222222222222222222222222222222222",
        createdAt,
        updatedAt: "2026-05-11T04:01:00.000Z",
        lastSyncedAt: "2026-05-11T04:01:00.000Z"
      }
    ],
    githubWebhookDeliveries: [
      {
        deliveryId: "delivery.synthetic.pr.42.opened",
        event: "pull_request",
        repoFullName: "skilllayer-synthetic/private-skills",
        prNumber: 42,
        action: "opened",
        headSha: "2222222222222222222222222222222222222222",
        prState: "open",
        receivedAt: "2026-05-11T04:01:00.000Z"
      }
    ],
    auditEvents: [
      {
        id: "audit.import.budget.2026-05-11",
        orgId: packageSnapshot.org_id,
        reviewPackageId,
        reviewId: packageSnapshot.review_id,
        actorUserId: "system.seed",
        action: "import_update",
        createdAt,
        summary: "Imported synthetic CRM budget update"
      }
    ]
  });

  return packageSnapshot.review_id;
}
