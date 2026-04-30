import { z } from "zod";
import type {
  DecisionRuleRecord,
  EvidenceChunkRecord,
  RetrieveContextRequest,
  RetrieveContextResponse,
  SkillFile,
} from "@/lib/domain/types";
import type { SkillLayerRepository } from "@/lib/storage/repository";

const retrieveRequestSchema: z.ZodType<RetrieveContextRequest> = z.object({
  actor: z.object({
    id: z.string().min(1),
    role: z.string().min(1),
    acl: z.array(z.string().min(1)),
  }),
  task: z.string().min(1),
  context: z.record(z.string(), z.unknown()),
});

function matchingSkillId(task: string): string | null {
  const normalizedTask = task.toLowerCase();
  if (normalizedTask.includes("refund") || normalizedTask.includes("billing")) {
    return "customer_ops.refunds.handle_refund_request";
  }
  return null;
}

function uniqueEvidenceIds(skill: SkillFile): string[] {
  const ids = new Set<string>();
  for (const rule of skill.skill.decision_rules) {
    for (const evidenceId of rule.evidence_ids) {
      ids.add(evidenceId);
    }
  }
  for (const step of skill.skill.procedure) {
    for (const evidenceId of step.evidence_ids) {
      ids.add(evidenceId);
    }
  }
  return Array.from(ids);
}

function actorCanAccessEvidence(actorAcl: string[], evidence: EvidenceChunkRecord[]): boolean {
  const actorAclSet = new Set(actorAcl);
  return evidence.every((item) => item.acl.some((acl) => actorAclSet.has(acl)));
}

function missingRequiredInputs(skill: SkillFile, context: Record<string, unknown>): string[] {
  return skill.skill.required_inputs
    .filter((input) => input.required)
    .filter((input) => context[input.name] === undefined || context[input.name] === null)
    .map((input) => input.name);
}

function numericContextValue(context: Record<string, unknown>, key: string): number | null {
  const value = context[key];
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === "string" && value.trim().length > 0) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

function booleanContextValue(context: Record<string, unknown>, key: string): boolean {
  return context[key] === true;
}

function stringContextValue(context: Record<string, unknown>, key: string): string {
  const value = context[key];
  return typeof value === "string" ? value.toLowerCase() : "";
}

function refundGuidance(
  skill: SkillFile,
  context: Record<string, unknown>,
): RetrieveContextResponse["actionGuidance"] {
  const refundAmount = numericContextValue(context, "refund_amount");
  const accountType = stringContextValue(context, "account_type");
  const fraudFlag = booleanContextValue(context, "fraud_flag");
  if (fraudFlag) {
    return {
      verdict: "needs_human",
      reason: "fraud_flag is true and requires manager review",
      escalationTarget: skill.skill.escalation.target,
    };
  }
  if (accountType === "enterprise") {
    return {
      verdict: "needs_human",
      reason: "enterprise account requires manager approval",
      escalationTarget: skill.skill.escalation.target,
    };
  }
  if (refundAmount !== null && refundAmount > 1) {
    return {
      verdict: "needs_human",
      reason: "refund_amount > $1 requires manager approval",
      escalationTarget: skill.skill.escalation.target,
    };
  }
  return {
    verdict: "pass",
    reason: "refund_amount <= $1 and no high-risk signal was present",
    escalationTarget: null,
  };
}

function relevantRuleIds(context: Record<string, unknown>, rules: DecisionRuleRecord[]): string[] {
  const refundAmount = numericContextValue(context, "refund_amount");
  if (refundAmount !== null && refundAmount > 1) {
    return rules.filter((rule) => rule.id === "rule_refund_manager_approval").map((rule) => rule.id);
  }
  return rules.map((rule) => rule.id);
}

export async function retrieveContext(
  repository: SkillLayerRepository,
  input: RetrieveContextRequest,
): Promise<RetrieveContextResponse> {
  const request = retrieveRequestSchema.parse(input);
  const skillId = matchingSkillId(request.task);
  if (!skillId) {
    return {
      status: "fail_closed",
      failureReason: "No approved skill version matched the task.",
      skill: null,
      matchScore: 0,
      requiredInputsMissing: [],
      citations: [],
      aclDecision: "denied",
      actionGuidance: {
        verdict: "block",
        reason: "No approved SkillLayer skill matched the task.",
        escalationTarget: null,
      },
    };
  }

  const version = await repository.getSkillVersion(skillId);
  if (!version || version.status !== "approved" || version.skill.skill.status !== "approved") {
    return {
      status: "fail_closed",
      failureReason: "No approved skill version is retrievable.",
      skill: version
        ? {
            id: version.skillId,
            version: version.version,
            title: version.skill.skill.title,
            status: version.status,
          }
        : null,
      matchScore: 0,
      requiredInputsMissing: [],
      citations: [],
      aclDecision: "denied",
      actionGuidance: {
        verdict: "block",
        reason: "Draft, stale, and disabled skills are not retrievable.",
        escalationTarget: null,
      },
    };
  }

  const evidenceIds = uniqueEvidenceIds(version.skill);
  const evidence = await repository.listEvidenceByIds(evidenceIds);
  if (!actorCanAccessEvidence(request.actor.acl, evidence)) {
    return {
      status: "fail_closed",
      failureReason: "Actor is not authorized for cited source evidence.",
      skill: {
        id: version.skillId,
        version: version.version,
        title: version.skill.skill.title,
        status: version.status,
      },
      matchScore: 0,
      requiredInputsMissing: missingRequiredInputs(version.skill, request.context),
      citations: [],
      aclDecision: "denied",
      actionGuidance: {
        verdict: "block",
        reason: "Retrieval failed closed because actor lacks source ACL access.",
        escalationTarget: null,
      },
    };
  }

  const relevantIds = relevantRuleIds(request.context, version.skill.skill.decision_rules);
  const citations = version.skill.skill.decision_rules
    .filter((rule) => relevantIds.includes(rule.id))
    .flatMap((rule) => rule.evidence_ids)
    .filter((evidenceId, index, array) => array.indexOf(evidenceId) === index);

  return {
    status: "matched",
    failureReason: null,
    skill: {
      id: version.skillId,
      version: version.version,
      title: version.skill.skill.title,
      status: version.status,
    },
    matchScore: 0.93,
    requiredInputsMissing: missingRequiredInputs(version.skill, request.context),
    citations,
    aclDecision: "allowed",
    actionGuidance: refundGuidance(version.skill, request.context),
  };
}
