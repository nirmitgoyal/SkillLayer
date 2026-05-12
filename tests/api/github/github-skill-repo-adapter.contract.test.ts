import { describe, expect, it } from "vitest";

import { GitHubSkillRepoAdapter } from "../../../apps/api/src/github/github-skill-repo-adapter.js";
import { SkillRepoAdapterError, type SkillRepoPrInput } from "../../../apps/api/src/github/skill-repo-adapter.js";

const env = {
  SKILLLAYER_GITHUB_ADAPTER: "real",
  NODE_ENV: "test"
};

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

describe("GitHub skill repo adapter contract", () => {
  it("is environment-gated and cannot be constructed accidentally in tests", () => {
    const fetch = createFetchMock(() => jsonResponse({}));

    expect(
      () =>
        new GitHubSkillRepoAdapter({
          fetch,
          tokenProvider: async () => "token",
          env: { NODE_ENV: "development" }
        })
    ).toThrowError(SkillRepoAdapterError);

    expect(
      () =>
        new GitHubSkillRepoAdapter({
          fetch,
          tokenProvider: async () => "token",
          env
        })
    ).toThrowError(SkillRepoAdapterError);
  });

  it("creates once and updates the existing open PR for repeated update IDs", async () => {
    const pr = prResponse();
    let pullListCalls = 0;
    const fetch = createFetchMock((url, init) => {
      if (url.endsWith("/pulls?head=skilllayer-synthetic%3Askilllayer%2Fupdate-update.budget.2026-05-11&state=open")) {
        pullListCalls += 1;
        return jsonResponse(pullListCalls === 1 ? [] : [pr]);
      }

      if (url.endsWith("/git/ref/heads/main")) {
        return jsonResponse({ object: { sha: "base-sha" } });
      }

      if (url.endsWith("/git/refs") && init.method === "POST") {
        return jsonResponse({ ref: "refs/heads/skilllayer/update-update.budget.2026-05-11" }, 201);
      }

      if (url.includes("/contents/skills/lead-qualification-skill/SKILL.md?ref=")) {
        return pullListCalls === 1 ? jsonResponse({ message: "not found" }, 404) : jsonResponse({ sha: "file-sha" });
      }

      if (isBranchTreeUrl(url)) {
        return treeResponse([{ path: "skills/lead-qualification-skill/SKILL.md", sha: "file-sha" }]);
      }

      if (url.endsWith("/contents/skills/lead-qualification-skill/SKILL.md") && init.method === "PUT") {
        return jsonResponse({ content: { sha: "new-file-sha" } });
      }

      if (url.endsWith("/pulls") && init.method === "POST") {
        return jsonResponse(pr, 201);
      }

      if (url.endsWith("/pulls/42") && init.method === "PATCH") {
        return jsonResponse(pr);
      }

      return jsonResponse({ unexpected: { url, method: init.method } }, 500);
    });
    const adapter = new GitHubSkillRepoAdapter({
      fetch,
      tokenProvider: async () => "token",
      env,
      allowInTests: true
    });

    const first = await adapter.createOrUpdateSkillPr({
      ...input,
      branchName: "caller/supplied-branch"
    });
    const second = await adapter.createOrUpdateSkillPr({
      ...input,
      branchName: "caller/supplied-different-branch"
    });

    expect(second).toEqual(first);
    expect(first).toEqual({
      provider: "github",
      repoFullName: "skilllayer-synthetic/private-skills",
      prNumber: 42,
      prUrl: "https://github.com/skilllayer-synthetic/private-skills/pull/42",
      branchName: "skilllayer/update-update.budget.2026-05-11",
      baseBranch: "main",
      headSha: "2222222222222222222222222222222222222222",
      state: "open"
    });
    expect(fetch.calls.filter((call) => call.url.endsWith("/pulls") && call.init.method === "POST")).toHaveLength(1);
    expect(fetch.calls.filter((call) => call.url.endsWith("/git/refs") && call.init.method === "POST")).toHaveLength(1);
    expect(fetch.calls.filter((call) => call.url.endsWith("/pulls/42") && call.init.method === "PATCH")).toHaveLength(1);
    expect(fetch.calls.some((call) => call.url.includes("caller") || String(call.init.body ?? "").includes("caller"))).toBe(
      false
    );
    expect(fetch.calls.every((call) => call.init.headers.authorization === "Bearer token")).toBe(true);
  });

  it.each([
    [403, "github_permission_denied"],
    [404, "github_not_found"],
    [429, "github_rate_limited"],
    [500, "github_request_failed"]
  ] as const)("maps GitHub %s responses to safe error code %s", async (status, code) => {
    const adapter = new GitHubSkillRepoAdapter({
      fetch: createFetchMock(() => jsonResponse({ message: "raw github message" }, status)),
      tokenProvider: async () => "token",
      env,
      allowInTests: true
    });

    await expect(adapter.getPullRequest("skilllayer-synthetic/private-skills", 42)).rejects.toMatchObject({
      code,
      message: "GitHub request failed."
    });
  });

  it("maps GitHub rate-limit headers to github_rate_limited", async () => {
    const cases = [
      jsonResponse({ message: "rate limited" }, 403, { "x-ratelimit-remaining": "0" }),
      jsonResponse({ message: "retry later" }, 403, { "retry-after": "60" }),
      jsonResponse({ message: "too many requests" }, 429)
    ];

    for (const response of cases) {
      const adapter = new GitHubSkillRepoAdapter({
        fetch: createFetchMock(() => response),
        tokenProvider: async () => "token",
        env,
        allowInTests: true
      });

      await expect(adapter.getPullRequest("skilllayer-synthetic/private-skills", 42)).rejects.toMatchObject({
        code: "github_rate_limited"
      });
    }
  });

  it("recovers from pull request creation races by re-querying the deterministic branch", async () => {
    const pr = prResponse();
    let pullListCalls = 0;
    const fetch = createFetchMock((url, init) => {
      if (url.endsWith("/pulls?head=skilllayer-synthetic%3Askilllayer%2Fupdate-update.budget.2026-05-11&state=open")) {
        pullListCalls += 1;
        return jsonResponse(pullListCalls === 1 ? [] : [pr]);
      }

      if (url.endsWith("/git/ref/heads/main")) {
        return jsonResponse({ object: { sha: "base-sha" } });
      }

      if (url.endsWith("/git/refs") && init.method === "POST") {
        return jsonResponse({ ref: "refs/heads/skilllayer/update-update.budget.2026-05-11" }, 201);
      }

      if (url.includes("/contents/skills/lead-qualification-skill/SKILL.md?ref=")) {
        return jsonResponse({ message: "not found" }, 404);
      }

      if (url.endsWith("/contents/skills/lead-qualification-skill/SKILL.md") && init.method === "PUT") {
        return jsonResponse({ content: { sha: "new-file-sha" } });
      }

      if (url.endsWith("/pulls") && init.method === "POST") {
        return jsonResponse({ message: "Validation Failed" }, 422);
      }

      if (url.endsWith("/pulls/42") && init.method === "PATCH") {
        return jsonResponse(pr);
      }

      return jsonResponse({ unexpected: { url, method: init.method } }, 500);
    });
    const adapter = new GitHubSkillRepoAdapter({
      fetch,
      tokenProvider: async () => "token",
      env,
      allowInTests: true
    });

    await expect(adapter.createOrUpdateSkillPr(input)).resolves.toMatchObject({
      prNumber: 42,
      branchName: "skilllayer/update-update.budget.2026-05-11"
    });
    expect(fetch.calls.filter((call) => call.url.endsWith("/pulls") && call.init.method === "POST")).toHaveLength(1);
    expect(fetch.calls.filter((call) => call.url.endsWith("/pulls/42") && call.init.method === "PATCH")).toHaveLength(1);
  });

  it("rethrows a safe error when pull request creation returns 422 and no PR appears on requery", async () => {
    const fetch = createFetchMock((url, init) => {
      if (url.endsWith("/pulls?head=skilllayer-synthetic%3Askilllayer%2Fupdate-update.budget.2026-05-11&state=open")) {
        return jsonResponse([]);
      }

      if (url.endsWith("/git/ref/heads/main")) {
        return jsonResponse({ object: { sha: "base-sha" } });
      }

      if (url.endsWith("/git/refs") && init.method === "POST") {
        return jsonResponse({ ref: "refs/heads/skilllayer/update-update.budget.2026-05-11" }, 201);
      }

      if (url.includes("/contents/skills/lead-qualification-skill/SKILL.md?ref=")) {
        return jsonResponse({ message: "not found" }, 404);
      }

      if (url.endsWith("/contents/skills/lead-qualification-skill/SKILL.md") && init.method === "PUT") {
        return jsonResponse({ content: { sha: "new-file-sha" } });
      }

      if (url.endsWith("/pulls") && init.method === "POST") {
        return jsonResponse({ message: "Validation Failed" }, 422);
      }

      return jsonResponse({ unexpected: { url, method: init.method } }, 500);
    });
    const adapter = new GitHubSkillRepoAdapter({
      fetch,
      tokenProvider: async () => "token",
      env,
      allowInTests: true
    });

    await expect(adapter.createOrUpdateSkillPr(input)).rejects.toMatchObject({
      code: "github_request_failed",
      status: 422
    });
    expect(fetch.calls.filter((call) => call.url.endsWith("/pulls?head=skilllayer-synthetic%3Askilllayer%2Fupdate-update.budget.2026-05-11&state=open"))).toHaveLength(2);
  });

  it("allows valid skill folder roots", async () => {
    const fetch = createFetchMock((url, init) => {
      if (url.endsWith("/pulls?head=skilllayer-synthetic%3Askilllayer%2Fupdate-update.budget.2026-05-11&state=open")) {
        return jsonResponse([prResponse()]);
      }

      if (url.includes("/contents/skills/lead-qualification-skill/SKILL.md?ref=")) {
        return jsonResponse({ sha: "file-sha" });
      }

      if (isBranchTreeUrl(url)) {
        return treeResponse([{ path: "skills/lead-qualification-skill/SKILL.md", sha: "file-sha" }]);
      }

      if (url.endsWith("/contents/skills/lead-qualification-skill/SKILL.md") && init.method === "PUT") {
        return jsonResponse({ content: { sha: "new-file-sha" } });
      }

      if (url.endsWith("/pulls/42") && init.method === "PATCH") {
        return jsonResponse(prResponse());
      }

      return jsonResponse({ unexpected: { url, method: init.method } }, 500);
    });
    const adapter = new GitHubSkillRepoAdapter({
      fetch,
      tokenProvider: async () => "token",
      env,
      allowInTests: true
    });

    await expect(adapter.createOrUpdateSkillPr(input)).resolves.toMatchObject({
      prNumber: 42
    });
  });

  it("deletes stale files from a reused PR branch before writing the validated package", async () => {
    const fetch = createFetchMock((url, init) => {
      if (url.endsWith("/pulls?head=skilllayer-synthetic%3Askilllayer%2Fupdate-update.budget.2026-05-11&state=open")) {
        return jsonResponse([prResponse()]);
      }

      if (isBranchTreeUrl(url)) {
        return treeResponse([
          { path: "skills/lead-qualification-skill/SKILL.md", sha: "file-sha" },
          { path: "skills/lead-qualification-skill/resources/old-policy.md", sha: "old-sha" },
          { path: "skills/other-skill/SKILL.md", sha: "other-sha" }
        ]);
      }

      if (url.endsWith("/contents/skills/lead-qualification-skill/resources/old-policy.md") && init.method === "DELETE") {
        return jsonResponse({ commit: { sha: "delete-sha" } });
      }

      if (url.includes("/contents/skills/lead-qualification-skill/SKILL.md?ref=")) {
        return jsonResponse({ sha: "file-sha" });
      }

      if (url.endsWith("/contents/skills/lead-qualification-skill/SKILL.md") && init.method === "PUT") {
        return jsonResponse({ content: { sha: "new-file-sha" } });
      }

      if (url.endsWith("/pulls/42") && init.method === "PATCH") {
        return jsonResponse(prResponse());
      }

      return jsonResponse({ unexpected: { url, method: init.method } }, 500);
    });
    const adapter = new GitHubSkillRepoAdapter({
      fetch,
      tokenProvider: async () => "token",
      env,
      allowInTests: true
    });

    await expect(adapter.createOrUpdateSkillPr(input)).resolves.toMatchObject({
      prNumber: 42
    });

    const deleteCalls = fetch.calls.filter((call) => call.init.method === "DELETE");
    expect(deleteCalls).toHaveLength(1);
    expect(deleteCalls[0]!.url).toContain("/contents/skills/lead-qualification-skill/resources/old-policy.md");
    expect(JSON.parse(String(deleteCalls[0]!.init.body))).toMatchObject({
      branch: "skilllayer/update-update.budget.2026-05-11",
      sha: "old-sha"
    });
  });

  it("rejects unsafe file paths before making GitHub calls", async () => {
    const fetch = createFetchMock(() => {
      throw new Error("GitHub should not be called for unsafe paths.");
    });
    const adapter = new GitHubSkillRepoAdapter({
      fetch,
      tokenProvider: async () => "token",
      env,
      allowInTests: true
    });

    await expect(
      adapter.createOrUpdateSkillPr({
        ...input,
        skillFolders: [
          {
            ...input.skillFolders[0]!,
            files: [
              {
                path: "skills/lead-qualification-skill/../secrets.md",
                content: "unsafe"
              }
            ]
          }
        ]
      })
    ).rejects.toMatchObject({
      code: "github_invalid_input"
    });
    expect(fetch.calls).toHaveLength(0);
  });

  it("rejects malicious skill folder roots before making GitHub calls", async () => {
    const fetch = createFetchMock(() => {
      throw new Error("GitHub should not be called for unsafe folder roots.");
    });
    const adapter = new GitHubSkillRepoAdapter({
      fetch,
      tokenProvider: async () => "token",
      env,
      allowInTests: true
    });

    await expect(
      adapter.createOrUpdateSkillPr({
        ...input,
        skillFolders: [
          {
            ...input.skillFolders[0]!,
            relativePath: ".github/workflows/foo",
            files: [
              {
                path: ".github/workflows/foo/ci.yml",
                content: "unsafe"
              }
            ]
          }
        ]
      })
    ).rejects.toMatchObject({
      code: "github_invalid_input"
    });
    expect(fetch.calls).toHaveLength(0);
  });

  it("rejects skill folder roots that do not match the agent skill name before making GitHub calls", async () => {
    const fetch = createFetchMock(() => {
      throw new Error("GitHub should not be called for mismatched folder roots.");
    });
    const adapter = new GitHubSkillRepoAdapter({
      fetch,
      tokenProvider: async () => "token",
      env,
      allowInTests: true
    });

    await expect(
      adapter.createOrUpdateSkillPr({
        ...input,
        skillFolders: [
          {
            ...input.skillFolders[0]!,
            relativePath: "skills/other-skill",
            files: [
              {
                path: "skills/other-skill/SKILL.md",
                content: "unsafe"
              }
            ]
          }
        ]
      })
    ).rejects.toMatchObject({
      code: "github_invalid_input"
    });
    expect(fetch.calls).toHaveLength(0);
  });

  it("rejects invalid agent skill names before making GitHub calls", async () => {
    const fetch = createFetchMock(() => {
      throw new Error("GitHub should not be called for invalid agent skill names.");
    });
    const adapter = new GitHubSkillRepoAdapter({
      fetch,
      tokenProvider: async () => "token",
      env,
      allowInTests: true
    });

    await expect(
      adapter.createOrUpdateSkillPr({
        ...input,
        skillFolders: [
          {
            ...input.skillFolders[0]!,
            agentSkillName: "Lead_Qualification_Skill"
          }
        ]
      })
    ).rejects.toMatchObject({
      code: "github_invalid_input"
    });
    expect(fetch.calls).toHaveLength(0);
  });

  it("maps malformed GitHub payloads to github_invalid_response", async () => {
    const adapter = new GitHubSkillRepoAdapter({
      fetch: createFetchMock(() => jsonResponse({ number: 42 })),
      tokenProvider: async () => "token",
      env,
      allowInTests: true
    });

    await expect(adapter.getPullRequest("skilllayer-synthetic/private-skills", 42)).rejects.toMatchObject({
      code: "github_invalid_response"
    });
  });

  it("does not read ambient tokens by default", async () => {
    const adapter = new GitHubSkillRepoAdapter({
      fetch: createFetchMock(() => jsonResponse(prResponse())),
      tokenProvider: async () => "",
      env,
      allowInTests: true
    });

    await expect(adapter.getPullRequest("skilllayer-synthetic/private-skills", 42)).rejects.toMatchObject({
      code: "github_config_missing"
    });
  });
});

function prResponse() {
  return {
    number: 42,
    html_url: "https://github.com/skilllayer-synthetic/private-skills/pull/42",
    state: "open",
    base: { ref: "main" },
    head: {
      ref: "skilllayer/update-update.budget.2026-05-11",
      sha: "2222222222222222222222222222222222222222"
    }
  };
}

function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "content-type": "application/json",
      ...headers
    }
  });
}

function isBranchTreeUrl(url: string): boolean {
  return url.includes("/git/trees/skilllayer%2Fupdate-update.budget.2026-05-11?recursive=1");
}

function treeResponse(entries: Array<{ path: string; sha: string }>): Response {
  return jsonResponse({
    tree: entries.map((entry) => ({ ...entry, type: "blob" })),
    truncated: false
  });
}

function createFetchMock(handler: (url: string, init: RequestInit) => Response): FetchMock {
  const calls: FetchCall[] = [];
  const fetch: FetchMock = async (url, init = {}) => {
    const call = {
      url,
      init: {
        ...init,
        headers: init.headers as Record<string, string>
      }
    };
    calls.push(call);
    return handler(url, call.init);
  };

  fetch.calls = calls;
  return fetch;
}

interface FetchCall {
  url: string;
  init: RequestInit & { headers: Record<string, string> };
}

interface FetchMock {
  (url: string, init?: RequestInit): Promise<Response>;
  calls: FetchCall[];
}
