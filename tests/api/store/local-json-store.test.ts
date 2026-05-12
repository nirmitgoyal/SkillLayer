import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { createLocalJsonStore, resetLocalJsonStore } from "../../../apps/api/src/store/local-json-store.js";
import type { ApprovalArtifactRecord } from "../../../apps/api/src/store/types.js";
import { downstreamSurfaceLabels, requiredFolderFiles } from "../../../packages/contracts/src/index.js";

describe("local JSON review store", () => {
  let root: string;

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), "skilllayer-store-"));
  });

  afterEach(async () => {
    await rm(root, { recursive: true, force: true });
  });

  it("reset seeds deterministic synthetic users, roles, package, and initial version", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);

    expect((await store.listUsers()).map((user) => user.email).sort()).toEqual([
      "admin@skilllayer.local",
      "dev@skilllayer.local",
      "manager@skilllayer.local"
    ]);

    const reviews = await store.listReviews("org.synthetic");
    expect(reviews).toHaveLength(1);
    expect(reviews[0]?.state).toBe("updated");
    expect(reviews[0]?.currentVersionId).toBeTruthy();
  });

  it("reset seeds deterministic PR-backed skill update store records", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);

    expect(await store.getCompanyRepoConfig("org.synthetic")).toEqual({
      companyId: "org.synthetic",
      repoProvider: "github",
      repoFullName: "skilllayer-synthetic/private-skills",
      defaultBranch: "main",
      skillsRoot: "skills",
      installationId: "installation.synthetic.skilllayer",
      active: true
    });

    expect(await store.getSkillUpdateRecord("org.synthetic", "update.budget.2026-05-11")).toEqual({
      updateId: "update.budget.2026-05-11",
      companyId: "org.synthetic",
      status: "pr_created",
      changedSkills: [
        {
          displayName: "Lead_Qualification_Skill",
          agentSkillName: "lead-qualification-skill",
          relativePath: "skills/lead-qualification-skill"
        }
      ],
      validationSummaryHash: "sha256:33b18e1b80043d69ff8f916c84c97a27b81a1733d3627fabd7dcac5d1a6e7070",
      repoFullName: "skilllayer-synthetic/private-skills",
      prNumber: 42,
      prUrl: "https://github.com/skilllayer-synthetic/private-skills/pull/42",
      branchName: "skilllayer/update-budget-2026-05-11",
      headSha: "1111111111111111111111111111111111111111",
      latestObservedPrHeadSha: "2222222222222222222222222222222222222222",
      createdAt: "2026-05-11T04:00:00.000Z",
      updatedAt: "2026-05-11T04:01:00.000Z",
      lastSyncedAt: "2026-05-11T04:01:00.000Z"
    });

    expect(await store.getGithubWebhookDelivery("delivery.synthetic.pr.42.opened")).toEqual({
      deliveryId: "delivery.synthetic.pr.42.opened",
      event: "pull_request",
      repoFullName: "skilllayer-synthetic/private-skills",
      prNumber: 42,
      action: "opened",
      headSha: "2222222222222222222222222222222222222222",
      prState: "open" as const,
      receivedAt: "2026-05-11T04:01:00.000Z"
    });
  });

  it("upserts company repo configs by company ID", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);

    const updated = await store.upsertCompanyRepoConfig({
      companyId: "org.synthetic",
      repoProvider: "github",
      repoFullName: "skilllayer-synthetic/private-skills-v2",
      defaultBranch: "trunk",
      skillsRoot: "skills",
      active: false
    });

    expect(updated.repoFullName).toBe("skilllayer-synthetic/private-skills-v2");
    expect(updated.defaultBranch).toBe("trunk");
    expect(await store.listCompanyRepoConfigs("org.synthetic")).toHaveLength(1);
    expect(await store.getCompanyRepoConfig("org.synthetic")).toEqual(updated);
  });

  it("upserts one skill update record per company and update ID", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);

    const first = (await store.getSkillUpdateRecord("org.synthetic", "update.budget.2026-05-11"))!;
    const updated = await store.upsertSkillUpdateRecord({
      ...first,
      status: "pr_updated",
      latestObservedPrHeadSha: "3333333333333333333333333333333333333333",
      updatedAt: "2026-05-11T04:02:00.000Z",
      lastSyncedAt: "2026-05-11T04:02:00.000Z"
    });

    expect(updated.status).toBe("pr_updated");
    expect(await store.listSkillUpdateRecords("org.synthetic")).toHaveLength(1);
    expect((await store.getSkillUpdateRecord("org.synthetic", "update.budget.2026-05-11"))?.latestObservedPrHeadSha).toBe(
      "3333333333333333333333333333333333333333"
    );

    expect(await store.getSkillUpdateRecord("org.other", "update.budget.2026-05-11")).toBeUndefined();
  });

  it("scopes skill update records by company ID and update ID", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);
    const first = (await store.getSkillUpdateRecord("org.synthetic", "update.budget.2026-05-11"))!;
    const other = await store.upsertSkillUpdateRecord({
      ...first,
      companyId: "org.other",
      status: "validation_failed",
      updatedAt: "2026-05-11T04:05:00.000Z"
    });

    expect(other.companyId).toBe("org.other");
    expect(await store.listSkillUpdateRecords("org.synthetic")).toHaveLength(1);
    expect(await store.listSkillUpdateRecords("org.other")).toHaveLength(1);
    expect((await store.getSkillUpdateRecord("org.synthetic", first.updateId))?.status).toBe("pr_created");
    expect((await store.getSkillUpdateRecord("org.other", first.updateId))?.status).toBe("validation_failed");
  });

  it("returns defensive copies from skill update store getters", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);

    const config = (await store.getCompanyRepoConfig("org.synthetic"))!;
    config.repoFullName = "mutated/private-skills";
    expect((await store.getCompanyRepoConfig("org.synthetic"))?.repoFullName).toBe(
      "skilllayer-synthetic/private-skills"
    );

    const update = (await store.getSkillUpdateRecord("org.synthetic", "update.budget.2026-05-11"))!;
    update.changedSkills[0]!.relativePath = "skills/mutated";
    expect((await store.getSkillUpdateRecord("org.synthetic", "update.budget.2026-05-11"))?.changedSkills[0]?.relativePath).toBe(
      "skills/lead-qualification-skill"
    );
  });

  it("records GitHub webhook deliveries idempotently for replay protection", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);

    const replay = await store.recordGithubWebhookDelivery({
      deliveryId: "delivery.synthetic.pr.42.opened",
      event: "pull_request",
      repoFullName: "skilllayer-synthetic/private-skills",
      prNumber: 42,
      action: "synchronize",
      headSha: "3333333333333333333333333333333333333333",
      prState: "open" as const,
      receivedAt: "2026-05-11T04:02:00.000Z"
    });

    expect(replay).toMatchObject({ created: false });
    expect(replay.delivery.action).toBe("opened");

    const created = await store.recordGithubWebhookDelivery({
      deliveryId: "delivery.synthetic.pr.42.synchronize",
      event: "pull_request",
      repoFullName: "skilllayer-synthetic/private-skills",
      prNumber: 42,
      action: "synchronize",
      headSha: "3333333333333333333333333333333333333333",
      prState: "open",
      receivedAt: "2026-05-11T04:02:00.000Z"
    });

    expect(created).toMatchObject({ created: true });
    expect((await store.getGithubWebhookDelivery("delivery.synthetic.pr.42.synchronize"))?.action).toBe(
      "synchronize"
    );
  });

  it("serializes concurrent duplicate GitHub webhook deliveries without appending twice", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);

    const delivery = {
      deliveryId: "delivery.synthetic.pr.42.concurrent",
      event: "pull_request" as const,
      repoFullName: "skilllayer-synthetic/private-skills",
      prNumber: 42,
      action: "synchronize",
      headSha: "4444444444444444444444444444444444444444",
      prState: "open" as const,
      receivedAt: "2026-05-11T04:03:00.000Z"
    };

    const results = await Promise.all([
      store.recordGithubWebhookDelivery(delivery),
      store.recordGithubWebhookDelivery(delivery)
    ]);

    expect(results.map((result) => result.created).sort()).toEqual([false, true]);

    const persisted = JSON.parse(await readFile(join(root, "store.json"), "utf8")) as {
      githubWebhookDeliveries: Array<{ deliveryId: string }>;
    };
    expect(
      persisted.githubWebhookDeliveries.filter((candidate) => candidate.deliveryId === delivery.deliveryId)
    ).toHaveLength(1);
  });

  it("rejects duplicate review IDs inside one org", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);
    const review = (await store.listReviews("org.synthetic"))[0];

    expect(review).toBeDefined();
    await expect(store.insertReviewPackage(review!)).rejects.toThrow("Duplicate review_id");
  });

  it("keeps draft versions immutable after insertion", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);
    const review = (await store.listReviews("org.synthetic"))[0];
    expect(review?.currentVersionId).toBeTruthy();

    const version = await store.getVersion(review!.currentVersionId);
    expect(version).toBeDefined();

    await expect(store.updateVersion(version!.id, { ...version!, versionNumber: 99 })).rejects.toThrow(
      "Review versions are immutable"
    );
  });

  it("returns defensive copies from nested getters", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);

    const users = await store.listUsers();
    users[0]!.email = "mutated@skilllayer.local";
    expect((await store.listUsers()).map((user) => user.email).sort()).toEqual([
      "admin@skilllayer.local",
      "dev@skilllayer.local",
      "manager@skilllayer.local"
    ]);

    const review = (await store.listReviews("org.synthetic"))[0]!;
    review.state = "submitted";
    review.packageSnapshot.source_summary.sanitized_reason = "Mutated outside the store";

    const rereadReview = (await store.listReviews("org.synthetic"))[0]!;
    expect(rereadReview.state).toBe("updated");
    expect(rereadReview.packageSnapshot.source_summary.sanitized_reason).toBe(
      "Accommodation budget rule changed upstream"
    );

    const version = (await store.getVersion(rereadReview.currentVersionId))!;
    version.folderSnapshot["README.md"] = "mutated outside the store";
    expect((await store.getVersion(rereadReview.currentVersionId))?.folderSnapshot["README.md"]).toContain(
      "# Lead Qualification Skill v0.1"
    );
  });

  it("serializes concurrent audit and comment writes without losing updates", async () => {
    const store = createLocalJsonStore({ root });
    const siblingStore = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);
    const review = (await store.listReviews("org.synthetic"))[0]!;
    const events = Array.from({ length: 20 }, (_, index) => ({
      id: `audit.concurrent.${index}`,
      reviewId: review.reviewId,
      actorUserId: "user.dev",
      action: "comment" as const,
      createdAt: `2026-05-11T04:00:${String(index).padStart(2, "0")}.000Z`,
      summary: `Concurrent audit ${index}`
    }));
    const comments = Array.from({ length: 20 }, (_, index) => ({
      id: `comment.concurrent.${index}`,
      reviewPackageId: review.id,
      authorUserId: "user.dev",
      body: `Concurrent comment ${index}`,
      createdAt: `2026-05-11T04:01:${String(index).padStart(2, "0")}.000Z`
    }));

    await Promise.all([
      ...events.map((event, index) => (index % 2 === 0 ? store : siblingStore).insertAuditEvent(event)),
      ...comments.map((comment, index) => (index % 2 === 0 ? siblingStore : store).insertComment(comment))
    ]);

    expect((await store.listAuditEvents(review.reviewId)).map((event) => event.id)).toEqual(
      expect.arrayContaining(events.map((event) => event.id))
    );
    expect((await store.listComments(review.id)).map((comment) => comment.id).sort()).toEqual(
      comments.map((comment) => comment.id).sort()
    );
  });

  it("keeps audit events scoped when two orgs use the same review ID", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);
    const review = (await store.listReviews("org.synthetic"))[0]!;
    const otherReview = {
      ...review,
      id: "review-package.other.same-review-id",
      orgId: "org.other",
      packageSnapshot: {
        ...review.packageSnapshot,
        org_id: "org.other"
      },
      updatedAt: "2026-05-11T04:03:00.000Z"
    };

    await store.insertReviewPackage(otherReview);
    await store.insertAuditEvent({
      id: "audit.synthetic.same-review-id",
      orgId: review.orgId,
      reviewId: review.reviewId,
      actorUserId: "user.dev",
      action: "comment",
      createdAt: "2026-05-11T04:03:00.000Z",
      summary: "Synthetic org audit event"
    });
    await store.insertAuditEvent({
      id: "audit.other.same-review-id",
      orgId: otherReview.orgId,
      reviewId: otherReview.reviewId,
      actorUserId: "user.dev",
      action: "comment",
      createdAt: "2026-05-11T04:04:00.000Z",
      summary: "Other org audit event"
    });

    expect(
      (await store.listAuditEvents({ orgId: review.orgId, reviewId: review.reviewId }))
        .map((event) => event.id)
        .sort()
    ).toEqual(["audit.import.budget.2026-05-11", "audit.synthetic.same-review-id"]);
    expect((await store.listAuditEvents({ reviewPackageId: otherReview.id })).map((event) => event.id)).toEqual([
      "audit.other.same-review-id"
    ]);
    await expect(store.listAuditEvents(review.reviewId)).rejects.toThrow("Ambiguous review_id");
  });

  it("rejects duplicate version IDs and duplicate version numbers in one review package", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);
    const review = (await store.listReviews("org.synthetic"))[0]!;
    const version = (await store.getVersion(review.currentVersionId))!;

    await expect(store.insertVersion({ ...version })).rejects.toThrow("Duplicate version_id");
    await expect(store.insertVersion({ ...version, id: "review-version.budget.2026-05-11.duplicate" })).rejects.toThrow(
      "Duplicate version_number"
    );
  });

  it("lists roles scoped by org and user", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);

    expect(await store.listRolesForUser("org.synthetic", "user.dev")).toEqual([
      { userId: "user.dev", orgId: "org.synthetic", role: "dev" }
    ]);
    expect(await store.listRolesForUser("org.synthetic", "user.manager")).toEqual([
      { userId: "user.manager", orgId: "org.synthetic", role: "manager" }
    ]);
    expect(await store.listRolesForUser("org.other", "user.dev")).toEqual([]);
  });

  it("appends a version and updates the current review atomically for the workflow", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);
    const detail = await store.getReviewWithCurrentVersion("org.synthetic", "review.budget.2026-05-11");
    expect(detail?.version?.versionNumber).toBe(1);

    const nextVersion = {
      ...detail!.version!,
      id: "review-version.budget.2026-05-11.2",
      versionNumber: 2,
      contentHash: "sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
      createdAt: "2026-05-11T04:02:00.000Z"
    };

    await expect(
      store.appendVersionAndUpdateReview(nextVersion, {
        state: "dev_draft",
        updatedAt: "2026-05-11T04:02:00.000Z"
      })
    ).rejects.toThrow("Appended version must become current review version");

    const updatedReview = await store.appendVersionAndUpdateReview(nextVersion, (review) => ({
      ...review,
      state: "dev_draft",
      currentVersionId: nextVersion.id,
      updatedAt: "2026-05-11T04:02:00.000Z"
    }));

    expect(updatedReview.currentVersionId).toBe(nextVersion.id);
    expect(updatedReview.state).toBe("dev_draft");

    const versions = await store.listVersions(updatedReview.id);
    expect(versions.map((version) => version.versionNumber)).toEqual([1, 2]);

    const current = await store.getReviewWithCurrentVersion("org.synthetic", "review.budget.2026-05-11");
    expect(current?.review.currentVersionId).toBe(nextVersion.id);
    expect(current?.version?.id).toBe(nextVersion.id);
  });

  it("approves a submitted current version atomically", async () => {
    const store = createLocalJsonStore({ root });
    await resetLocalJsonStore(store);
    const current = await store.getReviewWithCurrentVersion("org.synthetic", "review.budget.2026-05-11");
    const version = {
      ...current!.version!,
      id: "review-version.ready.2",
      versionNumber: 2,
      validationSnapshot: { status: "passed" as const, generatedAt: "2026-05-11T05:00:00.000Z", blockerCodes: [] },
      contentHash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      createdAt: "2026-05-11T05:00:00.000Z"
    };
    const review = await store.appendVersionAndUpdateReview(version, (record) => ({
      ...record,
      state: "submitted",
      currentVersionId: version.id,
      submittedVersionId: version.id,
      submittedBy: "user.dev",
      submittedAt: "2026-05-11T05:01:00.000Z",
      updatedAt: "2026-05-11T05:01:00.000Z"
    }));

    const approved = await store.approveReviewIfCurrent({
      orgId: "org.synthetic",
      reviewId: review.reviewId,
      expectedSubmittedVersionId: version.id,
      expectedContentHash: version.contentHash,
      approvedBy: "user.manager",
      approvedAt: "2026-05-11T05:02:00.000Z",
      approvalAuditEventId: "audit.approve.review.budget.2026-05-11.2"
    });

    expect(approved).toMatchObject({ ok: true });
    const after = await store.getReviewWithCurrentVersion("org.synthetic", review.reviewId);
    expect(after?.review).toMatchObject({
      state: "approved",
      approvedVersionId: version.id,
      approvedBy: "user.manager",
      approvedAt: "2026-05-11T05:02:00.000Z",
      approvalAuditEventId: "audit.approve.review.budget.2026-05-11.2"
    });
  });

  it("requests changes while preserving the submitted version for audit", async () => {
    const store = createLocalJsonStore({ root });
    await resetLocalJsonStore(store);
    const current = await store.getReviewWithCurrentVersion("org.synthetic", "review.budget.2026-05-11");
    const version = {
      ...current!.version!,
      id: "review-version.ready.2",
      versionNumber: 2,
      validationSnapshot: { status: "passed" as const, generatedAt: "2026-05-11T05:00:00.000Z", blockerCodes: [] },
      createdAt: "2026-05-11T05:00:00.000Z"
    };
    const review = await store.appendVersionAndUpdateReview(version, (record) => ({
      ...record,
      state: "submitted",
      currentVersionId: version.id,
      submittedVersionId: version.id,
      submittedBy: "user.dev",
      submittedAt: "2026-05-11T05:01:00.000Z",
      updatedAt: "2026-05-11T05:01:00.000Z"
    }));

    const requested = await store.requestChangesIfCurrent({
      orgId: "org.synthetic",
      reviewId: review.reviewId,
      expectedSubmittedVersionId: version.id,
      requestedBy: "user.manager",
      requestedAt: "2026-05-11T05:02:00.000Z",
      requestChangesAuditEventId: "audit.request_changes.review.budget.2026-05-11.2",
      note: "Please add the missing counterexample before approval."
    });

    expect(requested).toMatchObject({ ok: true });
    const after = await store.getReviewWithCurrentVersion("org.synthetic", review.reviewId);
    expect(after?.review).toMatchObject({
      state: "changes_requested",
      currentVersionId: version.id,
      submittedVersionId: version.id,
      changesRequestedBy: "user.manager",
      changesRequestedAt: "2026-05-11T05:02:00.000Z",
      changesRequestedNote: "Please add the missing counterexample before approval."
    });
  });

  it("upserts approval artifacts idempotently by artifact id", async () => {
    const store = createLocalJsonStore({ root });
    await resetLocalJsonStore(store);
    const review = (await store.listReviews("org.synthetic"))[0]!;
    const artifact = {
      id: "skill_approval_artifact.review.budget.2026-05-11.review-version.ready.2",
      orgId: review.orgId,
      reviewPackageId: review.id,
      reviewId: review.reviewId,
      approvedVersionId: "review-version.ready.2",
      artifactHash: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      payload: {
        schema_version: "skill_approval_artifact.v0",
        artifact_id: "skill_approval_artifact.review.budget.2026-05-11.review-version.ready.2",
        artifact_hash: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        artifact_scope: {
          environment: "local_demo",
          production_approval: false,
          retention: "resettable_local_store"
        },
        review_id: review.reviewId,
        folder_label: "Lead_Qualification_Skill",
        submitted_version_id: "review-version.ready.2",
        submitted_version_number: 2,
        content_hash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        evidence: {
          source_update_hash: "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
          affected_rule_ids: ["budget.monthly_gbp"],
          affected_scenario_ids: ["scenario.invalid_budget.chat", "scenario.invalid_budget.voice"],
          validation_snapshot_hash: "sha256:eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
          mapping_state: "mapped",
          coverage_state: "complete",
          approval_rationale: "Submitted folder passed validation with mapped impact and complete scenario coverage."
        },
        approved_by: { user_id: "user.manager", role: "manager" },
        approved_at: "2026-05-11T05:02:00.000Z",
        approval_audit_event_id: "audit.approve.review.budget.2026-05-11.2",
        export_audit_event_id: "audit.export_approval_artifact.review.budget.2026-05-11.review-version.ready.2",
        locked_files: requiredFolderFiles.map((file) => ({
          file,
          content_hash: "sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"
        })),
        downstream_surfaces: [
          { id: "chat_surface", label: downstreamSurfaceLabels.chat_surface },
          { id: "voice_surface", label: downstreamSurfaceLabels.voice_surface }
        ]
      },
      exportedAt: "2026-05-11T05:03:00.000Z"
    } satisfies ApprovalArtifactRecord;
    await store.updateReviewPackage({
      ...review,
      state: "approved",
      approvedVersionId: artifact.approvedVersionId,
      approvedBy: "user.manager",
      approvedAt: "2026-05-11T05:02:00.000Z",
      approvalAuditEventId: artifact.payload.approval_audit_event_id,
      updatedAt: "2026-05-11T05:02:00.000Z"
    });

    const first = await store.upsertApprovalArtifact(artifact);
    const second = await store.upsertApprovalArtifact(artifact);

    expect(first.id).toBe(artifact.id);
    expect(second).toEqual(first);
    expect(await store.listApprovalArtifacts({ reviewPackageId: review.id })).toHaveLength(1);
  });
});
