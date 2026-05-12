import cors from "@fastify/cors";
import Fastify, { type FastifyError, type FastifyInstance } from "fastify";

import { verifyLocalSession } from "./auth/local-session.js";
import { FakeSkillRepoAdapter } from "./github/fake-skill-repo-adapter.js";
import type { SkillRepoAdapter } from "./github/skill-repo-adapter.js";
import { registerAdminRoutes } from "./routes/admin.js";
import { registerGithubWebhookRoutes } from "./routes/github-webhooks.js";
import { registerHealthRoutes } from "./routes/health.js";
import { registerMeRoutes } from "./routes/me.js";
import { registerReviewRoutes } from "./routes/reviews.js";
import { registerSkillsRoutes } from "./routes/skills.js";
import { registerSkillUpdateRoutes } from "./routes/skill-updates.js";
import { createLocalJsonStore, resetLocalJsonStore } from "./store/local-json-store.js";

export type BuildServerOptions = {
  storeRoot: string;
  resetOnStart?: boolean;
  allowedOrigins?: readonly string[];
  skillRepoAdapter?: SkillRepoAdapter;
  githubWebhookSecret?: string;
};

const defaultAllowedOrigins = ["http://127.0.0.1:5173", "http://localhost:5173"] as const;

function isApiRoute(url: string): boolean {
  return url === "/api" || url.startsWith("/api/");
}

function isGithubWebhookRoute(url: string): boolean {
  return url === "/api/github/webhooks";
}

export async function buildServer(options: BuildServerOptions): Promise<FastifyInstance> {
  const app = Fastify({ logger: false });
  const store = createLocalJsonStore({ root: options.storeRoot });
  const allowedOrigins = new Set(options.allowedOrigins ?? defaultAllowedOrigins);
  const nodeEnv = process.env.NODE_ENV;
  const isProduction = nodeEnv === "production";
  const isLocalDev = nodeEnv === "development" || nodeEnv === "test" || process.env.LOCAL_DEV === "true" || !nodeEnv;

  let skillRepoAdapter: SkillRepoAdapter;
  if (options.skillRepoAdapter !== undefined) {
    skillRepoAdapter = options.skillRepoAdapter;
  } else if (isLocalDev) {
    skillRepoAdapter = new FakeSkillRepoAdapter();
  } else {
    throw new Error("skillRepoAdapter is required in production environments. Set NODE_ENV=development or LOCAL_DEV=true for local development with FakeSkillRepoAdapter.");
  }

  const githubWebhookSecret = options.githubWebhookSecret ?? process.env.SKILLLAYER_GITHUB_WEBHOOK_SECRET;

  if (isProduction && !githubWebhookSecret) {
    throw new Error("githubWebhookSecret is required in production environments. Set SKILLLAYER_GITHUB_WEBHOOK_SECRET or pass it in options.");
  }

  if (options.resetOnStart ?? true) {
    await resetLocalJsonStore(store);
  }

  app.decorateRequest("auth", undefined);

  await app.register(cors, {
    origin(origin, callback) {
      if (origin === undefined || allowedOrigins.has(origin)) {
        callback(null, true);
        return;
      }

      callback(null, false);
    }
  });

  app.setErrorHandler((error: FastifyError & { validation?: unknown }, _request, reply) => {
    if (reply.sent) {
      return;
    }

    if (error.statusCode === 400 || "validation" in error) {
      reply.status(400).send({ code: "InvalidInput", message: "Request body is invalid." });
      return;
    }

    reply.status(500).send({ code: "Conflict", message: "Request could not be completed." });
  });

  app.setNotFoundHandler((request, reply) => {
    if (
      isApiRoute(request.url) &&
      !isGithubWebhookRoute(request.url) &&
      verifyLocalSession(request.headers.authorization) === undefined
    ) {
      reply.status(401).send({ code: "Unauthenticated", message: "Authentication is required." });
      return;
    }

    reply.status(404).send({ code: "NotFound", message: "Route was not found." });
  });

  app.addHook("preHandler", async (request, reply) => {
    if (!isApiRoute(request.url) || isGithubWebhookRoute(request.url)) {
      return;
    }

    const auth = verifyLocalSession(request.headers.authorization);
    if (auth === undefined) {
      await reply.status(401).send({ code: "Unauthenticated", message: "Authentication is required." });
      return;
    }

    request.auth = auth;
  });

  registerHealthRoutes(app);
  registerMeRoutes(app, { store });
  registerReviewRoutes(app, { store });
  registerAdminRoutes(app, { store });
  registerSkillUpdateRoutes(app, { store, skillRepoAdapter });
  registerSkillsRoutes(app, { store });
  await app.register(async (webhookApp) => {
    registerGithubWebhookRoutes(webhookApp, { store, githubWebhookSecret });
  });

  return app;
}
