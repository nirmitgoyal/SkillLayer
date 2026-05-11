import { describe, expect, it } from "vitest";

import {
  downstreamSurfaceLabels,
  parseSkillApprovalArtifact,
  requiredFolderFiles,
  skillApprovalArtifactSchemaVersion,
  type SkillApprovalArtifact
} from "../../packages/contracts/src/index.js";

const artifact = {
  schema_version: "skill_approval_artifact.v0",
  artifact_id: "skill_approval_artifact.review.budget.2026-05-11.review-version.ready.2",
  artifact_hash: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  artifact_scope: {
    environment: "local_demo",
    production_approval: false,
    retention: "resettable_local_store"
  },
  review_id: "review.budget.2026-05-11",
  folder_label: "Lead_Qualification_Skill",
  submitted_version_id: "review-version.ready.2",
  submitted_version_number: 2,
  content_hash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  evidence: {
    source_update_hash: "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
    affected_rule_ids: ["budget_rule.fall_2026"],
    affected_scenario_ids: ["scenario.invalid_budget.chat", "scenario.invalid_budget.voice"],
    validation_snapshot_hash: "sha256:eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
    mapping_state: "mapped",
    coverage_state: "complete",
    approval_rationale: "Budget rule update is covered by chat and voice invalid-budget scenarios."
  },
  approved_by: {
    user_id: "user.manager",
    role: "manager"
  },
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
} satisfies SkillApprovalArtifact;

describe("skill approval artifact contract", () => {
  it("uses the locked v0 schema version", () => {
    expect(skillApprovalArtifactSchemaVersion).toBe("skill_approval_artifact.v0");
    expect(parseSkillApprovalArtifact(artifact)).toEqual(artifact);
  });

  it("rejects raw downstream names and extra fields", () => {
    expect(() =>
      parseSkillApprovalArtifact({
        ...artifact,
        downstream_surfaces: [{ id: "chat_surface", label: "n8n" }]
      })
    ).toThrow();

    expect(() =>
      parseSkillApprovalArtifact({
        ...artifact,
        raw_payload: "sync to n8n"
      })
    ).toThrow();
  });

  it("rejects unsafe approval rationale copy", () => {
    expect(() =>
      parseSkillApprovalArtifact({
        ...artifact,
        evidence: {
          ...artifact.evidence,
          approval_rationale: "Call student@example.com before approving this version."
        }
      })
    ).toThrow();
  });

  it("rejects missing locked files", () => {
    expect(() =>
      parseSkillApprovalArtifact({
        ...artifact,
        locked_files: artifact.locked_files.filter((entry) => entry.file !== "approval.md")
      })
    ).toThrow();
  });
});
