import YAML from "yaml";
import { z, ZodError } from "zod";
import { ValidationFailureError } from "@/lib/domain/errors";
import type { SkillFile, SkillStatus } from "@/lib/domain/types";

const sourceTypeSchema = z.enum([
  "slack",
  "notion",
  "gmail",
  "linear",
  "google_drive",
  "ticket",
  "database",
  "manual",
]);

const skillFileSchema: z.ZodType<SkillFile> = z.object({
  skill: z.object({
    id: z.string().min(1),
    title: z.string().min(1),
    domain: z.string().min(1),
    version: z.string().min(1),
    status: z.enum(["draft", "approved", "stale", "disabled"]),
    owner: z.object({
      name: z.string().min(1),
      team: z.string().min(1),
      contact: z.string().min(1),
    }),
    summary: z.string().min(1),
    scope: z.object({
      applies_when: z.array(z.string().min(1)),
      does_not_apply_when: z.array(z.string().min(1)),
    }),
    triggers: z.array(z.string().min(1)),
    required_inputs: z.array(
      z.object({
        name: z.string().min(1),
        type: z.string().min(1),
        required: z.boolean(),
        description: z.string().min(1),
      }),
    ),
    decision_rules: z.array(
      z.object({
        id: z.string().min(1),
        if: z.string().min(1),
        then: z.string().min(1),
        rationale: z.string().min(1),
        risk_level: z.enum(["low", "medium", "high"]),
        evidence_ids: z.array(z.string().min(1)),
      }),
    ),
    procedure: z.array(
      z.object({
        step: z.number().int().positive(),
        instruction: z.string().min(1),
        tool_allowed: z.string().min(1).nullable(),
        evidence_ids: z.array(z.string().min(1)),
      }),
    ),
    constraints: z.object({
      do: z.array(z.string().min(1)),
      do_not: z.array(z.string().min(1)),
    }),
    escalation: z.object({
      required_when: z.array(z.string().min(1)),
      target: z.string().min(1),
      sla: z.string().min(1),
    }),
    output_contract: z.object({
      format: z.string().min(1),
      required_fields: z.array(z.string().min(1)),
    }),
    allowed_tools: z.array(
      z.object({
        name: z.string().min(1),
        scope: z.string().min(1),
      }),
    ),
    freshness: z.object({
      review_interval_days: z.number().int().positive(),
      last_reviewed_at: z.string().min(1),
      expires_at: z.string().min(1),
    }),
    tests: z.object({
      positive: z.array(
        z.object({
          input: z.record(z.string(), z.unknown()),
          expected: z.record(z.string(), z.unknown()),
        }),
      ),
      negative: z.array(
        z.object({
          input: z.record(z.string(), z.unknown()),
          expected_block_reason: z.string().min(1),
        }),
      ),
    }),
    evidence: z.array(
      z.object({
        id: z.string().min(1),
        source_type: sourceTypeSchema,
        source_url: z.string().min(1),
        title: z.string().min(1),
        author: z.string().min(1),
        captured_at: z.string().min(1),
        quote: z.string().min(1),
      }),
    ),
    changelog: z.array(
      z.object({
        version: z.string().min(1),
        changed_at: z.string().min(1),
        changed_by: z.string().min(1),
        summary: z.string().min(1),
      }),
    ),
  }),
});

export function validateSkillFile(input: unknown): SkillFile {
  let parsed: SkillFile;
  try {
    parsed = skillFileSchema.parse(input);
  } catch (error) {
    throw new ValidationFailureError("Skill file schema validation failed", {
      error:
        error instanceof ZodError
          ? z.treeifyError(error)
          : error instanceof Error
            ? error.message
            : "Unknown schema validation error",
    });
  }
  for (const rule of parsed.skill.decision_rules) {
    if (rule.evidence_ids.length === 0) {
      throw new ValidationFailureError(`Decision rule ${rule.id} must cite evidence`, {
        skillId: parsed.skill.id,
        ruleId: rule.id,
      });
    }
  }
  return parsed;
}

export function compileSkillToYaml(skill: SkillFile): string {
  const validated = validateSkillFile(skill);
  return YAML.stringify(validated, {
    lineWidth: 100,
    minContentWidth: 40,
  });
}

export function parseSkillYaml(yaml: string): SkillFile {
  let parsed: unknown;
  try {
    parsed = YAML.parse(yaml);
  } catch (error) {
    throw new ValidationFailureError("Skill YAML could not be parsed", {
      error: error instanceof Error ? error.message : "Unknown YAML parse error",
    });
  }
  return validateSkillFile(parsed);
}

export function buildRefundSkill(status: SkillStatus, version: string): SkillFile {
  return {
    skill: {
      id: "customer_ops.refunds.handle_refund_request",
      title: "Handle customer refund request",
      domain: "Customer Operations",
      version,
      status,
      owner: {
        name: "Support Ops Lead",
        team: "Customer Operations",
        contact: "support-ops@example.com",
      },
      summary:
        "Determine whether a customer refund can be granted, requires approval, or must be denied.",
      scope: {
        applies_when: [
          "Customer asks for a refund on an active or recently cancelled account.",
          "Support agent has account, plan, amount, invoice, and cancellation context.",
        ],
        does_not_apply_when: [
          "Legal threat is present.",
          "Payment fraud is suspected.",
          "Enterprise contract terms override standard policy.",
        ],
      },
      triggers: ["refund request", "billing complaint", "cancellation refund"],
      required_inputs: [
        {
          name: "account_id",
          type: "string",
          required: true,
          description: "Customer account identifier.",
        },
        {
          name: "refund_amount",
          type: "number",
          required: true,
          description: "Requested refund amount in account currency.",
        },
        {
          name: "account_type",
          type: "string",
          required: true,
          description: "Customer plan tier or account category.",
        },
        {
          name: "fraud_flag",
          type: "boolean",
          required: true,
          description: "Whether fraud review has flagged the account.",
        },
      ],
      decision_rules: [
        {
          id: "rule_refund_small_amount",
          if: "refund_amount <= 1 and no fraud_flag and account is not enterprise",
          then: "Agent may approve refund using billing tool.",
          rationale:
            "Low-dollar refunds are operationally safe when account is standard and no fraud signal exists.",
          risk_level: "low",
          evidence_ids: ["ev_refund_policy_doc_001"],
        },
        {
          id: "rule_refund_manager_approval",
          if: "refund_amount > 1 or account is enterprise",
          then: "Escalate to Support Manager before action.",
          rationale: "Large or enterprise refunds require explicit human approval.",
          risk_level: "high",
          evidence_ids: ["ev_refund_policy_doc_002", "ev_slack_refunds_014"],
        },
      ],
      procedure: [
        {
          step: 1,
          instruction: "Confirm customer identity and account ownership.",
          tool_allowed: "crm.read",
          evidence_ids: ["ev_refund_policy_doc_001"],
        },
        {
          step: 2,
          instruction:
            "Check account status, invoice history, refund amount, fraud flag, and contract type.",
          tool_allowed: "billing.read",
          evidence_ids: ["ev_refund_policy_doc_001"],
        },
        {
          step: 3,
          instruction: "Apply decision rules.",
          tool_allowed: null,
          evidence_ids: ["ev_refund_policy_doc_002"],
        },
        {
          step: 4,
          instruction: "If approved, issue refund and send customer response using approved template.",
          tool_allowed: "billing.refund.create",
          evidence_ids: ["ev_refund_policy_doc_003"],
        },
      ],
      constraints: {
        do: [
          "Cite the policy basis in the internal note.",
          "Escalate if the customer is angry, legal language is present, or contract terms are unclear.",
        ],
        do_not: [
          "Do not issue refunds above approval threshold.",
          "Do not override enterprise contract terms.",
          "Do not expose internal policy text to the customer.",
        ],
      },
      escalation: {
        required_when: [
          "refund_amount > 1",
          "enterprise account",
          "fraud_flag is true",
          "conflicting source evidence exists",
        ],
        target: "support_manager_queue",
        sla: "1 business day",
      },
      output_contract: {
        format: "json",
        required_fields: [
          "decision",
          "reason",
          "required_approval",
          "customer_response_draft",
          "internal_note",
        ],
      },
      allowed_tools: [
        {
          name: "crm.read",
          scope: "read account and plan metadata",
        },
        {
          name: "billing.read",
          scope: "read invoice and refund history",
        },
        {
          name: "billing.refund.create",
          scope: "create refund only when retrieval guidance verdict is pass",
        },
      ],
      freshness: {
        review_interval_days: 30,
        last_reviewed_at: "2026-04-29",
        expires_at: "2026-05-29",
      },
      tests: {
        positive: [
          {
            input: {
              refund_amount: 0.5,
              account_type: "standard",
              fraud_flag: false,
            },
            expected: {
              decision: "approve",
              required_approval: false,
            },
          },
        ],
        negative: [
          {
            input: {
              refund_amount: 2,
              account_type: "standard",
              fraud_flag: false,
            },
            expected_block_reason: "manager approval required",
          },
        ],
      },
      evidence: [
        {
          id: "ev_refund_policy_doc_001",
          source_type: "notion",
          source_url: "https://www.notion.so/Refund_Policy-351d930d21e08034b786ee7d89fee3ff",
          title: "Refund Policy",
          author: "Support Ops",
          captured_at: "2026-04-29T00:00:00Z",
          quote: "Small refunds may be handled by frontline support when no risk flag exists.",
        },
        {
          id: "ev_refund_policy_doc_002",
          source_type: "notion",
          source_url: "https://www.notion.so/Refund_Policy-351d930d21e08034b786ee7d89fee3ff",
          title: "Refund Policy - Manager approval",
          author: "Support Ops",
          captured_at: "2026-04-29T00:00:00Z",
          quote:
            "Refunds above $1 require manager approval. Enterprise refunds always require approval.",
        },
        {
          id: "ev_slack_refunds_014",
          source_type: "slack",
          source_url: "https://slack.example/billing/14",
          title: "Old refund threshold note",
          author: "@taylor",
          captured_at: "2024-06-01T00:00:00Z",
          quote: "We've been bumping anything > $500 to managers.",
        },
      ],
      changelog: [
        {
          version,
          changed_at: "2026-04-29T00:00:00Z",
          changed_by: "Support Ops Lead",
          summary: status === "approved" ? "Initial approved version." : "Draft version.",
        },
      ],
    },
  };
}
