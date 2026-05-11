import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { createLocalJsonStore, resetLocalJsonStore } from "../../apps/api/src/store/local-json-store.js";
import {
  addArtifactComment,
  saveDraft,
  submitForManagerReview,
  submitForManagerReviewWithOptions
} from "../../apps/api/src/workflow/commands.js";
import { sha256NormalizedText } from "../../src/lead-qualification/hash.js";

const devAuth = { userId: "user.dev", orgId: "org.synthetic", roles: ["dev" as const] };
const managerAuth = { userId: "user.manager", orgId: "org.synthetic", roles: ["manager" as const] };
const reviewId = "review.budget.2026-05-11";
const readyCreatedAt = "2026-05-11T05:00:00.000Z";

describe("workflow commands", () => {
  let root: string;
  let store: ReturnType<typeof createLocalJsonStore>;

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), "skilllayer-workflow-"));
    store = createLocalJsonStore({ root });
    await resetLocalJsonStore(store);
  });

  afterEach(async () => {
    await rm(root, { recursive: true, force: true });
  });

  async function makeReadyDraft(): Promise<{ versionId: string }> {
    const appendResult = await store.appendCurrentReviewVersion({
      orgId: devAuth.orgId,
      reviewId,
      allowedStates: ["updated", "dev_draft", "stale_after_update"],
      buildVersion: ({ review, currentVersion, nextVersionNumber }) => ({
        ...currentVersion,
        id: `review-version.ready.${nextVersionNumber}`,
        reviewPackageId: review.id,
        versionNumber: nextVersionNumber,
        createdBy: devAuth.userId,
        validationSnapshot: {
          status: "passed",
          generatedAt: readyCreatedAt,
          blockerCodes: []
        },
        diffSnapshot: [],
        createdAt: readyCreatedAt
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
        updatedAt: readyCreatedAt
      })
    });

    if (!appendResult.ok) {
      throw new Error(`Failed to create ready draft: ${appendResult.reason}`);
    }

    return { versionId: appendResult.version.id };
  }

  it("saveDraft saves an editable file as a new immutable draft version", async () => {
    const current = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    expect(current?.version?.versionNumber).toBe(1);

    const result = await saveDraft(store, devAuth, {
      reviewId,
      file: "README.md",
      content: `${current!.version!.folderSnapshot["README.md"]}\nDraft note: validate the budget rule update.\n`
    });

    expect(result).toMatchObject({
      ok: true,
      value: {
        state: "dev_draft",
        versionNumber: 2
      },
      auditEvent: {
        action: "save_draft"
      }
    });

    if (!result.ok) {
      throw new Error(result.message);
    }

    const updated = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    expect(updated?.review.state).toBe("dev_draft");
    expect(updated?.review.currentVersionId).toBe(result.value.versionId);
    expect(updated?.version?.versionNumber).toBe(2);
    expect(updated?.version?.folderSnapshot["README.md"]).toContain("Draft note");
    expect(updated?.version?.folderSnapshot["approval.md"]).not.toBe(current?.version?.folderSnapshot["approval.md"]);
    expect(updated?.version?.folderSnapshot["approval.md"]).toContain(
      `README.md | ${sha256NormalizedText(updated!.version!.folderSnapshot["README.md"])}`
    );

    await expect(store.updateVersion(result.value.versionId, { ...updated!.version!, versionNumber: 99 })).rejects.toThrow(
      "Review versions are immutable"
    );
  });

  it("saveDraft rejects edits to approval.md", async () => {
    const result = await saveDraft(store, devAuth, {
      reviewId,
      file: "approval.md",
      content: "# Manually edited approval\n"
    });

    expect(result).toMatchObject({ ok: false, code: "Forbidden" });
  });

  it("submitForManagerReview blocks while validation or coverage blockers remain", async () => {
    const draftResult = await saveDraft(store, devAuth, {
      reviewId,
      file: "README.md",
      content: "# Draft with missing approval lock update\n"
    });
    expect(draftResult.ok).toBe(true);

    const result = await submitForManagerReview(store, devAuth, { reviewId });

    expect(result).toMatchObject({ ok: false, code: "SubmitBlocked" });
  });

  it("manager submit attempts are forbidden", async () => {
    const result = await submitForManagerReview(store, managerAuth, { reviewId });

    expect(result).toMatchObject({ ok: false, code: "Forbidden" });
  });

  it("submitForManagerReview submits a ready developer draft", async () => {
    const { versionId } = await makeReadyDraft();

    const result = await submitForManagerReview(store, devAuth, { reviewId });

    expect(result).toMatchObject({
      ok: true,
      value: {
        state: "submitted",
        submittedVersionId: versionId
      },
      auditEvent: {
        action: "submit"
      }
    });

    const submitted = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    expect(submitted?.review).toMatchObject({
      state: "submitted",
      submittedVersionId: versionId,
      submittedBy: devAuth.userId
    });
  });

  it("saveDraft rejects submitted reviews without reopening or clearing submit metadata", async () => {
    const { versionId } = await makeReadyDraft();
    const submitResult = await submitForManagerReview(store, devAuth, { reviewId });
    expect(submitResult.ok).toBe(true);

    const result = await saveDraft(store, devAuth, {
      reviewId,
      file: "README.md",
      content: "# Attempt to reopen a submitted review\n"
    });

    expect(result).toMatchObject({
      ok: false,
      code: "Conflict",
      auditEvent: {
        action: "security_reject"
      }
    });

    const after = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    expect(after?.review).toMatchObject({
      state: "submitted",
      submittedVersionId: versionId,
      submittedBy: devAuth.userId
    });
    expect(after?.review.currentVersionId).toBe(versionId);
  });

  it("submitForManagerReview conflicts instead of submitting when the draft changes after readiness", async () => {
    const { versionId } = await makeReadyDraft();

    const result = await submitForManagerReviewWithOptions(
      store,
      devAuth,
      { reviewId },
      {
        beforeSubmit: async () => {
          const current = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
          const draftResult = await saveDraft(store, devAuth, {
            reviewId,
            file: "README.md",
            content: `${current!.version!.folderSnapshot["README.md"]}\nConcurrent draft edit.\n`
          });
          expect(draftResult.ok).toBe(true);
        }
      }
    );

    expect(result).toMatchObject({ ok: false, code: "Conflict" });
    const after = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    expect(after?.review.state).toBe("dev_draft");
    expect(after?.review.currentVersionId).not.toBe(versionId);
    expect(after?.review.submittedVersionId).toBeUndefined();
  });

  it("concurrent saveDraft calls allocate unique versions and preserve both edits", async () => {
    const current = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);

    const results = await Promise.all([
      saveDraft(store, devAuth, {
        reviewId,
        file: "README.md",
        content: `${current!.version!.folderSnapshot["README.md"]}\nConcurrent README edit.\n`
      }),
      saveDraft(store, devAuth, {
        reviewId,
        file: "current_flow_audit.md",
        content: `${current!.version!.folderSnapshot["current_flow_audit.md"]}\nConcurrent audit edit.\n`
      })
    ]);

    expect(results.every((result) => result.ok)).toBe(true);
    const successValues = results.map((result) => {
      if (!result.ok) {
        throw new Error(result.message);
      }
      return result.value;
    });
    expect(new Set(successValues.map((value) => value.versionId)).size).toBe(2);
    expect(successValues.map((value) => value.versionNumber).sort()).toEqual([2, 3]);

    const review = (await store.listReviews(devAuth.orgId))[0]!;
    const versions = await store.listVersions(review.id);
    expect(versions.map((version) => version.versionNumber)).toEqual([1, 2, 3]);
    const latest = versions.at(-1)!;
    expect(latest.folderSnapshot["README.md"]).toContain("Concurrent README edit.");
    expect(latest.folderSnapshot["current_flow_audit.md"]).toContain("Concurrent audit edit.");
  });

  it("addArtifactComment stores safe comments and concurrent comments get unique IDs", async () => {
    const first = await addArtifactComment(store, devAuth, {
      reviewId,
      body: "Please confirm scenario coverage before approval."
    });

    expect(first).toMatchObject({
      ok: true,
      auditEvent: {
        action: "comment"
      }
    });

    const concurrentResults = await Promise.all(
      Array.from({ length: 8 }, (_, index) =>
        addArtifactComment(store, devAuth, {
          reviewId,
          body: `Concurrent safe comment ${index}`
        })
      )
    );
    expect(concurrentResults.every((result) => result.ok)).toBe(true);

    const review = (await store.listReviews(devAuth.orgId))[0]!;
    const comments = await store.listComments(review.id);
    expect(comments).toHaveLength(9);
    expect(new Set(comments.map((comment) => comment.id)).size).toBe(comments.length);
  });

  it("addArtifactComment enforces role visibility by review state", async () => {
    const managerOnUpdated = await addArtifactComment(store, managerAuth, {
      reviewId,
      body: "Safe manager comment before submit."
    });
    expect(managerOnUpdated).toMatchObject({ ok: false, code: "Forbidden" });

    const { versionId } = await makeReadyDraft();
    const submitResult = await submitForManagerReview(store, devAuth, { reviewId });
    expect(submitResult).toMatchObject({
      ok: true,
      value: { submittedVersionId: versionId }
    });

    const devOnSubmitted = await addArtifactComment(store, devAuth, {
      reviewId,
      body: "Safe developer comment after submit."
    });
    expect(devOnSubmitted).toMatchObject({ ok: false, code: "Forbidden" });

    const review = (await store.listReviews(devAuth.orgId))[0]!;
    expect(await store.listComments(review.id)).toEqual([]);
  });

  it("rejects unsafe draft content before storage without echoing raw content", async () => {
    const rawContent = "Do not store student@example.com or sync to n8n.";
    const result = await saveDraft(store, devAuth, {
      reviewId,
      file: "README.md",
      content: rawContent
    });

    expect(result).toMatchObject({ ok: false, code: "UnsafeInput" });
    expect(JSON.stringify(result)).not.toContain("student@example.com");
    expect(JSON.stringify(result).toLowerCase()).not.toContain("sync to n8n");

    const current = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    expect(current?.version?.folderSnapshot["README.md"]).not.toContain("student@example.com");
    const auditEvents = await store.listAuditEvents({ orgId: devAuth.orgId, reviewId });
    const rejectEvents = auditEvents.filter((event) => event.action === "security_reject");
    expect(rejectEvents).toHaveLength(1);
    expect(JSON.stringify(rejectEvents)).not.toContain("student@example.com");
    expect(JSON.stringify(rejectEvents).toLowerCase()).not.toContain("sync to n8n");
  });

  it("rejects unsafe comments before storage without echoing raw content", async () => {
    const rawComment = "Call recording says assign owner by due date.";
    const result = await addArtifactComment(store, devAuth, {
      reviewId,
      body: rawComment
    });

    expect(result).toMatchObject({ ok: false, code: "UnsafeInput" });
    expect(JSON.stringify(result).toLowerCase()).not.toContain("call recording");
    expect(JSON.stringify(result).toLowerCase()).not.toContain("assign owner");

    const review = (await store.listReviews(devAuth.orgId))[0]!;
    expect(await store.listComments(review.id)).toEqual([]);
    const auditEvents = await store.listAuditEvents({ orgId: devAuth.orgId, reviewId });
    const rejectEvents = auditEvents.filter((event) => event.action === "security_reject");
    expect(rejectEvents).toHaveLength(1);
    expect(JSON.stringify(rejectEvents).toLowerCase()).not.toContain("call recording");
    expect(JSON.stringify(rejectEvents).toLowerCase()).not.toContain("assign owner");
  });
});
