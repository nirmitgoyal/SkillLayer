import type { SkillRepoAdapter, SkillRepoPr, SkillRepoPrInput } from "./skill-repo-adapter.js";
import { SkillRepoAdapterError } from "./skill-repo-adapter.js";

const syntheticHeadSha = "1111111111111111111111111111111111111111";

export class FakeSkillRepoAdapter implements SkillRepoAdapter {
  private readonly prsByIdentity = new Map<string, SkillRepoPr>();
  private readonly prsByNumber = new Map<string, SkillRepoPr>();

  async createOrUpdateSkillPr(input: SkillRepoPrInput): Promise<SkillRepoPr> {
    const repoFullName = `${input.repo.owner}/${input.repo.name}`;
    const identity = `${input.companyId}:${repoFullName}:${input.updateId}:${input.branchName}`;
    const existing = this.prsByIdentity.get(identity);

    if (existing) {
      return { ...existing };
    }

    const prNumber = deterministicPrNumber(input.updateId, input.branchName);
    const pr: SkillRepoPr = {
      provider: "github",
      repoFullName,
      prNumber,
      prUrl: `https://github.com/${repoFullName}/pull/${prNumber}`,
      branchName: input.branchName,
      baseBranch: input.repo.defaultBranch,
      headSha: syntheticHeadSha,
      state: "open"
    };

    this.prsByIdentity.set(identity, pr);
    this.prsByNumber.set(prIdentity(repoFullName, pr.prNumber), pr);
    return { ...pr };
  }

  async getPullRequest(repoFullName: string, prNumber: number): Promise<SkillRepoPr> {
    const pr = this.prsByNumber.get(prIdentity(repoFullName, prNumber));

    if (!pr) {
      throw new SkillRepoAdapterError("github_not_found", "Pull request was not found.");
    }

    return { ...pr };
  }
}

function prIdentity(repoFullName: string, prNumber: number): string {
  return `${repoFullName}#${prNumber}`;
}

function deterministicPrNumber(updateId: string, branchName: string): number {
  if (updateId === "update.budget.2026-05-11" && branchName === "skilllayer/update-budget-2026-05-11") {
    return 42;
  }

  const source = `${updateId}:${branchName}`;
  let hash = 0;

  for (const character of source) {
    hash = (hash * 31 + character.charCodeAt(0)) >>> 0;
  }

  return (hash % 9000) + 1000;
}
