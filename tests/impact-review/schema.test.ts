import { describe, expect, it } from "vitest";
import {
  approvalStates,
  contentHashStatuses,
  handoffTargets,
  handoffTargetStates,
  impactReviewBlockingCodes,
  impactValidationStatuses,
  mappingStates,
  parseImpactReview,
  scenarioReviewStates
} from "../../src/impact-review/index.js";

const validImpactReview = {
  schema_version: "skilllayer_impact_review.v0.1",
  source_summary: {
    source_summary_id: "source.summary.2026-05-10-budget-rules",
    source_system: "CRM",
    change_kind: "budget_rule_update",
    received_at: "2026-05-10T07:05:18Z",
    affected_business_area: "lead_qualification",
    sanitized_reason: "Accommodation budget rule changed upstream"
  },
  mapping: {
    state: "mapped_with_warnings",
    affected_rule_ids: ["budget.monthly_gbp"],
    warnings: ["missing_edge_case"]
  },
  affected_rules: [
    {
      rule_id: "budget.monthly_gbp",
      label: "Monthly GBP budget",
      state: "mapped_with_warnings"
    }
  ],
  affected_scenarios: [
    {
      scenario_id: "scenario.clear.chat.1",
      title: "Clear chat lead",
      state: "affected_review_required",
      reason: "References budget.monthly_gbp"
    }
  ],
  folder: {
    path_label: "Lead_Qualification_Skill",
    files: ["README.md", "current_flow_audit.md", "skill_contract.json", "scenarios.json", "approval.md"],
    changed_files: ["skill_contract.json", "scenarios.json", "approval.md"]
  },
  validation: {
    status: "failed",
    blocking_codes: ["MissingScenarioCoverage"],
    content_hash_status: "fresh"
  },
  approval: {
    state: "blocked_validation",
    required_reviewer: "customer_product_owner"
  },
  handoff_targets: [
    {
      target: "n8n_chatbot",
      state: "blocked_pending_approval",
      requires_update: true
    },
    {
      target: "elevenlabs_voice",
      state: "blocked_pending_approval",
      requires_update: true
    }
  ]
};

function expectUnique(values: readonly string[]): void {
  expect(new Set(values).size).toBe(values.length);
}

describe("impact review schema", () => {
  it("parses the fixture-first v0.1 contract shape", () => {
    const parsed = parseImpactReview(validImpactReview);

    expect(parsed.schema_version).toBe("skilllayer_impact_review.v0.1");
    expect(parsed.source_summary.source_system).toBe("CRM");
    expect(parsed.mapping.state).toBe("mapped_with_warnings");
    expect(parsed.validation.blocking_codes).toEqual(["MissingScenarioCoverage"]);
  });

  it("rejects unlocked schema versions and unknown closed-registry states", () => {
    expect(() => parseImpactReview({ ...validImpactReview, schema_version: "skilllayer_impact_review.v0.2" })).toThrow();
    expect(() => parseImpactReview({ ...validImpactReview, mapping: { ...validImpactReview.mapping, state: "guessed" } })).toThrow();
    expect(() =>
      parseImpactReview({
        ...validImpactReview,
        affected_scenarios: [{ ...validImpactReview.affected_scenarios[0], state: "maybe_affected" }]
      })
    ).toThrow();
    expect(() => parseImpactReview({ ...validImpactReview, approval: { ...validImpactReview.approval, state: "rubber_stamped" } })).toThrow();
    expect(() =>
      parseImpactReview({
        ...validImpactReview,
        handoff_targets: [{ ...validImpactReview.handoff_targets[0], state: "sent_to_runtime" }]
      })
    ).toThrow();
  });

  it("rejects raw CRM payload fields through strict source-summary parsing", () => {
    expect(() =>
      parseImpactReview({
        ...validImpactReview,
        source_summary: {
          ...validImpactReview.source_summary,
          crm_record_id: "crm.lead.123",
          raw_before_value: "850",
          raw_after_value: "900"
        }
      })
    ).toThrow();
  });

  it("rejects missing or duplicate folder file entries", () => {
    expect(() =>
      parseImpactReview({
        ...validImpactReview,
        folder: {
          ...validImpactReview.folder,
          files: ["README.md", "current_flow_audit.md", "skill_contract.json", "scenarios.json"]
        }
      })
    ).toThrow();
    expect(() =>
      parseImpactReview({
        ...validImpactReview,
        folder: {
          ...validImpactReview.folder,
          files: ["README.md", "README.md", "current_flow_audit.md", "skill_contract.json", "scenarios.json"]
        }
      })
    ).toThrow();
  });

  it("rejects duplicate changed folder file entries", () => {
    expect(() =>
      parseImpactReview({
        ...validImpactReview,
        folder: {
          ...validImpactReview.folder,
          changed_files: ["skill_contract.json", "scenarios.json", "skill_contract.json"]
        }
      })
    ).toThrow();
  });

  it("rejects duplicate handoff targets", () => {
    expect(() =>
      parseImpactReview({
        ...validImpactReview,
        handoff_targets: [
          validImpactReview.handoff_targets[0],
          {
            ...validImpactReview.handoff_targets[1],
            target: "n8n_chatbot"
          }
        ]
      })
    ).toThrow();
  });

  it("requires both read-only handoff targets", () => {
    expect(() =>
      parseImpactReview({
        ...validImpactReview,
        handoff_targets: [validImpactReview.handoff_targets[0]]
      })
    ).toThrow();
    expect(() =>
      parseImpactReview({
        ...validImpactReview,
        handoff_targets: [validImpactReview.handoff_targets[1]]
      })
    ).toThrow();
  });

  it("keeps closed registries deterministic and unique", () => {
    expect(mappingStates).toEqual(["mapped", "mapped_with_warnings", "ambiguous", "unmapped"]);
    expect(scenarioReviewStates).toEqual(["unchanged", "affected_review_required", "updated_expected_outcome", "missing_edge_case", "accepted"]);
    expect(approvalStates).toEqual([
      "draft",
      "needs_customer_review",
      "blocked_mapping",
      "blocked_validation",
      "approved_for_handoff",
      "revoked_after_change"
    ]);
    expect(handoffTargets).toEqual(["n8n_chatbot", "elevenlabs_voice"]);
    expect(handoffTargetStates).toEqual([
      "blocked_pending_approval",
      "ready_for_owner",
      "owner_acknowledged",
      "implemented_outside_skilllayer",
      "not_verified"
    ]);
    expect(impactValidationStatuses).toEqual(["passed", "failed"]);
    expect(contentHashStatuses).toEqual(["fresh", "stale"]);
    expect(impactReviewBlockingCodes).toEqual([
      "MissingScenarioCoverage",
      "MappingAmbiguous",
      "MappingUnmapped",
      "ValidatorFailed",
      "StaleContentHash",
      "UnsafeSourceSummary"
    ]);

    expectUnique(mappingStates);
    expectUnique(scenarioReviewStates);
    expectUnique(approvalStates);
    expectUnique(handoffTargets);
    expectUnique(handoffTargetStates);
    expectUnique(impactValidationStatuses);
    expectUnique(contentHashStatuses);
    expectUnique(impactReviewBlockingCodes);
  });
});
