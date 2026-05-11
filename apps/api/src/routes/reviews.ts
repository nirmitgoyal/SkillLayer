import type { FastifyInstance, FastifyReply, FastifyRequest } from "fastify";
import * as z from "zod";

import {
  requiredFolderFiles,
  type AuthContext,
  type CommandFailureCode,
  type CommandResult,
  type RequiredFolderFile,
  type ReviewState
} from "../../../../packages/contracts/src/index.js";
import { buildReviewDetail } from "../read-models/review-detail.js";
import { buildReviewQueue } from "../read-models/review-queue.js";
import { resetLocalJsonStore, type LocalJsonStore } from "../store/local-json-store.js";
import {
  addArtifactComment,
  approveReview,
  exportApprovalArtifact,
  requestReviewChanges,
  saveDraft,
  submitForManagerReview
} from "../workflow/commands.js";

const reviewParamsSchema = z.object({ reviewId: z.string().min(1).max(160) }).strict();
const draftBodySchema = z
  .object({
    file: z.enum(requiredFolderFiles),
    content: z.string().min(1).max(400_000)
  })
  .strict();
const commentBodySchema = z.object({ body: z.string().min(1).max(4_000) }).strict();
const approveBodySchema = z
  .object({
    submittedVersionId: z.string().min(1).max(200),
    contentHash: z.string().regex(/^sha256:[a-f0-9]{64}$/),
    note: z.string().max(4_000).optional()
  })
  .strict();
const requestChangesBodySchema = z
  .object({
    submittedVersionId: z.string().min(1).max(200),
    comment: z.string().min(1).max(4_000)
  })
  .strict();
const approvalArtifactBodySchema = z
  .object({
    approvedVersionId: z.string().min(1).max(200)
  })
  .strict();

const developerDetailStates = new Set<ReviewState>([
  "updated",
  "dev_draft",
  "changes_requested",
  "stale_after_update",
  "submitted",
  "approved"
]);

function hasRole(auth: AuthContext, role: AuthContext["roles"][number]): boolean {
  return auth.roles.includes(role);
}

function sendUnauthenticated(reply: FastifyReply): FastifyReply {
  return reply.status(401).send({ code: "Unauthenticated", message: "Authentication is required." });
}

function sendApiError(reply: FastifyReply, status: number, code: CommandFailureCode, message: string): FastifyReply {
  return reply.status(status).send({ code, message });
}

function invalidInput(reply: FastifyReply): FastifyReply {
  return sendApiError(reply, 400, "InvalidInput", "Request body is invalid.");
}

function statusForCommandFailure(code: CommandFailureCode): number {
  switch (code) {
    case "Unauthenticated":
      return 401;
    case "Forbidden":
      return 403;
    case "NotFound":
      return 404;
    case "InvalidInput":
    case "UnsafeInput":
      return 400;
    case "Conflict":
    case "SubmitBlocked":
      return 409;
  }
}

function sendCommandResult<T>(reply: FastifyReply, result: CommandResult<T>): FastifyReply | { result: T } {
  if (result.ok) {
    return { result: result.value };
  }

  return sendApiError(reply, statusForCommandFailure(result.code), result.code, result.message);
}

function parseReviewParams(params: unknown): { reviewId: string } | undefined {
  const parsed = reviewParamsSchema.safeParse(params);
  return parsed.success ? parsed.data : undefined;
}

function canReadDetail(auth: AuthContext, state: ReviewState): boolean {
  if (hasRole(auth, "admin")) {
    return true;
  }

  return (
    (hasRole(auth, "dev") && developerDetailStates.has(state)) ||
    (hasRole(auth, "manager") && (state === "submitted" || state === "changes_requested" || state === "approved"))
  );
}

async function makeTestReadyDraft(store: LocalJsonStore, auth: AuthContext) {
  return store.appendCurrentReviewVersion({
    orgId: auth.orgId,
    reviewId: "review.budget.2026-05-11",
    allowedStates: ["updated", "dev_draft", "changes_requested", "stale_after_update"] satisfies ReviewState[],
    buildVersion: ({ review, currentVersion, nextVersionNumber }) => ({
      ...currentVersion,
      id: `review-version.ready.${nextVersionNumber}`,
      reviewPackageId: review.id,
      versionNumber: nextVersionNumber,
      createdBy: auth.userId,
      validationSnapshot: {
        status: "passed" as const,
        generatedAt: "2026-05-11T05:00:00.000Z",
        blockerCodes: []
      },
      diffSnapshot: [],
      createdAt: "2026-05-11T05:00:00.000Z"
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
      updatedAt: "2026-05-11T05:00:00.000Z"
    })
  });
}

function bodyViolatesEmptyContract(body: unknown): boolean {
  return body !== undefined && (typeof body !== "object" || body === null || Array.isArray(body) || Object.keys(body).length > 0);
}

export function registerReviewRoutes(app: FastifyInstance, options: { store: LocalJsonStore }): void {
  app.get("/api/reviews", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    return { items: await buildReviewQueue(options.store, auth) };
  });

  app.get("/api/reviews/:reviewId", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    const params = parseReviewParams(request.params);
    if (params === undefined) {
      return sendApiError(reply, 404, "NotFound", "Review package was not found.");
    }

    const review = await buildReviewDetail(options.store, auth, params.reviewId);
    if (review === undefined) {
      return sendApiError(reply, 404, "NotFound", "Review package was not found.");
    }

    if (!canReadDetail(auth, review.state)) {
      return sendApiError(reply, 403, "Forbidden", "This review is not available for the current role.");
    }

    return { review };
  });

  app.post("/api/reviews/import", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    if (bodyViolatesEmptyContract(request.body)) {
      return invalidInput(reply);
    }

    if (!hasRole(auth, "admin") && !hasRole(auth, "dev")) {
      return sendApiError(reply, 403, "Forbidden", "Only developers or admins can import the synthetic review package.");
    }

    const reviewId = await resetLocalJsonStore(options.store);

    return { ok: true, reviewId };
  });

  app.post("/api/reviews/:reviewId/draft", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    const params = parseReviewParams(request.params);
    const body = draftBodySchema.safeParse(request.body);
    if (params === undefined || !body.success) {
      return invalidInput(reply);
    }

    const result = await saveDraft(options.store, auth, {
      reviewId: params.reviewId,
      file: body.data.file as RequiredFolderFile,
      content: body.data.content
    });

    return sendCommandResult(reply, result);
  });

  app.post("/api/reviews/:reviewId/comments", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    const params = parseReviewParams(request.params);
    const body = commentBodySchema.safeParse(request.body);
    if (params === undefined || !body.success) {
      return invalidInput(reply);
    }

    const result = await addArtifactComment(options.store, auth, {
      reviewId: params.reviewId,
      body: body.data.body
    });

    return sendCommandResult(reply, result);
  });

  app.post("/api/reviews/:reviewId/submit", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    const params = parseReviewParams(request.params);
    if (params === undefined || bodyViolatesEmptyContract(request.body)) {
      return invalidInput(reply);
    }

    const result = await submitForManagerReview(options.store, auth, { reviewId: params.reviewId });

    return sendCommandResult(reply, result);
  });

  app.post("/api/reviews/:reviewId/approve", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    const params = parseReviewParams(request.params);
    const body = approveBodySchema.safeParse(request.body);
    if (params === undefined || !body.success) {
      return invalidInput(reply);
    }

    const approveInput = {
      reviewId: params.reviewId,
      submittedVersionId: body.data.submittedVersionId,
      contentHash: body.data.contentHash
    };
    const result = await approveReview(
      options.store,
      auth,
      body.data.note === undefined ? approveInput : { ...approveInput, note: body.data.note }
    );

    return sendCommandResult(reply, result);
  });

  app.post("/api/reviews/:reviewId/request-changes", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    const params = parseReviewParams(request.params);
    const body = requestChangesBodySchema.safeParse(request.body);
    if (params === undefined || !body.success) {
      return invalidInput(reply);
    }

    const result = await requestReviewChanges(options.store, auth, {
      reviewId: params.reviewId,
      submittedVersionId: body.data.submittedVersionId,
      comment: body.data.comment
    });

    return sendCommandResult(reply, result);
  });

  app.post("/api/reviews/:reviewId/approval-artifact", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    const params = parseReviewParams(request.params);
    const body = approvalArtifactBodySchema.safeParse(request.body);
    if (params === undefined || !body.success) {
      return invalidInput(reply);
    }

    const result = await exportApprovalArtifact(options.store, auth, {
      reviewId: params.reviewId,
      approvedVersionId: body.data.approvedVersionId
    });

    return sendCommandResult(reply, result);
  });

  if (process.env.NODE_ENV === "test") {
    app.post("/api/test-only/ready-draft", async (request: FastifyRequest, reply: FastifyReply) => {
      const auth = request.auth;
      if (auth === undefined) {
        return sendUnauthenticated(reply);
      }

      if (bodyViolatesEmptyContract(request.body)) {
        return invalidInput(reply);
      }

      if (!hasRole(auth, "dev") && !hasRole(auth, "admin")) {
        return sendApiError(reply, 403, "Forbidden", "Only developers or admins can create a ready test draft.");
      }

      const result = await makeTestReadyDraft(options.store, auth);
      if (!result.ok) {
        return sendApiError(reply, statusForCommandFailure("Conflict"), "Conflict", "Ready test draft could not be created.");
      }

      return { ok: true, versionId: result.version.id, contentHash: result.version.contentHash };
    });
  }
}
