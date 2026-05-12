import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import type { FastifyInstance } from "fastify";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { verifyLocalSession } from "../../apps/api/src/auth/local-session.js";
import { buildServer } from "../../apps/api/src/server.js";
import { createLocalJsonStore } from "../../apps/api/src/store/local-json-store.js";

const reviewId = "review.budget.2026-05-11";
const devAuth = { userId: "user.dev", orgId: "org.synthetic", roles: ["dev" as const] };
const readyCreatedAt = "2026-05-11T05:00:00.000Z";

describe("impact review API server", () => {
  let root: string;
  let app: FastifyInstance;

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), "skilllayer-api-"));
    app = await buildServer({ storeRoot: root, resetOnStart: true });
  });

  afterEach(async () => {
    await app.close();
    await rm(root, { recursive: true, force: true });
  });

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
});
