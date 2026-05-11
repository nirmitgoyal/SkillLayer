import * as z from "zod";

import {
  downstreamSurfaceIds,
  downstreamSurfaceLabels,
  type DownstreamSurfaceId
} from "./downstream-surfaces.js";
import { requiredFolderFiles, type RequiredFolderFile } from "./folder-files.js";

const safeIdSchema = z
  .string()
  .min(1)
  .max(200)
  .regex(/^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$/);
const sha256HashSchema = z.string().regex(/^sha256:[a-f0-9]{64}$/);

const lockedFileSchema = z
  .object({
    file: z.enum(requiredFolderFiles),
    content_hash: sha256HashSchema
  })
  .strict();

const downstreamSurfaceSchema = z.discriminatedUnion("id", [
  z
    .object({
      id: z.literal("chat_surface"),
      label: z.literal(downstreamSurfaceLabels.chat_surface)
    })
    .strict(),
  z
    .object({
      id: z.literal("voice_surface"),
      label: z.literal(downstreamSurfaceLabels.voice_surface)
    })
    .strict()
]);

export const skillApprovalArtifactSchemaVersion = "skill_approval_artifact.v0" as const;

export const skillApprovalArtifactSchema = z
  .object({
    schema_version: z.literal(skillApprovalArtifactSchemaVersion),
    artifact_id: safeIdSchema,
    artifact_hash: sha256HashSchema,
    review_id: safeIdSchema,
    folder_label: z.literal("Lead_Qualification_Skill"),
    submitted_version_id: safeIdSchema,
    submitted_version_number: z.number().int().positive(),
    content_hash: sha256HashSchema,
    approved_by: z
      .object({
        user_id: safeIdSchema,
        role: z.literal("manager")
      })
      .strict(),
    approved_at: z.iso.datetime({ offset: true }),
    approval_audit_event_id: safeIdSchema,
    export_audit_event_id: safeIdSchema,
    locked_files: z
      .array(lockedFileSchema)
      .length(requiredFolderFiles.length)
      .superRefine((files, ctx) => {
        const seen = new Set(files.map((entry) => entry.file));
        for (const file of requiredFolderFiles) {
          if (!seen.has(file)) {
            ctx.addIssue({ code: "custom", message: `Missing locked file: ${file}` });
          }
        }
      }),
    downstream_surfaces: z
      .array(downstreamSurfaceSchema)
      .length(downstreamSurfaceIds.length)
      .superRefine((surfaces, ctx) => {
        const seen = new Set(surfaces.map((surface) => surface.id));
        for (const surfaceId of downstreamSurfaceIds) {
          if (!seen.has(surfaceId)) {
            ctx.addIssue({ code: "custom", message: `Missing downstream surface: ${surfaceId}` });
          }
        }
      })
  })
  .strict();

export type SkillApprovalArtifact = z.infer<typeof skillApprovalArtifactSchema>;
export type SkillApprovalArtifactVersion = typeof skillApprovalArtifactSchemaVersion;
export type SkillApprovalArtifactLockedFile = { file: RequiredFolderFile; content_hash: `sha256:${string}` };
export type SkillApprovalArtifactSurface = {
  id: DownstreamSurfaceId;
  label: (typeof downstreamSurfaceLabels)[DownstreamSurfaceId];
};

export function parseSkillApprovalArtifact(input: unknown): SkillApprovalArtifact {
  return skillApprovalArtifactSchema.parse(input);
}
