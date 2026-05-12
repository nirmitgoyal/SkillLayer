import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

describe("skills docs", () => {
  it("documents the active Skills tab design contract", () => {
    const text = readFileSync("docs/impact-review-design.md", "utf8");

    expect(text).toContain("replaces the old Impact Review And Handoff Workspace design contract");
    expect(text).toContain("Show updated skill names and safe update status in the Skills tab");
    expect(text).toContain("The Skills tab shows names and status only");
    expect(text).toContain("raw Agent Skills folder contents");
    expect(text).toContain("raw folder diffs");
    expect(text).toContain("User review, edits, commits, and pushes happen outside SkillLayer");
    expect(text).toContain("skilllayer-synthetic/private-skills");
    expect(text).toContain("At mobile width, each row becomes a single-column item with skill name before status");
    expect(text).toContain("The UI must not expose an in-product folder editor, diff viewer, approve/request-change flow");
    expect(text).not.toContain("isImpactApprovalActionEnabled(review, issues)");
    expect(text).not.toContain("Approve for handoff");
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
    expect(appDoc).toContain("PR identity and sync metadata stay in server-side update records");
    expect(appDoc).toContain("must not receive or render repo names, PR numbers, PR URLs, branch names, SHAs");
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
