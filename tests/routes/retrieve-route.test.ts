import { describe, expect, it } from "vitest";
import { handleRetrieveContextPOST } from "@/app/api/v1/context/retrieve/route";
import { createDemoRepository } from "@/lib/storage/demo-repository";

describe("POST /api/v1/context/retrieve", () => {
  it("returns n8n-ready deterministic retrieval guidance", async () => {
    const response = await handleRetrieveContextPOST(
      new Request("http://localhost/api/v1/context/retrieve", {
        method: "POST",
        body: JSON.stringify({
          actor: {
            id: "agent_support_01",
            role: "support_agent",
            acl: ["support_team"],
          },
          task: "refund request",
          context: {
            refund_amount: 2,
            account_type: "standard",
            fraud_flag: false,
          },
        }),
      }),
      { repository: createDemoRepository() },
    );

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.actionGuidance.verdict).toBe("needs_human");
    expect(body.skill.id).toBe("customer_ops.refunds.handle_refund_request");
  });
});
