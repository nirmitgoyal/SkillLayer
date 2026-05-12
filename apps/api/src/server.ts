import cors from "@fastify/cors";
import Fastify, { type FastifyError, type FastifyInstance } from "fastify";

import { verifyLocalSession } from "./auth/local-session.js";
import { registerAdminRoutes } from "./routes/admin.js";
import { registerHealthRoutes } from "./routes/health.js";
import { registerMeRoutes } from "./routes/me.js";
import { registerReviewRoutes } from "./routes/reviews.js";
import { createLocalJsonStore, resetLocalJsonStore } from "./store/local-json-store.js";

export type BuildServerOptions = {
  storeRoot: string;
  resetOnStart?: boolean;
  allowedOrigins?: readonly string[];
};

const defaultAllowedOrigins = ["http://127.0.0.1:5173", "http://localhost:5173"] as const;

function isApiRoute(url: string): boolean {
  return url === "/api" || url.startsWith("/api/");
}

export async function buildServer(options: BuildServerOptions): Promise<FastifyInstance> {
  const app = Fastify({ logger: false });
  const store = createLocalJsonStore({ root: options.storeRoot });
  const allowedOrigins = new Set(options.allowedOrigins ?? defaultAllowedOrigins);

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
    if (isApiRoute(request.url) && verifyLocalSession(request.headers.authorization) === undefined) {
      reply.status(401).send({ code: "Unauthenticated", message: "Authentication is required." });
      return;
    }

    reply.status(404).send({ code: "NotFound", message: "Route was not found." });
  });

  app.addHook("preHandler", async (request, reply) => {
    if (!isApiRoute(request.url)) {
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

  return app;
}
