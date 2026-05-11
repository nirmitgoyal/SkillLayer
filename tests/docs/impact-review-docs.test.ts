import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

describe("impact review docs", () => {
  it("documents the local design contract for the fixture-first prototype", () => {
    const text = readFileSync("docs/impact-review-design.md", "utf8");

    expect(text).toContain("dark operator workspace");
    expect(text).toContain("Approval blocked");
    expect(text).toContain("Read-only handoff target");
    expect(text).toContain("Do not display raw CRM records");
    expect(text).toContain("isImpactApprovalActionEnabled(review, issues)");
    expect(text).toContain("mapping warnings");
    expect(text).toContain("Affected rule rows");
    expect(text).toContain("non-blocking states");
  });

  it("documents the responsive and accessibility QA path", () => {
    const text = readFileSync("docs/impact-review-qa.md", "utf8");

    expect(text).toContain("Desktop >= 1200px");
    expect(text).toContain("Mobile < 768px");
    expect(text).toContain("Tab order");
    expect(text).toContain("approval blockers");
    expect(text).toContain("Future accessibility acceptance");
    expect(text).toContain("approval-blocking errors should use assertive live-region semantics");
  });

  it("documents the local manager approval and export boundary", () => {
    const appDoc = readFileSync("docs/impact-review-app.md", "utf8");

    expect(appDoc).toContain("POST /api/reviews/:reviewId/approve");
    expect(appDoc).toContain("POST /api/reviews/:reviewId/request-changes");
    expect(appDoc).toContain("POST /api/reviews/:reviewId/approval-artifact");
    expect(appDoc).toContain("skill_approval_artifact.v0");
    expect(appDoc).toContain("Approval Evidence Packet");
    expect(appDoc).toContain("affected scenario IDs");
    expect(appDoc).toContain("validation snapshot hash");
    expect(appDoc).toContain("Hosted auth, hosted database, and deployment remain out of scope for Milestone 2.");
    expect(appDoc).toContain("Forbidden UI copy");
  });

  it("keeps the root README prototype command discoverable", () => {
    const text = readFileSync("README.md", "utf8");

    expect(text).toContain("npm run prototype:impact-review");
    expect(text).toContain("fixture-first-prototype.html");
  });
});
