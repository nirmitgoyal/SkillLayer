import type {
  ConflictResolution,
  EvidenceChunkRecord,
  ReviewItemRecord,
  SkillConflictRecord,
  SkillVersionRecord,
} from "@/lib/domain/types";
import { buildRefundSkill } from "@/lib/skills/schema";

export interface CustomerOpsDiscovery {
  reviewItems: ReviewItemRecord[];
  conflicts: SkillConflictRecord[];
}

function includesRefundText(text: string): boolean {
  return text.toLowerCase().includes("refund");
}

function includesDocThreshold(text: string): boolean {
  return text.includes("$1") || text.includes("> 1") || text.includes("above 1");
}

function includesSlackThreshold(text: string): boolean {
  return text.includes("$500") || text.includes("> 500") || text.includes("above 500");
}

function createRefundConflict(
  docEvidence: EvidenceChunkRecord,
  slackEvidence: EvidenceChunkRecord,
): SkillConflictRecord {
  return {
    id: "conflict_refund_threshold_docs_vs_slack",
    skillId: "customer_ops.refunds.handle_refund_request",
    docEvidenceId: docEvidence.id,
    slackEvidenceId: slackEvidence.id,
    sourceOfTruth: "notion",
    staleSource: "slack",
    recommendedResolution: "keep_doc_rule",
    resolved: false,
    resolvedAt: null,
  };
}

function createRefundReviewItem(conflicts: SkillConflictRecord[]): ReviewItemRecord {
  return {
    id: "customer_ops.refunds.handle_refund_request",
    title: "Handle customer refund request",
    reviewState: conflicts.length > 0 ? "conflict_detected" : "ready_for_review",
    risk: "high",
    owner: "Support Ops Lead",
    skill: buildRefundSkill("draft", "0.1.0"),
    conflicts,
    canApprove: conflicts.length === 0,
  };
}

export function discoverCustomerOpsKnowledge(
  evidence: EvidenceChunkRecord[],
): CustomerOpsDiscovery {
  const refundEvidence = evidence.filter(
    (item) => includesRefundText(item.text) || includesDocThreshold(item.text) || includesSlackThreshold(item.text),
  );
  const docEvidence = refundEvidence.find(
    (item) => item.sourceType === "notion" && includesDocThreshold(item.text),
  );
  const slackEvidence = refundEvidence.find(
    (item) => item.sourceType === "slack" && includesSlackThreshold(item.text),
  );
  const conflicts =
    docEvidence && slackEvidence ? [createRefundConflict(docEvidence, slackEvidence)] : [];

  return {
    reviewItems: [
      createRefundReviewItem(conflicts),
      {
        id: "customer_ops.pricing.exception_request",
        title: "Pricing exception request",
        reviewState: "stale",
        risk: "high",
        owner: "Billing Lead",
        skill: buildRefundSkill("stale", "1.2.0"),
        conflicts: [],
        canApprove: false,
      },
      {
        id: "customer_ops.handoff.technical_handoff",
        title: "Technical handoff to engineering / product",
        reviewState: "needs_owner",
        risk: "medium",
        owner: "—",
        skill: buildRefundSkill("draft", "0.9.0"),
        conflicts: [],
        canApprove: false,
      },
      {
        id: "customer_ops.support.angry_customer_template",
        title: "De-escalate angry customer message",
        reviewState: "needs_evidence",
        risk: "medium",
        owner: "CX Manager",
        skill: buildRefundSkill("draft", "0.1.0"),
        conflicts: [],
        canApprove: false,
      },
    ],
    conflicts,
  };
}

export function resolveSkillConflict(
  reviewItem: ReviewItemRecord,
  conflictId: string,
  resolution: ConflictResolution,
): ReviewItemRecord {
  const conflicts = reviewItem.conflicts.map((conflict) => {
    if (conflict.id !== conflictId) {
      return conflict;
    }
    return {
      ...conflict,
      recommendedResolution: resolution,
      resolved: true,
      resolvedAt: new Date().toISOString(),
    };
  });
  const unresolvedConflicts = conflicts.filter((conflict) => !conflict.resolved);
  const skill = {
    ...reviewItem.skill,
    skill: {
      ...reviewItem.skill.skill,
      decision_rules: reviewItem.skill.skill.decision_rules.map((rule) => {
        if (rule.id !== "rule_refund_manager_approval") {
          return rule;
        }
        return {
          ...rule,
          if: "refund_amount > 1 or account is enterprise",
          then: "Escalate to Support Manager before action.",
        };
      }),
    },
  };
  return {
    ...reviewItem,
    conflicts,
    skill,
    reviewState: unresolvedConflicts.length === 0 ? "ready_for_review" : "conflict_detected",
    canApprove: unresolvedConflicts.length === 0,
  };
}

function skillUsesSourceObject(version: SkillVersionRecord, sourceObjectId: string): boolean {
  const evidenceIds = new Set<string>();
  for (const evidence of version.skill.skill.evidence) {
    evidenceIds.add(evidence.id);
  }
  if (sourceObjectId === "obj_notion_refund") {
    return evidenceIds.has("ev_refund_policy_doc_001") || evidenceIds.has("ev_refund_policy_doc_002");
  }
  if (sourceObjectId === "obj_slack_refund") {
    return evidenceIds.has("ev_slack_refunds_014");
  }
  return false;
}

export function markSkillsStaleForDeletedSource(
  versions: SkillVersionRecord[],
  sourceObjectId: string,
): SkillVersionRecord[] {
  return versions.map((version) => {
    if (!skillUsesSourceObject(version, sourceObjectId) || version.status !== "approved") {
      return version;
    }
    return {
      ...version,
      status: "stale",
      skill: {
        ...version.skill,
        skill: {
          ...version.skill.skill,
          status: "stale",
        },
      },
    };
  });
}
