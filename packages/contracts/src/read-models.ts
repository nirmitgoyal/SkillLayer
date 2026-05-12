import * as z from "zod";

import type { SubmitBlockerCode } from "./blockers.js";
import type { DownstreamSurfaceSummary } from "./downstream-surfaces.js";
import type { EditableFolderFile, RequiredFolderFile } from "./folder-files.js";
import { skillUpdatePrStatuses } from "./skill-update-pr.js";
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

const repoFullNameSchema = z
  .string()
  .min(3)
  .max(200)
  .regex(/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/);

const agentSkillNameSchema = z
  .string()
  .min(1)
  .max(120)
  .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/);

const displayNameSchema = z
  .string()
  .trim()
  .min(1)
  .max(160)
  .regex(/^[A-Za-z0-9][A-Za-z0-9_. -]*$/);

const gitShaSchema = z
  .string()
  .min(7)
  .max(64)
  .regex(/^[a-f0-9]+$/i);

export const skillListItemSchema = z
  .object({
    displayName: displayNameSchema,
    agentSkillName: agentSkillNameSchema,
    status: z.enum(skillUpdatePrStatuses),
    repoFullName: repoFullNameSchema,
    prNumber: z.number().int().positive(),
    latestObservedPrHeadSha: gitShaSchema,
    updatedAt: z.iso.datetime({ offset: true })
  })
  .strict();

export const skillsTabResponseSchema = z
  .object({
    items: z.array(skillListItemSchema).max(500)
  })
  .strict();

export type SkillListItem = z.infer<typeof skillListItemSchema>;
export type SkillsTabResponse = z.infer<typeof skillsTabResponseSchema>;

export function parseSkillListItem(input: unknown): SkillListItem {
  return skillListItemSchema.parse(input);
}

export function parseSkillsTabResponse(input: unknown): SkillsTabResponse {
  return skillsTabResponseSchema.parse(input);
}
