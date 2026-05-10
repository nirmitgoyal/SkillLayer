import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parseScenarioSet, parseSkillContract } from "../../src/lead-qualification/index.js";
import {
  assertImpactReviewSafeForFixture,
  findImpactReviewReferenceIssues,
  isImpactApprovalActionEnabled,
  parseImpactReview,
  renderImpactReviewPrototype,
  type ImpactReview,
  type ImpactReviewIssue
} from "../../src/impact-review/index.js";

const review = parseImpactReview(JSON.parse(readFileSync("fixtures/impact-review/budget-rule-missing-scenario.json", "utf8")));
const contract = parseSkillContract(JSON.parse(readFileSync("fixtures/lead-qualification/valid/skill_contract.json", "utf8")));
const scenarios = parseScenarioSet(JSON.parse(readFileSync("fixtures/lead-qualification/valid/scenarios.json", "utf8")));
const forbiddenProductBoundaryText = [
  "crm record",
  "raw payload",
  "sync to n8n",
  "write to elevenlabs",
  "assign owner",
  "due date",
  "verified live"
];
const completeBudgetScenarioRows = [
  ...review.affected_scenarios,
  {
    scenario_id: "scenario.missing_room.voice.1",
    title: "Missing room voice",
    state: "affected_review_required" as const,
    reason: "References budget.monthly_gbp after the upstream budget-rule update"
  }
];

function reviewWithPassedValidation(overrides: Partial<Parameters<typeof parseImpactReview>[0]> = {}) {
  return parseImpactReview({
    ...review,
    mapping: {
      ...review.mapping,
      state: "mapped",
      warnings: []
    },
    affected_rules: review.affected_rules.map((rule) => ({ ...rule, state: "mapped" })),
    affected_scenarios: completeBudgetScenarioRows.map((scenario) => ({ ...scenario, state: "accepted" as const })),
    validation: {
      status: "passed",
      blocking_codes: [],
      content_hash_status: "fresh"
    },
    approval: {
      ...review.approval,
      state: "needs_customer_review"
    },
    handoff_targets: [
      {
        target: "n8n_chatbot",
        state: "ready_for_owner",
        requires_update: true
      },
      {
        target: "elevenlabs_voice",
        state: "ready_for_owner",
        requires_update: true
      }
    ],
    ...overrides
  });
}

function issuesFor(review: ImpactReview): ImpactReviewIssue[] {
  return [...findImpactReviewReferenceIssues(review, contract, scenarios), ...assertImpactReviewSafeForFixture(review)];
}

function render(review: ImpactReview): string {
  return renderImpactReviewPrototype(review, issuesFor(review));
}

describe("impact review prototype", () => {
  it("renders the approved workspace shell around impact-review content", () => {
    const html = render(review);

    expect(html).toContain("SkillLayer");
    expect(html).toContain("Synthetic Review Workspace");
    expect(html).not.toContain("University Living");
    expect(html).toContain("Lead_Qualification_Skill");
    expect(html).toContain("Skills");
    expect(html).toContain("Connectors");
    expect(html).toContain("Impact review");
  });

  it("shows sanitized source summary, blocker, affected scenarios, and read-only handoff targets", () => {
    const html = render(review);

    expect(html).toContain("Upstream budget-rule update interpreted by SkillLayer");
    expect(html).toContain("Approval blocked");
    expect(html).toContain("Missing scenario coverage");
    expect(html).toContain("Clear chat lead");
    expect(html).toContain("n8n chatbot");
    expect(html).toContain("ElevenLabs voice");
    expect(html).toContain("Read-only handoff target");
    expect(html).toContain("Blocked pending approval");
  });

  it("renders curated mapping and scenario state labels", () => {
    const html = render(review);

    expect(html).toContain("Mapped with warnings");
    expect(html).toContain("Review required");
    expect(html).toContain("Missing edge-case coverage");
    expect(html).not.toContain("Mapped With Warnings");
    expect(html).not.toContain("Missing Edge Case");
  });

  it("does not render raw CRM browsing, sync, write, assignment, due date, or live verification actions", () => {
    const html = render(review).toLowerCase();

    for (const forbiddenText of forbiddenProductBoundaryText) {
      expect(html).not.toContain(forbiddenText);
    }
  });

  it("keeps approval visually and semantically disabled while fixture is blocked", () => {
    const html = render(review);

    expect(isImpactApprovalActionEnabled(review, issuesFor(review))).toBe(false);
    expect(html).toContain('<button class="approval-button" disabled>');
    expect(html).toContain("Approval requires scenario coverage");
  });

  it("keeps rendered approval disabled when final-gate reference issues exist", () => {
    const referenceIssueReview = reviewWithPassedValidation({
      mapping: {
        ...review.mapping,
        state: "mapped",
        affected_rule_ids: ["budget.unknown_valid_shape"],
        warnings: []
      },
      affected_rules: [
        {
          ...review.affected_rules[0],
          rule_id: "budget.unknown_valid_shape",
          state: "mapped"
        }
      ],
      affected_scenarios: [
        {
          ...review.affected_scenarios[0],
          scenario_id: "scenario.unknown.valid_shape",
          state: "accepted"
        },
        {
          ...review.affected_scenarios[1],
          state: "accepted"
        },
        {
          ...review.affected_scenarios[2],
          state: "accepted"
        }
      ]
    });
    const issues = issuesFor(referenceIssueReview);
    const html = renderImpactReviewPrototype(referenceIssueReview, issues);

    expect(isImpactApprovalActionEnabled(referenceIssueReview, [])).toBe(true);
    expect(isImpactApprovalActionEnabled(referenceIssueReview, issues)).toBe(false);
    expect(html).toContain("Review issues found");
    expect(html).toContain("Approval requires resolved review issues");
    expect(html).not.toContain("Approve for handoff");
  });

  it("redacts unsafe rendered identifiers while blocking approval", () => {
    const unsafeIdentifierReview = reviewWithPassedValidation({
      mapping: {
        ...review.mapping,
        state: "mapped",
        affected_rule_ids: ["crm.lead.abcdef123456"],
        warnings: []
      },
      affected_rules: [
        {
          ...review.affected_rules[0],
          rule_id: "crm.lead.abcdef123456",
          state: "mapped"
        }
      ],
      affected_scenarios: [
        {
          ...review.affected_scenarios[0],
          scenario_id: "contact:abcdef123456",
          state: "accepted"
        },
        {
          ...review.affected_scenarios[1],
          state: "accepted"
        },
        {
          ...review.affected_scenarios[2],
          state: "accepted"
        }
      ]
    });
    const issues = issuesFor(unsafeIdentifierReview);
    const html = renderImpactReviewPrototype(unsafeIdentifierReview, issues);

    expect(issues).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ code: "UnsafeImpactFixture", path: "affected_rules[0].rule_id" }),
        expect.objectContaining({ code: "UnsafeImpactFixture", path: "affected_scenarios[0].scenario_id" })
      ])
    );
    expect(html).toContain("[redacted unsafe fixture text]");
    expect(html).toContain("Review issues found");
    expect(html).not.toContain("crm.lead.abcdef123456");
    expect(html).not.toContain("contact:abcdef123456");
    expect(html).not.toContain("Approve for handoff");
  });

  it("redacts operational promise text while blocking approval", () => {
    const operationalPromiseReview = reviewWithPassedValidation({
      source_summary: {
        ...review.source_summary,
        sanitized_reason: "Sync to n8n after upstream update"
      }
    });
    const issues = issuesFor(operationalPromiseReview);
    const html = renderImpactReviewPrototype(operationalPromiseReview, issues);

    expect(issues).toEqual([
      {
        code: "UnsafeImpactFixture",
        path: "source_summary.sanitized_reason",
        message: "Impact fixture contains raw customer-data-shaped text."
      }
    ]);
    expect(html).toContain("[redacted unsafe fixture text]");
    expect(html.toLowerCase()).not.toContain("sync to n8n");
    expect(html).not.toContain("Approve for handoff");
  });

  it("renders curated handoff-state labels for ready no-update handoff targets", () => {
    const readyReview = reviewWithPassedValidation({
      handoff_targets: [
        {
          target: "n8n_chatbot",
          state: "ready_for_owner",
          requires_update: false
        },
        {
          target: "elevenlabs_voice",
          state: "owner_acknowledged",
          requires_update: false
        }
      ]
    });
    const html = render(readyReview);
    const lowerCaseHtml = html.toLowerCase();

    expect(html).toContain("Ready for handoff review");
    expect(html).toContain("Handoff review acknowledged");
    expect(html).toContain("Ready for approval");
    expect(html).not.toContain("Approval blocked");
    expect(html).not.toContain("Blocked pending approval");
    expect(html).not.toContain("Owner Acknowledged");
    expect(html).not.toContain("Ready For Owner");
    for (const forbiddenText of forbiddenProductBoundaryText) {
      expect(lowerCaseHtml).not.toContain(forbiddenText);
    }

    const evidenceReview = parseImpactReview({
      ...readyReview,
      handoff_targets: [
        {
          target: "n8n_chatbot",
          state: "not_verified",
          requires_update: true
        },
        {
          target: "elevenlabs_voice",
          state: "implemented_outside_skilllayer",
          requires_update: false
        }
      ]
    });
    const evidenceHtml = render(evidenceReview);

    expect(evidenceHtml).toContain("Needs handoff evidence");
    expect(evidenceHtml).toContain("Implemented outside SkillLayer");
    expect(evidenceHtml).not.toContain("Not Verified");
  });

  it("does not render a blocked handoff summary for implemented targets", () => {
    const implementedReview = reviewWithPassedValidation({
      handoff_targets: [
        {
          target: "n8n_chatbot",
          state: "implemented_outside_skilllayer",
          requires_update: false
        },
        {
          target: "elevenlabs_voice",
          state: "implemented_outside_skilllayer",
          requires_update: false
        }
      ]
    });
    const html = render(implementedReview);

    expect(html).toContain("Implemented outside SkillLayer");
    expect(html).not.toContain("Blocked pending approval");
    expect(html).not.toContain("Owner Acknowledged");
    expect(html).not.toContain("Ready For Owner");
  });

  it("renders draft-specific disabled copy without validation blocker text", () => {
    const draftReview = reviewWithPassedValidation({
      approval: {
        ...review.approval,
        state: "draft"
      }
    });
    const html = render(draftReview);

    expect(html).toContain("Draft review");
    expect(html).toContain("Approval requires customer review state");
    expect(html).toContain("Draft reviews must be moved into customer review");
    expect(html).not.toContain("Folder validation failed");
    expect(html).not.toContain("Folder validation must pass");
  });

  it("renders revoked-change disabled copy without validation blocker text", () => {
    const revokedReview = reviewWithPassedValidation({
      approval: {
        ...review.approval,
        state: "revoked_after_change"
      }
    });
    const html = render(revokedReview);

    expect(html).toContain("Approval revoked after change");
    expect(html).toContain("Approval requires renewed customer review");
    expect(html).toContain("needs renewed customer review before handoff");
    expect(html).not.toContain("Folder validation failed");
    expect(html).not.toContain("Folder validation must pass");
  });

  it("renders handoff-specific disabled copy when validation passes without blockers", () => {
    const handoffBlockedReview = reviewWithPassedValidation({
      handoff_targets: [
        {
          target: "n8n_chatbot",
          state: "blocked_pending_approval",
          requires_update: true
        },
        {
          target: "elevenlabs_voice",
          state: "ready_for_owner",
          requires_update: true
        }
      ]
    });
    const html = render(handoffBlockedReview);

    expect(html).toContain("Handoff review required");
    expect(html).toContain("Approval requires handoff readiness");
    expect(html).toContain("Read-only handoff targets must be ready");
    expect(html).not.toContain("Folder validation failed");
    expect(html).not.toContain("Folder validation must pass");
  });

  it("renders mapping-review disabled copy for warnings without blocker codes", () => {
    const warningReview = reviewWithPassedValidation({
      mapping: {
        ...review.mapping,
        state: "mapped",
        warnings: ["missing_edge_case"]
      }
    });
    const html = render(warningReview);

    expect(html).toContain("Mapping review required");
    expect(html).toContain("Approval requires mapping review");
    expect(html).toContain("Mapping warnings must be reviewed");
    expect(html).not.toContain("Approval requires scenario coverage");
    expect(html).not.toContain("Folder validation failed");
    expect(html).not.toContain("Folder validation must pass");
  });

  it("renders blocker labels from blocker codes instead of reusing scenario copy", () => {
    const ambiguousReview = parseImpactReview({
      ...review,
      mapping: {
        ...review.mapping,
        state: "ambiguous",
        warnings: []
      },
      affected_rules: review.affected_rules.map((rule) => ({ ...rule, state: "ambiguous" })),
      affected_scenarios: completeBudgetScenarioRows,
      validation: {
        ...review.validation,
        blocking_codes: ["MappingAmbiguous"]
      },
      approval: {
        ...review.approval,
        state: "blocked_mapping"
      }
    });
    const html = render(ambiguousReview);

    expect(html).toContain("Mapping needs customer clarification");
    expect(html).toContain("Approval requires mapping clarification");
    expect(html).toContain("MappingAmbiguous");
    expect(html).not.toContain("Approval requires scenario coverage");
    expect(html).not.toContain("Missing scenario coverage must be resolved");
  });

  it("does not classify unmapped rule pills as ok", () => {
    const unmappedReview = parseImpactReview({
      ...review,
      mapping: {
        ...review.mapping,
        state: "unmapped",
        warnings: []
      },
      affected_rules: review.affected_rules.map((rule) => ({ ...rule, state: "unmapped" })),
      validation: {
        ...review.validation,
        blocking_codes: ["MappingUnmapped"]
      },
      approval: {
        ...review.approval,
        state: "blocked_mapping"
      }
    });
    const html = render(unmappedReview);

    expect(html).toContain('<span class="pill status-danger">Not mapped</span>');
    expect(html).not.toContain('<span class="pill status-ok">Not mapped</span>');
  });

  it("escapes dynamic impact-review text before rendering", () => {
    const unsafeTextReview = parseImpactReview({
      ...review,
      source_summary: {
        ...review.source_summary,
        sanitized_reason: "<script>alert('x')</script>"
      },
      affected_scenarios: [
        {
          ...review.affected_scenarios[0],
          title: '<img src="x" alt="bad">'
        },
        ...review.affected_scenarios.slice(1)
      ]
    });
    const html = render(unsafeTextReview);

    expect(html).not.toContain("<script>");
    expect(html).not.toContain("</script>");
    expect(html).not.toContain("<img");
    expect(html).toContain("&lt;script&gt;alert(&#39;x&#39;)&lt;/script&gt;");
    expect(html).toContain("&lt;img src=&quot;x&quot; alt=&quot;bad&quot;&gt;");
  });
});
