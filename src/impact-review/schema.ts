import * as z from "zod";
import { requiredFolderFiles } from "../lead-qualification/index.js";

const safeIdSchema = z
  .string()
  .min(1)
  .max(160)
  .regex(/^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$/);

const nonEmptyTextSchema = z.string().trim().min(1).max(4000);

export const impactReviewSchemaVersion = "skilllayer_impact_review.v0.1" as const;

export const mappingStates = ["mapped", "mapped_with_warnings", "ambiguous", "unmapped"] as const;
export const scenarioReviewStates = ["unchanged", "affected_review_required", "updated_expected_outcome", "missing_edge_case", "accepted"] as const;
export const approvalStates = [
  "draft",
  "needs_customer_review",
  "blocked_mapping",
  "blocked_validation",
  "approved_for_handoff",
  "revoked_after_change"
] as const;
export const handoffTargets = ["n8n_chatbot", "elevenlabs_voice"] as const;
export const handoffTargetStates = [
  "blocked_pending_approval",
  "ready_for_owner",
  "owner_acknowledged",
  "implemented_outside_skilllayer",
  "not_verified"
] as const;
export const impactValidationStatuses = ["passed", "failed"] as const;
export const contentHashStatuses = ["fresh", "stale"] as const;
export const impactReviewBlockingCodes = [
  "MissingScenarioCoverage",
  "MappingAmbiguous",
  "MappingUnmapped",
  "ValidatorFailed",
  "StaleContentHash",
  "UnsafeSourceSummary"
] as const;

const mappingWarningCodes = ["missing_edge_case", "content_hash_stale", "scenario_review_required"] as const;

function findDuplicateValues(values: readonly string[]): string[] {
  const seen = new Set<string>();
  const duplicates = new Set<string>();

  for (const value of values) {
    if (seen.has(value)) {
      duplicates.add(value);
    }
    seen.add(value);
  }

  return [...duplicates].sort();
}

const sourceSummarySchema = z
  .object({
    source_summary_id: safeIdSchema,
    source_system: z.literal("CRM"),
    change_kind: z.literal("budget_rule_update"),
    received_at: z.iso.datetime({ offset: true }),
    affected_business_area: z.literal("lead_qualification"),
    sanitized_reason: nonEmptyTextSchema
  })
  .strict();

const mappingSchema = z
  .object({
    state: z.enum(mappingStates),
    affected_rule_ids: z.array(safeIdSchema).min(1).max(12),
    warnings: z.array(z.enum(mappingWarningCodes)).default([])
  })
  .strict();

const affectedRuleSchema = z
  .object({
    rule_id: safeIdSchema,
    label: nonEmptyTextSchema,
    state: z.enum(mappingStates)
  })
  .strict();

const affectedScenarioSchema = z
  .object({
    scenario_id: safeIdSchema,
    title: nonEmptyTextSchema,
    state: z.enum(scenarioReviewStates),
    reason: nonEmptyTextSchema
  })
  .strict();

const folderFileSchema = z.enum(requiredFolderFiles);

const exactFolderFilesSchema = z
  .array(folderFileSchema)
  .length(requiredFolderFiles.length)
  .superRefine((files, ctx) => {
    const duplicates = findDuplicateValues(files);
    for (const duplicate of duplicates) {
      ctx.addIssue({
        code: "custom",
        message: `Duplicate required folder file: ${duplicate}`
      });
    }

    for (const requiredFile of requiredFolderFiles) {
      if (!files.includes(requiredFile)) {
        ctx.addIssue({
          code: "custom",
          message: `Missing required folder file: ${requiredFile}`
        });
      }
    }
  });

const changedFolderFilesSchema = z
  .array(folderFileSchema)
  .min(1)
  .max(requiredFolderFiles.length)
  .superRefine((files, ctx) => {
    for (const duplicate of findDuplicateValues(files)) {
      ctx.addIssue({
        code: "custom",
        message: `Duplicate changed folder file: ${duplicate}`
      });
    }
  });

const folderSchema = z
  .object({
    path_label: z.literal("Lead_Qualification_Skill"),
    files: exactFolderFilesSchema,
    changed_files: changedFolderFilesSchema
  })
  .strict();

const validationSchema = z
  .object({
    status: z.enum(impactValidationStatuses),
    blocking_codes: z.array(z.enum(impactReviewBlockingCodes)).default([]),
    content_hash_status: z.enum(contentHashStatuses)
  })
  .strict();

const approvalSchema = z
  .object({
    state: z.enum(approvalStates),
    required_reviewer: nonEmptyTextSchema
  })
  .strict();

const handoffTargetSchema = z
  .object({
    target: z.enum(handoffTargets),
    state: z.enum(handoffTargetStates),
    requires_update: z.boolean()
  })
  .strict();

function sameStringSet(left: readonly string[], right: readonly string[]): boolean {
  const leftSet = new Set(left);
  const rightSet = new Set(right);
  return left.length === right.length && leftSet.size === left.length && rightSet.size === right.length && right.every((value) => leftSet.has(value));
}

export const impactReviewSchema = z
  .object({
    schema_version: z.literal(impactReviewSchemaVersion),
    source_summary: sourceSummarySchema,
    mapping: mappingSchema,
    affected_rules: z.array(affectedRuleSchema).min(1).max(12),
    affected_scenarios: z.array(affectedScenarioSchema).min(1).max(24),
    folder: folderSchema,
    validation: validationSchema,
    approval: approvalSchema,
    handoff_targets: z
      .array(handoffTargetSchema)
      .length(handoffTargets.length)
      .superRefine((targets, ctx) => {
        for (const duplicate of findDuplicateValues(targets.map((target) => target.target))) {
          ctx.addIssue({
            code: "custom",
            message: `Duplicate handoff target: ${duplicate}`
          });
        }

        if (!sameStringSet(targets.map((target) => target.target), handoffTargets)) {
          ctx.addIssue({
            code: "custom",
            message: "Impact review handoff targets must include n8n_chatbot and elevenlabs_voice."
          });
        }
      })
  })
  .strict();

export type ImpactReview = z.infer<typeof impactReviewSchema>;
export type ImpactReviewValidation = ImpactReview["validation"];
export type ImpactReviewBlockingCode = (typeof impactReviewBlockingCodes)[number];

export function parseImpactReview(input: unknown): ImpactReview {
  return impactReviewSchema.parse(input);
}
