import { describe, expect, it } from "vitest";
import { createDemoRepository } from "@/lib/storage/demo-repository";
import { retrieveContext } from "@/lib/retrieval/retrieve";

describe("context retrieval", () => {
  it("returns approved refund skill and needs_human guidance for a $2 refund", async () => {
    const repository = createDemoRepository();

    const result = await retrieveContext(repository, {
      actor: {
        id: "agent_support_01",
        role: "support_agent",
        acl: ["support_team"],
      },
      task: "Customer asks for refund after cancellation",
      context: {
        refund_amount: 2,
        account_type: "standard",
        fraud_flag: false,
      },
    });

    expect(result.status).toBe("matched");
    expect(result.skill?.id).toBe("customer_ops.refunds.handle_refund_request");
    expect(result.actionGuidance.verdict).toBe("needs_human");
    expect(result.actionGuidance.reason).toContain("refund_amount > $1");
    expect(result.citations).toContain("ev_refund_policy_doc_002");
  });

  it("fails closed when the matching skill is draft, stale, or disabled", async () => {
    const repository = createDemoRepository();
    await repository.setSkillStatus(
      "customer_ops.refunds.handle_refund_request",
      "draft",
    );

    const result = await retrieveContext(repository, {
      actor: {
        id: "agent_support_01",
        role: "support_agent",
        acl: ["support_team"],
      },
      task: "refund request",
      context: { refund_amount: 0.5 },
    });

    expect(result.status).toBe("fail_closed");
    expect(result.failureReason).toBe("No approved skill version is retrievable.");
  });

  it("fails closed when source ACL does not allow the actor", async () => {
    const repository = createDemoRepository();

    const result = await retrieveContext(repository, {
      actor: {
        id: "agent_sales_01",
        role: "sales_agent",
        acl: ["sales_team"],
      },
      task: "refund request",
      context: { refund_amount: 0.5 },
    });

    expect(result.status).toBe("fail_closed");
    expect(result.failureReason).toBe("Actor is not authorized for cited source evidence.");
  });
});
