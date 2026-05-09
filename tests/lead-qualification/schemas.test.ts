import { describe, expect, it } from "vitest";
import {
  checkIds,
  collectContractIds,
  errorCodes,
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

describe("lead qualification contract schemas", () => {
  it("parses the v0.1 skill contract and exposes canonical ID sets", () => {
    const parsed = parseSkillContract(contract);
    const ids = collectContractIds(parsed);
    expect(ids.actions.has("action.ask_university")).toBe(true);
    expect(ids.universities.has("university.descartes")).toBe(true);
    expect(ids.measurement_labels.has("measurement.vague_university")).toBe(true);
  });

  it("parses scenario metadata needed for matrix and parity checks", () => {
    const parsed = parseScenarioSet({
      schema_version: "lead_qualification_scenarios.v0.1",
      scenarios: [
        {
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
        }
      ]
    });

    expect(parsed.scenarios[0]?.channel).toBe("chat");
    expect(parsed.scenarios[0]?.class_tags).toEqual(["vague_university"]);
  });

  it("keeps closed registries for report stability", () => {
    expect(errorCodes).toContain("UnknownCanonicalReference");
    expect(errorCodes).toContain("UnsafeCustomerData");
    expect(checkIds).toContain("canonical_references");
    expect(checkIds).toContain("pii_scan");
    expect(scenarioClassTags).toContain("conflicting_facts_across_turns");
  });
});
