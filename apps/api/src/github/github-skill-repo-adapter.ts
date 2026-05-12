import type { SkillRepoAdapter, SkillRepoPr, SkillRepoPrInput } from "./skill-repo-adapter.js";
import {
  getSkillRepoUpdateBranchName,
  SkillRepoAdapterError,
  type SkillRepoAdapterErrorCode
} from "./skill-repo-adapter.js";

type FetchLike = (url: string, init?: RequestInit) => Promise<Response>;

export interface GitHubSkillRepoAdapterConfig {
  fetch: FetchLike;
  tokenProvider: () => Promise<string>;
  apiBaseUrl?: string;
  env?: Record<string, string | undefined>;
  allowInTests?: boolean;
  requestTimeoutMs?: number;
}

interface GitHubPullRequestResponse {
  number: number;
  html_url: string;
  state: "open" | "closed";
  merged?: boolean;
  base: { ref: string };
  head: { ref: string; sha: string };
}

interface GitHubRefResponse {
  object: { sha: string };
}

interface GitHubContentResponse {
  sha?: string;
}

interface GitHubTreeResponse {
  tree: Array<{
    path: string;
    type: string;
    sha: string;
  }>;
  truncated?: boolean;
}

interface ValidatedSkillFile {
  path: string;
  content: string;
  contentEncoding: "utf8" | "base64";
}

export class GitHubSkillRepoAdapter implements SkillRepoAdapter {
  private readonly fetch: FetchLike;
  private readonly tokenProvider: () => Promise<string>;
  private readonly apiBaseUrl: string;
  private readonly requestTimeoutMs: number;

  constructor(config: GitHubSkillRepoAdapterConfig) {
    const env = config.env ?? process.env;

    if (env["SKILLLAYER_GITHUB_ADAPTER"] !== "real") {
      throw new SkillRepoAdapterError(
        "github_config_missing",
        "GitHub adapter requires SKILLLAYER_GITHUB_ADAPTER=real."
      );
    }

    if (env["NODE_ENV"] === "test" && config.allowInTests !== true) {
      throw new SkillRepoAdapterError("github_config_missing", "GitHub adapter is disabled in tests.");
    }

    this.fetch = config.fetch;
    this.tokenProvider = config.tokenProvider;
    this.apiBaseUrl = (config.apiBaseUrl ?? "https://api.github.com").replace(/\/+$/, "");
    this.requestTimeoutMs = config.requestTimeoutMs ?? 15000;
  }

  async createOrUpdateSkillPr(input: SkillRepoPrInput): Promise<SkillRepoPr> {
    const branchName = getSkillRepoUpdateBranchName(input.updateId);
    const files = validateSkillFilePaths(input);
    const existingPr = await this.findOpenPullRequest(input, branchName);

    await this.ensureBranch(input, branchName, existingPr !== undefined);
    if (existingPr !== undefined) {
      await this.deleteRemovedSkillFiles(input, branchName, files);
    }
    await this.putSkillFiles(input, branchName, files);

    if (existingPr) {
      return this.updatePullRequest(input, existingPr.number);
    }

    try {
      const created = await this.requestJson<GitHubPullRequestResponse>(
        "POST",
        `/repos/${encodeURIComponent(input.repo.owner)}/${encodeURIComponent(input.repo.name)}/pulls`,
        {
          title: input.summary.title,
          body: input.summary.body,
          head: branchName,
          base: input.repo.defaultBranch,
          maintainer_can_modify: false
        }
      );

      return toSkillRepoPr(`${input.repo.owner}/${input.repo.name}`, created);
    } catch (error) {
      if (error instanceof SkillRepoAdapterError && error.status === 422) {
        const racedPr = await this.findOpenPullRequest(input, branchName);

        if (racedPr) {
          return this.updatePullRequest(input, racedPr.number);
        }
      }

      throw error;
    }
  }

  async getPullRequest(repoFullName: string, prNumber: number): Promise<SkillRepoPr> {
    const [owner, name] = parseRepoFullName(repoFullName);
    const pr = await this.requestJson<GitHubPullRequestResponse>(
      "GET",
      `/repos/${encodeURIComponent(owner)}/${encodeURIComponent(name)}/pulls/${prNumber}`
    );

    return toSkillRepoPr(repoFullName, pr);
  }

  private async findOpenPullRequest(
    input: SkillRepoPrInput,
    branchName: string
  ): Promise<GitHubPullRequestResponse | undefined> {
    const path =
      `/repos/${encodeURIComponent(input.repo.owner)}/${encodeURIComponent(input.repo.name)}/pulls` +
      `?head=${encodeURIComponent(`${input.repo.owner}:${branchName}`)}&state=open`;
    const prs = await this.requestJson<GitHubPullRequestResponse[]>("GET", path);

    if (!Array.isArray(prs)) {
      throw new SkillRepoAdapterError("github_invalid_response", "GitHub returned an invalid pull request list.");
    }

    return prs[0];
  }

  private async updatePullRequest(input: SkillRepoPrInput, prNumber: number): Promise<SkillRepoPr> {
    const updated = await this.requestJson<GitHubPullRequestResponse>(
      "PATCH",
      `/repos/${encodeURIComponent(input.repo.owner)}/${encodeURIComponent(input.repo.name)}/pulls/${prNumber}`,
      {
        title: input.summary.title,
        body: input.summary.body
      }
    );

    return toSkillRepoPr(`${input.repo.owner}/${input.repo.name}`, updated);
  }

  private async ensureBranch(
    input: SkillRepoPrInput,
    branchName: string,
    branchAlreadyHasOpenPr: boolean
  ): Promise<void> {
    if (branchAlreadyHasOpenPr) {
      return;
    }

    const baseRef = await this.requestJson<GitHubRefResponse>(
      "GET",
      `/repos/${encodeURIComponent(input.repo.owner)}/${encodeURIComponent(input.repo.name)}/git/ref/heads/${encodeRefPath(
        input.repo.defaultBranch
      )}`
    );

    if (!isGitHubRefResponse(baseRef)) {
      throw new SkillRepoAdapterError("github_invalid_response", "GitHub returned an invalid base branch ref.");
    }

    try {
      await this.requestJson<unknown>(
        "POST",
        `/repos/${encodeURIComponent(input.repo.owner)}/${encodeURIComponent(input.repo.name)}/git/refs`,
        {
          ref: `refs/heads/${branchName}`,
          sha: baseRef.object.sha
        }
      );
    } catch (error) {
      if (error instanceof SkillRepoAdapterError && error.status === 422) {
        return;
      }

      throw error;
    }
  }

  private async putSkillFiles(input: SkillRepoPrInput, branchName: string, files: ValidatedSkillFile[]): Promise<void> {
    for (const file of files) {
      const sha = await this.getExistingFileSha(input, branchName, file.path);
      const body: { message: string; content: string; branch: string; sha?: string } = {
        message: `SkillLayer update ${input.updateId}: ${file.path}`,
        content: file.contentEncoding === "base64" ? file.content : Buffer.from(file.content, "utf8").toString("base64"),
        branch: branchName
      };

      if (sha) {
        body.sha = sha;
      }

      await this.requestJson<unknown>(
        "PUT",
        `/repos/${encodeURIComponent(input.repo.owner)}/${encodeURIComponent(input.repo.name)}/contents/${encodePath(
          file.path
        )}`,
        body
      );
    }
  }

  private async deleteRemovedSkillFiles(
    input: SkillRepoPrInput,
    branchName: string,
    files: ValidatedSkillFile[]
  ): Promise<void> {
    const desiredPaths = new Set(files.map((file) => file.path));
    const skillRoots = input.skillFolders.map((folder) => `${folder.relativePath}/`);
    const tree = await this.requestJson<GitHubTreeResponse>(
      "GET",
      `/repos/${encodeURIComponent(input.repo.owner)}/${encodeURIComponent(input.repo.name)}/git/trees/${encodeURIComponent(
        branchName
      )}?recursive=1`
    );

    if (!isGitHubTreeResponse(tree) || tree.truncated === true) {
      throw new SkillRepoAdapterError("github_invalid_response", "GitHub returned an invalid branch tree.");
    }

    for (const entry of tree.tree) {
      if (entry.type !== "blob" || desiredPaths.has(entry.path)) {
        continue;
      }
      if (!skillRoots.some((root) => entry.path.startsWith(root))) {
        continue;
      }

      await this.requestJson<unknown>(
        "DELETE",
        `/repos/${encodeURIComponent(input.repo.owner)}/${encodeURIComponent(input.repo.name)}/contents/${encodePath(
          entry.path
        )}`,
        {
          message: `SkillLayer update ${input.updateId}: remove ${entry.path}`,
          branch: branchName,
          sha: entry.sha
        }
      );
    }
  }

  private async getExistingFileSha(
    input: SkillRepoPrInput,
    branchName: string,
    path: string
  ): Promise<string | undefined> {
    try {
      const existing = await this.requestJson<GitHubContentResponse>(
        "GET",
        `/repos/${encodeURIComponent(input.repo.owner)}/${encodeURIComponent(input.repo.name)}/contents/${encodePath(
          path
        )}?ref=${encodeURIComponent(branchName)}`
      );

      if (!isGitHubContentResponse(existing)) {
        throw new SkillRepoAdapterError("github_invalid_response", "GitHub returned an invalid file response.");
      }

      return existing.sha;
    } catch (error) {
      if (error instanceof SkillRepoAdapterError && error.code === "github_not_found") {
        return undefined;
      }

      throw error;
    }
  }

  private async requestJson<T>(method: string, path: string, body?: unknown): Promise<T> {
    let token: string;

    try {
      token = await this.tokenProvider();
    } catch (error) {
      throw new SkillRepoAdapterError("github_config_missing", "GitHub token is unavailable.", { cause: error });
    }

    if (token.trim() === "") {
      throw new SkillRepoAdapterError("github_config_missing", "GitHub token is unavailable.");
    }

    let response: Response;

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), this.requestTimeoutMs);

    const request: RequestInit = {
      method,
      headers: {
        accept: "application/vnd.github+json",
        authorization: `Bearer ${token}`,
        "content-type": "application/json",
        "x-github-api-version": "2022-11-28"
      },
      signal: controller.signal
    };

    if (body !== undefined) {
      request.body = JSON.stringify(body);
    }

    try {
      response = await this.fetch(`${this.apiBaseUrl}${path}`, request);
      clearTimeout(timeoutId);
    } catch (error) {
      clearTimeout(timeoutId);
      if (error instanceof Error && error.name === "AbortError") {
        throw new SkillRepoAdapterError("github_request_timeout", "GitHub request timed out.", { cause: error });
      }
      throw new SkillRepoAdapterError("github_request_failed", "GitHub request failed.", { cause: error });
    }

    if (!response.ok) {
      throw new SkillRepoAdapterError(codeForResponse(response), "GitHub request failed.", {
        status: response.status
      });
    }

    if (response.status === 204) {
      return undefined as T;
    }

    try {
      return (await response.json()) as T;
    } catch (error) {
      throw new SkillRepoAdapterError("github_invalid_response", "GitHub returned invalid JSON.", { cause: error });
    }
  }
}

export function createGitHubSkillRepoAdapterFromEnv(
  config: Omit<GitHubSkillRepoAdapterConfig, "env"> & { env?: Record<string, string | undefined> }
): GitHubSkillRepoAdapter {
  return new GitHubSkillRepoAdapter(config);
}

function codeForResponse(response: Response): SkillRepoAdapterErrorCode {
  if (
    response.status === 429 ||
    response.headers.has("retry-after") ||
    (response.status === 403 && response.headers.get("x-ratelimit-remaining") === "0")
  ) {
    return "github_rate_limited";
  }

  const { status } = response;

  if (status === 401 || status === 403) {
    return "github_permission_denied";
  }

  if (status === 404) {
    return "github_not_found";
  }

  if (status === 429) {
    return "github_rate_limited";
  }

  return "github_request_failed";
}

function toSkillRepoPr(repoFullName: string, pr: GitHubPullRequestResponse): SkillRepoPr {
  if (!isGitHubPullRequestResponse(pr)) {
    throw new SkillRepoAdapterError("github_invalid_response", "GitHub returned invalid pull request metadata.");
  }

  return {
    provider: "github",
    repoFullName,
    prNumber: pr.number,
    prUrl: pr.html_url,
    branchName: pr.head.ref,
    baseBranch: pr.base.ref,
    headSha: pr.head.sha,
    state: pr.merged === true ? "merged" : pr.state
  };
}

function parseRepoFullName(repoFullName: string): [string, string] {
  const [owner, name, extra] = repoFullName.split("/");

  if (!owner || !name || extra !== undefined) {
    throw new SkillRepoAdapterError("github_invalid_response", "Repository full name is invalid.");
  }

  return [owner, name];
}

function encodePath(path: string): string {
  return path.split("/").map(encodeURIComponent).join("/");
}

function encodeRefPath(path: string): string {
  return path.split("/").map(encodeURIComponent).join("/");
}

function validateSkillFilePaths(input: SkillRepoPrInput): ValidatedSkillFile[] {
  const files: ValidatedSkillFile[] = [];

  for (const folder of input.skillFolders) {
    validateAgentSkillName(folder.agentSkillName);
    const relativePath = validateRelativePath(folder.relativePath, "Skill folder path is invalid.");
    const expectedRelativePath = `skills/${folder.agentSkillName}`;

    if (relativePath !== expectedRelativePath) {
      throw new SkillRepoAdapterError("github_invalid_input", "Skill folder path must match its agent skill name.");
    }

    for (const file of folder.files) {
      const filePath = validateRelativePath(file.path, "Skill file path is invalid.");

      if (!filePath.startsWith(`${relativePath}/`)) {
        throw new SkillRepoAdapterError("github_invalid_input", "Skill file path must stay under its skill folder.");
      }

      files.push({
        path: filePath,
        content: file.content,
        contentEncoding: file.contentEncoding ?? "utf8"
      });
    }
  }

  return files;
}

function validateAgentSkillName(agentSkillName: string): void {
  if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(agentSkillName)) {
    throw new SkillRepoAdapterError("github_invalid_input", "Agent skill name is invalid.");
  }
}

function validateRelativePath(path: string, message: string): string {
  if (
    path.trim() !== path ||
    path === "" ||
    path.startsWith("/") ||
    path.includes("\\") ||
    /^[a-zA-Z]:/.test(path)
  ) {
    throw new SkillRepoAdapterError("github_invalid_input", message);
  }

  const segments = path.split("/");

  if (segments.some((segment) => segment === "" || segment === "." || segment === "..")) {
    throw new SkillRepoAdapterError("github_invalid_input", message);
  }

  return path;
}

function isGitHubPullRequestResponse(value: unknown): value is GitHubPullRequestResponse {
  const candidate = value as GitHubPullRequestResponse;

  return (
    typeof candidate === "object" &&
    candidate !== null &&
    Number.isInteger(candidate.number) &&
    typeof candidate.html_url === "string" &&
    (candidate.state === "open" || candidate.state === "closed") &&
    typeof candidate.base?.ref === "string" &&
    typeof candidate.head?.ref === "string" &&
    typeof candidate.head?.sha === "string"
  );
}

function isGitHubRefResponse(value: unknown): value is GitHubRefResponse {
  const candidate = value as GitHubRefResponse;

  return typeof candidate === "object" && candidate !== null && typeof candidate.object?.sha === "string";
}

function isGitHubContentResponse(value: unknown): value is GitHubContentResponse {
  const candidate = value as GitHubContentResponse;

  return typeof candidate === "object" && candidate !== null && (candidate.sha === undefined || typeof candidate.sha === "string");
}

function isGitHubTreeResponse(value: unknown): value is GitHubTreeResponse {
  const candidate = value as GitHubTreeResponse;

  return (
    typeof candidate === "object" &&
    candidate !== null &&
    Array.isArray(candidate.tree) &&
    candidate.tree.every(
      (entry) =>
        typeof entry === "object" &&
        entry !== null &&
        typeof entry.path === "string" &&
        typeof entry.type === "string" &&
        typeof entry.sha === "string"
    ) &&
    (candidate.truncated === undefined || typeof candidate.truncated === "boolean")
  );
}
