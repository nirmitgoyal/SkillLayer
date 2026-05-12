import { describe, expect, it } from "vitest";

import { FakeSkillRepoAdapter } from "../../../apps/api/src/github/fake-skill-repo-adapter.js";
import {
  getSkillRepoUpdateBranchName,
  SkillRepoAdapterError,
  type SkillRepoPrInput
} from "../../../apps/api/src/github/skill-repo-adapter.js";

const input: SkillRepoPrInput = {
  companyId: "org.synthetic",
  repo: {
    owner: "skilllayer-synthetic",
    name: "private-skills",
    defaultBranch: "main"
  },
  updateId: "update.budget.2026-05-11",
  branchName: "skilllayer/update-budget-2026-05-11",
  skillFolders: [
    {
      displayName: "Lead_Qualification_Skill",
      agentSkillName: "lead-qualification-skill",
      relativePath: "skills/lead-qualification-skill",
      files: [
        {
          path: "skills/lead-qualification-skill/SKILL.md",
          content: "# Lead Qualification Skill\n"
        }
      ]
    }
  ],
  summary: {
    title: "Update lead qualification budget rules",
    body: "Synthetic validation summary.",
    validationSummaryHash: "sha256:33b18e1b80043d69ff8f916c84c97a27b81a1733d3627fabd7dcac5d1a6e7070"
  }
};

describe("fake skill repo adapter", () => {
  it("returns deterministic synthetic GitHub PR metadata", async () => {
    const adapter = new FakeSkillRepoAdapter();

    await expect(adapter.createOrUpdateSkillPr(input)).resolves.toEqual({
      provider: "github",
      repoFullName: "skilllayer-synthetic/private-skills",
      prNumber: 42,
      prUrl: "https://github.com/skilllayer-synthetic/private-skills/pull/42",
      branchName: "skilllayer/update-update.budget.2026-05-11",
      baseBranch: "main",
      headSha: "1111111111111111111111111111111111111111",
      state: "open"
    });
  });

  it("is idempotent by update ID and branch name", async () => {
    const adapter = new FakeSkillRepoAdapter();

    const first = await adapter.createOrUpdateSkillPr(input);
    const second = await adapter.createOrUpdateSkillPr({
      ...input,
      branchName: "caller/supplied-different-branch",
      summary: {
        ...input.summary,
        body: "Updated synthetic summary."
      }
    });

    expect(second).toEqual(first);
    await expect(adapter.getPullRequest(first.repoFullName, first.prNumber)).resolves.toEqual(first);
  });

  it("maps missing synthetic PR lookups to a safe error code", async () => {
    const adapter = new FakeSkillRepoAdapter();

    await expect(adapter.getPullRequest("skilllayer-synthetic/private-skills", 404)).rejects.toMatchObject({
      code: "github_not_found"
    } satisfies Partial<SkillRepoAdapterError>);
  });

  it("rejects update IDs that cannot map one-to-one to branch names", () => {
    expect(() => getSkillRepoUpdateBranchName("update.budget.2026-05-11")).not.toThrow();
    expect(() => getSkillRepoUpdateBranchName("Update:Budget")).toThrowError(SkillRepoAdapterError);
    expect(() => getSkillRepoUpdateBranchName("update..budget")).toThrowError(SkillRepoAdapterError);
    expect(() => getSkillRepoUpdateBranchName("update-budget.lock")).toThrowError(SkillRepoAdapterError);
  });
});
