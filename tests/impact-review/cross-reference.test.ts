import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { buildValidationReport, createValidationError, parseScenarioSet, parseSkillContract } from "../../src/lead-qualification/index.js";
import {
  assertImpactReviewSafeForFixture,
  buildImpactValidationSummary,
  findImpactReviewReferenceIssues,
  isImpactApprovalActionEnabled,
  parseImpactReview,
  type ImpactReview,
  type ImpactReviewIssue
} from "../../src/impact-review/index.js";

const contract = parseSkillContract(JSON.parse(readFileSync("fixtures/lead-qualification/valid/skill_contract.json", "utf8")));
const scenarios = parseScenarioSet(JSON.parse(readFileSync("fixtures/lead-qualification/valid/scenarios.json", "utf8")));

const baseReview = parseImpactReview({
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
    },
    {
      scenario_id: "scenario.clear.voice.1",
      title: "Clear voice lead",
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
});

function readyReview(): ImpactReview {
  return parseImpactReview({
    ...baseReview,
    mapping: {
      state: "mapped",
      affected_rule_ids: ["budget.monthly_gbp"],
      warnings: []
    },
    affected_rules: [
      {
        rule_id: "budget.monthly_gbp",
        label: "Monthly GBP budget",
        state: "mapped"
      }
    ],
    affected_scenarios: [
      ...baseReview.affected_scenarios.map((scenario) => ({
        ...scenario,
        state: "accepted" as const
      })),
      {
        scenario_id: "scenario.missing_room.chat.1",
        title: "Missing room chat",
        state: "accepted" as const,
        reason: "References budget.monthly_gbp after the upstream budget-rule update"
      },
      {
        scenario_id: "scenario.missing_room.voice.1",
        title: "Missing room voice",
        state: "accepted" as const,
        reason: "References budget.monthly_gbp after the upstream budget-rule update"
      }
    ],
    validation: {
      status: "passed",
      blocking_codes: [],
      content_hash_status: "fresh"
    },
    approval: {
      state: "needs_customer_review",
      required_reviewer: "customer_product_owner"
    },
    handoff_targets: baseReview.handoff_targets.map((target) => ({
      ...target,
      state: "ready_for_owner"
    }))
  });
}

function loadFixture(path: string): ImpactReview {
  return parseImpactReview(JSON.parse(readFileSync(path, "utf8")));
}

describe("impact review cross-reference helpers", () => {
  it("accepts the synthetic budget-rule review when it references existing contract and scenario IDs", () => {
    expect(findImpactReviewReferenceIssues(baseReview, contract, scenarios)).toEqual([]);
  });

  it("loads the committed missing-scenario fixture and keeps it blocked for approval", () => {
    const review = loadFixture("fixtures/impact-review/budget-rule-missing-scenario.json");
    const issues: ImpactReviewIssue[] = [
      ...findImpactReviewReferenceIssues(review, contract, scenarios),
      ...assertImpactReviewSafeForFixture(review)
    ];

    expect(issues).toEqual([]);
    expect(review.validation).toEqual({
      status: "failed",
      blocking_codes: ["MissingScenarioCoverage"],
      content_hash_status: "fresh"
    });
    expect(isImpactApprovalActionEnabled(review, issues)).toBe(false);
  });

  it("keeps handoff targets read-only and blocked before approval", () => {
    const review = loadFixture("fixtures/impact-review/budget-rule-missing-scenario.json");

    expect(review.handoff_targets).toEqual([
      { target: "n8n_chatbot", state: "blocked_pending_approval", requires_update: true },
      { target: "elevenlabs_voice", state: "blocked_pending_approval", requires_update: true }
    ]);
  });

  it("reports unknown affected rules without echoing private CRM data", () => {
    const review = parseImpactReview({
      ...baseReview,
      mapping: {
        ...baseReview.mapping,
        affected_rule_ids: ["budget.private_missing"]
      },
      affected_rules: [
        {
          ...baseReview.affected_rules[0],
          rule_id: "budget.private_missing"
        }
      ]
    });

    expect(findImpactReviewReferenceIssues(review, contract, scenarios)).toEqual([
      {
        code: "UnknownImpactRule",
        path: "mapping.affected_rule_ids[0]",
        message: "Impact review references a budget rule that is not defined in skill_contract.json."
      },
      {
        code: "UnknownImpactRule",
        path: "affected_rules[0].rule_id",
        message: "Affected rule is not defined in skill_contract.json."
      }
    ]);
  });

  it("reports unknown affected scenario IDs", () => {
    const review = parseImpactReview({
      ...baseReview,
      affected_scenarios: [
        {
          ...baseReview.affected_scenarios[0],
          scenario_id: "scenario.private_missing"
        },
        baseReview.affected_scenarios[1]
      ]
    });

    expect(findImpactReviewReferenceIssues(review, contract, scenarios)).toEqual([
      {
        code: "UnknownImpactScenario",
        path: "affected_scenarios[0].scenario_id",
        message: "Affected scenario is not defined in scenarios.json."
      }
    ]);
  });

  it("reports duplicated folder files that omit a required file", () => {
    const review = {
      ...baseReview,
      folder: {
        ...baseReview.folder,
        files: ["README.md", "README.md", "current_flow_audit.md", "skill_contract.json", "scenarios.json"]
      }
    } as ImpactReview;

    expect(findImpactReviewReferenceIssues(review, contract, scenarios)).toEqual([
      {
        code: "FolderFileSetMismatch",
        path: "folder.files",
        message: "Impact review folder file list must match the five-file folder contract."
      }
    ]);
  });

  it("reports failed validation summaries that omit blockers", () => {
    const review = parseImpactReview({
      ...readyReview(),
      validation: {
        status: "failed",
        blocking_codes: [],
        content_hash_status: "fresh"
      }
    });

    expect(findImpactReviewReferenceIssues(review, contract, scenarios)).toEqual([
      {
        code: "ValidationSummaryMismatch",
        path: "validation.blocking_codes",
        message: "Failed impact validation must include at least one blocking code."
      }
    ]);
  });

  it("reports affected rule row mismatches without echoing rule IDs", () => {
    const review = parseImpactReview({
      ...readyReview(),
      mapping: {
        ...readyReview().mapping,
        affected_rule_ids: ["budget.monthly_gbp", "budget.period_unclear"]
      }
    });

    expect(findImpactReviewReferenceIssues(review, contract, scenarios)).toEqual([
      {
        code: "ValidationSummaryMismatch",
        path: "affected_rules",
        message: "Impact review affected rule rows must match mapping affected rule IDs."
      }
    ]);
  });

  it("reports duplicate-distribution affected rule mismatches and keeps approval disabled", () => {
    const review = parseImpactReview({
      ...readyReview(),
      mapping: {
        ...readyReview().mapping,
        affected_rule_ids: ["budget.monthly_gbp", "budget.monthly_gbp", "budget.period_unclear"]
      },
      affected_rules: [
        ...readyReview().affected_rules,
        {
          rule_id: "budget.period_unclear",
          label: "Budget period unclear",
          state: "mapped"
        },
        {
          rule_id: "budget.period_unclear",
          label: "Budget period unclear duplicate",
          state: "mapped"
        }
      ]
    });

    expect(findImpactReviewReferenceIssues(review, contract, scenarios)).toEqual([
      {
        code: "ValidationSummaryMismatch",
        path: "affected_rules",
        message: "Impact review affected rule rows must match mapping affected rule IDs."
      }
    ]);
    expect(isImpactApprovalActionEnabled(review, [])).toBe(false);
  });

  it("keeps blocked approval disabled and ready approval enabled", () => {
    expect(isImpactApprovalActionEnabled(baseReview, [])).toBe(false);
    expect(isImpactApprovalActionEnabled(readyReview(), [])).toBe(true);
  });

  it("blocks final-gate approval when ready state references unknown rules or scenarios", () => {
    const review = parseImpactReview({
      ...readyReview(),
      mapping: {
        ...readyReview().mapping,
        affected_rule_ids: ["budget.unknown_valid_shape"]
      },
      affected_rules: [
        {
          ...readyReview().affected_rules[0],
          rule_id: "budget.unknown_valid_shape"
        }
      ],
      affected_scenarios: [
        {
          ...readyReview().affected_scenarios[0],
          scenario_id: "scenario.unknown.valid_shape"
        },
        readyReview().affected_scenarios[1]
      ]
    });
    const issues = findImpactReviewReferenceIssues(review, contract, scenarios);

    expect(isImpactApprovalActionEnabled(review, [])).toBe(true);
    expect(issues).toEqual([
      {
        code: "UnknownImpactRule",
        path: "mapping.affected_rule_ids[0]",
        message: "Impact review references a budget rule that is not defined in skill_contract.json."
      },
      {
        code: "UnknownImpactRule",
        path: "affected_rules[0].rule_id",
        message: "Affected rule is not defined in skill_contract.json."
      },
      {
        code: "UnknownImpactScenario",
        path: "affected_scenarios[0].scenario_id",
        message: "Affected scenario is not defined in scenarios.json."
      }
    ]);
    expect(isImpactApprovalActionEnabled(review, issues)).toBe(false);
  });

  it("allows final-gate approval when ready review has no reference issues", () => {
    const review = readyReview();
    const issues = findImpactReviewReferenceIssues(review, contract, scenarios);

    expect(issues).toEqual([]);
    expect(isImpactApprovalActionEnabled(review, issues)).toBe(true);
  });

  it("blocks passed reviews that omit scenarios for an affected budget rule", () => {
    const review = parseImpactReview({
      ...readyReview(),
      affected_scenarios: readyReview().affected_scenarios.filter((scenario) => scenario.scenario_id !== "scenario.missing_room.voice.1")
    });
    const issues = findImpactReviewReferenceIssues(review, contract, scenarios);

    expect(issues).toEqual([
      {
        code: "ValidationSummaryMismatch",
        path: "affected_scenarios",
        message:
          "Impact review must include every scenario that references an affected budget rule, or keep MissingScenarioCoverage blocking approval."
      }
    ]);
    expect(isImpactApprovalActionEnabled(review, [])).toBe(true);
    expect(isImpactApprovalActionEnabled(review, issues)).toBe(false);
  });

  it("keeps approval disabled when mapped review still has mapping warnings", () => {
    const review = parseImpactReview({
      ...readyReview(),
      mapping: {
        ...readyReview().mapping,
        warnings: ["missing_edge_case"]
      }
    });

    expect(isImpactApprovalActionEnabled(review, [])).toBe(false);
  });

  it("keeps approval disabled when any affected rule is not mapped", () => {
    const review = parseImpactReview({
      ...readyReview(),
      affected_rules: [
        {
          ...readyReview().affected_rules[0],
          state: "ambiguous"
        }
      ]
    });

    expect(isImpactApprovalActionEnabled(review, [])).toBe(false);
  });

  it("keeps approval disabled when mapping includes a rule without an affected rule row", () => {
    const review = parseImpactReview({
      ...readyReview(),
      mapping: {
        ...readyReview().mapping,
        affected_rule_ids: ["budget.monthly_gbp", "budget.period_unclear"]
      }
    });

    expect(isImpactApprovalActionEnabled(review, [])).toBe(false);
  });

  it("keeps approval disabled when affected rules include a row missing from mapping", () => {
    const review = parseImpactReview({
      ...readyReview(),
      affected_rules: [
        ...readyReview().affected_rules,
        {
          rule_id: "budget.period_unclear",
          label: "Budget period unclear",
          state: "mapped"
        }
      ]
    });

    expect(isImpactApprovalActionEnabled(review, [])).toBe(false);
  });

  it("keeps approval disabled when no-update handoff target is still blocked", () => {
    const review = parseImpactReview({
      ...readyReview(),
      handoff_targets: [
        {
          ...readyReview().handoff_targets[0],
          state: "blocked_pending_approval",
          requires_update: false
        },
        readyReview().handoff_targets[1]
      ]
    });

    expect(isImpactApprovalActionEnabled(review, [])).toBe(false);
  });

  it("keeps approval disabled when no-update handoff target is not verified", () => {
    const review = parseImpactReview({
      ...readyReview(),
      handoff_targets: [
        {
          ...readyReview().handoff_targets[0],
          state: "not_verified",
          requires_update: false
        },
        readyReview().handoff_targets[1]
      ]
    });

    expect(isImpactApprovalActionEnabled(review, [])).toBe(false);
  });

  it("allows approval when no-update handoff target is implemented outside SkillLayer", () => {
    const review = parseImpactReview({
      ...readyReview(),
      handoff_targets: [
        {
          ...readyReview().handoff_targets[0],
          state: "implemented_outside_skilllayer",
          requires_update: false
        },
        readyReview().handoff_targets[1]
      ]
    });

    expect(isImpactApprovalActionEnabled(review, [])).toBe(true);
  });

  it("keeps approval disabled if a caller bypasses parsing with an incomplete handoff target set", () => {
    const review = {
      ...readyReview(),
      handoff_targets: [readyReview().handoff_targets[0]]
    } as ImpactReview;

    expect(isImpactApprovalActionEnabled(review, [])).toBe(false);
  });

  it("keeps missing-edge-case scenario rows disabled even if validation looks passed", () => {
    const review = parseImpactReview({
      ...readyReview(),
      affected_scenarios: [
        {
          ...readyReview().affected_scenarios[0],
          state: "missing_edge_case"
        },
        readyReview().affected_scenarios[1]
      ]
    });

    expect(isImpactApprovalActionEnabled(review, [])).toBe(false);
  });

  it("maps existing validator reports into impact-review validation summaries", () => {
    const report = buildValidationReport({
      folderPath: `${process.cwd()}/fixtures/lead-qualification/valid`,
      errors: [],
      checks: []
    });

    expect(buildImpactValidationSummary(report)).toEqual({
      status: "passed",
      blocking_codes: [],
      content_hash_status: "fresh"
    });

    const generatedReport = buildValidationReport({
      folderPath: `${process.cwd()}/fixtures/lead-qualification/valid`,
      generatedAt: "2026-05-10T07:05:18Z",
      errors: [],
      checks: []
    });

    expect(buildImpactValidationSummary(generatedReport, ["MissingScenarioCoverage"])).toEqual({
      status: "failed",
      blocking_codes: ["MissingScenarioCoverage"],
      content_hash_status: "fresh"
    });
  });

  it("adds validator and stale-content blockers to impact-review validation summaries", () => {
    const failedReport = buildValidationReport({
      folderPath: `${process.cwd()}/fixtures/lead-qualification/valid`,
      errors: [
        createValidationError({
          error_code: "UnknownCanonicalReference",
          check_id: "canonical_references",
          file: "scenarios.json",
          path: "scenarios[0].expected.budget_rule_id",
          problem: "Unknown budget rule reference.",
          why: "The scenario references a budget rule that is not defined in skill_contract.json.",
          fix: "Use a synthetic budget rule from skill_contract.json.",
          docs_url: "docs/validator.md#unknowncanonicalreference",
          blocking: true
        })
      ],
      checks: []
    });
    const passedReport = buildValidationReport({
      folderPath: `${process.cwd()}/fixtures/lead-qualification/valid`,
      errors: [],
      checks: []
    });

    expect(buildImpactValidationSummary(failedReport)).toEqual({
      status: "failed",
      blocking_codes: ["ValidatorFailed"],
      content_hash_status: "fresh"
    });
    expect(buildImpactValidationSummary(passedReport, [], "stale")).toEqual({
      status: "failed",
      blocking_codes: ["StaleContentHash"],
      content_hash_status: "stale"
    });
    expect(buildImpactValidationSummary(failedReport, [], "stale")).toEqual({
      status: "failed",
      blocking_codes: ["ValidatorFailed", "StaleContentHash"],
      content_hash_status: "stale"
    });
  });

  it("orders impact validation blockers by the closed registry", () => {
    const passedReport = buildValidationReport({
      folderPath: `${process.cwd()}/fixtures/lead-qualification/valid`,
      errors: [],
      checks: []
    });

    expect(buildImpactValidationSummary(passedReport, ["UnsafeSourceSummary", "MappingAmbiguous"])).toEqual({
      status: "failed",
      blocking_codes: ["MappingAmbiguous", "UnsafeSourceSummary"],
      content_hash_status: "fresh"
    });
    expect(buildImpactValidationSummary(passedReport, ["UnsafeSourceSummary", "MappingAmbiguous"], "stale")).toEqual({
      status: "failed",
      blocking_codes: ["MappingAmbiguous", "StaleContentHash", "UnsafeSourceSummary"],
      content_hash_status: "stale"
    });
  });

  it("does not scan safe synthetic source summary IDs for fixture safety", () => {
    const review = parseImpactReview({
      ...baseReview,
      source_summary: {
        ...baseReview.source_summary,
        source_summary_id: "lead-qualification"
      }
    });

    expect(assertImpactReviewSafeForFixture(review)).toEqual([]);
  });

  it("rejects dotted CRM-shaped source summary IDs without flagging safe synthetic IDs", () => {
    const review = parseImpactReview({
      ...baseReview,
      source_summary: {
        ...baseReview.source_summary,
        source_summary_id: "crm.lead.abcdef123456"
      }
    });

    expect(assertImpactReviewSafeForFixture(review)).toEqual([
      {
        code: "UnsafeImpactFixture",
        path: "source_summary.source_summary_id",
        message: "Impact fixture contains raw customer-data-shaped text."
      }
    ]);
  });

  it("blocks final-gate approval when required reviewer contains a CRM-shaped identifier", () => {
    const review = parseImpactReview({
      ...readyReview(),
      approval: {
        ...readyReview().approval,
        required_reviewer: "crm.lead.abcdef123456"
      }
    });
    const issues = assertImpactReviewSafeForFixture(review);

    expect(issues).toEqual([
      {
        code: "UnsafeImpactFixture",
        path: "approval.required_reviewer",
        message: "Impact fixture contains raw customer-data-shaped text."
      }
    ]);
    expect(isImpactApprovalActionEnabled(review, [])).toBe(true);
    expect(isImpactApprovalActionEnabled(review, issues)).toBe(false);
  });

  it("rejects raw CRM and lead-like source summary text for committed fixtures", () => {
    expect(assertImpactReviewSafeForFixture(baseReview)).toEqual([]);

    const review = parseImpactReview({
      ...baseReview,
      source_summary: {
        ...baseReview.source_summary,
        sanitized_reason: "Raw lead_abcdef123456 budget changed from private before value to private after value."
      }
    });

    expect(assertImpactReviewSafeForFixture(review)).toEqual([
      {
        code: "UnsafeImpactFixture",
        path: "source_summary.sanitized_reason",
        message: "Impact fixture contains raw customer-data-shaped text."
      }
    ]);
  });

  it("rejects operational promise text before it can reach approval or rendering", () => {
    const review = parseImpactReview({
      ...readyReview(),
      source_summary: {
        ...readyReview().source_summary,
        sanitized_reason: "Sync to n8n after upstream update"
      }
    });
    const issues = assertImpactReviewSafeForFixture(review);

    expect(issues).toEqual([
      {
        code: "UnsafeImpactFixture",
        path: "source_summary.sanitized_reason",
        message: "Impact fixture contains raw customer-data-shaped text."
      }
    ]);
    expect(isImpactApprovalActionEnabled(review, [])).toBe(true);
    expect(isImpactApprovalActionEnabled(review, issues)).toBe(false);
  });

  it("rejects unsafe affected rule labels without echoing the unsafe text", () => {
    const review = parseImpactReview({
      ...baseReview,
      affected_rules: [
        {
          ...baseReview.affected_rules[0],
          label: "Budget rule copied from raw transcript lead_abcdef123456."
        }
      ]
    });

    expect(assertImpactReviewSafeForFixture(review)).toEqual([
      {
        code: "UnsafeImpactFixture",
        path: "affected_rules[0].label",
        message: "Impact fixture contains raw customer-data-shaped text."
      }
    ]);
  });

  it("rejects unsafe mapped, rule, and scenario identifiers without echoing the unsafe text", () => {
    const review = parseImpactReview({
      ...baseReview,
      mapping: {
        ...baseReview.mapping,
        affected_rule_ids: ["crm.lead.abcdef123456"]
      },
      affected_rules: [
        {
          ...baseReview.affected_rules[0],
          rule_id: "crm.lead.abcdef123456"
        }
      ],
      affected_scenarios: [
        {
          ...baseReview.affected_scenarios[0],
          scenario_id: "contact:abcdef123456"
        },
        baseReview.affected_scenarios[1]
      ]
    });

    expect(assertImpactReviewSafeForFixture(review)).toEqual([
      {
        code: "UnsafeImpactFixture",
        path: "mapping.affected_rule_ids[0]",
        message: "Impact fixture contains raw customer-data-shaped text."
      },
      {
        code: "UnsafeImpactFixture",
        path: "affected_rules[0].rule_id",
        message: "Impact fixture contains raw customer-data-shaped text."
      },
      {
        code: "UnsafeImpactFixture",
        path: "affected_scenarios[0].scenario_id",
        message: "Impact fixture contains raw customer-data-shaped text."
      }
    ]);
  });

  it("rejects unsafe affected scenario titles without echoing the unsafe text", () => {
    const review = parseImpactReview({
      ...baseReview,
      affected_scenarios: [
        {
          ...baseReview.affected_scenarios[0],
          title: "Call recording for lead_abcdef123456"
        },
        baseReview.affected_scenarios[1]
      ]
    });

    expect(assertImpactReviewSafeForFixture(review)).toEqual([
      {
        code: "UnsafeImpactFixture",
        path: "affected_scenarios[0].title",
        message: "Impact fixture contains raw customer-data-shaped text."
      }
    ]);
  });

  it("rejects unsafe affected scenario reasons without echoing the unsafe text", () => {
    const review = parseImpactReview({
      ...baseReview,
      affected_scenarios: [
        baseReview.affected_scenarios[0],
        {
          ...baseReview.affected_scenarios[1],
          reason: "References raw before value from contactabcdef123456."
        }
      ]
    });

    expect(assertImpactReviewSafeForFixture(review)).toEqual([
      {
        code: "UnsafeImpactFixture",
        path: "affected_scenarios[1].reason",
        message: "Impact fixture contains raw customer-data-shaped text."
      }
    ]);
  });
});
