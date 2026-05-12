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

  it("documents the responsive and accessibility QA path for the Skills tab", () => {
    const text = readFileSync("docs/skills-tab-qa.md", "utf8");

    expect(text).toContain("Desktop >= 1200px");
    expect(text).toContain("Mobile < 768px");
    expect(text).toContain("Tab order");
    expect(text).toContain("SkillLayer shows names only in the Skills tab");
    expect(text).toContain("User review, edits, commits, and pushes happen outside SkillLayer");
    expect(text).toContain("SKILLLAYER_GITHUB_WEBHOOK_SECRET=local-dev-synthetic-webhook-secret npm run dev:api");
  });

  it("documents the private repo PR-backed Skills flow", () => {
    const appDoc = readFileSync("docs/skills-pr-flow.md", "utf8");

    expect(appDoc).toContain("Each company gets one private GitHub repository");
    expect(appDoc).toContain("skilllayer-synthetic/private-skills");
    expect(appDoc).toContain("lead-qualification-skill.zip");
    expect(appDoc).toContain("POST /api/skill-updates");
    expect(appDoc).toContain("GET  /api/skills");
    expect(appDoc).toContain("POST /api/github/webhooks");
    expect(appDoc).toContain("User review, edits, commits, and pushes happen outside SkillLayer");
    expect(appDoc).toContain("SKILLLAYER_GITHUB_WEBHOOK_SECRET=local-dev-synthetic-webhook-secret");
    expect(appDoc).toContain("It must not render `SKILL.md` contents");
    expect(appDoc).toContain("`skill_approval_artifact.v0` export");
  });

  it("keeps the root README fake-GitHub smoke path discoverable", () => {
    const text = readFileSync("README.md", "utf8");

    expect(text).toContain("POST /api/skill-updates");
    expect(text).toContain("GET  /api/skills");
    expect(text).toContain("POST /api/github/webhooks");
    expect(text).toContain("http://127.0.0.1:5173");
    expect(text).toContain("fixtures/agent-skills/valid/lead-qualification-skill");
    expect(text).toContain("User reviews folder content, edits files, commits, and pushes");
  });
});
