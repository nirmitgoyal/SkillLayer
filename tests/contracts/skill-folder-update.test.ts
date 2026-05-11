import { describe, expect, it } from "vitest";
import { ZodError } from "zod";
import {
  downstreamSurfaceLabels,
  parseSkillFolderUpdate,
  skillFolderUpdateSchemaVersion,
  toImpactReviewInput
} from "../../packages/contracts/src/index.js";
import { parseImpactReview } from "../../src/impact-review/index.js";

const folderFiles = {
  "README.md": "# Lead Qualification\n",
  "current_flow_audit.md": "# Current flow\n",
  "skill_contract.json": JSON.stringify({
    schema_version: "lead_qualification_skill_contract.v0.1",
    skill_version: "lead_qualification_skill.v0.1",
    fields: [{ id: "budget", label: "Budget", required: true }],
    universities: [{ id: "uni.leeds", display_name: "Leeds", aliases: [] }],
    room_types: [{ id: "room.studio", label: "Studio" }],
    budget_rules: [{ id: "budget.monthly_gbp", label: "Monthly GBP budget" }],
    actions: [{ id: "action.qualify", label: "Qualify", type: "complete" }],
    handoffs: [{ id: "handoff.sales", label: "Sales handoff", owner: "Sales" }],
    ambiguous_inputs: [],
    measurement_labels: [{ id: "measure.qualified", label: "Qualified" }]
  }),
  "scenarios.json": JSON.stringify({
    schema_version: "lead_qualification_scenarios.v0.1",
    scenarios: []
  }),
  "approval.md": "# Approval\n"
};

const validUpdate = {
  schema_version: skillFolderUpdateSchemaVersion,
  org_id: "org.synthetic",
  review_id: "review.budget.2026-05-11",
  folder_label: "Lead_Qualification_Skill",
  source_summary: {
    source_summary_id: "source.summary.budget.2026-05-11",
    source_system: "CRM",
    change_kind: "budget_rule_update",
    received_at: "2026-05-11T04:00:00.000Z",
    affected_business_area: "lead_qualification",
    sanitized_reason: "Accommodation budget rule changed upstream"
  },
  previous_hash: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  update_hash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  files: folderFiles,
  changed_files: ["skill_contract.json", "scenarios.json"],
  mapping: {
    state: "mapped_with_warnings",
    affected_rule_ids: ["budget.monthly_gbp"],
    warnings: ["missing_edge_case"]
  },
  coverage: {
    chat_surface: "incomplete",
    voice_surface: "incomplete"
  }
};

const scenarioEvidence = [
  {
    scenario_id: "scenario.budget.chat.1",
    title: "Budget change chat coverage",
    state: "affected_review_required",
    reason: "References budget.monthly_gbp after the upstream budget rule update"
  }
] as const;

const unsafeContractTexts = [
  "raw before value",
  "raw payload",
  "sync to n8n",
  "write to ElevenLabs",
  "assign owner",
  "due date",
  "verified live"
] as const;

describe("skill_folder_update.v0", () => {
  it("parses the app input package and adapts it to the impact read model input", () => {
    const parsed = parseSkillFolderUpdate(validUpdate);
    const impactInput = toImpactReviewInput(parsed);

    expect(parsed.files["approval.md"]).toContain("# Approval");
    expect(impactInput.schema_version).toBe("skilllayer_impact_review.v0.1");
    expect(impactInput.folder.files).toEqual([
      "README.md",
      "current_flow_audit.md",
      "skill_contract.json",
      "scenarios.json",
      "approval.md"
    ]);
  });

  it("keeps sanitized source summary unchanged in the adapter", () => {
    const parsed = parseSkillFolderUpdate(validUpdate);
    const impactInput = toImpactReviewInput(parsed);

    expect(impactInput.source_summary).toEqual(validUpdate.source_summary);
  });

  it("builds affected rule rows from mapped rule IDs", () => {
    const parsed = parseSkillFolderUpdate(validUpdate);
    const impactInput = toImpactReviewInput(parsed);

    expect(impactInput.mapping.affected_rule_ids).toEqual(["budget.monthly_gbp"]);
    expect(impactInput.affected_rules).toEqual([
      {
        rule_id: "budget.monthly_gbp",
        label: "budget.monthly_gbp",
        state: "mapped_with_warnings"
      }
    ]);
  });

  it("provides a placeholder scenario when the update has no scenario evidence", () => {
    const parsed = parseSkillFolderUpdate(validUpdate);
    const impactInput = toImpactReviewInput(parsed);

    expect(impactInput.affected_scenarios).toEqual([
      {
        scenario_id: "scenario.placeholder.no_evidence",
        title: "No scenario evidence provided",
        state: "not_affected",
        reason: "Update has no scenario evidence"
      }
    ]);
  });

  it("produces legacy-parser-valid output even when no scenario evidence is present", () => {
    const parsed = parseSkillFolderUpdate(validUpdate);
    const impactInput = toImpactReviewInput(parsed);

    const legacyParsed = parseImpactReview(impactInput);
    expect(legacyParsed.affected_scenarios).toHaveLength(1);
    expect(legacyParsed.affected_scenarios[0]!.scenario_id).toBe("scenario.placeholder.no_evidence");
  });

  it("adapts scenario evidence into legacy-parser-valid affected scenarios", () => {
    const parsed = parseSkillFolderUpdate({
      ...validUpdate,
      scenario_evidence: scenarioEvidence
    });
    const impactInput = toImpactReviewInput(parsed);

    expect(impactInput.affected_scenarios).toEqual(scenarioEvidence);
    expect(parseImpactReview(impactInput).affected_scenarios).toEqual(scenarioEvidence);
  });

  it("marks incomplete downstream coverage as missing scenario coverage", () => {
    const parsed = parseSkillFolderUpdate(validUpdate);
    const impactInput = toImpactReviewInput(parsed);

    expect(impactInput.validation).toEqual({
      status: "failed",
      blocking_codes: ["MissingScenarioCoverage"],
      content_hash_status: "fresh"
    });
  });

  it("rejects raw CRM fields and raw before-after values", () => {
    expect(() =>
      parseSkillFolderUpdate({
        ...validUpdate,
        source_summary: {
          ...validUpdate.source_summary,
          crm_record_id: "crm.lead.123456",
          raw_before_value: "850",
          raw_after_value: "900"
        }
      })
    ).toThrow();
  });

  it.each(unsafeContractTexts)("rejects unsafe sanitized source summary text: %s", (unsafeText) => {
    expect(() =>
      parseSkillFolderUpdate({
        ...validUpdate,
        source_summary: {
          ...validUpdate.source_summary,
          sanitized_reason: unsafeText
        }
      })
    ).toThrow(/forbidden downstream copy/);
  });

  it("rejects unsafe scenario evidence title and reason text", () => {
    expect(() =>
      parseSkillFolderUpdate({
        ...validUpdate,
        scenario_evidence: [
          {
            ...scenarioEvidence[0],
            title: "sync to n8n"
          }
        ]
      })
    ).toThrow(/forbidden downstream copy/);

    expect(() =>
      parseSkillFolderUpdate({
        ...validUpdate,
        scenario_evidence: [
          {
            ...scenarioEvidence[0],
            reason: "write to ElevenLabs"
          }
        ]
      })
    ).toThrow(/forbidden downstream copy/);
  });

  it("rejects missing required folder files", () => {
    const { "approval.md": _approval, ...files } = folderFiles;

    expect(() => parseSkillFolderUpdate({ ...validUpdate, files })).toThrow();
  });

  it("rejects duplicate changed files", () => {
    expect(() =>
      parseSkillFolderUpdate({
        ...validUpdate,
        changed_files: ["skill_contract.json", "scenarios.json", "skill_contract.json"]
      })
    ).toThrow();
  });

  it("rejects duplicate scenario evidence IDs", () => {
    expect(() =>
      parseSkillFolderUpdate({
        ...validUpdate,
        scenario_evidence: [scenarioEvidence[0], scenarioEvidence[0]]
      })
    ).toThrow();
  });

  it("exposes only UI-safe downstream labels", () => {
    expect(downstreamSurfaceLabels).toEqual({
      chat_surface: "Chat surface",
      voice_surface: "Voice surface"
    });
    expect(JSON.stringify(downstreamSurfaceLabels).toLowerCase()).not.toContain("n8n");
    expect(JSON.stringify(downstreamSurfaceLabels).toLowerCase()).not.toContain("elevenlabs");
  });
});
