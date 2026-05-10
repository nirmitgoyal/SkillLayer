import {
  collectContractIds,
  requiredFolderFiles,
  type ScenarioSet,
  type SkillContract,
  type ValidationReport
} from "../lead-qualification/index.js";
import { handoffTargets, impactReviewBlockingCodes, type ImpactReview, type ImpactReviewBlockingCode, type ImpactReviewValidation } from "./schema.js";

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
  /\b(?:crm|lead|contact)(?=[a-z0-9_.:-]*\d)[a-z0-9_.:-]{6,96}\b/i,
  /\b(?:crm record|raw payload|sync to n8n|write to elevenlabs|assign owner|due date|verified live)\b/i,
  /\b(raw transcript|verbatim transcript|call recording|raw before|raw after|before value|after value)\b/i
];
const unsafeFixtureMessage = "Impact fixture contains raw customer-data-shaped text.";

function issue(code: ImpactReviewIssueCode, path: string, message: string): ImpactReviewIssue {
  return { code, path, message };
}

function sameStringSet(left: readonly string[], right: readonly string[]): boolean {
  const leftSet = new Set(left);
  const rightSet = new Set(right);
  return left.length === right.length && leftSet.size === left.length && rightSet.size === right.length && right.every((value) => leftSet.has(value));
}

function isUnsafeFixtureText(value: string): boolean {
  return unsafeFixtureTextPatterns.some((pattern) => pattern.test(value));
}

function isImpactHandoffTargetReady(target: ImpactReview["handoff_targets"][number]): boolean {
  if (target.requires_update) {
    return target.state === "ready_for_owner";
  }

  return target.state === "ready_for_owner" || target.state === "owner_acknowledged" || target.state === "implemented_outside_skilllayer";
}

function hasExactImpactHandoffTargets(review: ImpactReview): boolean {
  return sameStringSet(
    review.handoff_targets.map((target) => target.target),
    handoffTargets
  );
}

function hasMissingScenarioCoverage(review: ImpactReview, scenarios: ScenarioSet): boolean {
  const affectedRuleIds = new Set(review.mapping.affected_rule_ids);
  const reviewedScenarioIds = new Set(review.affected_scenarios.map((scenario) => scenario.scenario_id));

  return scenarios.scenarios.some((scenario) => {
    const budgetRuleId = scenario.expected.budget_rule_id;
    return budgetRuleId !== undefined && affectedRuleIds.has(budgetRuleId) && !reviewedScenarioIds.has(scenario.id);
  });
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

  review.affected_rules.forEach((affectedRule, index) => {
    if (!contractIds.budget_rules.has(affectedRule.rule_id)) {
      issues.push(issue("UnknownImpactRule", `affected_rules[${index}].rule_id`, "Affected rule is not defined in skill_contract.json."));
    }
  });

  review.affected_scenarios.forEach((affectedScenario, index) => {
    if (!scenarioIds.has(affectedScenario.scenario_id)) {
      issues.push(
        issue("UnknownImpactScenario", `affected_scenarios[${index}].scenario_id`, "Affected scenario is not defined in scenarios.json.")
      );
    }
  });

  if (!sameStringSet(review.folder.files, requiredFolderFiles)) {
    issues.push(issue("FolderFileSetMismatch", "folder.files", "Impact review folder file list must match the five-file folder contract."));
  }

  if (
    !sameStringSet(
      review.mapping.affected_rule_ids,
      review.affected_rules.map((rule) => rule.rule_id)
    )
  ) {
    issues.push(
      issue("ValidationSummaryMismatch", "affected_rules", "Impact review affected rule rows must match mapping affected rule IDs.")
    );
  }

  if (review.validation.status === "passed" && review.validation.blocking_codes.length > 0) {
    issues.push(issue("ValidationSummaryMismatch", "validation.blocking_codes", "Passed impact validation cannot include blocking codes."));
  }

  if (review.validation.status === "failed" && review.validation.blocking_codes.length === 0) {
    issues.push(issue("ValidationSummaryMismatch", "validation.blocking_codes", "Failed impact validation must include at least one blocking code."));
  }

  if (review.validation.content_hash_status === "stale" && !review.validation.blocking_codes.includes("StaleContentHash")) {
    issues.push(
      issue("ValidationSummaryMismatch", "validation.content_hash_status", "Stale content hashes must add the StaleContentHash blocker.")
    );
  }

  const hasRuleOrScenarioShapeIssues = issues.some(
    (currentIssue) =>
      currentIssue.code === "UnknownImpactRule" ||
      currentIssue.code === "UnknownImpactScenario" ||
      (currentIssue.code === "ValidationSummaryMismatch" && currentIssue.path === "affected_rules")
  );

  if (
    !hasRuleOrScenarioShapeIssues &&
    hasMissingScenarioCoverage(review, scenarios) &&
    !review.validation.blocking_codes.includes("MissingScenarioCoverage")
  ) {
    issues.push(
      issue(
        "ValidationSummaryMismatch",
        "affected_scenarios",
        "Impact review must include every scenario that references an affected budget rule, or keep MissingScenarioCoverage blocking approval."
      )
    );
  }

  return issues;
}

export function assertImpactReviewSafeForFixture(review: ImpactReview): ImpactReviewIssue[] {
  const sourceSummary = review.source_summary;
  const fields: Array<{ path: string; value: string }> = [
    { path: "source_summary.source_summary_id", value: sourceSummary.source_summary_id },
    { path: "source_summary.source_system", value: sourceSummary.source_system },
    { path: "source_summary.change_kind", value: sourceSummary.change_kind },
    { path: "source_summary.affected_business_area", value: sourceSummary.affected_business_area },
    { path: "source_summary.sanitized_reason", value: sourceSummary.sanitized_reason },
    { path: "mapping.state", value: review.mapping.state },
    { path: "approval.required_reviewer", value: review.approval.required_reviewer }
  ];

  review.mapping.affected_rule_ids.forEach((ruleId, index) => {
    fields.push({ path: `mapping.affected_rule_ids[${index}]`, value: ruleId });
  });

  review.mapping.warnings.forEach((warning, index) => {
    fields.push({ path: `mapping.warnings[${index}]`, value: warning });
  });

  review.affected_rules.forEach((affectedRule, index) => {
    fields.push({ path: `affected_rules[${index}].rule_id`, value: affectedRule.rule_id });
    fields.push({ path: `affected_rules[${index}].label`, value: affectedRule.label });
    fields.push({ path: `affected_rules[${index}].state`, value: affectedRule.state });
  });

  review.affected_scenarios.forEach((affectedScenario, index) => {
    fields.push({ path: `affected_scenarios[${index}].scenario_id`, value: affectedScenario.scenario_id });
    fields.push({ path: `affected_scenarios[${index}].title`, value: affectedScenario.title });
    fields.push({ path: `affected_scenarios[${index}].state`, value: affectedScenario.state });
    fields.push({ path: `affected_scenarios[${index}].reason`, value: affectedScenario.reason });
  });

  fields.push({ path: "folder.path_label", value: review.folder.path_label });
  review.folder.files.forEach((file, index) => {
    fields.push({ path: `folder.files[${index}]`, value: file });
  });
  review.folder.changed_files.forEach((file, index) => {
    fields.push({ path: `folder.changed_files[${index}]`, value: file });
  });
  fields.push({ path: "validation.status", value: review.validation.status });
  review.validation.blocking_codes.forEach((code, index) => {
    fields.push({ path: `validation.blocking_codes[${index}]`, value: code });
  });
  fields.push({ path: "validation.content_hash_status", value: review.validation.content_hash_status });
  fields.push({ path: "approval.state", value: review.approval.state });
  review.handoff_targets.forEach((target, index) => {
    fields.push({ path: `handoff_targets[${index}].target`, value: target.target });
    fields.push({ path: `handoff_targets[${index}].state`, value: target.state });
  });

  return fields
    .filter(({ value }) => isUnsafeFixtureText(value))
    .map(({ path }) => issue("UnsafeImpactFixture", path, unsafeFixtureMessage));
}

export function buildImpactValidationSummary(
  report: ValidationReport,
  additionalBlockers: readonly ImpactReviewBlockingCode[] = [],
  contentHashStatus: ImpactReviewValidation["content_hash_status"] = "fresh"
): ImpactReviewValidation {
  const blockers = new Set<ImpactReviewBlockingCode>(additionalBlockers);

  if (report.status === "failed") {
    blockers.add("ValidatorFailed");
  }
  if (contentHashStatus === "stale") {
    blockers.add("StaleContentHash");
  }

  return {
    status: blockers.size > 0 ? "failed" : "passed",
    blocking_codes: impactReviewBlockingCodes.filter((code) => blockers.has(code)),
    content_hash_status: contentHashStatus
  };
}

export function isImpactApprovalActionEnabled(review: ImpactReview, issues: readonly ImpactReviewIssue[] = []): boolean {
  return (
    issues.length === 0 &&
    review.approval.state === "needs_customer_review" &&
    review.mapping.state === "mapped" &&
    review.mapping.warnings.length === 0 &&
    review.validation.status === "passed" &&
    review.validation.blocking_codes.length === 0 &&
    review.validation.content_hash_status === "fresh" &&
    sameStringSet(
      review.mapping.affected_rule_ids,
      review.affected_rules.map((rule) => rule.rule_id)
    ) &&
    review.affected_rules.every((rule) => rule.state === "mapped") &&
    review.affected_scenarios.every((scenario) => scenario.state === "accepted" || scenario.state === "updated_expected_outcome") &&
    hasExactImpactHandoffTargets(review) &&
    review.handoff_targets.every((target) => isImpactHandoffTargetReady(target))
  );
}
