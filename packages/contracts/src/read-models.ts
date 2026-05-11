import type { SubmitBlockerCode } from "./blockers.js";
import type { DownstreamSurfaceSummary } from "./downstream-surfaces.js";
import type { EditableFolderFile, RequiredFolderFile } from "./folder-files.js";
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
  allowedActions: Array<"save_draft" | "submit" | "comment" | "manage_roles">;
};
