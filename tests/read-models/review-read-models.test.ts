import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { buildReviewDetail } from "../../apps/api/src/read-models/review-detail.js";
import { buildReviewQueue } from "../../apps/api/src/read-models/review-queue.js";
import { createLocalJsonStore, resetLocalJsonStore } from "../../apps/api/src/store/local-json-store.js";
import { addArtifactComment } from "../../apps/api/src/workflow/commands.js";
import type { AuthContext, ReviewState } from "../../packages/contracts/src/index.js";

const reviewId = "review.budget.2026-05-11";
const devAuth = { userId: "user.dev", orgId: "org.synthetic", roles: ["dev" as const] } satisfies AuthContext;
const managerAuth = {
  userId: "user.manager",
  orgId: "org.synthetic",
  roles: ["manager" as const]
} satisfies AuthContext;
const adminAuth = { userId: "user.admin", orgId: "org.synthetic", roles: ["admin" as const] } satisfies AuthContext;

describe("impact review read models", () => {
  let root: string;
  let store: ReturnType<typeof createLocalJsonStore>;

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), "skilllayer-read-models-"));
    store = createLocalJsonStore({ root });
    await resetLocalJsonStore(store);
  });

  afterEach(async () => {
    await rm(root, { recursive: true, force: true });
  });

  async function cloneSeedReview(state: Exclude<ReviewState, "updated">): Promise<void> {
    const seedReview = (await store.listReviews(devAuth.orgId))[0];
    if (seedReview === undefined) {
      throw new Error("Expected seed review.");
    }

    const seedVersion = await store.getVersion(seedReview.currentVersionId);
    if (seedVersion === undefined) {
      throw new Error("Expected seed version.");
    }

    const review = {
      ...seedReview,
      id: `review-package.${state}`,
      reviewId: `review.${state}`,
      state,
      currentVersionId: `review-version.${state}.1`,
      updatedAt: `2026-05-11T04:0${state === "dev_draft" ? "1" : state === "submitted" ? "2" : "3"}:00.000Z`
    };

    await store.insertReviewPackage(review);
    await store.insertVersion({
      ...seedVersion,
      id: review.currentVersionId,
      reviewPackageId: review.id,
      versionNumber: 1,
      createdAt: review.updatedAt
    });
  }

  it("filters review queues by role and state", async () => {
    await cloneSeedReview("dev_draft");
    await cloneSeedReview("submitted");
    await cloneSeedReview("stale_after_update");

    await expect(buildReviewQueue(store, devAuth)).resolves.toEqual(
      expect.arrayContaining([
        expect.objectContaining({ reviewId, state: "updated" }),
        expect.objectContaining({ reviewId: "review.dev_draft", state: "dev_draft" }),
        expect.objectContaining({ reviewId: "review.stale_after_update", state: "stale_after_update" })
      ])
    );
    expect((await buildReviewQueue(store, devAuth)).map((item) => item.state)).not.toContain("submitted");

    expect(await buildReviewQueue(store, managerAuth)).toEqual([
      expect.objectContaining({ reviewId: "review.submitted", state: "submitted" })
    ]);

    expect((await buildReviewQueue(store, adminAuth)).map((item) => item.state).sort()).toEqual([
      "dev_draft",
      "stale_after_update",
      "submitted",
      "updated"
    ]);
  });

  it("builds detail with server-computed actions, comments, and UI-safe downstream labels", async () => {
    const commentResult = await addArtifactComment(store, managerAuth, {
      reviewId,
      body: "Please confirm scenario coverage before customer approval."
    });
    expect(commentResult.ok).toBe(true);

    const devDetail = await buildReviewDetail(store, devAuth, reviewId);
    const managerDetail = await buildReviewDetail(store, managerAuth, reviewId);
    if (devDetail === undefined) {
      throw new Error("Expected developer detail.");
    }

    expect(devDetail).toMatchObject({
      reviewId,
      folderLabel: "Lead_Qualification_Skill",
      state: "updated",
      selectedFile: "skill_contract.json",
      editableFiles: ["README.md", "current_flow_audit.md", "skill_contract.json", "scenarios.json"],
      readOnlyFiles: [
        {
          file: "approval.md",
          reason: "Approval file is generated from validated review state."
        }
      ],
      comments: [
        {
          authorName: "Manager Reviewer",
          body: "Please confirm scenario coverage before customer approval."
        }
      ],
      allowedActions: ["save_draft", "comment"]
    });
    expect(devDetail.files["approval.md"]).toContain("Approval state: draft");
    expect(devDetail.submitReadiness.ready).toBe(false);
    expect(devDetail.submitReadiness.blockers.map((blocker) => blocker.code)).toEqual(
      expect.arrayContaining(["MissingSavedDraft", "MissingScenarioCoverage", "WrongState"])
    );
    expect(managerDetail?.allowedActions).toEqual([]);

    const serialized = JSON.stringify(devDetail).toLowerCase();
    expect(serialized).not.toContain("n8n");
    expect(serialized).not.toContain("elevenlabs");
    expect(serialized).not.toContain("raw payload");
  });
});
