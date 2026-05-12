import * as z from "zod";

const safeIdSchema = z
  .string()
  .min(1)
  .max(160)
  .regex(/^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$/);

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

const httpsUrlSchema = z.url().startsWith("https://");

export const skillUpdatePrFieldSchemas = {
  repoFullName: repoFullNameSchema,
  agentSkillName: agentSkillNameSchema,
  displayName: displayNameSchema,
  gitSha: gitShaSchema
} as const;

export const skillUpdatePrStatuses = [
  "pr_open",
  "updated_from_pr",
  "validation_pending",
  "validation_failed",
  "validation_passed",
  "merged",
  "closed"
] as const;

export const skillPackageValidationStatuses = ["pending", "passed", "failed"] as const;

export const skillPackageValidationSchema = z
  .object({
    status: z.enum(skillPackageValidationStatuses),
    checkedAt: z.iso.datetime({ offset: true }).optional(),
    commitSha: skillUpdatePrFieldSchemas.gitSha.optional(),
    errors: z.array(z.string().trim().min(1).max(1_000)).max(50).default([])
  })
  .strict();

export const skillUpdatePrSchema = z
  .object({
    skillUpdatePrId: safeIdSchema,
    displayName: skillUpdatePrFieldSchemas.displayName,
    agentSkillName: skillUpdatePrFieldSchemas.agentSkillName,
    status: z.enum(skillUpdatePrStatuses),
    repoFullName: skillUpdatePrFieldSchemas.repoFullName,
    prNumber: z.number().int().positive(),
    prUrl: httpsUrlSchema,
    latestObservedPrHeadSha: skillUpdatePrFieldSchemas.gitSha,
    latestObservedPrBaseSha: skillUpdatePrFieldSchemas.gitSha.optional(),
    validation: skillPackageValidationSchema,
    createdAt: z.iso.datetime({ offset: true }),
    updatedAt: z.iso.datetime({ offset: true })
  })
  .strict();

export type SkillUpdatePrStatus = (typeof skillUpdatePrStatuses)[number];
export type SkillPackageValidationStatus = (typeof skillPackageValidationStatuses)[number];
export type SkillPackageValidation = z.infer<typeof skillPackageValidationSchema>;
export type SkillUpdatePr = z.infer<typeof skillUpdatePrSchema>;

export function parseSkillPackageValidation(input: unknown): SkillPackageValidation {
  return skillPackageValidationSchema.parse(input);
}

export function parseSkillUpdatePr(input: unknown): SkillUpdatePr {
  return skillUpdatePrSchema.parse(input);
}
