import canonicalize from "canonicalize";

import {
  downstreamSurfaceLabels,
  requiredFolderFiles,
  skillApprovalArtifactSchema,
  type FileSnapshot,
  type SkillApprovalArtifact
} from "../../../../packages/contracts/src/index.js";
import { sha256NormalizedText } from "../../../../src/lead-qualification/hash.js";

type BuildSkillApprovalArtifactInput = {
  reviewId: string;
  submittedVersionId: string;
  submittedVersionNumber: number;
  contentHash: `sha256:${string}`;
  folderSnapshot: FileSnapshot;
  approvedBy: string;
  approvedAt: string;
  approvalAuditEventId: string;
};

function artifactIdFor(reviewId: string, versionId: string): string {
  return `skill_approval_artifact.${reviewId}.${versionId}`;
}

function exportAuditEventIdFor(reviewId: string, versionId: string): string {
  return `audit.export_approval_artifact.${reviewId}.${versionId}`;
}

function hashCanonicalJson(value: unknown): `sha256:${string}` {
  const canonical = canonicalize(value);
  if (canonical === undefined) {
    throw new Error("Approval artifact is not canonicalizable");
  }
  return sha256NormalizedText(canonical);
}

export function buildSkillApprovalArtifact(input: BuildSkillApprovalArtifactInput): SkillApprovalArtifact {
  const withoutArtifactHash = {
    schema_version: "skill_approval_artifact.v0" as const,
    artifact_id: artifactIdFor(input.reviewId, input.submittedVersionId),
    review_id: input.reviewId,
    folder_label: "Lead_Qualification_Skill" as const,
    submitted_version_id: input.submittedVersionId,
    submitted_version_number: input.submittedVersionNumber,
    content_hash: input.contentHash,
    approved_by: {
      user_id: input.approvedBy,
      role: "manager" as const
    },
    approved_at: input.approvedAt,
    approval_audit_event_id: input.approvalAuditEventId,
    export_audit_event_id: exportAuditEventIdFor(input.reviewId, input.submittedVersionId),
    locked_files: requiredFolderFiles.map((file) => ({
      file,
      content_hash: sha256NormalizedText(input.folderSnapshot[file])
    })),
    downstream_surfaces: [
      { id: "chat_surface" as const, label: downstreamSurfaceLabels.chat_surface },
      { id: "voice_surface" as const, label: downstreamSurfaceLabels.voice_surface }
    ]
  };

  return skillApprovalArtifactSchema.parse({
    ...withoutArtifactHash,
    artifact_hash: hashCanonicalJson(withoutArtifactHash)
  });
}
