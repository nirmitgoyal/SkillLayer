import * as z from "zod";

const safeIdSchema = z
  .string()
  .min(1)
  .max(120)
  .regex(/^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$/);

export const scenarioClassTags = [
  "clear_complete",
  "vague_university",
  "misspelled_university",
  "campus_ambiguity",
  "multiple_universities",
  "unknown_university",
  "missing_room_type",
  "room_type_synonym",
  "missing_budget",
  "invalid_budget",
  "third_party_contact",
  "non_english_or_accented",
  "abandoned_flow",
  "duplicate_lead",
  "conflicting_facts_across_turns",
  "human_fallback"
] as const;

const nonEmptyTextSchema = z.string().trim().min(1).max(4000);

const fieldSchema = z.object({
  id: safeIdSchema,
  label: nonEmptyTextSchema,
  required: z.boolean()
}).strict();

const universitySchema = z.object({
  id: safeIdSchema,
  display_name: nonEmptyTextSchema,
  aliases: z.array(nonEmptyTextSchema).default([])
}).strict();

const labeledIdSchema = z.object({
  id: safeIdSchema,
  label: nonEmptyTextSchema
}).strict();

const actionSchema = z.object({
  id: safeIdSchema,
  label: nonEmptyTextSchema,
  type: z.enum(["clarification", "fallback", "handoff", "follow_up", "complete"])
}).strict();

const handoffSchema = z.object({
  id: safeIdSchema,
  label: nonEmptyTextSchema,
  owner: nonEmptyTextSchema
}).strict();

const ambiguousInputSchema = z.object({
  id: safeIdSchema,
  input: nonEmptyTextSchema,
  clarification_action_id: safeIdSchema
}).strict();

export const skillContractSchema = z.object({
  schema_version: z.literal("lead_qualification_skill_contract.v0.1"),
  skill_version: z.literal("lead_qualification_skill.v0.1"),
  fields: z.array(fieldSchema).min(1),
  universities: z.array(universitySchema).min(1),
  room_types: z.array(labeledIdSchema).min(1),
  budget_rules: z.array(labeledIdSchema).min(1),
  actions: z.array(actionSchema).min(1),
  handoffs: z.array(handoffSchema).min(1),
  ambiguous_inputs: z.array(ambiguousInputSchema).default([]),
  measurement_labels: z.array(labeledIdSchema).min(1)
}).strict();

const scenarioExpectedSchema = z.object({
  field_ids: z.array(safeIdSchema).min(1),
  university_id: safeIdSchema.optional(),
  room_type_id: safeIdSchema.optional(),
  budget_rule_id: safeIdSchema.optional(),
  action_id: safeIdSchema,
  handoff_id: safeIdSchema.optional(),
  ambiguous_input_id: safeIdSchema.optional(),
  measurement_label_ids: z.array(safeIdSchema).min(1)
}).strict();

const scenarioSchema = z.object({
  id: safeIdSchema,
  title: nonEmptyTextSchema,
  channel: z.enum(["chat", "voice"]),
  class_tags: z.array(z.enum(scenarioClassTags)).min(1),
  parity_group_id: safeIdSchema.optional(),
  source_summary_ids: z.array(safeIdSchema).min(1),
  input_summary: nonEmptyTextSchema,
  expected: scenarioExpectedSchema
}).strict();

export const scenarioSetSchema = z.object({
  schema_version: z.literal("lead_qualification_scenarios.v0.1"),
  scenarios: z.array(scenarioSchema).min(1).max(24)
}).strict();

export type SkillContract = z.infer<typeof skillContractSchema>;
export type ScenarioSet = z.infer<typeof scenarioSetSchema>;
export type ScenarioClassTag = (typeof scenarioClassTags)[number];

export type ContractIds = {
  fields: Set<string>;
  universities: Set<string>;
  room_types: Set<string>;
  budget_rules: Set<string>;
  actions: Set<string>;
  handoffs: Set<string>;
  ambiguous_inputs: Set<string>;
  measurement_labels: Set<string>;
};

export function parseSkillContract(input: unknown): SkillContract {
  return skillContractSchema.parse(input);
}

export function parseScenarioSet(input: unknown): ScenarioSet {
  return scenarioSetSchema.parse(input);
}

export function collectContractIds(contract: SkillContract): ContractIds {
  return {
    fields: new Set(contract.fields.map((item) => item.id)),
    universities: new Set(contract.universities.map((item) => item.id)),
    room_types: new Set(contract.room_types.map((item) => item.id)),
    budget_rules: new Set(contract.budget_rules.map((item) => item.id)),
    actions: new Set(contract.actions.map((item) => item.id)),
    handoffs: new Set(contract.handoffs.map((item) => item.id)),
    ambiguous_inputs: new Set(contract.ambiguous_inputs.map((item) => item.id)),
    measurement_labels: new Set(contract.measurement_labels.map((item) => item.id))
  };
}

export function findDuplicateIds(items: readonly { id: string }[]): string[] {
  const seen = new Set<string>();
  const duplicateIds = new Set<string>();

  for (const item of items) {
    if (seen.has(item.id)) {
      duplicateIds.add(item.id);
    }
    seen.add(item.id);
  }

  return [...duplicateIds].sort();
}
