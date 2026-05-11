import { describe, expect, it } from "vitest";

import { buildSkillApprovalArtifact } from "../../apps/api/src/workflow/approval-artifact.js";
import { requiredFolderFiles } from "../../packages/contracts/src/index.js";

describe("approval artifact builder", () => {
  it("builds deterministic artifact hashes from approved version content", () => {
    const base = buildSkillApprovalArtifact({
      reviewId: "review.budget.2026-05-11",
      submittedVersionId: "review-version.ready.2",
      submittedVersionNumber: 2,
      contentHash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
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
    expect(base.locked_files.map((entry) => entry.file)).toEqual(requiredFolderFiles);
  });
});
