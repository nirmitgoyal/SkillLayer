import * as z from "zod";

import type { SubmitBlockerCode } from "./blockers.js";
import type { DownstreamSurfaceSummary } from "./downstream-surfaces.js";
import type { EditableFolderFile, RequiredFolderFile } from "./folder-files.js";
import { skillUpdatePrFieldSchemas } from "./skill-update-pr.js";
import type { ReviewState, SubmitBlocker } from "./workflow.js";

export type FileSnapshot = Record<RequiredFolderFile, string>;

export type ReviewQueueItem = {
  reviewId: string;
  folderLabel: "Lead_Qualification_Skill";
  state: ReviewState;
  blockerSummary: string;
  updatedAt: string;
  roleAction: "edit_draft" | "inspect_submitted" | "manage_roles";
  downstreamSurfaces: DownstreamSurfaceSummary[];
};

export type ApprovalDecisionSummary =
  | { state: "none" }
  | {
      state: "changes_requested";
      decidedBy: string;
      decidedAt: string;
      submittedVersionId: string;
      note: string;
    }
  | {
      state: "approved";
      decidedBy: string;
      decidedAt: string;
      submittedVersionId: string;
      contentHash: string;
    };

export type ApprovalArtifactSummary =
  | { available: false }
  | { available: true; artifactHash?: string; exportedAt?: string };

export type ReviewDetail = {
  reviewId: string;
  folderLabel: "Lead_Qualification_Skill";
  state: ReviewState;
  currentVersionId: string;
  versionNumber: number;
  selectedFile: RequiredFolderFile;
  files: FileSnapshot;
  editableFiles: EditableFolderFile[];
  readOnlyFiles: Array<{ file: RequiredFolderFile; reason: string }>;
  diff: Array<{ file: RequiredFolderFile; added: number; removed: number; changed: boolean }>;
  validation: { status: "passed" | "failed"; generatedAt: string; blockerCodes: SubmitBlockerCode[] };
  submitReadiness: { ready: boolean; blockers: SubmitBlocker[] };
  comments: Array<{ id: string; authorName: string; body: string; createdAt: string }>;
  submittedVersionId?: string;
  contentHash: string;
  approvalDecision: ApprovalDecisionSummary;
  approvalArtifact: ApprovalArtifactSummary;
  allowedActions: Array<
    | "save_draft"
    | "submit"
    | "comment"
    | "approve"
    | "request_changes"
    | "export_approval_artifact"
    | "manage_roles"
  >;
};

export const skillListItemStatuses = [
  "update_pending",
  "update_received",
  "validation_pending",
  "validation_failed",
  "sync_failed",
  "update_accepted",
  "update_closed"
] as const;

export const skillListItemSchema = z
  .object({
    agentSkillName: skillUpdatePrFieldSchemas.agentSkillName,
    displayName: skillUpdatePrFieldSchemas.displayName,
    status: z.enum(skillListItemStatuses),
    updatedAt: z.iso.datetime({ offset: true })
  })
  .strict();

export const skillsTabResponseSchema = z
  .object({
    items: z.array(skillListItemSchema).max(500)
  })
  .strict();

export type SkillListItem = z.infer<typeof skillListItemSchema>;
export type SkillListItemStatus = (typeof skillListItemStatuses)[number];
export type SkillsTabResponse = z.infer<typeof skillsTabResponseSchema>;

export function parseSkillListItem(input: unknown): SkillListItem {
  return skillListItemSchema.parse(input);
}

export function parseSkillsTabResponse(input: unknown): SkillsTabResponse {
  return skillsTabResponseSchema.parse(input);
}
