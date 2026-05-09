import { describe, expect, it } from "vitest";
import {
  checkIds,
  collectContractIds,
  errorCodes,
  exitCodes,
  findDuplicateIds,
  parseScenarioSet,
  parseSkillContract,
  scenarioClassTags
} from "../../src/lead-qualification/index.js";

const contract = {
  schema_version: "lead_qualification_skill_contract.v0.1",
  skill_version: "lead_qualification_skill.v0.1",
  fields: [{ id: "field.university", label: "University", required: true }],
  universities: [{ id: "university.descartes", display_name: "Descartes University", aliases: ["Descartes"] }],
  room_types: [{ id: "room.ensuite", label: "Ensuite" }],
  budget_rules: [{ id: "budget.monthly_gbp", label: "Monthly GBP budget" }],
  actions: [{ id: "action.ask_university", label: "Ask for full university name", type: "clarification" }],
  handoffs: [{ id: "handoff.crm_create_lead", label: "Create CRM lead", owner: "sales" }],
  ambiguous_inputs: [{ id: "ambiguous.descartes", input: "Descartes", clarification_action_id: "action.ask_university" }],
  measurement_labels: [{ id: "measurement.vague_university", label: "Vague university" }]
};

const scenario = {
  id: "scenario.vague.chat",
  title: "Vague university chat example",
  channel: "chat",
  class_tags: ["vague_university"],
  parity_group_id: "parity.vague_university.1",
  source_summary_ids: ["source.summary.1"],
  input_summary: "Student says Descartes without a campus.",
  expected: {
    field_ids: ["field.university"],
    university_id: "university.descartes",
    action_id: "action.ask_university",
    measurement_label_ids: ["measurement.vague_university"]
  }
};

const scenarioSet = {
  schema_version: "lead_qualification_scenarios.v0.1",
  scenarios: [scenario]
};

function expectNoDuplicates(values: readonly string[]): void {
  expect(new Set(values).size).toBe(values.length);
}

describe("lead qualification contract schemas", () => {
  it("parses the v0.1 skill contract and exposes canonical ID sets", () => {
    const parsed = parseSkillContract(contract);
    const ids = collectContractIds(parsed);
    expect(ids.actions.has("action.ask_university")).toBe(true);
    expect(ids.universities.has("university.descartes")).toBe(true);
    expect(ids.measurement_labels.has("measurement.vague_university")).toBe(true);
  });

  it("defaults omitted ambiguous inputs to an empty registry", () => {
    const contractWithoutAmbiguousInputs = { ...contract } as Record<string, unknown>;
    delete contractWithoutAmbiguousInputs.ambiguous_inputs;

    const parsed = parseSkillContract(contractWithoutAmbiguousInputs);

    expect(parsed.ambiguous_inputs).toEqual([]);
  });

  it("parses scenario metadata needed for matrix and parity checks", () => {
    const parsed = parseScenarioSet(scenarioSet);

    expect(parsed.scenarios[0]?.channel).toBe("chat");
    expect(parsed.scenarios[0]?.class_tags).toEqual(["vague_university"]);
  });

  it("rejects extra keys in strict contract and scenario schemas", () => {
    expect(() => parseSkillContract({ ...contract, unexpected: true })).toThrow();
    expect(() =>
      parseSkillContract({
        ...contract,
        fields: [{ id: "field.university", label: "University", required: true, unexpected: true }]
      })
    ).toThrow();
    expect(() => parseScenarioSet({ ...scenarioSet, unexpected: true })).toThrow();
    expect(() => parseScenarioSet({ ...scenarioSet, scenarios: [{ ...scenario, unexpected: true }] })).toThrow();
  });

  it("rejects unlocked schema versions", () => {
    expect(() => parseSkillContract({ ...contract, schema_version: "lead_qualification_skill_contract.v0.2" })).toThrow();
    expect(() => parseScenarioSet({ ...scenarioSet, schema_version: "lead_qualification_scenarios.v0.2" })).toThrow();
  });

  it("rejects invalid scenario channels", () => {
    expect(() => parseScenarioSet({ ...scenarioSet, scenarios: [{ ...scenario, channel: "email" }] })).toThrow();
  });

  it("rejects invalid scenario class tags", () => {
    expect(() => parseScenarioSet({ ...scenarioSet, scenarios: [{ ...scenario, class_tags: ["unsupported"] }] })).toThrow();
  });

  it.each([
    ["fields", { ...contract, fields: [] }],
    ["universities", { ...contract, universities: [] }],
    ["room_types", { ...contract, room_types: [] }],
    ["budget_rules", { ...contract, budget_rules: [] }],
    ["actions", { ...contract, actions: [] }],
    ["handoffs", { ...contract, handoffs: [] }],
    ["measurement_labels", { ...contract, measurement_labels: [] }]
  ] satisfies Array<[string, unknown]>)("rejects empty contract array: %s", (_name, input) => {
    expect(() => parseSkillContract(input)).toThrow();
  });

  it.each([
    ["scenarios", { ...scenarioSet, scenarios: [] }],
    ["class_tags", { ...scenarioSet, scenarios: [{ ...scenario, class_tags: [] }] }],
    ["source_summary_ids", { ...scenarioSet, scenarios: [{ ...scenario, source_summary_ids: [] }] }],
    ["expected.field_ids", { ...scenarioSet, scenarios: [{ ...scenario, expected: { ...scenario.expected, field_ids: [] } }] }],
    [
      "expected.measurement_label_ids",
      { ...scenarioSet, scenarios: [{ ...scenario, expected: { ...scenario.expected, measurement_label_ids: [] } }] }
    ]
  ] satisfies Array<[string, unknown]>)("rejects empty scenario array: %s", (_name, input) => {
    expect(() => parseScenarioSet(input)).toThrow();
  });

  it("rejects more than 24 scenarios", () => {
    expect(() =>
      parseScenarioSet({
        ...scenarioSet,
        scenarios: Array.from({ length: 25 }, (_item, index) => ({
          ...scenario,
          id: `scenario.too_many.${index}`
        }))
      })
    ).toThrow();
  });

  it("keeps closed registries for report stability", () => {
    expect(errorCodes).toContain("UnknownCanonicalReference");
    expect(errorCodes).toContain("UnsafeCustomerData");
    expect(checkIds).toContain("canonical_references");
    expect(checkIds).toContain("pii_scan");
    expect(scenarioClassTags).toContain("conflicting_facts_across_turns");
  });

  it("keeps registry values deterministic and unique", () => {
    expect(exitCodes).toEqual({
      passed: 0,
      validationFailed: 1,
      usageError: 2,
      internalError: 3
    });
    expectNoDuplicates(errorCodes);
    expectNoDuplicates(checkIds);
    expectNoDuplicates(scenarioClassTags);
  });

  it("reports duplicate IDs once in sorted order", () => {
    expect(
      findDuplicateIds([
        { id: "measurement.z" },
        { id: "measurement.a" },
        { id: "measurement.z" },
        { id: "measurement.b" },
        { id: "measurement.a" },
        { id: "measurement.a" }
      ])
    ).toEqual(["measurement.a", "measurement.z"]);
  });
});
