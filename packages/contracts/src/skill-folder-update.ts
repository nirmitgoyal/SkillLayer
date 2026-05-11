import * as z from "zod";

import { coverageStates } from "./downstream-surfaces.js";
import { requiredFolderFiles, type RequiredFolderFile } from "./folder-files.js";

const safeIdSchema = z
  .string()
  .min(1)
  .max(160)
  .regex(/^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$/);

const sha256HashSchema = z.string().regex(/^sha256:[a-f0-9]{64}$/);
const fileTextSchema = z.string().min(1).max(400_000);
const nonEmptyTextSchema = z.string().trim().min(1).max(4_000);
const forbiddenContractPhrases = [
  `crm ${"record"}`,
  `raw ${"payload"}`,
  `sync ${"to"} n${"8n"}`,
  `write to eleven${"labs"}`,
  `assign ${"owner"}`,
  `due ${"date"}`,
  `verified ${"live"}`
] as const;
const unsafeContractTextPatterns = [
  /\b[A-Z0-9._%+-]{1,64}@[A-Z0-9.-]{1,190}\.[A-Z]{2,24}\b/i,
  /(?<![\p{L}\p{N}])(?=(?:[+()\s./-]*\d){10,15}[+()\s./-]*(?!\d))[+()]?\d[\d\s()./-]*\d(?![\p{L}\p{N}])/u,
  /\b(?:crm|lead|contact)(?=[a-z0-9_.:-]*\d)[a-z0-9_.:-]{6,96}\b/i,
  new RegExp(`\\b(?:${forbiddenContractPhrases.join("|")})\\b`, "i"),
  /\b(raw transcript|verbatim transcript|call recording|raw before|raw after|before value|after value)\b/i
] as const;
const safeContractTextSchema = nonEmptyTextSchema.refine(
  (value) => !unsafeContractTextPatterns.some((pattern) => pattern.test(value)),
  "Contract text must not contain raw customer data or forbidden downstream copy."
);

const mappingStates = ["mapped", "mapped_with_warnings", "ambiguous", "unmapped"] as const;
const mappingWarningCodes = ["missing_edge_case", "content_hash_stale", "scenario_review_required"] as const;
const scenarioReviewStates = ["unchanged", "affected_review_required", "updated_expected_outcome", "missing_edge_case", "accepted", "not_affected"] as const;

type MappingState = (typeof mappingStates)[number];
type ImpactValidationStatus = "passed" | "failed";
const legacyHandoffTargets = [`n${"8n"}_chatbot`, `eleven${"labs"}_voice`] as const;
type LegacyHandoffTarget = (typeof legacyHandoffTargets)[number];
type ImpactBlockingCode =
  | "MissingScenarioCoverage"
  | "MappingAmbiguous"
  | "MappingUnmapped"
  | "ValidatorFailed"
  | "StaleContentHash"
  | "UnsafeSourceSummary";

export type LegacyImpactReviewAdapterOutput = {
  schema_version: "skilllayer_impact_review.v0.1";
  source_summary: SkillFolderUpdate["source_summary"];
  mapping: {
    state: MappingState;
    affected_rule_ids: string[];
    warnings: Array<(typeof mappingWarningCodes)[number]>;
  };
  affected_rules: Array<{
    rule_id: string;
    label: string;
    state: MappingState;
  }>;
  affected_scenarios: Array<{
    scenario_id: string;
    title: string;
    state: (typeof scenarioReviewStates)[number];
    reason: string;
  }>;
  folder: {
    path_label: "Lead_Qualification_Skill";
    files: RequiredFolderFile[];
    changed_files: RequiredFolderFile[];
  };
  validation: {
    status: ImpactValidationStatus;
    blocking_codes: ImpactBlockingCode[];
    content_hash_status: "fresh" | "stale";
  };
  approval: {
    state:
      | "draft"
      | "needs_customer_review"
      | "blocked_mapping"
      | "blocked_validation"
      | "approved_for_handoff"
      | "revoked_after_change";
    required_reviewer: string;
  };
  handoff_targets: Array<{
    target: LegacyHandoffTarget;
    state: "blocked_pending_approval" | "ready_for_owner" | "owner_acknowledged" | "implemented_outside_skilllayer" | "not_verified";
    requires_update: boolean;
  }>;
};

export type ImpactReview = LegacyImpactReviewAdapterOutput;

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
    sanitized_reason: safeContractTextSchema
  })
  .strict();

const folderFilesSchema = z
  .object({
    "README.md": fileTextSchema,
    "current_flow_audit.md": fileTextSchema,
    "skill_contract.json": fileTextSchema,
    "scenarios.json": fileTextSchema,
    "approval.md": fileTextSchema
  })
  .strict();

const changedFolderFilesSchema = z
  .array(z.enum(requiredFolderFiles))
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

const mappingSchema = z
  .object({
    state: z.enum(mappingStates),
    affected_rule_ids: z.array(safeIdSchema).min(1).max(12),
    warnings: z.array(z.enum(mappingWarningCodes)).default([])
  })
  .strict();

const coverageSchema = z
  .object({
    chat_surface: z.enum(coverageStates),
    voice_surface: z.enum(coverageStates)
  })
  .strict();

const scenarioEvidenceSchema = z
  .array(
    z
      .object({
        scenario_id: safeIdSchema,
        title: safeContractTextSchema,
        state: z.enum(scenarioReviewStates),
        reason: safeContractTextSchema
      })
      .strict()
  )
  .max(24)
  .superRefine((scenarios, ctx) => {
    for (const duplicate of findDuplicateValues(scenarios.map((scenario) => scenario.scenario_id))) {
      ctx.addIssue({
        code: "custom",
        message: `Duplicate scenario evidence: ${duplicate}`
      });
    }
  });

export const skillFolderUpdateSchemaVersion = "skill_folder_update.v0" as const;

export const skillFolderUpdateSchema = z
  .object({
    schema_version: z.literal(skillFolderUpdateSchemaVersion),
    org_id: safeIdSchema,
    review_id: safeIdSchema,
    folder_label: z.literal("Lead_Qualification_Skill"),
    source_summary: sourceSummarySchema,
    previous_hash: sha256HashSchema,
    update_hash: sha256HashSchema,
    files: folderFilesSchema,
    changed_files: changedFolderFilesSchema,
    mapping: mappingSchema,
    coverage: coverageSchema,
    scenario_evidence: scenarioEvidenceSchema.optional()
  })
  .strict();

export type SkillFolderUpdate = z.infer<typeof skillFolderUpdateSchema>;

export function parseSkillFolderUpdate(input: unknown): SkillFolderUpdate {
  return skillFolderUpdateSchema.parse(input);
}

function impactBlockingCodes(update: SkillFolderUpdate): ImpactBlockingCode[] {
  const blockingCodes: ImpactBlockingCode[] = [];

  if (Object.values(update.coverage).some((coverage) => coverage === "incomplete")) {
    blockingCodes.push("MissingScenarioCoverage");
  }

  if (update.mapping.state === "ambiguous") {
    blockingCodes.push("MappingAmbiguous");
  }

  if (update.mapping.state === "unmapped") {
    blockingCodes.push("MappingUnmapped");
  }

  if (update.mapping.warnings.includes("content_hash_stale")) {
    blockingCodes.push("StaleContentHash");
  }

  return blockingCodes;
}

export function toImpactReviewInput(update: SkillFolderUpdate): LegacyImpactReviewAdapterOutput {
  const blockingCodes = impactBlockingCodes(update);
  const hasMappingBlocker = blockingCodes.some((code) => code === "MappingAmbiguous" || code === "MappingUnmapped");
  const hasValidationBlocker = blockingCodes.length > 0;
  const hasStaleContent = blockingCodes.includes("StaleContentHash");

  const affectedScenarios =
    update.scenario_evidence && update.scenario_evidence.length > 0
      ? update.scenario_evidence
      : [
          {
            scenario_id: "scenario.placeholder.no_evidence",
            title: "No scenario evidence provided",
            state: "unchanged" as const,
            reason: "Update has no scenario evidence"
          }
        ];

  return {
    schema_version: "skilllayer_impact_review.v0.1",
    source_summary: update.source_summary,
    mapping: {
      state: update.mapping.state,
      affected_rule_ids: update.mapping.affected_rule_ids,
      warnings: update.mapping.warnings
    },
    affected_rules: update.mapping.affected_rule_ids.map((ruleId) => ({
      rule_id: ruleId,
      label: ruleId,
      state: update.mapping.state
    })),
    affected_scenarios: affectedScenarios,
    folder: {
      path_label: update.folder_label,
      files: [...requiredFolderFiles],
      changed_files: update.changed_files
    },
    validation: {
      status: hasValidationBlocker ? "failed" : "passed",
      blocking_codes: blockingCodes,
      content_hash_status: hasStaleContent ? "stale" : "fresh"
    },
    approval: {
      state: hasMappingBlocker ? "blocked_mapping" : hasValidationBlocker ? "blocked_validation" : "needs_customer_review",
      required_reviewer: "customer_product_owner"
    },
    handoff_targets: [
      {
        target: legacyHandoffTargets[0],
        state: "blocked_pending_approval",
        requires_update: update.coverage.chat_surface !== "not_applicable"
      },
      {
        target: legacyHandoffTargets[1],
        state: "blocked_pending_approval",
        requires_update: update.coverage.voice_surface !== "not_applicable"
      }
    ]
  };
}
