import { describe, expect, it } from "vitest";
import {
  discoverCustomerOpsKnowledge,
  markSkillsStaleForDeletedSource,
  resolveSkillConflict,
} from "@/lib/extraction/customer-ops";
import { buildRefundSkill, compileSkillToYaml } from "@/lib/skills/schema";
import type { EvidenceChunkRecord, SkillVersionRecord } from "@/lib/domain/types";

const evidence: EvidenceChunkRecord[] = [
  {
    id: "ev_refund_policy_doc_002",
    sourceObjectId: "obj_notion_refund",
    sourceType: "notion",
    sourceUrl: "https://notion.example/refund",
    title: "Refund Policy",
    author: "Support Ops",
    text: "Refunds above $1 require manager approval. Enterprise refunds always require approval.",
    capturedAt: "2026-04-29T00:00:00Z",
    acl: ["support_team"],
    status: "current",
  },
  {
    id: "ev_slack_refunds_014",
    sourceObjectId: "obj_slack_refund",
    sourceType: "slack",
    sourceUrl: "https://slack.example/billing/14",
    title: "Old refund threshold note",
    author: "@taylor",
    text: "We've been bumping anything > $500 to managers.",
    capturedAt: "2024-06-01T00:00:00Z",
    acl: ["support_team"],
    status: "conflicting",
  },
];

describe("deterministic Customer Ops extraction", () => {
  it("detects refund threshold conflict and recommends docs over Slack", () => {
    const discovery = discoverCustomerOpsKnowledge(evidence);

    expect(discovery.reviewItems[0]?.title).toBe("Handle customer refund request");
    expect(discovery.conflicts[0]).toMatchObject({
      sourceOfTruth: "notion",
      staleSource: "slack",
      recommendedResolution: "keep_doc_rule",
      resolved: false,
    });
    expect(discovery.reviewItems[0]?.reviewState).toBe("conflict_detected");
  });

  it("resolves the refund conflict with the doc threshold and unlocks approval", () => {
    const discovery = discoverCustomerOpsKnowledge(evidence);
    const resolved = resolveSkillConflict(
      discovery.reviewItems[0]!,
      discovery.conflicts[0]!.id,
      "keep_doc_rule",
    );

    expect(resolved.canApprove).toBe(true);
    expect(resolved.conflicts[0]?.resolved).toBe(true);
    expect(resolved.skill.skill.decision_rules[1]?.if).toContain("refund_amount > 1");
  });

  it("marks approved skills stale when their source evidence is deleted", () => {
    const skill = buildRefundSkill("approved", "1.0.0");
    const version: SkillVersionRecord = {
      id: "skillver_001",
      skillId: "customer_ops.refunds.handle_refund_request",
      version: "1.0.0",
      status: "approved",
      ownerId: "user_support_ops_lead",
      compiledYaml: compileSkillToYaml(skill),
      approvedAt: "2026-04-29T00:00:00Z",
      expiresAt: "2026-05-29T00:00:00Z",
      skill,
    };

    const [stale] = markSkillsStaleForDeletedSource([version], "obj_notion_refund");

    expect(stale?.status).toBe("stale");
    expect(stale?.skill.skill.status).toBe("stale");
  });
});
