import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { isImpactApprovalActionEnabled, parseImpactReview, renderImpactReviewPrototype } from "../../src/impact-review/index.js";

const review = parseImpactReview(JSON.parse(readFileSync("fixtures/impact-review/budget-rule-missing-scenario.json", "utf8")));

describe("impact review prototype", () => {
  it("renders the approved workspace shell around impact-review content", () => {
    const html = renderImpactReviewPrototype(review);

    expect(html).toContain("SkillLayer");
    expect(html).toContain("University Living");
    expect(html).toContain("Lead_Qualification_Skill");
    expect(html).toContain("Skills");
    expect(html).toContain("Connectors");
    expect(html).toContain("Impact review");
  });

  it("shows sanitized source summary, blocker, affected scenarios, and read-only handoff targets", () => {
    const html = renderImpactReviewPrototype(review);

    expect(html).toContain("Upstream budget-rule update interpreted by SkillLayer");
    expect(html).toContain("Approval blocked");
    expect(html).toContain("Missing scenario coverage");
    expect(html).toContain("Clear chat lead");
    expect(html).toContain("n8n chatbot");
    expect(html).toContain("ElevenLabs voice");
    expect(html).toContain("Read-only handoff target");
  });

  it("does not render raw CRM browsing, sync, write, assignment, due date, or live verification actions", () => {
    const html = renderImpactReviewPrototype(review).toLowerCase();

    expect(html).not.toContain("crm record");
    expect(html).not.toContain("raw payload");
    expect(html).not.toContain("sync to n8n");
    expect(html).not.toContain("write to elevenlabs");
    expect(html).not.toContain("assign owner");
    expect(html).not.toContain("due date");
    expect(html).not.toContain("verified live");
  });

  it("keeps approval visually and semantically disabled while fixture is blocked", () => {
    const html = renderImpactReviewPrototype(review);

    expect(isImpactApprovalActionEnabled(review)).toBe(false);
    expect(html).toContain('<button class="approval-button" disabled>');
    expect(html).toContain("Approval requires scenario coverage");
  });
});
