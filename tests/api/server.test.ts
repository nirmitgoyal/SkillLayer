import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import type { FastifyInstance } from "fastify";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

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

  async function makeSubmittedReview(): Promise<void> {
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

    const submitResult = await store.submitReviewIfCurrent({
      orgId: devAuth.orgId,
      reviewId,
      expectedState: "dev_draft",
      expectedCurrentVersionId: appendResult.version.id,
      submittedBy: devAuth.userId,
      submittedAt: "2026-05-11T05:01:00.000Z"
    });

    if (!submitResult.ok) {
      throw new Error(`Failed to submit ready draft: ${submitResult.reason}`);
    }
  }

  it("GET /healthz returns a safe health response", async () => {
    const response = await app.inject({ method: "GET", url: "/healthz" });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual({ ok: true });
    expect(response.body.toLowerCase()).not.toContain("local-dev");
    expect(response.body.toLowerCase()).not.toContain("secret");
    expect(response.body.toLowerCase()).not.toContain("token");
  });

  it("GET /api/reviews requires auth", async () => {
    const response = await app.inject({ method: "GET", url: "/api/reviews" });

    expect(response.statusCode).toBe(401);
    expect(response.json()).toMatchObject({ code: "Unauthenticated" });
  });

  it("GET /api/reviews returns the developer queue without raw downstream targets", async () => {
    const response = await app.inject({
      method: "GET",
      url: "/api/reviews",
      headers: { authorization: "Bearer local-dev" }
    });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toMatchObject({
      reviews: [
        {
          folderLabel: "Lead_Qualification_Skill"
        }
      ]
    });
    expect(response.body.toLowerCase()).not.toContain("n8n");
    expect(response.body.toLowerCase()).not.toContain("elevenlabs");
  });

  it("lets managers read submitted review details", async () => {
    await makeSubmittedReview();

    const detailResponse = await app.inject({
      method: "GET",
      url: `/api/reviews/${reviewId}`,
      headers: { authorization: "Bearer local-manager" }
    });

    expect(detailResponse.statusCode).toBe(200);
    expect(detailResponse.json()).toMatchObject({
      review: {
        reviewId,
        state: "submitted",
        allowedActions: ["comment"]
      }
    });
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
