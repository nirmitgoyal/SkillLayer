import { describe, expect, it } from "vitest";
import {
  buildRefundSkill,
  compileSkillToYaml,
  parseSkillYaml,
  validateSkillFile,
} from "@/lib/skills/schema";

describe("skill schema and YAML compiler", () => {
  it("validates and round-trips the approved refund skill YAML", () => {
    const skill = validateSkillFile(buildRefundSkill("approved", "1.0.0"));

    const yaml = compileSkillToYaml(skill);
    const parsed = parseSkillYaml(yaml);

    expect(parsed.skill.id).toBe("customer_ops.refunds.handle_refund_request");
    expect(parsed.skill.status).toBe("approved");
    expect(parsed.skill.decision_rules[1]?.evidence_ids).toContain(
      "ev_refund_policy_doc_002",
    );
    expect(yaml).toContain("Handle customer refund request");
  });

  it("rejects decision rules without evidence", () => {
    const skill = buildRefundSkill("draft", "0.1.0");
    const invalidSkill = {
      ...skill,
      skill: {
        ...skill.skill,
        decision_rules: [
          {
            ...skill.skill.decision_rules[0],
            evidence_ids: [],
          },
        ],
      },
    };

    expect(() => validateSkillFile(invalidSkill)).toThrow(
      /Decision rule rule_refund_small_amount must cite evidence/,
    );
  });
});
