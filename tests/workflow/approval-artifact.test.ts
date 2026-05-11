import { describe, expect, it } from "vitest";

import {
  buildSkillApprovalArtifact,
  hashApprovalArtifactCanonicalJson
} from "../../apps/api/src/workflow/approval-artifact.js";
import { requiredFolderFiles } from "../../packages/contracts/src/index.js";

describe("approval artifact builder", () => {
  it("builds deterministic artifact hashes from approved version content", () => {
    const validationSnapshot = { status: "passed" as const, generatedAt: "2026-05-11T05:00:00.000Z", blockerCodes: [] };
    const validationSnapshotHash = hashApprovalArtifactCanonicalJson(validationSnapshot);
    const base = buildSkillApprovalArtifact({
      reviewId: "review.budget.2026-05-11",
      submittedVersionId: "review-version.ready.2",
      submittedVersionNumber: 2,
      contentHash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      sourceUpdateHash: "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
      affectedRuleIds: ["budget.monthly_gbp"],
      affectedScenarioIds: ["scenario.invalid_budget.chat", "scenario.invalid_budget.voice"],
      validationSnapshotHash,
      approvalRationale: "Submitted folder passed validation with mapped impact and complete scenario coverage.",
      folderSnapshot: Object.fromEntries(requiredFolderFiles.map((file) => [file, `${file}\n`])) as Record<
        (typeof requiredFolderFiles)[number],
        string
      >,
      approvedBy: "user.manager",
      approvedAt: "2026-05-11T05:02:00.000Z",
      approvalAuditEventId: "audit.approve.review.budget.2026-05-11.2"
    });
    const repeat = buildSkillApprovalArtifact({
      reviewId: "review.budget.2026-05-11",
      submittedVersionId: "review-version.ready.2",
      submittedVersionNumber: 2,
      contentHash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      sourceUpdateHash: "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
      affectedRuleIds: ["budget.monthly_gbp"],
      affectedScenarioIds: ["scenario.invalid_budget.chat", "scenario.invalid_budget.voice"],
      validationSnapshotHash,
      approvalRationale: "Submitted folder passed validation with mapped impact and complete scenario coverage.",
      folderSnapshot: Object.fromEntries(requiredFolderFiles.map((file) => [file, `${file}\n`])) as Record<
        (typeof requiredFolderFiles)[number],
        string
      >,
      approvedBy: "user.manager",
      approvedAt: "2026-05-11T05:02:00.000Z",
      approvalAuditEventId: "audit.approve.review.budget.2026-05-11.2"
    });

    expect(repeat).toEqual(base);
    expect(base.artifact_hash).toMatch(/^sha256:[a-f0-9]{64}$/);
    expect(base.artifact_scope).toEqual({
      environment: "local_demo",
      production_approval: false,
      retention: "resettable_local_store"
    });
    expect(base.evidence).toMatchObject({
      source_update_hash: "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
      affected_rule_ids: ["budget.monthly_gbp"],
      affected_scenario_ids: ["scenario.invalid_budget.chat", "scenario.invalid_budget.voice"],
      validation_snapshot_hash: validationSnapshotHash,
      mapping_state: "mapped",
      coverage_state: "complete"
    });
    expect(base.locked_files.map((entry) => entry.file)).toEqual(requiredFolderFiles);
  });
});
