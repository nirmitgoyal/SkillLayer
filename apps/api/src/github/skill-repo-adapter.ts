export interface SkillRepoPrInput {
  companyId: string;
  repo: {
    owner: string;
    name: string;
    defaultBranch: string;
  };
  updateId: string;
  branchName: string;
  skillFolders: Array<{
    displayName: string;
    agentSkillName: string;
    relativePath: string;
    files: Array<{
      path: string;
      content: string;
    }>;
  }>;
  summary: {
    title: string;
    body: string;
    validationSummaryHash: string;
  };
}

export interface SkillRepoPr {
  provider: "github";
  repoFullName: string;
  prNumber: number;
  prUrl: string;
  branchName: string;
  baseBranch: string;
  headSha: string;
  state: "open" | "closed" | "merged";
}

export interface SkillRepoAdapter {
  createOrUpdateSkillPr(input: SkillRepoPrInput): Promise<SkillRepoPr>;
  getPullRequest(repoFullName: string, prNumber: number): Promise<SkillRepoPr>;
}

export const skillRepoAdapterErrorCodes = [
  "github_config_missing",
  "github_request_failed",
  "github_permission_denied",
  "github_not_found",
  "github_rate_limited",
  "github_invalid_response"
] as const;

export type SkillRepoAdapterErrorCode = (typeof skillRepoAdapterErrorCodes)[number];

export class SkillRepoAdapterError extends Error {
  readonly code: SkillRepoAdapterErrorCode;
  readonly status: number | undefined;

  constructor(code: SkillRepoAdapterErrorCode, message: string, options: { status?: number; cause?: unknown } = {}) {
    super(message, { cause: options.cause });
    this.name = "SkillRepoAdapterError";
    this.code = code;
    this.status = options.status;
  }
}
