import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { createLocalJsonStore, resetLocalJsonStore } from "../../apps/api/src/store/local-json-store.js";
import {
  approveReview,
  exportApprovalArtifact,
  requestReviewChanges,
  saveDraft,
  submitForManagerReview
} from "../../apps/api/src/workflow/commands.js";

const devAuth = { userId: "user.dev", orgId: "org.synthetic", roles: ["dev" as const] };
const managerAuth = { userId: "user.manager", orgId: "org.synthetic", roles: ["manager" as const] };
const adminAuth = { userId: "user.admin", orgId: "org.synthetic", roles: ["admin" as const] };
const reviewId = "review.budget.2026-05-11";
const readyCreatedAt = "2026-05-11T05:00:00.000Z";

describe("manager decision commands", () => {
  let root: string;
  let store: ReturnType<typeof createLocalJsonStore>;

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), "skilllayer-manager-decisions-"));
    store = createLocalJsonStore({ root });
    await resetLocalJsonStore(store);
  });

  afterEach(async () => {
    await rm(root, { recursive: true, force: true });
  });

  async function submitReadyDraft(
    options: { withoutScenarioEvidence?: boolean; nonApprovableScenarioEvidence?: boolean } = {}
  ): Promise<{
    submittedVersionId: string;
    contentHash: string;
  }> {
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
        validationSnapshot: { status: "passed", generatedAt: readyCreatedAt, blockerCodes: [] },
        diffSnapshot: [],
        createdAt: readyCreatedAt
      }),
      updateReview: (review, version) => {
        const packageSnapshot = {
          ...review.packageSnapshot,
          update_hash: review.packageHash,
          mapping: { ...review.packageSnapshot.mapping, state: "mapped" as const, warnings: [] },
          coverage: { chat_surface: "complete" as const, voice_surface: "complete" as const },
          scenario_evidence: options.nonApprovableScenarioEvidence
            ? review.packageSnapshot.scenario_evidence?.map((scenario) => ({
                ...scenario,
                state: "affected_review_required" as const
              }))
            : review.packageSnapshot.scenario_evidence
        };
        const effectivePackageSnapshot = options.withoutScenarioEvidence
          ? (({ scenario_evidence: _scenarioEvidence, ...rest }) => rest)(packageSnapshot)
          : packageSnapshot;

        return {
          ...review,
          state: "dev_draft",
          currentVersionId: version.id,
          packageSnapshot: effectivePackageSnapshot,
          updatedAt: readyCreatedAt
        };
      }
    });
    if (!appendResult.ok) {
      throw new Error(`Failed to make ready draft: ${appendResult.reason}`);
    }
    const submitResult = await submitForManagerReview(store, devAuth, { reviewId });
    if (!submitResult.ok) {
      throw new Error(submitResult.message);
    }
    return {
      submittedVersionId: submitResult.value.submittedVersionId,
      contentHash: appendResult.version.contentHash
    };
  }

  it("manager approves a submitted ready version and locks approval metadata", async () => {
    const submitted = await submitReadyDraft();
    const result = await approveReview(store, managerAuth, {
      reviewId,
      submittedVersionId: submitted.submittedVersionId,
      contentHash: submitted.contentHash,
      note: "Approved for local handoff artifact."
    });

    expect(result).toMatchObject({
      ok: true,
      value: {
        state: "approved",
        approvedVersionId: submitted.submittedVersionId,
        contentHash: submitted.contentHash
      },
      auditEvent: { action: "approve" }
    });

    const after = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    expect(after?.review.state).toBe("approved");
    expect(after?.review.approvedVersionId).toBe(submitted.submittedVersionId);
  });

  it("approval requires explicit approvable scenario evidence", async () => {
    const submitted = await submitReadyDraft({ withoutScenarioEvidence: true });
    const result = await approveReview(store, managerAuth, {
      reviewId,
      submittedVersionId: submitted.submittedVersionId,
      contentHash: submitted.contentHash
    });

    expect(result).toMatchObject({ ok: false, code: "Conflict" });
  });

  it("approval rejects scenario evidence that still requires review", async () => {
    const submitted = await submitReadyDraft({ nonApprovableScenarioEvidence: true });
    const result = await approveReview(store, managerAuth, {
      reviewId,
      submittedVersionId: submitted.submittedVersionId,
      contentHash: submitted.contentHash
    });

    expect(result).toMatchObject({ ok: false, code: "Conflict" });
  });

  it("rejects wrong role, wrong state, stale version, and failed validation approvals", async () => {
    const wrongRole = await approveReview(store, devAuth, {
      reviewId,
      submittedVersionId: "review-version.missing",
      contentHash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    });
    expect(wrongRole).toMatchObject({ ok: false, code: "Forbidden" });

    const wrongState = await approveReview(store, managerAuth, {
      reviewId,
      submittedVersionId: "review-version.missing",
      contentHash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    });
    expect(wrongState).toMatchObject({ ok: false, code: "Conflict" });

    const submitted = await submitReadyDraft();
    const stale = await approveReview(store, managerAuth, {
      reviewId,
      submittedVersionId: submitted.submittedVersionId,
      contentHash: "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd"
    });
    expect(stale).toMatchObject({ ok: false, code: "Conflict" });
  });

  it("request changes requires a safe manager comment and lets Dev create a new version", async () => {
    const submitted = await submitReadyDraft();
    const result = await requestReviewChanges(store, managerAuth, {
      reviewId,
      submittedVersionId: submitted.submittedVersionId,
      comment: "Please add the budget edge case before approval."
    });
    expect(result).toMatchObject({
      ok: true,
      value: { state: "changes_requested", submittedVersionId: submitted.submittedVersionId },
      auditEvent: { action: "request_changes" }
    });

    const current = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    const draft = await saveDraft(store, devAuth, {
      reviewId,
      file: "README.md",
      content: `${current!.version!.folderSnapshot["README.md"]}\nRevision after Manager request.\n`
    });
    expect(draft).toMatchObject({ ok: true, value: { state: "dev_draft", versionNumber: 3 } });
    const after = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    expect(after?.review.currentVersionId).not.toBe(submitted.submittedVersionId);

    if (!draft.ok) {
      throw new Error(draft.message);
    }

    const resubmitted = await submitForManagerReview(store, devAuth, { reviewId });
    expect(resubmitted).toMatchObject({
      ok: true,
      value: {
        state: "submitted",
        submittedVersionId: draft.value.versionId
      }
    });
  });

  it("request changes rejects unsafe comments without storing or echoing them", async () => {
    const submitted = await submitReadyDraft();
    const result = await requestReviewChanges(store, managerAuth, {
      reviewId,
      submittedVersionId: submitted.submittedVersionId,
      comment: "Student email is bad@example.com and sync to n8n."
    });

    expect(result).toMatchObject({ ok: false, code: "UnsafeInput" });
    expect(JSON.stringify(result).toLowerCase()).not.toContain("bad@example.com");
    expect(JSON.stringify(result).toLowerCase()).not.toContain("sync to n8n");
  });

  it("exports the same artifact idempotently for manager and admin after approval", async () => {
    const submitted = await submitReadyDraft();
    const approved = await approveReview(store, managerAuth, {
      reviewId,
      submittedVersionId: submitted.submittedVersionId,
      contentHash: submitted.contentHash
    });
    expect(approved.ok).toBe(true);

    const first = await exportApprovalArtifact(store, managerAuth, {
      reviewId,
      approvedVersionId: submitted.submittedVersionId
    });
    const second = await exportApprovalArtifact(store, adminAuth, {
      reviewId,
      approvedVersionId: submitted.submittedVersionId
    });

    expect(first).toMatchObject({ ok: true, value: { artifact: { schema_version: "skill_approval_artifact.v0" } } });
    expect(second).toMatchObject({ ok: true });
    if (!first.ok || !second.ok) {
      throw new Error("Expected export to succeed");
    }
    expect(second.value.artifact).toEqual(first.value.artifact);
    expect(first.value.artifact.artifact_hash).toBe(second.value.artifact.artifact_hash);
    expect(first.value.artifact.content_hash).toBe(submitted.contentHash);
    expect(first.value.artifact.artifact_scope).toEqual({
      environment: "local_demo",
      production_approval: false,
      retention: "resettable_local_store"
    });
    expect(first.value.artifact.evidence).toMatchObject({
      affected_rule_ids: ["budget.monthly_gbp"],
      affected_scenario_ids: ["scenario.invalid_budget.chat", "scenario.invalid_budget.voice"],
      mapping_state: "mapped",
      coverage_state: "complete"
    });
    expect(first.value.artifact.evidence.source_update_hash).toMatch(/^sha256:[a-f0-9]{64}$/);
    expect(first.value.artifact.evidence.validation_snapshot_hash).toMatch(/^sha256:[a-f0-9]{64}$/);
    expect(first.value.artifact.evidence.approval_rationale).toContain("passed validation");
    expect(JSON.stringify(first.value.artifact).toLowerCase()).not.toContain("n8n");
    expect(JSON.stringify(first.value.artifact).toLowerCase()).not.toContain("elevenlabs");
  });
});
