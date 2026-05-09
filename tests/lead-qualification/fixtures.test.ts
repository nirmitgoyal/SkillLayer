import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import {
  collectContractIds,
  parseScenarioSet,
  parseSkillContract,
  scanTextForUnsafeCustomerData,
  scenarioClassTags,
  sha256ApprovalSelfHash,
  sha256NormalizedText,
  type ScenarioClassTag,
  type ScenarioSet,
  type SkillContract
} from "../../src/lead-qualification/index.js";
import { writeLeadQualificationFixtures } from "../../scripts/dev/write-lead-qualification-fixtures.js";

const validRoot = "fixtures/lead-qualification/valid";
const validFixtureFiles = ["README.md", "current_flow_audit.md", "skill_contract.json", "scenarios.json", "approval.md"] as const;
const invalidRoots = ["fixtures/lead-qualification/invalid/pii", "fixtures/lead-qualification/invalid/bad-reference"] as const;
const allFixtureFiles = [
  ...validFixtureFiles.map((file) => join(validRoot, file)),
  ...invalidRoots.flatMap((root) => validFixtureFiles.map((file) => join(root, file)))
];

const plannedClassCoverage = {
  clear_complete: 2,
  vague_university: 2,
  misspelled_university: 1,
  campus_ambiguity: 1,
  multiple_universities: 1,
  unknown_university: 1,
  missing_room_type: 2,
  room_type_synonym: 1,
  missing_budget: 1,
  invalid_budget: 2,
  third_party_contact: 1,
  non_english_or_accented: 1,
  abandoned_flow: 1,
  duplicate_lead: 2,
  conflicting_facts_across_turns: 2,
  human_fallback: 2
} satisfies Record<ScenarioClassTag, number>;

const requiredParityClasses = [
  "vague_university",
  "missing_room_type",
  "invalid_budget",
  "duplicate_lead",
  "conflicting_facts_across_turns",
  "human_fallback"
] satisfies ScenarioClassTag[];

let tempRoots: string[] = [];

afterEach(() => {
  for (const root of tempRoots) {
    rmSync(root, { recursive: true, force: true });
  }
  tempRoots = [];
});

function readText(path: string): string {
  return readFileSync(path, "utf8");
}

function readValidFixture(file: (typeof validFixtureFiles)[number]): string {
  return readText(join(validRoot, file));
}

function readContract(): SkillContract {
  return parseSkillContract(JSON.parse(readValidFixture("skill_contract.json")));
}

function readScenarios(path = join(validRoot, "scenarios.json")): ScenarioSet {
  return parseScenarioSet(JSON.parse(readText(path)));
}

function parseContentLockRows(markdown: string): Map<(typeof validFixtureFiles)[number], string> {
  const rows = new Map<(typeof validFixtureFiles)[number], string>();

  for (const line of markdown.split("\n")) {
    const cells = line.split("|").map((cell) => cell.trim());
    const file = cells[1];
    const hash = cells[2];
    if (!file || !hash || !hash.startsWith("sha256:")) {
      continue;
    }
    if (validFixtureFiles.includes(file as (typeof validFixtureFiles)[number])) {
      rows.set(file as (typeof validFixtureFiles)[number], hash);
    }
  }

  return rows;
}

function collectUnknownScenarioReferences(contract: SkillContract, scenarioSet: ScenarioSet): string[] {
  const ids = collectContractIds(contract);
  const unknown: string[] = [];

  for (const [index, scenario] of scenarioSet.scenarios.entries()) {
    for (const [fieldIndex, fieldId] of scenario.expected.field_ids.entries()) {
      pushUnknown(unknown, ids.fields, fieldId, `scenarios[${index}].expected.field_ids[${fieldIndex}]`);
    }
    pushOptionalUnknown(unknown, ids.universities, scenario.expected.university_id, `scenarios[${index}].expected.university_id`);
    pushOptionalUnknown(unknown, ids.room_types, scenario.expected.room_type_id, `scenarios[${index}].expected.room_type_id`);
    pushOptionalUnknown(unknown, ids.budget_rules, scenario.expected.budget_rule_id, `scenarios[${index}].expected.budget_rule_id`);
    pushOptionalUnknown(unknown, ids.handoffs, scenario.expected.handoff_id, `scenarios[${index}].expected.handoff_id`);
    pushOptionalUnknown(unknown, ids.ambiguous_inputs, scenario.expected.ambiguous_input_id, `scenarios[${index}].expected.ambiguous_input_id`);
    pushUnknown(unknown, ids.actions, scenario.expected.action_id, `scenarios[${index}].expected.action_id`);

    for (const [labelIndex, labelId] of scenario.expected.measurement_label_ids.entries()) {
      pushUnknown(unknown, ids.measurement_labels, labelId, `scenarios[${index}].expected.measurement_label_ids[${labelIndex}]`);
    }
  }

  return unknown.sort();
}

function pushOptionalUnknown(unknown: string[], known: Set<string>, value: string | undefined, path: string): void {
  if (value) {
    pushUnknown(unknown, known, value, path);
  }
}

function pushUnknown(unknown: string[], known: Set<string>, value: string, path: string): void {
  if (!known.has(value)) {
    unknown.push(`${path}:${value}`);
  }
}

function collectMissingSourceSummaryIds(scenarioSet: ScenarioSet, auditText: string): string[] {
  const sourceSummaryIds = collectSourceSummaryIds(auditText);
  const missing = new Set<string>();

  for (const scenario of scenarioSet.scenarios) {
    for (const sourceSummaryId of scenario.source_summary_ids) {
      if (!sourceSummaryIds.has(sourceSummaryId)) {
        missing.add(sourceSummaryId);
      }
    }
  }

  return [...missing].sort();
}

function collectSourceSummaryIds(auditText: string): Set<string> {
  const ids = new Set<string>();
  const safeIdPattern = /^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$/;

  for (const line of auditText.split(/\r\n|\n|\r/)) {
    const cells = line.split("|").map((cell) => cell.trim());
    const firstColumn = cells[1];
    if (firstColumn && safeIdPattern.test(firstColumn)) {
      ids.add(firstColumn);
    }
  }

  return ids;
}

function textForUnsafeDataScan(file: (typeof validFixtureFiles)[number]): string {
  const text = readValidFixture(file);
  if (file !== "approval.md") {
    return text;
  }
  return text.replace(/sha256:[a-f0-9]{64}/g, "sha256:<content-lock-hash>");
}

describe("synthetic lead qualification fixtures", () => {
  it("keeps committed fixtures in sync with the deterministic writer", async () => {
    const tempRoot = mkdtempSync(join(tmpdir(), "lead-qualification-fixtures-"));
    tempRoots.push(tempRoot);

    await writeLeadQualificationFixtures(tempRoot);

    for (const fixturePath of allFixtureFiles) {
      expect(readText(join(tempRoot, fixturePath))).toBe(readText(fixturePath));
    }
  });

  it("commits a parseable lead qualification fixture set", () => {
    const contract = readContract();
    const scenarios = readScenarios();

    expect(contract.skill_version).toBe("lead_qualification_skill.v0.1");
    expect(scenarios.scenarios).toHaveLength(20);
  });

  it("keeps approval content-lock hashes aligned with current fixture files", () => {
    const approval = readValidFixture("approval.md");
    const contentLockRows = parseContentLockRows(approval);

    expect([...contentLockRows.keys()].sort()).toEqual([...validFixtureFiles].sort());
    for (const file of validFixtureFiles) {
      const actualHash = file === "approval.md" ? sha256ApprovalSelfHash(approval) : sha256NormalizedText(readValidFixture(file));
      expect(contentLockRows.get(file)).toBe(actualHash);
    }
  });

  it("keeps valid fixtures free of unsafe customer-data patterns", () => {
    for (const file of validFixtureFiles) {
      expect(scanTextForUnsafeCustomerData(file, textForUnsafeDataScan(file))).toEqual([]);
    }
  });

  it("resolves every valid scenario expected ID against the contract registries", () => {
    expect(collectUnknownScenarioReferences(readContract(), readScenarios())).toEqual([]);
  });

  it("references only source summaries recorded in the current flow audit", () => {
    expect(collectMissingSourceSummaryIds(readScenarios(), readValidFixture("current_flow_audit.md"))).toEqual([]);
  });

  it("covers the planned sanitized scenario class matrix", () => {
    expect(Object.keys(plannedClassCoverage).sort()).toEqual([...scenarioClassTags].sort());

    const scenarios = readScenarios();
    for (const [classTag, minimum] of Object.entries(plannedClassCoverage)) {
      const actual = scenarios.scenarios.filter((scenario) => scenario.class_tags.includes(classTag as ScenarioClassTag)).length;
      expect(actual).toBeGreaterThanOrEqual(minimum);
    }
  });

  it("keeps required parity groups as one chat scenario plus one voice scenario", () => {
    const scenarios = readScenarios();
    const scenariosByParityGroup = new Map<string, ScenarioSet["scenarios"]>();

    for (const scenario of scenarios.scenarios) {
      if (!scenario.parity_group_id) {
        continue;
      }
      const group = scenariosByParityGroup.get(scenario.parity_group_id) ?? [];
      group.push(scenario);
      scenariosByParityGroup.set(scenario.parity_group_id, group);
    }

    for (const [parityGroupId, groupScenarios] of scenariosByParityGroup) {
      expect(parityGroupId).toMatch(/^parity\./);
      expect(groupScenarios).toHaveLength(2);
      expect(groupScenarios.map((scenario) => scenario.channel).sort()).toEqual(["chat", "voice"]);
    }

    for (const classTag of requiredParityClasses) {
      const classScenarios = scenarios.scenarios.filter((scenario) => scenario.class_tags.includes(classTag));
      expect(classScenarios).toHaveLength(2);
      expect(classScenarios.every((scenario) => scenario.parity_group_id)).toBe(true);
      expect(new Set(classScenarios.map((scenario) => scenario.parity_group_id)).size).toBe(1);
      expect(classScenarios.map((scenario) => scenario.channel).sort()).toEqual(["chat", "voice"]);
    }
  });

  it("keeps the bad-reference invalid fixture focused on the missing action ID", () => {
    const badReferenceScenarios = readScenarios("fixtures/lead-qualification/invalid/bad-reference/scenarios.json");

    expect(collectMissingSourceSummaryIds(badReferenceScenarios, readValidFixture("current_flow_audit.md"))).toEqual([]);
    expect(collectUnknownScenarioReferences(readContract(), badReferenceScenarios)).toEqual([
      "scenarios[2].expected.action_id:action.missing"
    ]);
  });
});
