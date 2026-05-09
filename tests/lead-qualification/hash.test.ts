import { describe, expect, it } from "vitest";
import {
  normalizeApprovalForSelfHash,
  normalizeLineEndings,
  sha256ApprovalSelfHash,
  sha256NormalizedText
} from "../../src/lead-qualification/index.js";

describe("hash utilities", () => {
  it("normalizes CRLF and CR line endings before hashing", () => {
    expect(normalizeLineEndings("alpha\r\nbeta\rgamma\n")).toBe("alpha\nbeta\ngamma\n");
    expect(sha256NormalizedText("alpha\r\nbeta\rgamma\n")).toBe(sha256NormalizedText("alpha\nbeta\ngamma\n"));
  });

  it("blanks only the approval.md hash cell for self-hashing", () => {
    const approval = [
      "| File | SHA-256 | State | Owner | Notes |",
      "|---|---|---|---|---|",
      "| README.md | sha256:readme | draft | SkillLayer | keep |",
      "|   approval.md   | sha256:approval | draft | SkillLayer | self |",
      "| approval.md.backup | sha256:backup | draft | SkillLayer | keep |",
      "| scenarios.json | sha256:scenarios | draft | SkillLayer | keep |"
    ].join("\r\n");

    const normalized = normalizeApprovalForSelfHash(approval);

    expect(normalized).toContain("| README.md | sha256:readme | draft | SkillLayer | keep |");
    expect(normalized).toContain("|   approval.md   | | draft | SkillLayer | self |");
    expect(normalized).toContain("| approval.md.backup | sha256:backup | draft | SkillLayer | keep |");
    expect(normalized).toContain("| scenarios.json | sha256:scenarios | draft | SkillLayer | keep |");
    expect(normalized).not.toContain("sha256:approval");
    expect(sha256ApprovalSelfHash(approval)).toBe(sha256NormalizedText(normalized));
  });
});
