import {
  getSkillRepoUpdateBranchName,
  type SkillRepoAdapter,
  type SkillRepoPr,
  type SkillRepoPrInput
} from "./skill-repo-adapter.js";
import { SkillRepoAdapterError } from "./skill-repo-adapter.js";

const syntheticHeadSha = "1111111111111111111111111111111111111111";

export class FakeSkillRepoAdapter implements SkillRepoAdapter {
  private readonly prsByIdentity = new Map<string, SkillRepoPr>();
  private readonly prsByNumber = new Map<string, SkillRepoPr>();

  async createOrUpdateSkillPr(input: SkillRepoPrInput): Promise<SkillRepoPr> {
    const repoFullName = `${input.repo.owner}/${input.repo.name}`;
    const branchName = getSkillRepoUpdateBranchName(input.updateId);
    const identity = `${input.companyId}:${repoFullName}:${input.updateId}`;
    const existing = this.prsByIdentity.get(identity);

    if (existing) {
      return { ...existing };
    }

    const prNumber = deterministicPrNumber(input.updateId);
    const pr: SkillRepoPr = {
      provider: "github",
      repoFullName,
      prNumber,
      prUrl: `https://github.com/${repoFullName}/pull/${prNumber}`,
      branchName,
      baseBranch: input.repo.defaultBranch,
      headSha: syntheticHeadSha,
      state: "open"
    };

    this.prsByIdentity.set(identity, pr);
    this.prsByNumber.set(prIdentity(repoFullName, pr.prNumber, input.updateId), pr);
    return { ...pr };
  }

  async getPullRequest(repoFullName: string, prNumber: number): Promise<SkillRepoPr> {
    // For getPullRequest, we need to search since we don't have the updateId
    // This is acceptable for the fake adapter used in testing
    for (const [key, pr] of this.prsByNumber.entries()) {
      if (pr.repoFullName === repoFullName && pr.prNumber === prNumber) {
        return { ...pr };
      }
    }

    throw new SkillRepoAdapterError("github_not_found", "Pull request was not found.");
  }
}

function prIdentity(repoFullName: string, prNumber: number, updateId: string): string {
  return `${repoFullName}#${prNumber}:${updateId}`;
}

function deterministicPrNumber(updateId: string): number {
  if (updateId === "update.budget.2026-05-11") {
    return 42;
  }

  let hash = 0;

  for (const character of updateId) {
    hash = (hash * 31 + character.charCodeAt(0)) >>> 0;
  }

  return (hash % 9000) + 1000;
}
