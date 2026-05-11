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
const forbiddenArtifactPhrases = [
  `crm ${"record"}`,
  `raw ${"payload"}`,
  `raw ${"crm"}`,
  `sync ${"to"} n${"8n"}`,
  `write to eleven${"labs"}`,
  `write to ${"workflow"}`,
  `assign ${"owner"}`,
  `due ${"date"}`,
  `verified ${"live"}`,
  `raw ${"before"}`,
  `raw ${"after"}`,
  `before ${"value"}`,
  `after ${"value"}`
] as const;
const unsafeArtifactTextPatterns = [
  /\b[A-Z0-9._%+-]{1,64}@[A-Z0-9.-]{1,190}\.[A-Z]{2,24}\b/i,
  /(?<![\p{L}\p{N}])(?=(?:[+()\s./-]*\d){10,15}[+()\s./-]*(?!\d))[+()]?\d[\d\s()./-]*\d(?![\p{L}\p{N}])/u,
  new RegExp(`\\b(?:${forbiddenArtifactPhrases.join("|")})\\b`, "i"),
  /\b(raw transcript|verbatim transcript|call recording)\b/i
] as const;
const safeArtifactTextSchema = z
  .string()
  .min(20)
  .max(500)
  .refine((value) => value.trim().length >= 20, "Artifact text must include meaningful rationale text.")
  .refine(
    (value) => !unsafeArtifactTextPatterns.some((pattern) => pattern.test(value)),
    "Artifact text must not contain raw customer data or forbidden downstream copy."
  );

const lockedFileSchema = z
  .object({
    file: z.enum(requiredFolderFiles),
    content_hash: sha256HashSchema
  })
  .strict();

const artifactScopeSchema = z
  .object({
    environment: z.literal("local_demo"),
    production_approval: z.literal(false),
    retention: z.literal("resettable_local_store")
  })
  .strict();

const evidenceSchema = z
  .object({
    source_update_hash: sha256HashSchema,
    affected_rule_ids: z.array(safeIdSchema).min(1),
    affected_scenario_ids: z.array(safeIdSchema).min(1),
    validation_snapshot_hash: sha256HashSchema,
    mapping_state: z.literal("mapped"),
    coverage_state: z.literal("complete"),
    approval_rationale: safeArtifactTextSchema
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
    artifact_scope: artifactScopeSchema,
    review_id: safeIdSchema,
    folder_label: z.literal("Lead_Qualification_Skill"),
    submitted_version_id: safeIdSchema,
    submitted_version_number: z.number().int().positive(),
    content_hash: sha256HashSchema,
    evidence: evidenceSchema,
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
