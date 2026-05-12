import { createHmac, timingSafeEqual } from "node:crypto";

import type { FastifyInstance, FastifyReply, FastifyRequest } from "fastify";
import * as z from "zod";

import type { LocalJsonStore } from "../store/local-json-store.js";
import type { SkillUpdateRecord } from "../store/types.js";

const pullRequestWebhookSchema = z
  .object({
    action: z.string().min(1).max(80),
    repository: z
      .object({
        full_name: z.string().min(3).max(200).regex(/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/)
      })
      .passthrough(),
    pull_request: z
      .object({
        number: z.number().int().positive(),
        state: z.enum(["open", "closed"]),
        merged: z.boolean().optional(),
        head: z
          .object({
            sha: z.string().min(7).max(64).regex(/^[a-f0-9]+$/i)
          })
          .passthrough()
      })
      .passthrough()
  })
  .passthrough();

function safeHeaderValue(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

function payloadBytes(body: unknown): Buffer {
  if (body === undefined || body === null) {
    return Buffer.from("", "utf8");
  }
  return Buffer.from(typeof body === "string" ? body : JSON.stringify(body), "utf8");
}

function verifyGithubSignature(secret: string | undefined, body: unknown, signature: string | undefined): boolean {
  if (secret === undefined || secret.length === 0 || signature === undefined || !signature.startsWith("sha256=")) {
    return false;
  }

  const expected = Buffer.from(`sha256=${createHmac("sha256", secret).update(payloadBytes(body)).digest("hex")}`, "utf8");
  const actual = Buffer.from(signature, "utf8");
  return actual.length === expected.length && timingSafeEqual(actual, expected);
}

function parsePayload(body: unknown): unknown {
  if (typeof body !== "string") {
    return body;
  }

  try {
    return JSON.parse(body) as unknown;
  } catch {
    return undefined;
  }
}

function findMatchingRecord(records: SkillUpdateRecord[], repoFullName: string, prNumber: number): SkillUpdateRecord | undefined {
  return records.find((record) => record.repoFullName === repoFullName && record.prNumber === prNumber);
}

function statusForPullRequestWebhook(payload: { action: string; state: "open" | "closed"; merged?: boolean }): SkillUpdateRecord["status"] {
  if (payload.merged === true) {
    return "pr_merged";
  }

  if (payload.state === "closed" || payload.action === "closed") {
    return "pr_closed";
  }

  return "pr_updated";
}

function publicPrState(payload: { state: "open" | "closed"; merged?: boolean }): GithubWebhookPrState {
  return payload.merged === true ? "merged" : payload.state;
}

type GithubWebhookPrState = "open" | "closed" | "merged";

export function registerGithubWebhookRoutes(
  app: FastifyInstance,
  options: { store: LocalJsonStore; githubWebhookSecret: string | undefined }
): void {
  app.addContentTypeParser("application/json", { parseAs: "string" }, (_request, body, done) => {
    done(null, body);
  });

  app.post("/api/github/webhooks", async (request: FastifyRequest, reply: FastifyReply) => {
    const event = safeHeaderValue(request.headers["x-github-event"]);
    const deliveryId = safeHeaderValue(request.headers["x-github-delivery"]);
    const signature = safeHeaderValue(request.headers["x-hub-signature-256"]);

    if (
      deliveryId === undefined ||
      deliveryId.length === 0 ||
      !verifyGithubSignature(options.githubWebhookSecret, request.body, signature)
    ) {
      return reply.status(401).send({ code: "InvalidSignature", message: "GitHub webhook signature is invalid." });
    }

    if (event !== "pull_request") {
      return reply.status(200).send({ ok: true, ignored: true });
    }

    const existingDelivery = await options.store.getGithubWebhookDelivery(deliveryId);
    if (existingDelivery !== undefined) {
      return { ok: true, idempotent: true };
    }

    const payload = pullRequestWebhookSchema.safeParse(parsePayload(request.body));
    if (!payload.success) {
      return reply.status(400).send({ code: "InvalidInput", message: "Webhook payload is invalid." });
    }

    const repoFullName = payload.data.repository.full_name;
    const prNumber = payload.data.pull_request.number;
    const pullRequest = payload.data.pull_request;
    const headSha = pullRequest.head.sha;
    const prState = publicPrState({ state: pullRequest.state, merged: pullRequest.merged === true });
    const configs = await options.store.listCompanyRepoConfigs();
    const matchingConfig = configs.find((config) => config.active && config.repoFullName === repoFullName);
    const now = new Date().toISOString();

    if (matchingConfig === undefined) {
      await options.store.recordGithubWebhookDelivery({
        deliveryId,
        event: "pull_request",
        repoFullName,
        prNumber,
        action: payload.data.action,
        headSha,
        prState,
        receivedAt: now
      });
      return { ok: true, ignored: true };
    }

    const records = await options.store.listSkillUpdateRecords(matchingConfig.companyId);
    const record = findMatchingRecord(records, repoFullName, prNumber);
    if (record === undefined) {
      await options.store.recordGithubWebhookDelivery({
        deliveryId,
        event: "pull_request",
        repoFullName,
        prNumber,
        action: payload.data.action,
        headSha,
        prState,
        receivedAt: now
      });
      return { ok: true, ignored: true };
    }

    const result = await options.store.recordGithubWebhookDeliveryAndUpdateSkillRecord({
      delivery: {
        deliveryId,
        event: "pull_request",
        repoFullName,
        prNumber,
        action: payload.data.action,
        headSha,
        prState,
        receivedAt: now
      },
      record: {
        ...record,
        status: statusForPullRequestWebhook({
          action: payload.data.action,
          state: pullRequest.state,
          merged: pullRequest.merged === true
        }),
        latestObservedPrHeadSha: headSha,
        lastSyncedAt: now,
        updatedAt: now
      }
    });

    return result.created ? { ok: true, updated: true } : { ok: true, idempotent: true };
  });
}
