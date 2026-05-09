import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { sha256ApprovalSelfHash, sha256NormalizedText } from "../../src/lead-qualification/hash.js";

export const validRoot = "fixtures/lead-qualification/valid";

const readme = `# Lead Qualification Skill v0.1

Status: artifact_draft
Owner: SkillLayer
Customer: University Living synthetic fixture

## Handoff Checklist

- Chat owner receives the approved field, alias, action, handoff, and measurement IDs.
- Voice owner receives the same approved IDs and parity scenarios.
- CRM owner confirms the handoff ID and retained fields before implementation work starts.
`;

const audit = `# Current Flow Audit

## Sanitized Evidence Intake

| Source summary ID | Channel | Observed issue | Retained fields |
|---|---|---|---|
| source.summary.1 | chat | Student used a vague university name. | university, room type, budget |
| source.summary.2 | voice | Caller gave unclear budget period. | university, budget |
| source.summary.3 | chat | Duplicate inquiry was not linked. | university, CRM handoff |

Detailed source excerpts, CRM exports, student names, phone numbers, and email addresses are outside this folder.
`;

const contract = {
  schema_version: "lead_qualification_skill_contract.v0.1",
  skill_version: "lead_qualification_skill.v0.1",
  fields: [
    { id: "field.university", label: "University", required: true },
    { id: "field.room_type", label: "Room type", required: true },
    { id: "field.budget_range", label: "Budget range", required: true }
  ],
  universities: [
    { id: "university.descartes", display_name: "Descartes University", aliases: ["Descartes", "Descartz"] },
    { id: "university.raman", display_name: "Raman Institute", aliases: ["Raman"] }
  ],
  room_types: [
    { id: "room.ensuite", label: "Ensuite" },
    { id: "room.studio", label: "Studio" }
  ],
  budget_rules: [
    { id: "budget.monthly_gbp", label: "Monthly GBP budget" },
    { id: "budget.period_unclear", label: "Budget period unclear" }
  ],
  actions: [
    { id: "action.complete", label: "Mark lead qualification complete", type: "complete" },
    { id: "action.ask_university", label: "Ask for full university name", type: "clarification" },
    { id: "action.ask_room_type", label: "Ask for room type", type: "clarification" },
    { id: "action.ask_budget", label: "Ask for budget amount and period", type: "clarification" },
    { id: "action.human_fallback", label: "Route to human review", type: "fallback" },
    { id: "action.follow_up", label: "Send follow-up prompt", type: "follow_up" }
  ],
  handoffs: [
    { id: "handoff.crm_create_lead", label: "Create CRM lead", owner: "sales" },
    { id: "handoff.crm_merge_duplicate", label: "Merge duplicate lead", owner: "sales" }
  ],
  ambiguous_inputs: [
    { id: "ambiguous.descartes", input: "Descartes", clarification_action_id: "action.ask_university" },
    { id: "ambiguous.city_campus", input: "city campus", clarification_action_id: "action.ask_university" }
  ],
  measurement_labels: [
    { id: "measurement.complete", label: "Complete qualification" },
    { id: "measurement.vague_university", label: "Vague university" },
    { id: "measurement.missing_required_field", label: "Missing required field" },
    { id: "measurement.invalid_budget", label: "Invalid budget" },
    { id: "measurement.duplicate_or_conflict", label: "Duplicate or conflicting lead" },
    { id: "measurement.human_fallback", label: "Human fallback" }
  ]
};

type ScenarioFixture = {
  id: string;
  title: string;
  channel: "chat" | "voice";
  class_tags: string[];
  parity_group_id?: string;
  source_summary_ids: string[];
  input_summary: string;
  expected: Record<string, unknown>;
};

const scenarios = {
  schema_version: "lead_qualification_scenarios.v0.1",
  scenarios: [
    scenario(
      "scenario.clear.chat.1",
      "Clear chat lead",
      "chat",
      ["clear_complete"],
      undefined,
      ["source.summary.1"],
      "Student names Descartes University, ensuite, and 1200 GBP monthly.",
      {
        university_id: "university.descartes",
        room_type_id: "room.ensuite",
        budget_rule_id: "budget.monthly_gbp",
        action_id: "action.complete",
        handoff_id: "handoff.crm_create_lead",
        measurement_label_ids: ["measurement.complete"]
      }
    ),
    scenario(
      "scenario.clear.voice.1",
      "Clear voice lead",
      "voice",
      ["clear_complete"],
      undefined,
      ["source.summary.2"],
      "Caller names Raman Institute, studio, and 1500 GBP monthly.",
      {
        university_id: "university.raman",
        room_type_id: "room.studio",
        budget_rule_id: "budget.monthly_gbp",
        action_id: "action.complete",
        handoff_id: "handoff.crm_create_lead",
        measurement_label_ids: ["measurement.complete"]
      }
    ),
    scenario(
      "scenario.vague.chat.1",
      "Vague university chat",
      "chat",
      ["vague_university"],
      "parity.vague_university.1",
      ["source.summary.1"],
      "Student says Descartes without full campus detail.",
      {
        university_id: "university.descartes",
        action_id: "action.ask_university",
        ambiguous_input_id: "ambiguous.descartes",
        measurement_label_ids: ["measurement.vague_university"]
      }
    ),
    scenario(
      "scenario.vague.voice.1",
      "Vague university voice",
      "voice",
      ["vague_university"],
      "parity.vague_university.1",
      ["source.summary.2"],
      "Caller says Descartes but does not confirm campus.",
      {
        university_id: "university.descartes",
        action_id: "action.ask_university",
        ambiguous_input_id: "ambiguous.descartes",
        measurement_label_ids: ["measurement.vague_university"]
      }
    ),
    scenario(
      "scenario.misspelled_non_english.chat.1",
      "Misspelled accented university",
      "chat",
      ["misspelled_university", "non_english_or_accented"],
      undefined,
      ["source.summary.1"],
      "Student writes Descartz and includes an accented pronunciation summary.",
      {
        university_id: "university.descartes",
        action_id: "action.ask_university",
        measurement_label_ids: ["measurement.vague_university"]
      }
    ),
    scenario(
      "scenario.campus.chat.1",
      "Campus ambiguity",
      "chat",
      ["campus_ambiguity"],
      undefined,
      ["source.summary.1"],
      "Student says city campus without university name.",
      {
        action_id: "action.ask_university",
        ambiguous_input_id: "ambiguous.city_campus",
        measurement_label_ids: ["measurement.vague_university"]
      }
    ),
    scenario(
      "scenario.multiple.chat.1",
      "Multiple universities",
      "chat",
      ["multiple_universities"],
      undefined,
      ["source.summary.1"],
      "Student says Descartes or Raman may work.",
      {
        action_id: "action.human_fallback",
        measurement_label_ids: ["measurement.human_fallback"]
      }
    ),
    scenario(
      "scenario.unknown.voice.1",
      "Unknown university",
      "voice",
      ["unknown_university"],
      undefined,
      ["source.summary.2"],
      "Caller names an unknown college.",
      {
        action_id: "action.human_fallback",
        measurement_label_ids: ["measurement.human_fallback"]
      }
    ),
    scenario(
      "scenario.missing_room.chat.1",
      "Missing room chat",
      "chat",
      ["missing_room_type"],
      "parity.missing_room_type.1",
      ["source.summary.1"],
      "Student gives university and budget but no room type.",
      {
        university_id: "university.descartes",
        budget_rule_id: "budget.monthly_gbp",
        action_id: "action.ask_room_type",
        measurement_label_ids: ["measurement.missing_required_field"]
      }
    ),
    scenario(
      "scenario.missing_room.voice.1",
      "Missing room voice",
      "voice",
      ["missing_room_type"],
      "parity.missing_room_type.1",
      ["source.summary.2"],
      "Caller gives university and budget but no room type.",
      {
        university_id: "university.descartes",
        budget_rule_id: "budget.monthly_gbp",
        action_id: "action.ask_room_type",
        measurement_label_ids: ["measurement.missing_required_field"]
      }
    ),
    scenario(
      "scenario.room_synonym.chat.1",
      "Room synonym",
      "chat",
      ["room_type_synonym"],
      undefined,
      ["source.summary.1"],
      "Student asks for a self-contained studio.",
      {
        room_type_id: "room.studio",
        action_id: "action.complete",
        measurement_label_ids: ["measurement.complete"]
      }
    ),
    scenario(
      "scenario.missing_budget.chat.1",
      "Missing budget",
      "chat",
      ["missing_budget"],
      undefined,
      ["source.summary.1"],
      "Student gives university and room type but no budget.",
      {
        university_id: "university.raman",
        room_type_id: "room.ensuite",
        action_id: "action.ask_budget",
        measurement_label_ids: ["measurement.missing_required_field"]
      }
    ),
    scenario(
      "scenario.invalid_budget.chat.1",
      "Invalid budget chat",
      "chat",
      ["invalid_budget"],
      "parity.invalid_budget.1",
      ["source.summary.1"],
      "Student says 1200 but not currency or period.",
      {
        budget_rule_id: "budget.period_unclear",
        action_id: "action.ask_budget",
        measurement_label_ids: ["measurement.invalid_budget"]
      }
    ),
    scenario(
      "scenario.invalid_budget.voice.1",
      "Invalid budget voice",
      "voice",
      ["invalid_budget"],
      "parity.invalid_budget.1",
      ["source.summary.2"],
      "Caller says budget is fifteen hundred without period.",
      {
        budget_rule_id: "budget.period_unclear",
        action_id: "action.ask_budget",
        measurement_label_ids: ["measurement.invalid_budget"]
      }
    ),
    scenario(
      "scenario.third_party.voice.1",
      "Parent calling",
      "voice",
      ["third_party_contact"],
      undefined,
      ["source.summary.2"],
      "Parent calls for student and needs verification.",
      {
        action_id: "action.human_fallback",
        handoff_id: "handoff.crm_create_lead",
        measurement_label_ids: ["measurement.human_fallback"]
      }
    ),
    scenario(
      "scenario.abandoned.chat.1",
      "Abandoned flow",
      "chat",
      ["abandoned_flow"],
      undefined,
      ["source.summary.1"],
      "Student leaves before room type and budget.",
      {
        action_id: "action.follow_up",
        measurement_label_ids: ["measurement.missing_required_field"]
      }
    ),
    scenario(
      "scenario.duplicate.chat.1",
      "Duplicate chat lead",
      "chat",
      ["duplicate_lead"],
      "parity.duplicate_lead.1",
      ["source.summary.3"],
      "Student repeats a prior inquiry.",
      {
        university_id: "university.descartes",
        action_id: "action.human_fallback",
        handoff_id: "handoff.crm_merge_duplicate",
        measurement_label_ids: ["measurement.duplicate_or_conflict"]
      }
    ),
    scenario(
      "scenario.duplicate.voice.1",
      "Duplicate voice lead",
      "voice",
      ["duplicate_lead"],
      "parity.duplicate_lead.1",
      ["source.summary.3"],
      "Caller repeats a prior inquiry.",
      {
        university_id: "university.descartes",
        action_id: "action.human_fallback",
        handoff_id: "handoff.crm_merge_duplicate",
        measurement_label_ids: ["measurement.duplicate_or_conflict"]
      }
    ),
    scenario(
      "scenario.conflict.chat.1",
      "Conflicting facts chat",
      "chat",
      ["conflicting_facts_across_turns", "human_fallback"],
      "parity.conflicting_facts.1",
      ["source.summary.3"],
      "Student changes university and budget across turns.",
      {
        action_id: "action.human_fallback",
        measurement_label_ids: ["measurement.duplicate_or_conflict", "measurement.human_fallback"]
      }
    ),
    scenario(
      "scenario.conflict.voice.1",
      "Conflicting facts voice",
      "voice",
      ["conflicting_facts_across_turns", "human_fallback"],
      "parity.conflicting_facts.1",
      ["source.summary.3"],
      "Caller changes university and budget across turns.",
      {
        action_id: "action.human_fallback",
        measurement_label_ids: ["measurement.duplicate_or_conflict", "measurement.human_fallback"]
      }
    )
  ]
};

function scenario(
  id: string,
  title: string,
  channel: "chat" | "voice",
  class_tags: string[],
  parity_group_id: string | undefined,
  source_summary_ids: string[],
  input_summary: string,
  expected: Record<string, unknown>
): ScenarioFixture {
  return {
    id,
    title,
    channel,
    class_tags,
    ...(parity_group_id ? { parity_group_id } : {}),
    source_summary_ids,
    input_summary,
    expected: {
      field_ids: ["field.university", "field.room_type", "field.budget_range"],
      ...expected
    }
  };
}

function approvalWithHashes(hashes: Record<string, string>): string {
  return `# Approval

Rollout status: artifact_draft
Approval state: draft

## Content Lock

| File | SHA-256 | Review status | Reviewer | Notes |
|---|---|---|---|---|
| README.md | ${hashes["README.md"]} | draft | SkillLayer | synthetic fixture |
| current_flow_audit.md | ${hashes["current_flow_audit.md"]} | draft | SkillLayer | synthetic fixture |
| skill_contract.json | ${hashes["skill_contract.json"]} | draft | SkillLayer | synthetic fixture |
| scenarios.json | ${hashes["scenarios.json"]} | draft | SkillLayer | synthetic fixture |
| approval.md | ${hashes["approval.md"]} | draft | SkillLayer | synthetic fixture |

## PII Checklist

- Raw student names: absent
- Email-like values: absent
- Phone-like values: absent
- CRM IDs: absent
- Source evidence excerpts: absent

## Day 0 Readout

Owner: SkillLayer synthetic fixture
Metric: incomplete qualification rate
Window: synthetic
Numerator: 0
Denominator: 20
Target: reduce unresolved qualification drift before implementation handoff
`;
}

export type FixtureFile = {
  path: string;
  contents: string;
};

type FixturePackTexts = {
  readme: string;
  audit: string;
  contractText: string;
  scenarioText: string;
};

function buildFixturePackFiles(root: string, texts: FixturePackTexts): FixtureFile[] {
  const provisionalApproval = approvalWithHashes({
    "README.md": sha256NormalizedText(texts.readme),
    "current_flow_audit.md": sha256NormalizedText(texts.audit),
    "skill_contract.json": sha256NormalizedText(texts.contractText),
    "scenarios.json": sha256NormalizedText(texts.scenarioText),
    "approval.md": "sha256:0000000000000000000000000000000000000000000000000000000000000000"
  });
  const finalApproval = approvalWithHashes({
    "README.md": sha256NormalizedText(texts.readme),
    "current_flow_audit.md": sha256NormalizedText(texts.audit),
    "skill_contract.json": sha256NormalizedText(texts.contractText),
    "scenarios.json": sha256NormalizedText(texts.scenarioText),
    "approval.md": sha256ApprovalSelfHash(provisionalApproval)
  });

  return [
    { path: join(root, "README.md"), contents: texts.readme },
    { path: join(root, "current_flow_audit.md"), contents: texts.audit },
    { path: join(root, "skill_contract.json"), contents: texts.contractText },
    { path: join(root, "scenarios.json"), contents: texts.scenarioText },
    { path: join(root, "approval.md"), contents: finalApproval }
  ];
}

export function buildLeadQualificationFixtureFiles(): FixtureFile[] {
  const contractText = `${JSON.stringify(contract, null, 2)}\n`;
  const scenarioText = `${JSON.stringify(scenarios, null, 2)}\n`;
  const badReferenceScenarios = {
    ...scenarios,
    scenarios: scenarios.scenarios.map((item, index) =>
      index === 2 ? { ...item, expected: { ...item.expected, action_id: "action.missing" } } : item
    )
  };
  const badReferenceScenarioText = `${JSON.stringify(
    badReferenceScenarios,
    null,
    2
  )}\n`;

  return [
    ...buildFixturePackFiles(validRoot, { readme, audit, contractText, scenarioText }),
    ...buildFixturePackFiles("fixtures/lead-qualification/invalid/pii", {
      readme: "Contact test.student@example.com for details.\n",
      audit,
      contractText,
      scenarioText
    }),
    ...buildFixturePackFiles("fixtures/lead-qualification/invalid/bad-reference", {
      readme,
      audit,
      contractText,
      scenarioText: badReferenceScenarioText
    })
  ];
}

export async function writeLeadQualificationFixtures(root = "."): Promise<void> {
  for (const fixture of buildLeadQualificationFixtureFiles()) {
    const path = join(root, fixture.path);
    await mkdir(dirname(path), { recursive: true });
    await writeFile(path, fixture.contents);
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  await writeLeadQualificationFixtures();
}
