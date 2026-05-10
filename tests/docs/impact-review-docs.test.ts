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

  it("keeps the root README prototype command discoverable", () => {
    const text = readFileSync("README.md", "utf8");

    expect(text).toContain("npm run prototype:impact-review");
    expect(text).toContain("fixture-first-prototype.html");
  });
});
