import { describe, expect, it } from "vitest";

import {
  parseSkillPackageValidation,
  parseSkillUpdatePr,
  skillPackageValidationStatuses,
  skillUpdatePrStatuses,
  type SkillPackageValidation,
  type SkillUpdatePr
} from "../../packages/contracts/src/index.js";

const validation = {
  status: "passed",
  checkedAt: "2026-05-12T04:00:00.000Z",
  commitSha: "abc1234",
  errors: []
} satisfies SkillPackageValidation;

const skillUpdatePr = {
  skillUpdatePrId: "skill-update-pr.lead-qualification.42",
  displayName: "Lead_Qualification_Skill",
  agentSkillName: "lead-qualification-skill",
  status: "updated_from_pr",
  repoFullName: "skilllayer-synthetic/private-skills",
  prNumber: 42,
  prUrl: "https://github.com/skilllayer-synthetic/private-skills/pull/42",
  latestObservedPrHeadSha: "abc1234def5678",
  latestObservedPrBaseSha: "1111111",
  validation,
  createdAt: "2026-05-12T03:00:00.000Z",
  updatedAt: "2026-05-12T04:05:00.000Z"
} satisfies SkillUpdatePr;

describe("skill update PR contracts", () => {
  it("keeps PR and validation status registries deterministic", () => {
    expect(skillUpdatePrStatuses).toEqual([
      "pr_open",
      "updated_from_pr",
      "validation_pending",
      "validation_failed",
      "validation_passed",
      "merged",
      "closed"
    ]);
    expect(skillPackageValidationStatuses).toEqual(["pending", "passed", "failed"]);
  });

  it("accepts a PR-backed skill update with display and agent skill names", () => {
    expect(parseSkillUpdatePr(skillUpdatePr)).toEqual(skillUpdatePr);
  });

  it("includes package validation state without requiring approval actions", () => {
    const pendingValidation = parseSkillPackageValidation({
      status: "pending",
      errors: []
    });

    expect(pendingValidation).toEqual({ status: "pending", errors: [] });
    expect(parseSkillUpdatePr(skillUpdatePr)).not.toHaveProperty("allowedActions");
    expect(parseSkillUpdatePr(skillUpdatePr)).not.toHaveProperty("roleAction");
    expect(parseSkillUpdatePr(skillUpdatePr)).not.toHaveProperty("approvalDecision");
  });

  it("rejects role and approval action fields on new PR-backed DTOs", () => {
    expect(() =>
      parseSkillUpdatePr({
        ...skillUpdatePr,
        roleAction: "edit_draft"
      })
    ).toThrow();

    expect(() =>
      parseSkillUpdatePr({
        ...skillUpdatePr,
        allowedActions: ["approve"]
      })
    ).toThrow();
  });

  it("rejects invalid agent skill names and non-GitHub-style PR metadata", () => {
    expect(() =>
      parseSkillUpdatePr({
        ...skillUpdatePr,
        agentSkillName: "Lead_Qualification_Skill"
      })
    ).toThrow();

    expect(() =>
      parseSkillUpdatePr({
        ...skillUpdatePr,
        repoFullName: "private-skills",
        prNumber: 0
      })
    ).toThrow();
  });
});
