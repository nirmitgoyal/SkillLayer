import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { join } from "node:path";

import type { ReviewAuditEvent } from "../../../../packages/contracts/src/index.js";
import { requiredFolderFiles } from "../../../../packages/contracts/src/folder-files.js";
import { sha256NormalizedText } from "../../../../src/lead-qualification/hash.js";
import { buildSyntheticSkillFolderUpdate } from "../seed/synthetic-review-package.js";
import type {
  ReviewCommentRecord,
  ReviewPackageRecord,
  ReviewVersionRecord,
  StoreData
} from "./types.js";

export type LocalJsonStore = {
  listUsers(): Promise<StoreData["users"]>;
  listRoles(): Promise<StoreData["roles"]>;
  listReviews(orgId: string): Promise<ReviewPackageRecord[]>;
  getReviewByReviewId(orgId: string, reviewId: string): Promise<ReviewPackageRecord | undefined>;
  insertReviewPackage(review: ReviewPackageRecord): Promise<void>;
  getVersion(versionId: string): Promise<ReviewVersionRecord | undefined>;
  insertVersion(version: ReviewVersionRecord): Promise<void>;
  updateVersion(versionId: string, version: ReviewVersionRecord): Promise<void>;
  insertAuditEvent(event: ReviewAuditEvent): Promise<void>;
  listAuditEvents(reviewId?: string): Promise<ReviewAuditEvent[]>;
  insertComment(comment: ReviewCommentRecord): Promise<void>;
  listComments(reviewPackageId: string): Promise<ReviewCommentRecord[]>;
  replaceData(data: StoreData): Promise<void>;
};

function emptyStoreData(): StoreData {
  return {
    users: [],
    roles: [],
    reviews: [],
    versions: [],
    comments: [],
    auditEvents: []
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
    return JSON.parse(await readFile(storePath, "utf8")) as StoreData;
  } catch (error) {
    if (isMissingFileError(error)) {
      return emptyStoreData();
    }
    throw error;
  }
}

async function writeStoreFile(root: string, storePath: string, data: StoreData): Promise<void> {
  await mkdir(root, { recursive: true });
  const tempPath = `${storePath}.tmp`;
  await writeFile(tempPath, `${JSON.stringify(data, null, 2)}\n`, "utf8");
  await rename(tempPath, storePath);
}

export function createLocalJsonStore({ root }: { root: string }): LocalJsonStore {
  const storePath = join(root, "store.json");
  let cachedData: StoreData | undefined;

  async function load(): Promise<StoreData> {
    cachedData ??= await readStoreFile(storePath);
    return cachedData;
  }

  async function persist(data: StoreData): Promise<void> {
    cachedData = clone(data);
    await writeStoreFile(root, storePath, cachedData);
  }

  return {
    async listUsers() {
      return clone((await load()).users);
    },

    async listRoles() {
      return clone((await load()).roles);
    },

    async listReviews(orgId: string) {
      return clone((await load()).reviews.filter((review) => review.orgId === orgId));
    },

    async getReviewByReviewId(orgId: string, reviewId: string) {
      return clone((await load()).reviews.find((review) => review.orgId === orgId && review.reviewId === reviewId));
    },

    async insertReviewPackage(review: ReviewPackageRecord) {
      const data = await load();
      if (data.reviews.some((existing) => existing.orgId === review.orgId && existing.reviewId === review.reviewId)) {
        throw new Error("Duplicate review_id");
      }

      await persist({
        ...data,
        reviews: [...data.reviews, clone(review)]
      });
    },

    async getVersion(versionId: string) {
      return clone((await load()).versions.find((version) => version.id === versionId));
    },

    async insertVersion(version: ReviewVersionRecord) {
      const data = await load();
      await persist({
        ...data,
        versions: [...data.versions, clone(version)]
      });
    },

    async updateVersion(_versionId: string, _version: ReviewVersionRecord) {
      throw new Error("Review versions are immutable");
    },

    async insertAuditEvent(event: ReviewAuditEvent) {
      const data = await load();
      await persist({
        ...data,
        auditEvents: [...data.auditEvents, clone(event)]
      });
    },

    async listAuditEvents(reviewId?: string) {
      const events = (await load()).auditEvents;
      return clone(reviewId === undefined ? events : events.filter((event) => event.reviewId === reviewId));
    },

    async insertComment(comment: ReviewCommentRecord) {
      const data = await load();
      await persist({
        ...data,
        comments: [...data.comments, clone(comment)]
      });
    },

    async listComments(reviewPackageId: string) {
      return clone((await load()).comments.filter((comment) => comment.reviewPackageId === reviewPackageId));
    },

    async replaceData(data: StoreData) {
      await persist(clone(data));
    }
  };
}

function countLines(value: string): number {
  return value.length === 0 ? 0 : value.split(/\r\n|\r|\n/).length;
}

export async function resetLocalJsonStore(store: LocalJsonStore): Promise<void> {
  const packageSnapshot = buildSyntheticSkillFolderUpdate();
  const createdAt = "2026-05-11T04:00:00.000Z";
  const reviewPackageId = "review-package.budget.2026-05-11";
  const versionId = "review-version.budget.2026-05-11.1";
  const folderSnapshot = { ...packageSnapshot.files };
  const changedFiles = new Set(packageSnapshot.changed_files);

  await store.replaceData({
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
    auditEvents: [
      {
        id: "audit.import.budget.2026-05-11",
        reviewId: packageSnapshot.review_id,
        actorUserId: "system.seed",
        action: "import_update",
        createdAt,
        summary: "Imported synthetic CRM budget update"
      }
    ]
  });
}
