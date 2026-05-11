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

  async function makeSubmittedReadyReview(): Promise<{ versionId: string; contentHash: string }> {
    const appendResult = await store.appendCurrentReviewVersion({
      orgId: devAuth.orgId,
      reviewId,
      allowedStates: ["updated", "dev_draft", "changes_requested", "stale_after_update"],
      buildVersion: ({ review, currentVersion, nextVersionNumber }) => ({
        ...currentVersion,
        id: `review-version.ready.${nextVersionNumber}`,
        reviewPackageId: review.id,
        versionNumber: nextVersionNumber,
        createdBy: devAuth.userId,
        validationSnapshot: {
          status: "passed",
          generatedAt: "2026-05-11T05:00:00.000Z",
          blockerCodes: []
        },
        diffSnapshot: [],
        createdAt: "2026-05-11T05:00:00.000Z"
      }),
      updateReview: (review, version) => ({
        ...review,
        state: "dev_draft",
        currentVersionId: version.id,
        packageSnapshot: {
          ...review.packageSnapshot,
          update_hash: review.packageHash,
          mapping: {
            ...review.packageSnapshot.mapping,
            state: "mapped",
            warnings: []
          },
          coverage: {
            chat_surface: "complete",
            voice_surface: "complete"
          }
        },
        updatedAt: "2026-05-11T05:00:00.000Z"
      })
    });

    if (!appendResult.ok) {
      throw new Error(`Failed to create ready draft: ${appendResult.reason}`);
    }

    const submitResult = await store.submitReviewIfCurrent({
      orgId: devAuth.orgId,
      reviewId,
      expectedState: "dev_draft",
      expectedCurrentVersionId: appendResult.version.id,
      submittedBy: devAuth.userId,
      submittedAt: "2026-05-11T05:01:00.000Z"
    });

    if (!submitResult.ok) {
      throw new Error(`Failed to submit ready draft: ${submitResult.reason}`);
    }

    return { versionId: appendResult.version.id, contentHash: appendResult.version.contentHash };
  }

  it("filters review queues by role and state", async () => {
    await cloneSeedReview("dev_draft");
    await cloneSeedReview("submitted");
    await cloneSeedReview("stale_after_update");

    await expect(buildReviewQueue(store, devAuth)).resolves.toEqual(
      expect.arrayContaining([
        expect.objectContaining({ reviewId, state: "updated" }),
        expect.objectContaining({ reviewId: "review.dev_draft", state: "dev_draft" }),
        expect.objectContaining({ reviewId: "review.submitted", state: "submitted" }),
        expect.objectContaining({ reviewId: "review.stale_after_update", state: "stale_after_update" })
      ])
    );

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
    const commentResult = await addArtifactComment(store, devAuth, {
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
          authorName: "Dev Reviewer",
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

  it("manager submitted detail exposes approve and request-changes actions with version hash", async () => {
    const { versionId, contentHash } = await makeSubmittedReadyReview();
    const detail = await buildReviewDetail(store, managerAuth, reviewId);
    const devDetail = await buildReviewDetail(store, devAuth, reviewId);

    expect(detail).toMatchObject({
      state: "submitted",
      submittedVersionId: versionId,
      contentHash,
      approvalDecision: { state: "none" },
      approvalArtifact: { available: false }
    });
    expect(detail?.allowedActions).toEqual(["comment", "approve", "request_changes"]);
    expect(devDetail).toMatchObject({
      state: "submitted",
      submittedVersionId: versionId,
      contentHash
    });
    expect(devDetail?.allowedActions).toEqual([]);
  });

  it("approved detail is read-only and exposes export availability", async () => {
    const { versionId, contentHash } = await makeSubmittedReadyReview();
    const approved = await store.approveReviewIfCurrent({
      orgId: managerAuth.orgId,
      reviewId,
      expectedSubmittedVersionId: versionId,
      expectedContentHash: contentHash,
      approvedBy: managerAuth.userId,
      approvedAt: "2026-05-11T05:02:00.000Z",
      approvalAuditEventId: "audit.approve.review.budget.2026-05-11.2"
    });
    expect(approved.ok).toBe(true);

    const detail = await buildReviewDetail(store, managerAuth, reviewId);
    expect(detail).toMatchObject({
      state: "approved",
      approvalDecision: {
        state: "approved",
        decidedBy: "Manager Reviewer",
        decidedAt: "2026-05-11T05:02:00.000Z",
        submittedVersionId: versionId,
        contentHash
      },
      approvalArtifact: { available: true }
    });
    expect(detail?.allowedActions).toEqual(["comment", "export_approval_artifact"]);
  });

  it("changes-requested detail is visible to Dev and editable", async () => {
    const { versionId } = await makeSubmittedReadyReview();
    const requested = await store.requestChangesIfCurrent({
      orgId: managerAuth.orgId,
      reviewId,
      expectedSubmittedVersionId: versionId,
      requestedBy: managerAuth.userId,
      requestedAt: "2026-05-11T05:02:00.000Z",
      requestChangesAuditEventId: "audit.request_changes.review.budget.2026-05-11.2",
      note: "Please add the budget edge case before approval."
    });
    expect(requested.ok).toBe(true);

    const detail = await buildReviewDetail(store, devAuth, reviewId);
    expect(detail).toMatchObject({
      state: "changes_requested",
      approvalDecision: {
        state: "changes_requested",
        decidedBy: "Manager Reviewer",
        submittedVersionId: versionId,
        note: "Please add the budget edge case before approval."
      }
    });
    expect(detail?.allowedActions).toContain("save_draft");
  });
});
