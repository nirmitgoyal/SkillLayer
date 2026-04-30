import { beforeEach, describe, expect, it, vi } from "vitest";
import { GET as reviewsGET } from "@/app/api/reviews/route";
import { POST as resolveConflictPOST } from "@/app/api/reviews/refund/resolve-conflict/route";
import { POST as approvePOST } from "@/app/api/reviews/refund/approve/route";
import { POST as connectorStartPOST } from "@/app/api/connectors/[source]/start/route";
import { POST as connectorClaimPOST } from "@/app/api/connectors/[source]/claim/route";
import { POST as connectorRefreshPOST } from "@/app/api/connectors/[source]/refresh/route";
import { GET as skillsGET } from "@/app/api/skills/route";
import { POST as saveDraftPOST } from "@/app/api/skills/[skillId]/save-draft/route";
import { POST as commitPOST } from "@/app/api/skills/[skillId]/commit/route";
import { POST as syncPOST } from "@/app/api/sync/run/route";
import { resetDemoRuntime } from "@/lib/runtime/demo-state";

function jsonRequest(path: string, body: Record<string, unknown>): Request {
  return new Request(`http://localhost${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

describe("MVP route surface", () => {
  beforeEach(() => {
    resetDemoRuntime();
  });

  it("lists review queue states and blocks approval before conflict resolution", async () => {
    const response = await reviewsGET();
    const body = await response.json();

    expect(body.items.map((item: { reviewState: string }) => item.reviewState)).toEqual([
      "conflict_detected",
      "stale",
      "needs_owner",
      "needs_evidence",
    ]);

    const approveResponse = await approvePOST(jsonRequest("/api/reviews/refund/approve", {}));
    expect(approveResponse.status).toBe(409);
  });

  it("resolves the refund conflict and approves v1", async () => {
    const resolveResponse = await resolveConflictPOST(
      jsonRequest("/api/reviews/refund/resolve-conflict", {
        resolution: "keep_doc_rule",
      }),
    );
    expect(resolveResponse.status).toBe(200);
    expect((await resolveResponse.json()).item.canApprove).toBe(true);

    const approveResponse = await approvePOST(jsonRequest("/api/reviews/refund/approve", {}));
    expect(approveResponse.status).toBe(200);
    const approveBody = await approveResponse.json();
    expect(approveBody.message).toBe("Approved skill v1 is now available to agents.");
    expect(approveBody.skill.status).toBe("approved");
  });

  it("builds connector start URLs through the hosted OAuth adapter", async () => {
    const response = await connectorStartPOST(
      jsonRequest("/api/connectors/slack/start", {}),
      { params: Promise.resolve({ source: "slack" }) },
    );

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.authorizationUrl).toContain("https://auth.tracesearch.tech/slack/oauth/start");
    expect(body.source).toBe("slack");
  });

  it("claims and refreshes connector accounts through hosted OAuth", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        Response.json({
          ready: true,
          accessToken: "access-token",
          refreshToken: "refresh-token",
          expiresAt: 1_800_000_000_000,
          teamId: "T123",
          teamName: "Support",
          userId: "U123",
          scope: ["channels:history"],
        }),
      )
      .mockResolvedValueOnce(
        Response.json({
          accessToken: "new-access-token",
          refreshToken: "new-refresh-token",
          expiresAt: 1_800_000_100_000,
          scope: ["channels:history"],
        }),
      );

    const claimResponse = await connectorClaimPOST(
      jsonRequest("/api/connectors/slack/claim", {
        state: "state_123",
        sessionId: "session_123",
      }),
      { params: Promise.resolve({ source: "slack" }) },
    );
    expect(claimResponse.status).toBe(200);
    expect((await claimResponse.json()).account.externalAccountName).toBe("Support");

    const refreshResponse = await connectorRefreshPOST(
      jsonRequest("/api/connectors/slack/refresh", {
        refreshToken: "refresh-token",
      }),
      { params: Promise.resolve({ source: "slack" }) },
    );
    expect(refreshResponse.status).toBe(200);
    expect((await refreshResponse.json()).account.expiresAt).toBe(
      "2027-01-15T08:01:40.000Z",
    );

    fetchMock.mockRestore();
  });

  it("runs a visible incremental sync lifecycle", async () => {
    const response = await syncPOST(jsonRequest("/api/sync/run", {}));

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.job.status).toBe("completed");
    expect(body.job.objectsIndexed).toBe(12);
  });

  it("saves draft skills as non-retrievable and commits approved versions", async () => {
    const skillId = "customer_ops.refunds.handle_refund_request";
    const draftResponse = await saveDraftPOST(
      jsonRequest(`/api/skills/${skillId}/save-draft`, {
        title: "Handle customer refund request",
        owner: "Support Ops Lead",
        domain: "Customer Operations",
        yaml: "skill:\n  id: customer_ops.refunds.handle_refund_request",
      }),
      { params: Promise.resolve({ skillId }) },
    );

    expect(draftResponse.status).toBe(200);
    expect((await draftResponse.json()).retrievable).toBe(false);

    const commitResponse = await commitPOST(
      jsonRequest(`/api/skills/${skillId}/commit`, {
        title: "Handle customer refund request",
        owner: "Support Ops Lead",
        domain: "Customer Operations",
      }),
      { params: Promise.resolve({ skillId }) },
    );
    expect(commitResponse.status).toBe(200);
    expect((await commitResponse.json()).skill.status).toBe("approved");

    const skillsResponse = await skillsGET();
    const skillsBody = await skillsResponse.json();
    expect(
      skillsBody.skills.find((item: { id: string }) => item.id === skillId).status,
    ).toBe("approved");
  });
});
