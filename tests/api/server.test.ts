import { createHmac } from "node:crypto";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";

import type { FastifyInstance } from "fastify";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { verifyLocalSession } from "../../apps/api/src/auth/local-session.js";
import { SkillRepoAdapterError, type SkillRepoAdapter, type SkillRepoPr, type SkillRepoPrInput } from "../../apps/api/src/github/skill-repo-adapter.js";
import { buildServer } from "../../apps/api/src/server.js";
import { createLocalJsonStore } from "../../apps/api/src/store/local-json-store.js";
import { parseSkillsTabResponse } from "../../packages/contracts/src/index.js";

const reviewId = "review.budget.2026-05-11";
const devAuth = { userId: "user.dev", orgId: "org.synthetic", roles: ["dev" as const] };
const readyCreatedAt = "2026-05-11T05:00:00.000Z";
const validAgentSkillPackagePath = resolve(
  process.cwd(),
  "fixtures",
  "agent-skills",
  "valid",
  "lead-qualification-skill"
);
const invalidAgentSkillPackagePath = resolve(
  process.cwd(),
  "fixtures",
  "agent-skills",
  "legacy",
  "Lead_Qualification_Skill"
);
const webhookSecret = "synthetic-webhook-secret";
const forbiddenSkillsMetadataFields = [
  "repoFullName",
  "prNumber",
  "prUrl",
  "branchName",
  "headSha",
  "latestObservedPrHeadSha",
  "latestObservedPrBaseSha"
];
const changedSkills = [
  {
    displayName: "Lead_Qualification_Skill",
    agentSkillName: "lead-qualification-skill",
    relativePath: "skills/lead-qualification-skill"
  }
];

class FailingSkillRepoAdapter implements SkillRepoAdapter {
  async createOrUpdateSkillPr(_input: SkillRepoPrInput): Promise<SkillRepoPr> {
    throw new SkillRepoAdapterError("github_request_failed", "Synthetic adapter failure.");
  }

  async getPullRequest(_repoFullName: string, _prNumber: number): Promise<SkillRepoPr> {
    throw new SkillRepoAdapterError("github_not_found", "Synthetic PR not found.");
  }
}

class CountingSkillRepoAdapter implements SkillRepoAdapter {
  readonly inputs: SkillRepoPrInput[] = [];
  private readonly prsByUpdateId = new Map<string, SkillRepoPr>();

  async createOrUpdateSkillPr(input: SkillRepoPrInput): Promise<SkillRepoPr> {
    this.inputs.push(input);

    const existing = this.prsByUpdateId.get(input.updateId);
    if (existing !== undefined) {
      return { ...existing, headSha: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" };
    }

    const repoFullName = `${input.repo.owner}/${input.repo.name}`;
    const pr: SkillRepoPr = {
      provider: "github",
      repoFullName,
      prNumber: 77,
      prUrl: `https://github.com/${repoFullName}/pull/77`,
      branchName: input.branchName,
      baseBranch: input.repo.defaultBranch,
      headSha: "9999999999999999999999999999999999999999",
      state: "open"
    };
    this.prsByUpdateId.set(input.updateId, pr);
    return { ...pr };
  }

  async getPullRequest(_repoFullName: string, _prNumber: number): Promise<SkillRepoPr> {
    throw new SkillRepoAdapterError("github_not_found", "Synthetic PR not found.");
  }
}

function githubSignature(payload: unknown, secret = webhookSecret): string {
  return `sha256=${createHmac("sha256", secret).update(JSON.stringify(payload)).digest("hex")}`;
}

function githubRawSignature(payload: string, secret = webhookSecret): string {
  return `sha256=${createHmac("sha256", secret).update(payload).digest("hex")}`;
}

describe("impact review API server", () => {
  let root: string;
  let app: FastifyInstance;
  let packageRoots: string[] = [];

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), "skilllayer-api-"));
    packageRoots = [];
    app = await buildServer({ storeRoot: root, resetOnStart: true, githubWebhookSecret: webhookSecret });
  });

  afterEach(async () => {
    await app.close();
    await Promise.all(packageRoots.map((packageRoot) => rm(packageRoot, { recursive: true, force: true })));
    await rm(root, { recursive: true, force: true });
  });

  async function createFixturePackage(files: Array<{ path: string; content: string | Buffer }>): Promise<string> {
    const tempRoot = await mkdtemp(join(process.cwd(), "fixtures", "agent-skills", "tmp-route-package-"));
    const packageRoot = join(tempRoot, "lead-qualification-skill");
    packageRoots.push(tempRoot);

    for (const file of files) {
      const fullPath = join(packageRoot, file.path);
      await mkdir(dirname(fullPath), { recursive: true });
      await writeFile(fullPath, file.content);
    }

    return packageRoot;
  }

  async function makeReadyDraft(): Promise<string> {
    const store = createLocalJsonStore({ root });
    const appendResult = await store.appendCurrentReviewVersion({
      orgId: devAuth.orgId,
      reviewId,
      allowedStates: ["updated"],
      buildVersion: ({ review, currentVersion, nextVersionNumber }) => ({
        ...currentVersion,
        id: `review-version.ready.${nextVersionNumber}`,
        reviewPackageId: review.id,
        versionNumber: nextVersionNumber,
        createdBy: devAuth.userId,
        validationSnapshot: {
          status: "passed",
          generatedAt: readyCreatedAt,
          blockerCodes: []
        },
        diffSnapshot: [],
        createdAt: readyCreatedAt
      }),
      updateReview: (review, version) => ({
        ...review,
        state: "dev_draft",
        currentVersionId: version.id,
        packageSnapshot: {
          ...review.packageSnapshot,
          update_hash: review.packageHash,
          mapping: {
            ...review.packageSnapshot.mapping,
            state: "mapped",
            warnings: []
          },
          coverage: {
            chat_surface: "complete",
            voice_surface: "complete"
          }
        },
        updatedAt: readyCreatedAt
      })
    });

    if (!appendResult.ok) {
      throw new Error(`Failed to create ready draft: ${appendResult.reason}`);
    }

    return appendResult.version.id;
  }

  async function makeSubmittedReview(): Promise<void> {
    const store = createLocalJsonStore({ root });
    const versionId = await makeReadyDraft();

    const submitResult = await store.submitReviewIfCurrent({
      orgId: devAuth.orgId,
      reviewId,
      expectedState: "dev_draft",
      expectedCurrentVersionId: versionId,
      submittedBy: devAuth.userId,
      submittedAt: "2026-05-11T05:01:00.000Z"
    });

    if (!submitResult.ok) {
      throw new Error(`Failed to submit ready draft: ${submitResult.reason}`);
    }
  }

  it("verifies local sessions with exact Bearer tokens and defensive role copies", () => {
    expect(verifyLocalSession(undefined)).toBeUndefined();
    expect(verifyLocalSession("local-dev")).toBeUndefined();
    expect(verifyLocalSession("bearer local-dev")).toBeUndefined();
    expect(verifyLocalSession("Bearer  local-dev")).toBeUndefined();
    expect(verifyLocalSession("Bearer local-dev extra")).toBeUndefined();

    const auth = verifyLocalSession("Bearer local-dev");
    expect(auth).toEqual({ userId: "user.dev", orgId: "org.synthetic", roles: ["dev"] });
    auth?.roles.push("admin");
    expect(verifyLocalSession("Bearer local-dev")).toEqual({
      userId: "user.dev",
      orgId: "org.synthetic",
      roles: ["dev"]
    });
  });

  it("GET /healthz returns a safe health response", async () => {
    const response = await app.inject({ method: "GET", url: "/healthz" });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual({ ok: true });
    expect(response.body.toLowerCase()).not.toContain("local-dev");
    expect(response.body.toLowerCase()).not.toContain("secret");
    expect(response.body.toLowerCase()).not.toContain("token");
  });

  it("sets CORS headers only for local web origins", async () => {
    const allowed = await app.inject({
      method: "GET",
      url: "/healthz",
      headers: { origin: "http://127.0.0.1:5173" }
    });
    const disallowed = await app.inject({
      method: "GET",
      url: "/healthz",
      headers: { origin: "https://example.invalid" }
    });

    expect(allowed.statusCode).toBe(200);
    expect(allowed.headers["access-control-allow-origin"]).toBe("http://127.0.0.1:5173");
    expect(disallowed.statusCode).toBe(200);
    expect(disallowed.headers["access-control-allow-origin"]).toBeUndefined();
  });

  it("sets CORS headers for configured worktree web origins", async () => {
    const customRoot = await mkdtemp(join(tmpdir(), "skilllayer-api-"));
    const customApp = await buildServer({
      storeRoot: customRoot,
      resetOnStart: true,
      allowedOrigins: ["http://127.0.0.1:5273"]
    });

    try {
      const allowed = await customApp.inject({
        method: "GET",
        url: "/healthz",
        headers: { origin: "http://127.0.0.1:5273" }
      });
      const disallowed = await customApp.inject({
        method: "GET",
        url: "/healthz",
        headers: { origin: "http://127.0.0.1:5173" }
      });

      expect(allowed.statusCode).toBe(200);
      expect(allowed.headers["access-control-allow-origin"]).toBe("http://127.0.0.1:5273");
      expect(disallowed.statusCode).toBe(200);
      expect(disallowed.headers["access-control-allow-origin"]).toBeUndefined();
    } finally {
      await customApp.close();
      await rm(customRoot, { recursive: true, force: true });
    }
  });

  it("GET /api/reviews requires auth", async () => {
    const response = await app.inject({ method: "GET", url: "/api/reviews" });

    expect(response.statusCode).toBe(401);
    expect(response.json()).toMatchObject({ code: "Unauthenticated" });
  });

  it("GET /api/me returns the authenticated local user without session tokens", async () => {
    const response = await app.inject({
      method: "GET",
      url: "/api/me",
      headers: { authorization: "Bearer local-manager" }
    });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual({
      user: {
        id: "user.manager",
        orgId: "org.synthetic",
        roles: ["manager"],
        displayName: "Manager Reviewer",
        email: "manager@skilllayer.local"
      }
    });
    expect(response.body.toLowerCase()).not.toContain("local-manager");
  });

  it("returns API-shaped errors for authenticated unknown API routes", async () => {
    const response = await app.inject({
      method: "POST",
      url: "/api/unknown",
      headers: { authorization: "Bearer local-dev" },
      payload: { raw_payload: "sync to n8n after update" }
    });

    expect(response.statusCode).toBe(404);
    expect(response.json()).toEqual({ code: "NotFound", message: "Route was not found." });
    expect(response.body).not.toContain("statusCode");
    expect(response.body).not.toContain("error");
    expect(response.body.toLowerCase()).not.toContain("sync to n8n");
  });

  it("GET /api/reviews returns the developer queue without raw downstream targets", async () => {
    const response = await app.inject({
      method: "GET",
      url: "/api/reviews",
      headers: { authorization: "Bearer local-dev" }
    });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toMatchObject({
      items: [
        {
          folderLabel: "Lead_Qualification_Skill"
        }
      ]
    });
    expect(response.body.toLowerCase()).not.toContain("n8n");
    expect(response.body.toLowerCase()).not.toContain("elevenlabs");
  });

  it("lets managers and developers read submitted review details with role-scoped actions", async () => {
    await makeSubmittedReview();

    const detailResponse = await app.inject({
      method: "GET",
      url: `/api/reviews/${reviewId}`,
      headers: { authorization: "Bearer local-manager" }
    });
    const devDetailResponse = await app.inject({
      method: "GET",
      url: `/api/reviews/${reviewId}`,
      headers: { authorization: "Bearer local-dev" }
    });

    expect(detailResponse.statusCode).toBe(200);
    expect(detailResponse.json()).toMatchObject({
      review: {
        reviewId,
        state: "submitted",
        allowedActions: ["comment", "approve", "request_changes"]
      }
    });
    expect(devDetailResponse.statusCode).toBe(200);
    expect(devDetailResponse.json()).toMatchObject({
      review: {
        reviewId,
        state: "submitted",
        allowedActions: []
      }
    });
  });

  it("enforces admin access and returns local users with roles", async () => {
    const forbidden = await app.inject({
      method: "GET",
      url: "/api/admin/users",
      headers: { authorization: "Bearer local-manager" }
    });
    const allowed = await app.inject({
      method: "GET",
      url: "/api/admin/users",
      headers: { authorization: "Bearer local-admin" }
    });

    expect(forbidden.statusCode).toBe(403);
    expect(forbidden.json()).toMatchObject({ code: "Forbidden" });
    expect(allowed.statusCode).toBe(200);
    expect(allowed.json()).toMatchObject({
      users: expect.arrayContaining([
        expect.objectContaining({ id: "user.dev", roles: ["dev"] }),
        expect.objectContaining({ id: "user.manager", roles: ["manager"] }),
        expect.objectContaining({ id: "user.admin", roles: ["admin"] })
      ])
    });
    expect(allowed.body.toLowerCase()).not.toContain("local-admin");
  });

  it("stores safe comments and returns display names through detail", async () => {
    const commentResponse = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/comments`,
      headers: { authorization: "Bearer local-dev" },
      payload: { body: "Please confirm scenario coverage before customer approval." }
    });

    expect(commentResponse.statusCode).toBe(200);
    expect(commentResponse.json()).toMatchObject({
      result: {
        commentId: expect.stringMatching(/^comment\./)
      }
    });

    const detailResponse = await app.inject({
      method: "GET",
      url: `/api/reviews/${reviewId}`,
      headers: { authorization: "Bearer local-dev" }
    });

    expect(detailResponse.statusCode).toBe(200);
    expect(detailResponse.json()).toMatchObject({
      review: {
        comments: [
          {
            authorName: "Dev Reviewer",
            body: "Please confirm scenario coverage before customer approval."
          }
        ]
      }
    });
  });

  it("rejects comments outside role-visible review states", async () => {
    const managerOnUpdated = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/comments`,
      headers: { authorization: "Bearer local-manager" },
      payload: { body: "Safe manager comment before submit." }
    });
    expect(managerOnUpdated.statusCode).toBe(403);
    expect(managerOnUpdated.json()).toMatchObject({ code: "Forbidden" });
    expect(managerOnUpdated.body).not.toContain("Safe manager comment");

    await makeSubmittedReview();

    const devOnSubmitted = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/comments`,
      headers: { authorization: "Bearer local-dev" },
      payload: { body: "Safe developer comment after submit." }
    });
    expect(devOnSubmitted.statusCode).toBe(403);
    expect(devOnSubmitted.json()).toMatchObject({ code: "Forbidden" });
    expect(devOnSubmitted.body).not.toContain("Safe developer comment");
  });

  it("submit route blocks unready drafts and submits ready drafts", async () => {
    const blocked = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/submit`,
      headers: { authorization: "Bearer local-dev" },
      payload: {}
    });
    expect(blocked.statusCode).toBe(409);
    expect(blocked.json()).toMatchObject({ code: "SubmitBlocked" });

    const versionId = await makeReadyDraft();
    const submitted = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/submit`,
      headers: { authorization: "Bearer local-dev" }
    });

    expect(submitted.statusCode).toBe(200);
    expect(submitted.json()).toEqual({
      result: {
        state: "submitted",
        submittedVersionId: versionId
      }
    });
  });

  it("exposes ready-draft setup only for local test runs", async () => {
    const forbidden = await app.inject({
      method: "POST",
      url: "/api/test-only/ready-draft",
      headers: { authorization: "Bearer local-manager" }
    });
    expect(forbidden.statusCode).toBe(403);

    const invalid = await app.inject({
      method: "POST",
      url: "/api/test-only/ready-draft",
      headers: { authorization: "Bearer local-dev" },
      payload: { raw_payload: "sync to n8n" }
    });
    expect(invalid.statusCode).toBe(400);
    expect(invalid.body.toLowerCase()).not.toContain("sync to n8n");

    const response = await app.inject({
      method: "POST",
      url: "/api/test-only/ready-draft",
      headers: { authorization: "Bearer local-dev" }
    });
    expect(response.statusCode).toBe(200);
    expect(response.json()).toMatchObject({ ok: true, versionId: expect.stringMatching(/^review-version\.ready\./) });
  });

  it("manager approves a submitted review and exports a locked artifact", async () => {
    const versionId = await makeReadyDraft();
    const submitted = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/submit`,
      headers: { authorization: "Bearer local-dev" }
    });
    expect(submitted.statusCode).toBe(200);

    const detailBeforeApproval = await app.inject({
      method: "GET",
      url: `/api/reviews/${reviewId}`,
      headers: { authorization: "Bearer local-manager" }
    });
    const contentHash = detailBeforeApproval.json().review.contentHash;

    const approval = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/approve`,
      headers: { authorization: "Bearer local-manager" },
      payload: { submittedVersionId: versionId, contentHash }
    });
    expect(approval.statusCode).toBe(200);
    expect(approval.json()).toMatchObject({ result: { state: "approved", approvedVersionId: versionId } });

    const exportResponse = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/approval-artifact`,
      headers: { authorization: "Bearer local-manager" },
      payload: { approvedVersionId: versionId }
    });
    expect(exportResponse.statusCode).toBe(200);
    expect(exportResponse.json()).toMatchObject({
      result: {
        artifact: {
          schema_version: "skill_approval_artifact.v0",
          review_id: reviewId,
          submitted_version_id: versionId,
          artifact_scope: {
            environment: "local_demo",
            production_approval: false,
            retention: "resettable_local_store"
          },
          evidence: {
            affected_rule_ids: ["budget.monthly_gbp"],
            affected_scenario_ids: ["scenario.invalid_budget.chat", "scenario.invalid_budget.voice"],
            mapping_state: "mapped",
            coverage_state: "complete"
          }
        }
      }
    });
    expect(exportResponse.json().result.artifact.evidence.approval_rationale).toContain("passed validation");
    expect(exportResponse.body.toLowerCase()).not.toContain("n8n");
    expect(exportResponse.body.toLowerCase()).not.toContain("elevenlabs");
  });

  it("manager request changes reopens the review for developer edits", async () => {
    const versionId = await makeReadyDraft();
    await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/submit`,
      headers: { authorization: "Bearer local-dev" }
    });

    const response = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/request-changes`,
      headers: { authorization: "Bearer local-manager" },
      payload: { submittedVersionId: versionId, comment: "Please add the budget edge case before approval." }
    });
    expect(response.statusCode).toBe(200);
    expect(response.json()).toMatchObject({ result: { state: "changes_requested", submittedVersionId: versionId } });

    const devDetail = await app.inject({
      method: "GET",
      url: `/api/reviews/${reviewId}`,
      headers: { authorization: "Bearer local-dev" }
    });
    expect(devDetail.statusCode).toBe(200);
    expect(devDetail.json().review.allowedActions).toContain("save_draft");
  });

  it("rejects unsafe manager comments and stale artifact export bodies", async () => {
    const versionId = await makeReadyDraft();
    await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/submit`,
      headers: { authorization: "Bearer local-dev" }
    });

    const unsafe = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/request-changes`,
      headers: { authorization: "Bearer local-manager" },
      payload: { submittedVersionId: versionId, comment: "Call student@example.com and sync to n8n." }
    });
    expect(unsafe.statusCode).toBe(400);
    expect(unsafe.json()).toMatchObject({ code: "UnsafeInput" });
    expect(unsafe.body.toLowerCase()).not.toContain("student@example.com");
    expect(unsafe.body.toLowerCase()).not.toContain("sync to n8n");

    const exportBeforeApproval = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/approval-artifact`,
      headers: { authorization: "Bearer local-manager" },
      payload: { approvedVersionId: versionId }
    });
    expect(exportBeforeApproval.statusCode).toBe(409);
  });

  it("rejects manager draft saves", async () => {
    const response = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/draft`,
      headers: { authorization: "Bearer local-manager" },
      payload: { file: "README.md", content: "# bad\n" }
    });

    expect(response.statusCode).toBe(403);
    expect(response.json()).toMatchObject({ code: "Forbidden" });
  });

  it("returns a generic 400 for invalid draft bodies", async () => {
    const response = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/draft`,
      headers: { authorization: "Bearer local-dev" },
      payload: { file: "README.md", content: 42 }
    });

    expect(response.statusCode).toBe(400);
    expect(response.json()).toMatchObject({ code: "InvalidInput" });
    expect(response.body).not.toContain("42");
  });

  it("returns a generic 400 for invalid submit bodies", async () => {
    const response = await app.inject({
      method: "POST",
      url: `/api/reviews/${reviewId}/submit`,
      headers: { authorization: "Bearer local-dev" },
      payload: { raw_payload: "sync to n8n after update" }
    });

    expect(response.statusCode).toBe(400);
    expect(response.json()).toMatchObject({ code: "InvalidInput" });
    expect(response.body.toLowerCase()).not.toContain("sync to n8n");
  });

  it("rejects import request bodies instead of accepting raw customer payloads", async () => {
    const response = await app.inject({
      method: "POST",
      url: "/api/reviews/import",
      headers: { authorization: "Bearer local-dev" },
      payload: { raw_payload: "sync to n8n after update" }
    });

    expect(response.statusCode).toBe(400);
    expect(response.json()).toMatchObject({ code: "InvalidInput" });
    expect(response.body.toLowerCase()).not.toContain("sync to n8n");
  });

  it("POST /api/skill-updates creates a PR-backed safe update record", async () => {
    const response = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload: {
        updateId: "update.route.2026-05-12",
        changedSkills,
        packagePath: validAgentSkillPackagePath
      }
    });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toMatchObject({
      result: {
        updateId: "update.route.2026-05-12",
        companyId: "org.synthetic",
        status: "pr_created",
        changedSkills: [{ displayName: "Lead_Qualification_Skill", agentSkillName: "lead-qualification-skill" }],
        repoFullName: "skilllayer-synthetic/private-skills",
        prNumber: expect.any(Number),
        prUrl: expect.stringContaining("https://github.com/skilllayer-synthetic/private-skills/pull/")
      },
      validation: {
        status: "passed",
        checks: expect.arrayContaining([expect.objectContaining({ check_id: "summary_contract" })])
      }
    });
    expect(response.body).not.toContain("SKILL.md");
    expect(response.body).not.toContain("lead-qualification-policy");
    expect(response.body).not.toContain("files");
    expect(response.body).not.toContain("diff");

    const store = createLocalJsonStore({ root });
    await expect(store.getSkillUpdateRecord("org.synthetic", "update.route.2026-05-12")).resolves.toMatchObject({
      status: "pr_created",
      prNumber: response.json().result.prNumber,
      latestObservedPrHeadSha: "1111111111111111111111111111111111111111"
    });
  });

  it("POST /api/skill-updates rejects client-supplied company scope", async () => {
    const response = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload: {
        updateId: "update.cross-tenant.2026-05-12",
        companyId: "org.other",
        changedSkills,
        packagePath: validAgentSkillPackagePath
      }
    });

    expect(response.statusCode).toBe(400);

    const store = createLocalJsonStore({ root });
    await expect(store.getSkillUpdateRecord("org.other", "update.cross-tenant.2026-05-12")).resolves.toBeUndefined();
    await expect(store.getSkillUpdateRecord("org.synthetic", "update.cross-tenant.2026-05-12")).resolves.toBeUndefined();
  });

  it("POST /api/skill-updates rejects update IDs that would collide after branch normalization", async () => {
    const response = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload: {
        updateId: "Update:Budget",
        changedSkills,
        packagePath: validAgentSkillPackagePath
      }
    });

    expect(response.statusCode).toBe(400);
  });

  it("POST /api/skill-updates rejects multi-skill submissions until each package is validated separately", async () => {
    const response = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload: {
        updateId: "update.multi-skill.2026-05-12",
        changedSkills: [
          ...changedSkills,
          {
            displayName: "Admissions_Routing_Skill",
            agentSkillName: "admissions-routing-skill",
            relativePath: "skills/admissions-routing-skill"
          }
        ],
        packagePath: validAgentSkillPackagePath
      }
    });

    expect(response.statusCode).toBe(400);
  });

  it("POST /api/skill-updates is idempotent for repeated update IDs", async () => {
    const payload = {
      updateId: "update.repeat.2026-05-12",
      changedSkills,
      packagePath: validAgentSkillPackagePath
    };

    const first = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload
    });
    const second = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload
    });

    expect(first.statusCode).toBe(200);
    expect(second.statusCode).toBe(200);
    expect(second.json().result.prNumber).toBe(first.json().result.prNumber);

    const store = createLocalJsonStore({ root });
    const records = await store.listSkillUpdateRecords("org.synthetic");
    expect(records.filter((record) => record.updateId === "update.repeat.2026-05-12")).toHaveLength(1);
  });

  it("POST /api/skill-updates updates an existing PR when submission metadata changes", async () => {
    await app.close();
    const adapter = new CountingSkillRepoAdapter();
    app = await buildServer({
      storeRoot: root,
      resetOnStart: true,
      githubWebhookSecret: webhookSecret,
      skillRepoAdapter: adapter
    });

    const first = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload: {
        updateId: "update.changed-submission.2026-05-12",
        changedSkills,
        packagePath: validAgentSkillPackagePath,
        packageMetadata: { revision: "v1" }
      }
    });
    const second = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload: {
        updateId: "update.changed-submission.2026-05-12",
        changedSkills,
        packagePath: validAgentSkillPackagePath,
        packageMetadata: { revision: "v2" }
      }
    });

    expect(first.statusCode).toBe(200);
    expect(second.statusCode).toBe(200);
    expect(adapter.inputs).toHaveLength(2);
    expect(second.json().result).toMatchObject({
      updateId: "update.changed-submission.2026-05-12",
      status: "pr_updated",
      prNumber: first.json().result.prNumber,
      headSha: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    });
    expect(second.body).not.toContain("SKILL.md");
    expect(second.body).not.toContain("files");

    const store = createLocalJsonStore({ root });
    const record = await store.getSkillUpdateRecord("org.synthetic", "update.changed-submission.2026-05-12");
    expect(record).toMatchObject({
      status: "pr_updated",
      prNumber: first.json().result.prNumber,
      headSha: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    });
    expect(record?.validationSummaryHash).not.toBe(first.json().result.validationSummaryHash);
  });

  it("POST /api/skill-updates preserves binary package assets as base64 for PR creation", async () => {
    await app.close();
    const adapter = new CountingSkillRepoAdapter();
    app = await buildServer({
      storeRoot: root,
      resetOnStart: true,
      githubWebhookSecret: webhookSecret,
      skillRepoAdapter: adapter
    });
    const packagePath = await createFixturePackage([
      {
        path: "SKILL.md",
        content:
          "---\nname: lead-qualification-skill\ndescription: Synthetic package for safe skill update routing.\n---\n# Lead Qualification Skill\n"
      },
      { path: "assets/logo.bin", content: Buffer.from([0, 1, 2, 3]) }
    ]);

    const response = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload: {
        updateId: "update.binary-asset.2026-05-12",
        changedSkills,
        packagePath
      }
    });

    expect(response.statusCode).toBe(200);
    expect(adapter.inputs[0]?.skillFolders[0]?.files).toEqual(
      expect.arrayContaining([
        {
          path: "skills/lead-qualification-skill/assets/logo.bin",
          content: Buffer.from([0, 1, 2, 3]).toString("base64"),
          contentEncoding: "base64"
        }
      ])
    );
  });

  it("POST /api/skill-updates rejects oversized package assets before PR creation", async () => {
    await app.close();
    const adapter = new CountingSkillRepoAdapter();
    app = await buildServer({
      storeRoot: root,
      resetOnStart: true,
      githubWebhookSecret: webhookSecret,
      skillRepoAdapter: adapter
    });
    const packagePath = await createFixturePackage([
      {
        path: "SKILL.md",
        content:
          "---\nname: lead-qualification-skill\ndescription: Synthetic package for safe skill update routing.\n---\n# Lead Qualification Skill\n"
      },
      { path: "assets/huge.bin", content: Buffer.alloc(1_048_577, 1) }
    ]);

    const response = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload: {
        updateId: "update.oversized-asset.2026-05-12",
        changedSkills,
        packagePath
      }
    });

    expect(response.statusCode).toBe(422);
    expect(response.json()).toMatchObject({
      result: { status: "validation_failed" },
      validation: {
        status: "failed",
        errors: expect.arrayContaining([expect.objectContaining({ code: "PackageFileTooLarge" })])
      }
    });
    expect(adapter.inputs).toHaveLength(0);
  });

  it("POST /api/skill-updates stores validation failures without PR metadata", async () => {
    const response = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload: {
        updateId: "update.invalid-package.2026-05-12",
        changedSkills,
        packagePath: invalidAgentSkillPackagePath
      }
    });

    expect(response.statusCode).toBe(422);
    expect(response.json()).toMatchObject({
      result: {
        updateId: "update.invalid-package.2026-05-12",
        status: "validation_failed"
      },
      validation: {
        status: "failed",
        errors: expect.arrayContaining([expect.objectContaining({ check_id: "name" })])
      }
    });
    expect(response.json().result.prNumber).toBeUndefined();
    expect(response.json().result.prUrl).toBeUndefined();
    expect(response.body).not.toContain("SKILL.md");
  });

  it("POST /api/skill-updates stores pr_create_failed for adapter failures", async () => {
    await app.close();
    app = await buildServer({
      storeRoot: root,
      resetOnStart: true,
      githubWebhookSecret: webhookSecret,
      skillRepoAdapter: new FailingSkillRepoAdapter()
    });

    const response = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload: {
        updateId: "update.github-failure.2026-05-12",
        changedSkills,
        packagePath: validAgentSkillPackagePath
      }
    });

    expect(response.statusCode).toBe(502);
    expect(response.json()).toMatchObject({
      result: {
        updateId: "update.github-failure.2026-05-12",
        status: "pr_create_failed"
      },
      error: {
        code: "github_request_failed"
      }
    });

    const store = createLocalJsonStore({ root });
    await expect(store.getSkillUpdateRecord("org.synthetic", "update.github-failure.2026-05-12")).resolves.toMatchObject({
      status: "pr_create_failed"
    });

    const skillsResponse = await app.inject({
      method: "GET",
      url: "/api/skills",
      headers: { authorization: "Bearer local-dev" }
    });
    expect(skillsResponse.statusCode).toBe(200);
    expect(parseSkillsTabResponse(skillsResponse.json())).toEqual(skillsResponse.json());
    expect(skillsResponse.json()).toMatchObject({
      items: expect.arrayContaining([
        {
          agentSkillName: "lead-qualification-skill",
          displayName: "Lead_Qualification_Skill",
          status: "update_pending",
          updatedAt: expect.any(String)
        }
      ])
    });
    for (const field of forbiddenSkillsMetadataFields) {
      expect(skillsResponse.body).not.toContain(field);
    }
  });

  it("POST /api/skill-updates stores pr_create_failed for malformed repo config", async () => {
    const store = createLocalJsonStore({ root });
    await store.upsertCompanyRepoConfig({
      companyId: "org.synthetic",
      repoProvider: "github",
      repoFullName: "malformed-repo-name",
      defaultBranch: "main",
      skillsRoot: "skills",
      active: true
    });

    const response = await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload: {
        updateId: "update.malformed-config.2026-05-12",
        changedSkills,
        packagePath: validAgentSkillPackagePath
      }
    });

    expect(response.statusCode).toBe(409);
    expect(response.json()).toMatchObject({
      result: {
        updateId: "update.malformed-config.2026-05-12",
        status: "pr_create_failed"
      },
      error: {
        code: "github_config_missing"
      }
    });
    const record = await store.getSkillUpdateRecord("org.synthetic", "update.malformed-config.2026-05-12");
    expect(record).toMatchObject({ status: "pr_create_failed" });
    expect(record?.prNumber).toBeUndefined();
  });

  it("GET /api/skills returns names-only rows without raw folder content", async () => {
    const response = await app.inject({
      method: "GET",
      url: "/api/skills",
      headers: { authorization: "Bearer local-dev" }
    });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toMatchObject({
      items: expect.arrayContaining([
        {
          agentSkillName: "lead-qualification-skill",
          displayName: "Lead_Qualification_Skill",
          status: "update_received",
          updatedAt: expect.any(String)
        }
      ])
    });
    expect(parseSkillsTabResponse(response.json())).toEqual(response.json());
    expect(response.body).not.toContain("skilllayer-synthetic/private-skills");
    for (const field of forbiddenSkillsMetadataFields) {
      expect(response.body).not.toContain(field);
    }
    expect(response.body).not.toContain("files");
    expect(response.body).not.toContain("diff");
    expect(response.body).not.toContain("SKILL.md");
    expect(response.body).not.toContain("lead-qualification-policy");
  });

  it("GET /api/skills returns safe rows for failed updates without PR metadata", async () => {
    await app.inject({
      method: "POST",
      url: "/api/skill-updates",
      headers: { authorization: "Bearer local-dev" },
      payload: {
        updateId: "update.invalid-package.visible.2026-05-12",
        changedSkills,
        packagePath: invalidAgentSkillPackagePath
      }
    });

    const response = await app.inject({
      method: "GET",
      url: "/api/skills",
      headers: { authorization: "Bearer local-dev" }
    });

    expect(response.statusCode).toBe(200);
    expect(parseSkillsTabResponse(response.json())).toEqual(response.json());
    expect(response.json()).toMatchObject({
      items: expect.arrayContaining([
        {
          agentSkillName: "lead-qualification-skill",
          displayName: "Lead_Qualification_Skill",
          status: "update_pending",
          updatedAt: expect.any(String)
        }
      ])
    });
    for (const field of forbiddenSkillsMetadataFields) {
      expect(response.body).not.toContain(field);
    }
    expect(response.body).not.toContain("SKILL.md");
    expect(response.body).not.toContain("lead-qualification-policy");
  });

  it("POST /api/github/webhooks updates latest PR head SHA and duplicate deliveries are idempotent", async () => {
    const payload = {
      action: "synchronize",
      repository: { full_name: "skilllayer-synthetic/private-skills" },
      pull_request: {
        number: 42,
        state: "open",
        head: { sha: "3333333333333333333333333333333333333333" }
      }
    };
    const headers = {
      "x-github-event": "pull_request",
      "x-github-delivery": "delivery.synthetic.pr.42.sync",
      "x-hub-signature-256": githubSignature(payload)
    };

    const first = await app.inject({
      method: "POST",
      url: "/api/github/webhooks",
      headers,
      payload
    });
    const second = await app.inject({
      method: "POST",
      url: "/api/github/webhooks",
      headers,
      payload
    });

    expect(first.statusCode).toBe(200);
    expect(first.json()).toEqual({ ok: true, updated: true });
    expect(second.statusCode).toBe(200);
    expect(second.json()).toEqual({ ok: true, idempotent: true });

    const store = createLocalJsonStore({ root });
    await expect(store.getSkillUpdateRecord("org.synthetic", "update.budget.2026-05-11")).resolves.toMatchObject({
      status: "pr_updated",
      latestObservedPrHeadSha: "3333333333333333333333333333333333333333"
    });
  });

  it("POST /api/github/webhooks fails closed without a configured secret", async () => {
    const noSecretRoot = await mkdtemp(join(tmpdir(), "skilllayer-api-no-secret-"));
    const previousSecret = process.env.SKILLLAYER_GITHUB_WEBHOOK_SECRET;
    delete process.env.SKILLLAYER_GITHUB_WEBHOOK_SECRET;
    const noSecretApp = await buildServer({ storeRoot: noSecretRoot, resetOnStart: true });

    try {
      const payload = {
        action: "synchronize",
        repository: { full_name: "skilllayer-synthetic/private-skills" },
        pull_request: {
          number: 42,
          state: "open",
          head: { sha: "7777777777777777777777777777777777777777" }
        }
      };
      const response = await noSecretApp.inject({
        method: "POST",
        url: "/api/github/webhooks",
        headers: {
          "x-github-event": "pull_request",
          "x-github-delivery": "delivery.synthetic.no-secret",
          "x-hub-signature-256": githubSignature(payload)
        },
        payload
      });

      expect(response.statusCode).toBe(401);
      const store = createLocalJsonStore({ root: noSecretRoot });
      await expect(store.getGithubWebhookDelivery("delivery.synthetic.no-secret")).resolves.toBeUndefined();
    } finally {
      if (previousSecret === undefined) {
        delete process.env.SKILLLAYER_GITHUB_WEBHOOK_SECRET;
      } else {
        process.env.SKILLLAYER_GITHUB_WEBHOOK_SECRET = previousSecret;
      }
      await noSecretApp.close();
      await rm(noSecretRoot, { recursive: true, force: true });
    }
  });

  it("POST /api/github/webhooks applies concurrent duplicate deliveries at most once", async () => {
    const payload = {
      action: "synchronize",
        repository: { full_name: "skilllayer-synthetic/private-skills" },
        pull_request: {
          number: 42,
          state: "open",
          head: { sha: "8888888888888888888888888888888888888888" }
        }
    };
    const headers = {
      "x-github-event": "pull_request",
      "x-github-delivery": "delivery.synthetic.pr.42.concurrent",
      "x-hub-signature-256": githubSignature(payload)
    };

    const [left, right] = await Promise.all([
      app.inject({ method: "POST", url: "/api/github/webhooks", headers, payload }),
      app.inject({ method: "POST", url: "/api/github/webhooks", headers, payload })
    ]);

    expect([left.statusCode, right.statusCode]).toEqual([200, 200]);
    expect([left.json(), right.json()]).toEqual(
      expect.arrayContaining([{ ok: true, idempotent: true }, { ok: true, updated: true }])
    );

    const store = createLocalJsonStore({ root });
    const afterConcurrent = await store.getSkillUpdateRecord("org.synthetic", "update.budget.2026-05-11");
    const updatedAt = afterConcurrent?.updatedAt;
    expect(afterConcurrent).toMatchObject({
      status: "pr_updated",
      latestObservedPrHeadSha: "8888888888888888888888888888888888888888"
    });
    await expect(store.getGithubWebhookDelivery("delivery.synthetic.pr.42.concurrent")).resolves.toMatchObject({
      deliveryId: "delivery.synthetic.pr.42.concurrent",
      headSha: "8888888888888888888888888888888888888888"
    });

    const duplicate = await app.inject({ method: "POST", url: "/api/github/webhooks", headers, payload });
    expect(duplicate.json()).toEqual({ ok: true, idempotent: true });
    await expect(store.getSkillUpdateRecord("org.synthetic", "update.budget.2026-05-11")).resolves.toMatchObject({
      updatedAt,
      latestObservedPrHeadSha: "8888888888888888888888888888888888888888"
    });
  });

  it("POST /api/github/webhooks maps closed and merged PR lifecycle states", async () => {
    const storeRecord = (updateId: string) =>
      createLocalJsonStore({ root }).getSkillUpdateRecord("org.synthetic", updateId);
    const closedPayload = {
      action: "closed",
      repository: { full_name: "skilllayer-synthetic/private-skills" },
      pull_request: {
        number: 42,
        state: "closed",
        merged: false,
        head: { sha: "abababababababababababababababababababab" }
      }
    };
    const closed = await app.inject({
      method: "POST",
      url: "/api/github/webhooks",
      headers: {
        "x-github-event": "pull_request",
        "x-github-delivery": "delivery.synthetic.pr.42.closed",
        "x-hub-signature-256": githubSignature(closedPayload)
      },
      payload: closedPayload
    });

    expect(closed.statusCode).toBe(200);
    await expect(storeRecord("update.budget.2026-05-11")).resolves.toMatchObject({
      status: "pr_closed",
      latestObservedPrHeadSha: "abababababababababababababababababababab"
    });

    const closedSkills = await app.inject({
      method: "GET",
      url: "/api/skills",
      headers: { authorization: "Bearer local-dev" }
    });

    expect(closedSkills.statusCode).toBe(200);
    expect(closedSkills.json()).toMatchObject({
      items: expect.arrayContaining([
        expect.objectContaining({
          agentSkillName: "lead-qualification-skill",
          displayName: "Lead_Qualification_Skill",
          status: "update_closed"
        })
      ])
    });

    const mergedPayload = {
      action: "closed",
      repository: { full_name: "skilllayer-synthetic/private-skills" },
      pull_request: {
        number: 42,
        state: "closed",
        merged: true,
        head: { sha: "cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd" }
      }
    };
    const merged = await app.inject({
      method: "POST",
      url: "/api/github/webhooks",
      headers: {
        "x-github-event": "pull_request",
        "x-github-delivery": "delivery.synthetic.pr.42.merged",
        "x-hub-signature-256": githubSignature(mergedPayload)
      },
      payload: mergedPayload
    });

    expect(merged.statusCode).toBe(200);
    await expect(storeRecord("update.budget.2026-05-11")).resolves.toMatchObject({
      status: "pr_merged",
      latestObservedPrHeadSha: "cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd"
    });
  });

  it("POST /api/github/webhooks verifies signatures against raw JSON bodies", async () => {
    const rawPayload = `{
  "pull_request": {
    "head": { "sha": "9999999999999999999999999999999999999999" },
    "state": "open",
    "number": 42
  },
  "repository": { "full_name": "skilllayer-synthetic/private-skills" },
  "action": "synchronize"
}`;

    const response = await app.inject({
      method: "POST",
      url: "/api/github/webhooks",
      headers: {
        "content-type": "application/json",
        "x-github-event": "pull_request",
        "x-github-delivery": "delivery.synthetic.raw-json",
        "x-hub-signature-256": githubRawSignature(rawPayload)
      },
      payload: rawPayload
    });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual({ ok: true, updated: true });

    const store = createLocalJsonStore({ root });
    await expect(store.getSkillUpdateRecord("org.synthetic", "update.budget.2026-05-11")).resolves.toMatchObject({
      latestObservedPrHeadSha: "9999999999999999999999999999999999999999"
    });
  });

  it("POST /api/github/webhooks rejects invalid signatures and stores no delivery", async () => {
    const payload = {
      action: "synchronize",
      repository: { full_name: "skilllayer-synthetic/private-skills" },
      pull_request: {
        number: 42,
        state: "open",
        head: { sha: "5555555555555555555555555555555555555555" }
      }
    };
    const response = await app.inject({
      method: "POST",
      url: "/api/github/webhooks",
      headers: {
        "x-github-event": "pull_request",
        "x-github-delivery": "delivery.synthetic.invalid-signature",
        "x-hub-signature-256": "sha256=bad"
      },
      payload
    });

    expect(response.statusCode).toBe(401);

    const store = createLocalJsonStore({ root });
    await expect(store.getGithubWebhookDelivery("delivery.synthetic.invalid-signature")).resolves.toBeUndefined();
    await expect(store.getSkillUpdateRecord("org.synthetic", "update.budget.2026-05-11")).resolves.toMatchObject({
      latestObservedPrHeadSha: "2222222222222222222222222222222222222222"
    });
  });

  it("POST /api/github/webhooks ignores unknown repos without storing a delivery", async () => {
    const payload = {
      action: "synchronize",
      repository: { full_name: "unknown-org/private-skills" },
      pull_request: {
        number: 42,
        state: "open",
        head: { sha: "6666666666666666666666666666666666666666" }
      }
    };
    const response = await app.inject({
      method: "POST",
      url: "/api/github/webhooks",
      headers: {
        "x-github-event": "pull_request",
        "x-github-delivery": "delivery.synthetic.unknown-repo",
        "x-hub-signature-256": githubSignature(payload)
      },
      payload
    });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual({ ok: true, ignored: true });

    const store = createLocalJsonStore({ root });
    await expect(store.getGithubWebhookDelivery("delivery.synthetic.unknown-repo")).resolves.toBeUndefined();
  });
});
