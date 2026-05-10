# Impact Review Contract Fixture And Prototype Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the fixture-first `skilllayer_impact_review.v0.1` contract, synthetic University Living impact fixture, cross-reference and safety tests, and a gstack HTML prototype inside the approved C.B workspace shell.

**Architecture:** Keep the repo validator-first and folder-first. The new Impact Review layer is a typed, synthetic product fixture that references the existing five-file `Lead_Qualification_Skill` contract and existing validator report shape, then renders a local HTML artifact for buyer review without raw CRM data or live n8n/ElevenLabs mutation claims.

**Tech Stack:** Node 24.x, npm 11.x, TypeScript 6.0.3, Vitest 4.1.5, Zod 4.4.3, existing lead-qualification validator modules, self-contained HTML/CSS.

---

## Scope Boundary

This plan implements the P1 `Impact Review Contract Fixture And Prototype` slice from `/Users/nirmit/Codebases/SkillLayer/TODOS.md`.

It includes:

- A repo-owned `skilllayer_impact_review.v0.1` Zod schema.
- Closed state registries for mapping, scenario review, approval, validation, content hashes, and handoff targets.
- One committed synthetic fixture at `fixtures/impact-review/budget-rule-missing-scenario.json`.
- Cross-reference checks against `fixtures/lead-qualification/valid/skill_contract.json` and `fixtures/lead-qualification/valid/scenarios.json`.
- No-raw-CRM and no-PII safety checks for the impact fixture.
- A renderer that writes `/Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/impact-review-handoff-workspace-20260510/fixture-first-prototype.html`.
- Design contract and QA checklist docs for the prototype surface.

It does not include:

- Real customer folders or real lead data.
- Callable APIs, CRM adapters, n8n writes, ElevenLabs writes, owner assignment, due dates, or live tool verification.
- The post-draft validator approval ladder. The prototype may show fixture-only approval states, while the folder validator remains `draft`-only.
- Broader PII fixture expansion for passport, visa, WhatsApp, invalid UTF-8, JSON depth, or line-length cases.
- A production frontend app/package. The UI remains a gstack HTML artifact until buyer validation and app ownership are decided.

## File Structure

- Create `src/impact-review/schema.ts`: `skilllayer_impact_review.v0.1` schema, closed state registries, parser, and exported types.
- Create `src/impact-review/cross-reference.ts`: reference validation, fixture safety checks, validator-report summary mapping, and approval-readiness helper.
- Create `src/impact-review/prototype.ts`: deterministic HTML renderer for the approved dark operator shell plus impact-review content.
- Create `src/impact-review/index.ts`: public exports for tests and scripts.
- Create `fixtures/impact-review/budget-rule-missing-scenario.json`: synthetic blocked approval fixture using sanitized CRM source summary and existing folder/scenario IDs.
- Create `tests/impact-review/schema.test.ts`: schema strictness and closed-state tests.
- Create `tests/impact-review/cross-reference.test.ts`: fixture cross-reference, safety, validation summary, and approval disabled/enabled tests.
- Create `tests/impact-review/prototype.test.ts`: HTML rendering tests for disabled approval, read-only handoff targets, and no raw CRM actions.
- Create `scripts/impact-review/render-prototype.ts`: reads the committed fixture and writes the gstack HTML artifact.
- Modify `package.json`: add `prototype:impact-review`.
- Create `docs/impact-review-design.md`: local design-system contract for this workflow.
- Create `docs/impact-review-qa.md`: responsive, keyboard, screen-reader, and viewport QA checklist.
- Modify `README.md`: add the Impact Review prototype command without changing the validator quickstart.

## Task 1: Add The Impact Review Schema

**Files:**
- Create: `src/impact-review/schema.ts`
- Create: `src/impact-review/index.ts`
- Create: `tests/impact-review/schema.test.ts`

- [ ] **Step 1: Write the failing schema tests**

Create `tests/impact-review/schema.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import {
  approvalStates,
  handoffTargetStates,
  impactReviewBlockingCodes,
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

describe("impact review schema", () => {
  it("parses the fixture-first v0.1 contract shape", () => {
    const parsed = parseImpactReview(validImpactReview);

    expect(parsed.schema_version).toBe("skilllayer_impact_review.v0.1");
    expect(parsed.source_summary.source_system).toBe("CRM");
    expect(parsed.mapping.state).toBe("mapped_with_warnings");
    expect(parsed.validation.blocking_codes).toEqual(["MissingScenarioCoverage"]);
  });

  it("rejects unlocked schema versions and unknown states", () => {
    expect(() => parseImpactReview({ ...validImpactReview, schema_version: "skilllayer_impact_review.v0.2" })).toThrow();
    expect(() => parseImpactReview({ ...validImpactReview, mapping: { ...validImpactReview.mapping, state: "confident" } })).toThrow();
    expect(() =>
      parseImpactReview({
        ...validImpactReview,
        affected_scenarios: [{ ...validImpactReview.affected_scenarios[0]!, state: "unknown_state" }]
      })
    ).toThrow();
    expect(() => parseImpactReview({ ...validImpactReview, approval: { ...validImpactReview.approval, state: "approved" } })).toThrow();
    expect(() =>
      parseImpactReview({
        ...validImpactReview,
        handoff_targets: [{ ...validImpactReview.handoff_targets[0]!, state: "syncing_to_n8n" }]
      })
    ).toThrow();
  });

  it("rejects raw CRM payload fields through strict source-summary parsing", () => {
    expect(() =>
      parseImpactReview({
        ...validImpactReview,
        source_summary: {
          ...validImpactReview.source_summary,
          crm_record_id: "crm_abc123456",
          raw_before_value: "budget was 1200 GBP",
          raw_after_value: "budget is 1500 GBP"
        }
      })
    ).toThrow();
  });

  it("keeps closed registries deterministic and unique", () => {
    expect(mappingStates).toEqual(["mapped", "mapped_with_warnings", "ambiguous", "unmapped"]);
    expect(scenarioReviewStates).toContain("missing_edge_case");
    expect(approvalStates).toContain("needs_customer_review");
    expect(handoffTargetStates).toContain("ready_for_owner");
    expect(impactReviewBlockingCodes).toContain("MissingScenarioCoverage");

    for (const registry of [mappingStates, scenarioReviewStates, approvalStates, handoffTargetStates, impactReviewBlockingCodes]) {
      expect(new Set(registry).size).toBe(registry.length);
    }
  });
});
```

- [ ] **Step 2: Run the focused schema test to verify it fails**

Run:

```bash
npm test -- tests/impact-review/schema.test.ts
```

Expected: FAIL because `src/impact-review/index.ts` and `src/impact-review/schema.ts` do not exist.

- [ ] **Step 3: Add the schema implementation**

Create `src/impact-review/schema.ts`:

```ts
import * as z from "zod";
import { requiredFolderFiles } from "../lead-qualification/index.js";

const safeIdSchema = z
  .string()
  .min(1)
  .max(160)
  .regex(/^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$/);

const nonEmptyTextSchema = z.string().trim().min(1).max(4000);

export const impactReviewSchemaVersion = "skilllayer_impact_review.v0.1" as const;

export const mappingStates = ["mapped", "mapped_with_warnings", "ambiguous", "unmapped"] as const;
export const scenarioReviewStates = [
  "unchanged",
  "affected_review_required",
  "updated_expected_outcome",
  "missing_edge_case",
  "accepted"
] as const;
export const approvalStates = [
  "draft",
  "needs_customer_review",
  "blocked_mapping",
  "blocked_validation",
  "approved_for_handoff",
  "revoked_after_change"
] as const;
export const handoffTargets = ["n8n_chatbot", "elevenlabs_voice"] as const;
export const handoffTargetStates = ["blocked_pending_approval", "ready_for_owner", "owner_acknowledged", "implemented_outside_skilllayer", "not_verified"] as const;
export const impactValidationStatuses = ["passed", "failed"] as const;
export const contentHashStatuses = ["fresh", "stale"] as const;
export const impactReviewBlockingCodes = [
  "MissingScenarioCoverage",
  "MappingAmbiguous",
  "MappingUnmapped",
  "ValidatorFailed",
  "StaleContentHash",
  "UnsafeSourceSummary"
] as const;

const sourceSummarySchema = z
  .object({
    source_summary_id: safeIdSchema,
    source_system: z.literal("CRM"),
    change_kind: z.literal("budget_rule_update"),
    received_at: z.string().datetime({ offset: true }),
    affected_business_area: z.literal("lead_qualification"),
    sanitized_reason: nonEmptyTextSchema
  })
  .strict();

const mappingSchema = z
  .object({
    state: z.enum(mappingStates),
    affected_rule_ids: z.array(safeIdSchema).min(1).max(12),
    warnings: z.array(z.enum(["missing_edge_case", "content_hash_stale", "scenario_review_required"])).default([])
  })
  .strict();

const affectedRuleSchema = z
  .object({
    rule_id: safeIdSchema,
    label: nonEmptyTextSchema,
    state: z.enum(mappingStates)
  })
  .strict();

const affectedScenarioSchema = z
  .object({
    scenario_id: safeIdSchema,
    title: nonEmptyTextSchema,
    state: z.enum(scenarioReviewStates),
    reason: nonEmptyTextSchema
  })
  .strict();

const folderSchema = z
  .object({
    path_label: z.literal("Lead_Qualification_Skill"),
    files: z.array(z.enum(requiredFolderFiles)).min(1).max(requiredFolderFiles.length),
    changed_files: z.array(z.enum(requiredFolderFiles)).min(1).max(requiredFolderFiles.length)
  })
  .strict();

const validationSchema = z
  .object({
    status: z.enum(impactValidationStatuses),
    blocking_codes: z.array(z.enum(impactReviewBlockingCodes)).default([]),
    content_hash_status: z.enum(contentHashStatuses)
  })
  .strict();

const approvalSchema = z
  .object({
    state: z.enum(approvalStates),
    required_reviewer: z.literal("customer_product_owner")
  })
  .strict();

const handoffTargetSchema = z
  .object({
    target: z.enum(handoffTargets),
    state: z.enum(handoffTargetStates),
    requires_update: z.boolean()
  })
  .strict();

export const impactReviewSchema = z
  .object({
    schema_version: z.literal(impactReviewSchemaVersion),
    source_summary: sourceSummarySchema,
    mapping: mappingSchema,
    affected_rules: z.array(affectedRuleSchema).min(1).max(12),
    affected_scenarios: z.array(affectedScenarioSchema).min(1).max(24),
    folder: folderSchema,
    validation: validationSchema,
    approval: approvalSchema,
    handoff_targets: z.array(handoffTargetSchema).min(1).max(2)
  })
  .strict();

export type ImpactReview = z.infer<typeof impactReviewSchema>;
export type ImpactReviewValidation = ImpactReview["validation"];
export type ImpactReviewBlockingCode = (typeof impactReviewBlockingCodes)[number];

export function parseImpactReview(input: unknown): ImpactReview {
  return impactReviewSchema.parse(input);
}
```

Create `src/impact-review/index.ts`:

```ts
export * from "./schema.js";
```

- [ ] **Step 4: Run the focused schema test to verify it passes**

Run:

```bash
npm run typecheck
npm test -- tests/impact-review/schema.test.ts
```

Expected: both commands PASS.

- [ ] **Step 5: Commit**

```bash
git add src/impact-review/schema.ts src/impact-review/index.ts tests/impact-review/schema.test.ts
git commit -m "feat: add impact review schema"
```

## Task 2: Add Cross-Reference, Safety, And Approval Readiness Helpers

**Files:**
- Create: `src/impact-review/cross-reference.ts`
- Modify: `src/impact-review/index.ts`
- Create: `tests/impact-review/cross-reference.test.ts`

- [ ] **Step 1: Write the failing helper tests**

Create `tests/impact-review/cross-reference.test.ts`:

```ts
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { buildValidationReport, parseScenarioSet, parseSkillContract } from "../../src/lead-qualification/index.js";
import {
  assertImpactReviewSafeForFixture,
  buildImpactValidationSummary,
  findImpactReviewReferenceIssues,
  isImpactApprovalActionEnabled,
  parseImpactReview,
  type ImpactReview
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
  return {
    ...baseReview,
    mapping: { state: "mapped", affected_rule_ids: ["budget.monthly_gbp"], warnings: [] },
    affected_rules: [{ rule_id: "budget.monthly_gbp", label: "Monthly GBP budget", state: "mapped" }],
    affected_scenarios: baseReview.affected_scenarios.map((scenario) => ({ ...scenario, state: "accepted" })),
    validation: { status: "passed", blocking_codes: [], content_hash_status: "fresh" },
    approval: { state: "needs_customer_review", required_reviewer: "customer_product_owner" },
    handoff_targets: baseReview.handoff_targets.map((target) => ({ ...target, state: "ready_for_owner" }))
  };
}

describe("impact review cross references", () => {
  it("accepts the synthetic budget-rule review when it references existing contract and scenario IDs", () => {
    expect(findImpactReviewReferenceIssues(baseReview, contract, scenarios)).toEqual([]);
  });

  it("reports unknown affected rules without echoing private CRM data", () => {
    const review = {
      ...baseReview,
      mapping: { ...baseReview.mapping, affected_rule_ids: ["budget.private_missing"] },
      affected_rules: [{ ...baseReview.affected_rules[0]!, rule_id: "budget.private_missing" }]
    };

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
    const review = {
      ...baseReview,
      affected_scenarios: [{ ...baseReview.affected_scenarios[0]!, scenario_id: "scenario.private_missing" }]
    };

    expect(findImpactReviewReferenceIssues(review, contract, scenarios)).toEqual([
      {
        code: "UnknownImpactScenario",
        path: "affected_scenarios[0].scenario_id",
        message: "Affected scenario is not defined in scenarios.json."
      }
    ]);
  });

  it("keeps blocked approval disabled and ready approval enabled", () => {
    expect(isImpactApprovalActionEnabled(baseReview)).toBe(false);
    expect(isImpactApprovalActionEnabled(readyReview())).toBe(true);
  });

  it("keeps missing-edge-case scenario rows disabled even if validation looks passed", () => {
    const review = {
      ...readyReview(),
      affected_scenarios: [{ ...baseReview.affected_scenarios[0]!, state: "missing_edge_case" as const }]
    };

    expect(isImpactApprovalActionEnabled(review)).toBe(false);
  });

  it("maps existing validator reports into impact-review validation summaries", () => {
    const passedReport = buildValidationReport({
      folderPath: `${process.cwd()}/fixtures/lead-qualification/valid`,
      errors: [],
      checks: []
    });
    const failedReport = buildValidationReport({
      folderPath: `${process.cwd()}/fixtures/lead-qualification/valid`,
      errors: [],
      checks: [],
      generatedAt: "2026-05-10T07:05:18.000Z"
    });

    expect(buildImpactValidationSummary(passedReport)).toEqual({
      status: "passed",
      blocking_codes: [],
      content_hash_status: "fresh"
    });
    expect(buildImpactValidationSummary(failedReport, ["MissingScenarioCoverage"])).toEqual({
      status: "failed",
      blocking_codes: ["MissingScenarioCoverage"],
      content_hash_status: "fresh"
    });
  });

  it("rejects raw CRM and lead-like source summary text for committed fixtures", () => {
    const review = {
      ...baseReview,
      source_summary: {
        ...baseReview.source_summary,
        sanitized_reason: "Raw lead_abcdef123456 budget changed from private before value to private after value."
      }
    };

    expect(assertImpactReviewSafeForFixture(baseReview)).toEqual([]);
    expect(assertImpactReviewSafeForFixture(review)).toEqual([
      {
        code: "UnsafeImpactFixture",
        path: "source_summary.sanitized_reason",
        message: "Impact fixture source summary contains raw customer-data-shaped text."
      }
    ]);
  });
});
```

- [ ] **Step 2: Run the focused helper test to verify it fails**

Run:

```bash
npm test -- tests/impact-review/cross-reference.test.ts
```

Expected: FAIL because the helper exports do not exist.

- [ ] **Step 3: Add the helper implementation**

Create `src/impact-review/cross-reference.ts`:

```ts
import {
  collectContractIds,
  requiredFolderFiles,
  type ScenarioSet,
  type SkillContract,
  type ValidationReport
} from "../lead-qualification/index.js";
import type { ImpactReview, ImpactReviewBlockingCode, ImpactReviewValidation } from "./schema.js";

export type ImpactReviewIssueCode =
  | "UnknownImpactRule"
  | "UnknownImpactScenario"
  | "FolderFileSetMismatch"
  | "ValidationSummaryMismatch"
  | "UnsafeImpactFixture";

export type ImpactReviewIssue = {
  code: ImpactReviewIssueCode;
  path: string;
  message: string;
};

const unsafeFixtureTextPatterns = [
  /\b[A-Z0-9._%+-]{1,64}@[A-Z0-9.-]{1,190}\.[A-Z]{2,24}\b/i,
  /(?<![\p{L}\p{N}])(?=(?:[+()\s./-]*\d){10,15}[+()\s./-]*(?!\d))[+()]?\d[\d\s()./-]*\d(?![\p{L}\p{N}])/u,
  /\b(?:crm|lead|contact)[_-]?[0-9a-z]{6,64}\b/i,
  /\b(raw transcript|verbatim transcript|call recording|raw before|raw after|before value|after value)\b/i
];

function issue(code: ImpactReviewIssueCode, path: string, message: string): ImpactReviewIssue {
  return { code, path, message };
}

function sameStringSet(left: readonly string[], right: readonly string[]): boolean {
  return left.length === right.length && left.every((value) => right.includes(value));
}

export function findImpactReviewReferenceIssues(
  review: ImpactReview,
  contract: SkillContract,
  scenarios: ScenarioSet
): ImpactReviewIssue[] {
  const issues: ImpactReviewIssue[] = [];
  const contractIds = collectContractIds(contract);
  const scenarioIds = new Set(scenarios.scenarios.map((scenario) => scenario.id));

  review.mapping.affected_rule_ids.forEach((ruleId, index) => {
    if (!contractIds.budget_rules.has(ruleId)) {
      issues.push(
        issue(
          "UnknownImpactRule",
          `mapping.affected_rule_ids[${index}]`,
          "Impact review references a budget rule that is not defined in skill_contract.json."
        )
      );
    }
  });

  review.affected_rules.forEach((rule, index) => {
    if (!contractIds.budget_rules.has(rule.rule_id)) {
      issues.push(issue("UnknownImpactRule", `affected_rules[${index}].rule_id`, "Affected rule is not defined in skill_contract.json."));
    }
  });

  review.affected_scenarios.forEach((scenario, index) => {
    if (!scenarioIds.has(scenario.scenario_id)) {
      issues.push(
        issue("UnknownImpactScenario", `affected_scenarios[${index}].scenario_id`, "Affected scenario is not defined in scenarios.json.")
      );
    }
  });

  if (!sameStringSet(review.folder.files, requiredFolderFiles)) {
    issues.push(issue("FolderFileSetMismatch", "folder.files", "Impact review folder file list must match the five-file folder contract."));
  }

  if (review.validation.status === "passed" && review.validation.blocking_codes.length > 0) {
    issues.push(issue("ValidationSummaryMismatch", "validation.blocking_codes", "Passed impact validation cannot include blocking codes."));
  }

  if (review.validation.content_hash_status === "stale" && !review.validation.blocking_codes.includes("StaleContentHash")) {
    issues.push(
      issue("ValidationSummaryMismatch", "validation.content_hash_status", "Stale content hashes must add the StaleContentHash blocker.")
    );
  }

  return issues;
}

export function assertImpactReviewSafeForFixture(review: ImpactReview): ImpactReviewIssue[] {
  const sourceEntries: Array<[string, string]> = [
    ["source_summary.source_summary_id", review.source_summary.source_summary_id],
    ["source_summary.received_at", review.source_summary.received_at],
    ["source_summary.sanitized_reason", review.source_summary.sanitized_reason]
  ];

  return sourceEntries.flatMap(([path, value]) =>
    unsafeFixtureTextPatterns.some((pattern) => pattern.test(value))
      ? [
          issue(
            "UnsafeImpactFixture",
            path,
            "Impact fixture source summary contains raw customer-data-shaped text."
          )
        ]
      : []
  );
}

export function buildImpactValidationSummary(
  report: ValidationReport,
  additionalBlockers: readonly ImpactReviewBlockingCode[] = [],
  contentHashStatus: ImpactReviewValidation["content_hash_status"] = "fresh"
): ImpactReviewValidation {
  const blockingCodes = new Set<ImpactReviewBlockingCode>(additionalBlockers);

  if (report.status === "failed") {
    blockingCodes.add("ValidatorFailed");
  }
  if (contentHashStatus === "stale") {
    blockingCodes.add("StaleContentHash");
  }

  return {
    status: blockingCodes.size > 0 ? "failed" : "passed",
    blocking_codes: [...blockingCodes],
    content_hash_status: contentHashStatus
  };
}

export function isImpactApprovalActionEnabled(review: ImpactReview): boolean {
  return (
    review.approval.state === "needs_customer_review" &&
    review.mapping.state === "mapped" &&
    review.validation.status === "passed" &&
    review.validation.blocking_codes.length === 0 &&
    review.validation.content_hash_status === "fresh" &&
    review.affected_scenarios.every((scenario) => scenario.state === "accepted" || scenario.state === "updated_expected_outcome") &&
    review.handoff_targets.every((target) => target.state === "ready_for_owner" || target.requires_update === false)
  );
}
```

Modify `src/impact-review/index.ts`:

```ts
export * from "./cross-reference.js";
export * from "./schema.js";
```

- [ ] **Step 4: Run the focused helper test to verify it passes**

Run:

```bash
npm run typecheck
npm test -- tests/impact-review/cross-reference.test.ts
```

Expected: both commands PASS.

- [ ] **Step 5: Commit**

```bash
git add src/impact-review/cross-reference.ts src/impact-review/index.ts tests/impact-review/cross-reference.test.ts
git commit -m "feat: validate impact review references"
```

## Task 3: Commit The Synthetic Budget-Rule Impact Fixture

**Files:**
- Create: `fixtures/impact-review/budget-rule-missing-scenario.json`
- Modify: `tests/impact-review/cross-reference.test.ts`

- [ ] **Step 1: Add failing fixture-load coverage**

Append this import to the existing import from `../../src/impact-review/index.js` in `tests/impact-review/cross-reference.test.ts`:

```ts
  type ImpactReviewIssue
```

Add this helper below the `readyReview()` helper:

```ts
function loadFixture(path: string): ImpactReview {
  return parseImpactReview(JSON.parse(readFileSync(path, "utf8")));
}
```

Add these tests inside the `describe("impact review cross references", () => {` block:

```ts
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
    expect(isImpactApprovalActionEnabled(review)).toBe(false);
  });

  it("keeps handoff targets read-only and blocked before approval", () => {
    const review = loadFixture("fixtures/impact-review/budget-rule-missing-scenario.json");

    expect(review.handoff_targets).toEqual([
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
    ]);
  });
```

- [ ] **Step 2: Run the fixture tests to verify they fail**

Run:

```bash
npm test -- tests/impact-review/cross-reference.test.ts -t "committed missing-scenario fixture|handoff targets"
```

Expected: FAIL because `fixtures/impact-review/budget-rule-missing-scenario.json` does not exist.

- [ ] **Step 3: Add the synthetic fixture**

Create `fixtures/impact-review/budget-rule-missing-scenario.json`:

```json
{
  "schema_version": "skilllayer_impact_review.v0.1",
  "source_summary": {
    "source_summary_id": "source.summary.2026-05-10-budget-rules",
    "source_system": "CRM",
    "change_kind": "budget_rule_update",
    "received_at": "2026-05-10T07:05:18Z",
    "affected_business_area": "lead_qualification",
    "sanitized_reason": "Accommodation budget rule changed upstream"
  },
  "mapping": {
    "state": "mapped_with_warnings",
    "affected_rule_ids": [
      "budget.monthly_gbp"
    ],
    "warnings": [
      "missing_edge_case"
    ]
  },
  "affected_rules": [
    {
      "rule_id": "budget.monthly_gbp",
      "label": "Monthly GBP budget",
      "state": "mapped_with_warnings"
    }
  ],
  "affected_scenarios": [
    {
      "scenario_id": "scenario.clear.chat.1",
      "title": "Clear chat lead",
      "state": "affected_review_required",
      "reason": "References budget.monthly_gbp after the upstream budget-rule update"
    },
    {
      "scenario_id": "scenario.clear.voice.1",
      "title": "Clear voice lead",
      "state": "affected_review_required",
      "reason": "References budget.monthly_gbp after the upstream budget-rule update"
    },
    {
      "scenario_id": "scenario.missing_room.chat.1",
      "title": "Missing room chat",
      "state": "missing_edge_case",
      "reason": "Budget edge coverage needs customer review before handoff"
    }
  ],
  "folder": {
    "path_label": "Lead_Qualification_Skill",
    "files": [
      "README.md",
      "current_flow_audit.md",
      "skill_contract.json",
      "scenarios.json",
      "approval.md"
    ],
    "changed_files": [
      "skill_contract.json",
      "scenarios.json",
      "approval.md"
    ]
  },
  "validation": {
    "status": "failed",
    "blocking_codes": [
      "MissingScenarioCoverage"
    ],
    "content_hash_status": "fresh"
  },
  "approval": {
    "state": "blocked_validation",
    "required_reviewer": "customer_product_owner"
  },
  "handoff_targets": [
    {
      "target": "n8n_chatbot",
      "state": "blocked_pending_approval",
      "requires_update": true
    },
    {
      "target": "elevenlabs_voice",
      "state": "blocked_pending_approval",
      "requires_update": true
    }
  ]
}
```

- [ ] **Step 4: Run the fixture tests to verify they pass**

Run:

```bash
npm run typecheck
npm test -- tests/impact-review/cross-reference.test.ts
```

Expected: both commands PASS.

- [ ] **Step 5: Commit**

```bash
git add fixtures/impact-review/budget-rule-missing-scenario.json tests/impact-review/cross-reference.test.ts
git commit -m "test: add synthetic impact review fixture"
```

## Task 4: Render The Fixture-Driven HTML Prototype

**Files:**
- Create: `src/impact-review/prototype.ts`
- Modify: `src/impact-review/index.ts`
- Create: `tests/impact-review/prototype.test.ts`
- Create: `scripts/impact-review/render-prototype.ts`
- Modify: `package.json`
- Generate: `/Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/impact-review-handoff-workspace-20260510/fixture-first-prototype.html`

- [ ] **Step 1: Write the failing prototype tests**

Create `tests/impact-review/prototype.test.ts`:

```ts
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { isImpactApprovalActionEnabled, parseImpactReview, renderImpactReviewPrototype } from "../../src/impact-review/index.js";

const review = parseImpactReview(JSON.parse(readFileSync("fixtures/impact-review/budget-rule-missing-scenario.json", "utf8")));

describe("impact review prototype renderer", () => {
  it("renders the approved workspace shell around impact-review content", () => {
    const html = renderImpactReviewPrototype(review);

    expect(html).toContain("SkillLayer");
    expect(html).toContain("University Living");
    expect(html).toContain("Lead_Qualification_Skill");
    expect(html).toContain("Skills");
    expect(html).toContain("Connectors");
    expect(html).toContain("Impact review");
  });

  it("shows sanitized source summary, blocker, affected scenarios, and read-only handoff targets", () => {
    const html = renderImpactReviewPrototype(review);

    expect(html).toContain("Upstream budget-rule update interpreted by SkillLayer");
    expect(html).toContain("Approval blocked");
    expect(html).toContain("Missing scenario coverage");
    expect(html).toContain("Clear chat lead");
    expect(html).toContain("n8n chatbot");
    expect(html).toContain("ElevenLabs voice");
    expect(html).toContain("Read-only handoff target");
  });

  it("does not render raw CRM browsing, sync, write, assignment, due date, or live verification actions", () => {
    const html = renderImpactReviewPrototype(review).toLowerCase();

    expect(html).not.toContain("crm record");
    expect(html).not.toContain("raw payload");
    expect(html).not.toContain("sync to n8n");
    expect(html).not.toContain("write to elevenlabs");
    expect(html).not.toContain("assign owner");
    expect(html).not.toContain("due date");
    expect(html).not.toContain("verified live");
  });

  it("keeps approval visually and semantically disabled while the fixture is blocked", () => {
    const html = renderImpactReviewPrototype(review);

    expect(isImpactApprovalActionEnabled(review)).toBe(false);
    expect(html).toContain("<button class=\"approval-button\" disabled>");
    expect(html).toContain("Approval requires scenario coverage");
  });
});
```

- [ ] **Step 2: Run the prototype test to verify it fails**

Run:

```bash
npm test -- tests/impact-review/prototype.test.ts
```

Expected: FAIL because `renderImpactReviewPrototype` is not exported.

- [ ] **Step 3: Add the prototype renderer**

Create `src/impact-review/prototype.ts`:

```ts
import { isImpactApprovalActionEnabled } from "./cross-reference.js";
import type { ImpactReview } from "./schema.js";

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function titleCaseState(value: string): string {
  return value
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function statusClass(value: string): string {
  if (value.includes("blocked") || value.includes("missing") || value === "failed") {
    return "is-blocked";
  }
  if (value.includes("ready") || value.includes("accepted") || value === "passed") {
    return "is-ready";
  }
  return "is-warning";
}

function renderPill(value: string): string {
  return `<span class="pill ${statusClass(value)}">${escapeHtml(titleCaseState(value))}</span>`;
}

function renderScenarioRows(review: ImpactReview): string {
  return review.affected_scenarios
    .map(
      (scenario) => `
        <article class="entity-row">
          <div>
            <p class="eyebrow">${escapeHtml(scenario.scenario_id)}</p>
            <h3>${escapeHtml(scenario.title)}</h3>
            <p>${escapeHtml(scenario.reason)}</p>
          </div>
          ${renderPill(scenario.state)}
        </article>`
    )
    .join("");
}

function renderChangedFiles(review: ImpactReview): string {
  return review.folder.changed_files
    .map((file) => `<li><span>${escapeHtml(file)}</span><span class="mono">fresh hash</span></li>`)
    .join("");
}

function renderHandoffTargets(review: ImpactReview): string {
  return review.handoff_targets
    .map((target) => {
      const label = target.target === "n8n_chatbot" ? "n8n chatbot" : "ElevenLabs voice";
      return `
        <article class="handoff-row">
          <div>
            <p class="eyebrow">Read-only handoff target</p>
            <h3>${label}</h3>
            <p>${target.requires_update ? "Approved folder changes require downstream implementation." : "No downstream update required."}</p>
          </div>
          ${renderPill(target.state)}
        </article>`;
    })
    .join("");
}

export function renderImpactReviewPrototype(review: ImpactReview): string {
  const approvalEnabled = isImpactApprovalActionEnabled(review);
  const approvalCopy = approvalEnabled ? "Approve for handoff" : "Approval requires scenario coverage";
  const sourceSummary = review.source_summary;

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>SkillLayer Impact Review And Handoff Workspace</title>
  <style>
    :root {
      color-scheme: dark;
      --bg: #080a0d;
      --panel: #11161d;
      --panel-2: #151b23;
      --line: #27313d;
      --text: #f3f6f8;
      --muted: #9aa7b4;
      --blocked: #e2a23b;
      --ready: #6ec28b;
      --warning: #b8c2cc;
      --focus: #d8b45f;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      background: var(--bg);
      color: var(--text);
      font-family: "Aptos", "Helvetica Neue", sans-serif;
      font-size: 16px;
      line-height: 1.45;
    }
    a { color: inherit; }
    .workspace {
      display: grid;
      grid-template-columns: 248px minmax(0, 1fr) 320px;
      min-height: 100vh;
    }
    .rail, .handoff, .main {
      border-right: 1px solid var(--line);
      padding: 24px;
    }
    .handoff {
      border-right: 0;
      border-left: 1px solid var(--line);
      background: #0d1117;
    }
    .brand { margin-bottom: 28px; }
    .brand strong { display: block; font-size: 20px; }
    .brand span, .eyebrow, .muted { color: var(--muted); }
    .eyebrow {
      margin: 0 0 6px;
      font-size: 12px;
      letter-spacing: 0;
      text-transform: uppercase;
    }
    .nav {
      display: grid;
      gap: 8px;
      margin-bottom: 24px;
    }
    .nav a {
      display: flex;
      min-height: 44px;
      align-items: center;
      border-radius: 8px;
      padding: 0 12px;
      text-decoration: none;
      color: var(--muted);
    }
    .nav a.active {
      background: var(--panel-2);
      color: var(--text);
      border: 1px solid var(--line);
    }
    .folder-card, .blocker, .source, .entity-row, .handoff-row, .audit {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel);
    }
    .folder-card { padding: 16px; }
    .folder-card ul, .changed-files {
      list-style: none;
      padding: 0;
      margin: 12px 0 0;
      display: grid;
      gap: 8px;
    }
    .folder-card li, .changed-files li {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      color: var(--muted);
    }
    .main {
      min-width: 0;
      display: grid;
      gap: 18px;
      align-content: start;
    }
    .topbar {
      display: flex;
      align-items: start;
      justify-content: space-between;
      gap: 20px;
    }
    h1, h2, h3, p { margin-top: 0; }
    h1 { margin-bottom: 8px; font-size: 28px; line-height: 1.15; }
    h2 { margin-bottom: 12px; font-size: 18px; }
    h3 { margin-bottom: 4px; font-size: 16px; }
    p { margin-bottom: 0; }
    .blocker {
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 16px;
      padding: 18px;
      border-color: rgba(226, 162, 59, 0.65);
      background: #1a1510;
    }
    .source, .audit { padding: 16px; }
    .entity-stack, .handoff-stack {
      display: grid;
      gap: 10px;
    }
    .entity-row, .handoff-row {
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      align-items: center;
      gap: 12px;
      padding: 14px;
    }
    .pill {
      display: inline-flex;
      min-height: 28px;
      align-items: center;
      border-radius: 999px;
      padding: 0 10px;
      white-space: nowrap;
      border: 1px solid var(--line);
      font-size: 13px;
    }
    .is-blocked { color: var(--blocked); border-color: rgba(226, 162, 59, 0.55); }
    .is-ready { color: var(--ready); border-color: rgba(110, 194, 139, 0.55); }
    .is-warning { color: var(--warning); }
    .approval-button {
      min-height: 44px;
      border-radius: 8px;
      border: 1px solid var(--line);
      padding: 0 16px;
      background: #2a2115;
      color: var(--blocked);
      font: inherit;
    }
    .approval-button:not(:disabled) {
      background: #173322;
      color: var(--ready);
      cursor: pointer;
    }
    .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 13px; }
    @media (max-width: 1199px) {
      .workspace { grid-template-columns: 204px minmax(0, 1fr); }
      .handoff { grid-column: 2; border-left: 0; border-top: 1px solid var(--line); }
    }
    @media (max-width: 767px) {
      .workspace { display: block; }
      .rail, .main, .handoff { border: 0; border-bottom: 1px solid var(--line); padding: 18px; }
      .topbar, .blocker, .entity-row, .handoff-row { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="workspace">
    <aside class="rail" aria-label="Workspace navigation">
      <div class="brand">
        <strong>SkillLayer</strong>
        <span>University Living</span>
      </div>
      <nav class="nav">
        <a class="active" href="#impact">Skills</a>
        <a href="#handoff">Connectors</a>
        <a href="#impact">Workflows</a>
        <a href="#audit">Suggested Skills</a>
      </nav>
      <section class="folder-card" aria-labelledby="folder-title">
        <p class="eyebrow">Selected skill</p>
        <h2 id="folder-title">${escapeHtml(review.folder.path_label)}</h2>
        ${renderPill(review.approval.state)}
        <ul>
          ${review.folder.files.map((file) => `<li><span>${escapeHtml(file)}</span></li>`).join("")}
        </ul>
      </section>
    </aside>
    <main class="main" id="impact">
      <div class="topbar">
        <div>
          <p class="eyebrow">Impact review</p>
          <h1>Budget-rule update requires approval before handoff</h1>
          <p class="muted">Upstream budget-rule update interpreted by SkillLayer.</p>
        </div>
        ${renderPill(review.mapping.state)}
      </div>
      <section class="blocker" role="alert" aria-live="assertive">
        <div>
          <p class="eyebrow">Approval blocked</p>
          <h2>Missing scenario coverage</h2>
          <p>${escapeHtml(review.validation.blocking_codes.join(", "))} must be resolved before n8n or ElevenLabs owners use the folder.</p>
        </div>
        <button class="approval-button"${approvalEnabled ? "" : " disabled"}>${approvalCopy}</button>
      </section>
      <section class="source" aria-labelledby="source-title">
        <p class="eyebrow">Sanitized source summary</p>
        <h2 id="source-title">${escapeHtml(sourceSummary.sanitized_reason)}</h2>
        <p class="muted">${escapeHtml(sourceSummary.source_system)} / ${escapeHtml(sourceSummary.change_kind)} / ${escapeHtml(sourceSummary.received_at)}</p>
      </section>
      <section aria-labelledby="rules-title">
        <h2 id="rules-title">Affected rule</h2>
        <div class="entity-stack">
          ${review.affected_rules
            .map(
              (rule) => `
                <article class="entity-row">
                  <div>
                    <p class="eyebrow">${escapeHtml(rule.rule_id)}</p>
                    <h3>${escapeHtml(rule.label)}</h3>
                    <p>Mapped from sanitized source summary.</p>
                  </div>
                  ${renderPill(rule.state)}
                </article>`
            )
            .join("")}
        </div>
      </section>
      <section aria-labelledby="scenario-title">
        <h2 id="scenario-title">Affected scenarios</h2>
        <div class="entity-stack">${renderScenarioRows(review)}</div>
      </section>
      <section class="audit" id="audit" aria-labelledby="audit-title">
        <p class="eyebrow">Folder evidence</p>
        <h2 id="audit-title">Changed files and content hashes</h2>
        <ul class="changed-files">${renderChangedFiles(review)}</ul>
      </section>
    </main>
    <aside class="handoff" id="handoff" aria-label="Read-only handoff targets">
      <p class="eyebrow">Handoff targets</p>
      <h2>Blocked pending approval</h2>
      <p class="muted">Live agent tools remain unchanged until approved folder handoff.</p>
      <div class="handoff-stack">${renderHandoffTargets(review)}</div>
    </aside>
  </div>
</body>
</html>`;
}
```

Modify `src/impact-review/index.ts`:

```ts
export * from "./cross-reference.js";
export * from "./prototype.js";
export * from "./schema.js";
```

- [ ] **Step 4: Add the renderer script and package command**

Create `scripts/impact-review/render-prototype.ts`:

```ts
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname } from "node:path";
import { parseImpactReview, renderImpactReviewPrototype } from "../../src/impact-review/index.js";

const fixturePath = "fixtures/impact-review/budget-rule-missing-scenario.json";
const defaultOutputPath =
  "/Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/impact-review-handoff-workspace-20260510/fixture-first-prototype.html";
const outputPath = process.argv[2] ?? defaultOutputPath;

const review = parseImpactReview(JSON.parse(await readFile(fixturePath, "utf8")));
const html = renderImpactReviewPrototype(review);

await mkdir(dirname(outputPath), { recursive: true });
await writeFile(outputPath, html);

console.log(`Wrote ${outputPath}`);
```

Modify `package.json` so the `scripts` section includes `prototype:impact-review`:

```json
{
  "scripts": {
    "typecheck": "tsc --build --pretty false",
    "test": "vitest run",
    "fixtures:lead-qualification": "tsx scripts/dev/write-lead-qualification-fixtures.ts",
    "validate:lead-qualification": "tsx scripts/lead-qualification/validate.ts",
    "assert:no-customer-artifacts": "tsx scripts/security/assert-no-tracked-customer-artifacts.ts",
    "scan:customer-artifacts": "tsx scripts/security/scan-customer-artifacts.ts",
    "prototype:impact-review": "tsx scripts/impact-review/render-prototype.ts"
  }
}
```

Keep all existing top-level `package.json` fields unchanged.

- [ ] **Step 5: Run the renderer tests and generate the artifact**

Run:

```bash
npm run typecheck
npm test -- tests/impact-review/prototype.test.ts
npm run prototype:impact-review
```

Expected:

- `npm run typecheck` PASS.
- Prototype tests PASS.
- Renderer prints `Wrote /Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/impact-review-handoff-workspace-20260510/fixture-first-prototype.html`.

- [ ] **Step 6: Commit**

```bash
git add package.json src/impact-review/prototype.ts src/impact-review/index.ts tests/impact-review/prototype.test.ts scripts/impact-review/render-prototype.ts
git commit -m "feat: render impact review prototype"
```

Do not `git add` the generated gstack HTML artifact unless the repository is intentionally tracking files under `/Users/nirmit/.gstack/`. The artifact lives outside the repo and is produced by the script.

## Task 5: Add Design Contract, QA Checklist, And README Entry

**Files:**
- Create: `docs/impact-review-design.md`
- Create: `docs/impact-review-qa.md`
- Modify: `README.md`
- Create: `tests/docs/impact-review-docs.test.ts`

- [ ] **Step 1: Write failing docs coverage**

Create `tests/docs/impact-review-docs.test.ts`:

```ts
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

describe("impact review docs", () => {
  it("documents the local design contract for the fixture-first prototype", () => {
    const text = readFileSync("docs/impact-review-design.md", "utf8");

    expect(text).toContain("dark operator workspace");
    expect(text).toContain("Approval blocked");
    expect(text).toContain("Read-only handoff target");
    expect(text).toContain("Do not display raw CRM records");
  });

  it("documents the responsive and accessibility QA path", () => {
    const text = readFileSync("docs/impact-review-qa.md", "utf8");

    expect(text).toContain("Desktop >= 1200px");
    expect(text).toContain("Mobile < 768px");
    expect(text).toContain("Tab order");
    expect(text).toContain("approval blockers");
  });

  it("keeps the root README prototype command discoverable", () => {
    const text = readFileSync("README.md", "utf8");

    expect(text).toContain("npm run prototype:impact-review");
    expect(text).toContain("fixture-first-prototype.html");
  });
});
```

- [ ] **Step 2: Run docs tests to verify they fail**

Run:

```bash
npm test -- tests/docs/impact-review-docs.test.ts
```

Expected: FAIL because the new docs do not exist and the README does not mention the prototype command.

- [ ] **Step 3: Add the design contract doc**

Create `docs/impact-review-design.md`:

```md
# Impact Review Design Contract

This contract applies to the fixture-first Impact Review And Handoff Workspace prototype.

## Product Boundary

- Show SkillLayer's interpreted impact of an upstream budget-rule update.
- Do not display raw CRM records, raw CRM payloads, lead names, emails, phone numbers, CRM record IDs, transcripts, or raw before/after values.
- Keep `Lead_Qualification_Skill` as the reviewed source of truth.
- Keep n8n chatbot and ElevenLabs voice as read-only handoff targets.
- Do not show write, sync, mutate, assign, due-date, or live verification actions.

## Visual System

- Use a dark operator workspace.
- Keep the approved C.B shell shape: left product rail, active Skills tab, selected `Lead_Qualification_Skill`, center impact review, right read-only handoff targets.
- Use restrained amber for `Approval blocked` and missing evidence.
- Use green only for verified pass or ready states.
- Cards are only for repeated entities: affected rules, affected scenarios, changed files, and handoff targets.
- Do not put cards inside cards.
- Keep handoff target rows visually secondary to approval blockers and affected scenarios.

## Product Copy

- Use `Upstream budget-rule update interpreted by SkillLayer`.
- Use `Approval blocked`.
- Use `Missing scenario coverage`.
- Use `Read-only handoff target`.
- Use `Approve for handoff` only when fixture state is approval-ready.

## State Rules

- Approval is disabled when mapping is `ambiguous` or `unmapped`.
- Approval is disabled when validation status is `failed`.
- Approval is disabled when `content_hash_status` is `stale`.
- Approval is disabled when any affected scenario is `affected_review_required` or `missing_edge_case`.
- Handoff targets remain `blocked_pending_approval` until approval is complete.
```

- [ ] **Step 4: Add the QA checklist doc**

Create `docs/impact-review-qa.md`:

```md
# Impact Review QA Checklist

Use this checklist against:

`/Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/impact-review-handoff-workspace-20260510/fixture-first-prototype.html`

## Desktop >= 1200px

- Left rail, center impact review, and right handoff targets are all visible.
- First scan order shows approval blocker, sanitized source summary, affected rule, affected scenarios, folder state, and handoff targets.
- Approval blockers are visible without scrolling.
- Handoff targets are visually secondary to approval evidence.

## Tablet 768-1199px

- Handoff targets move below or after the center impact review.
- Approval blocker remains above affected scenarios.
- Changed files and audit evidence remain reachable without losing context.

## Mobile < 768px

- Layout becomes a single-column task stack.
- Approval blockers are not hidden behind tabs.
- Handoff targets may collapse below impact evidence.
- Text stays inside its container and touch targets remain at least 44px.

## Keyboard

- Tab order follows workspace nav, approval blocker, source summary, affected rule, affected scenarios, changed files, handoff targets, audit evidence, and approval button.
- Disabled approval has adjacent text explaining why it is disabled.
- Focus states are visible on interactive rows and buttons.

## Screen Reader

- Navigation, main impact review, complementary handoff targets, and audit evidence use landmarks.
- Approval-blocking errors use assertive live-region semantics.
- Loading or nonblocking status changes use polite live-region semantics.
- Blocked, warning, ready, and approved states are text labels, not color alone.

## Data Safety

- No raw CRM records appear.
- No raw CRM payload appears.
- No lead names, emails, phone numbers, CRM record IDs, transcripts, or raw before/after values appear.
- n8n and ElevenLabs rows do not imply write access or live verification.
```

- [ ] **Step 5: Add the README prototype entry**

Append this section to `README.md` after the existing validator quickstart or local commands section:

````md
## Impact Review Prototype

The fixture-first Impact Review prototype uses synthetic data only. It renders SkillLayer's interpreted impact of an upstream budget-rule update without raw CRM records, lead data, or live n8n/ElevenLabs writes.

Run:

```bash
npm run prototype:impact-review
```

The command writes:

`/Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/impact-review-handoff-workspace-20260510/fixture-first-prototype.html`

Verify the contract and UI support docs:

```bash
npm test -- tests/impact-review tests/docs/impact-review-docs.test.ts
```
````

- [ ] **Step 6: Run docs coverage**

Run:

```bash
npm run typecheck
npm test -- tests/docs/impact-review-docs.test.ts
```

Expected: both commands PASS.

- [ ] **Step 7: Commit**

```bash
git add docs/impact-review-design.md docs/impact-review-qa.md README.md tests/docs/impact-review-docs.test.ts
git commit -m "docs: add impact review prototype contract"
```

## Task 6: Final Verification

**Files:**
- No new source files.
- Verify: full repo and generated artifact.

- [ ] **Step 1: Run full repository checks**

Run:

```bash
npm run typecheck
npm test
npm run assert:no-customer-artifacts
npm run scan:customer-artifacts
npm run validate:lead-qualification -- fixtures/lead-qualification/valid
npm run prototype:impact-review
```

Expected:

- Typecheck PASS.
- Test suite PASS.
- Customer artifact assert PASS with no tracked customer artifacts.
- Customer artifact scan PASS.
- Lead-qualification fixture validation returns JSON with `"status": "passed"`.
- Prototype command rewrites `/Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/impact-review-handoff-workspace-20260510/fixture-first-prototype.html`.

- [ ] **Step 2: Inspect the generated HTML for product-boundary regressions**

Run:

```bash
rg -n "crm record|raw payload|sync to n8n|write to elevenlabs|assign owner|due date|verified live|@[a-zA-Z0-9.-]+|lead[_-]?[0-9a-z]{6,}" /Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/impact-review-handoff-workspace-20260510/fixture-first-prototype.html
```

Expected: no matches.

- [ ] **Step 3: Inspect git status**

Run:

```bash
git status --short
```

Expected: only intentional tracked repo changes are present. The generated gstack HTML artifact is outside the repo and does not appear in this status.

- [ ] **Step 4: Commit final cleanups if needed**

If Task 6 surfaced documentation or test cleanup changes, commit them:

```bash
git add README.md docs/impact-review-design.md docs/impact-review-qa.md tests/impact-review tests/docs src/impact-review scripts/impact-review package.json fixtures/impact-review
git commit -m "chore: verify impact review prototype"
```

If there are no cleanup changes, do not create an empty commit.

## Self-Review Notes

- Spec coverage: The plan covers the P1 fixture-first schema, one synthetic impact fixture, cross-reference tests, safety checks, existing validator-report summary mapping, blocked approval state, read-only n8n/ElevenLabs handoff targets, approved C.B shell lineage, design contract, and responsive/accessibility QA checklist.
- Explicitly out of scope: raw CRM display, direct n8n/ElevenLabs mutation, approval ladder implementation, broader PII fixture expansion, callable API graduation, and production frontend app creation.
- Type consistency: `ImpactReview`, `ImpactReviewValidation`, `ImpactReviewBlockingCode`, `findImpactReviewReferenceIssues`, `assertImpactReviewSafeForFixture`, `buildImpactValidationSummary`, `isImpactApprovalActionEnabled`, and `renderImpactReviewPrototype` are defined before later tasks use them.
- Placeholder scan: No task relies on unspecified implementation work. All code and fixture steps include concrete content and exact commands.
