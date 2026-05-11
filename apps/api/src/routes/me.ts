import type { FastifyInstance, FastifyReply, FastifyRequest } from "fastify";

import type { LocalJsonStore } from "../store/local-json-store.js";

function sendUnauthenticated(reply: FastifyReply): FastifyReply {
  return reply.status(401).send({ code: "Unauthenticated", message: "Authentication is required." });
}

export function registerMeRoutes(app: FastifyInstance, options: { store: LocalJsonStore }): void {
  app.get("/api/me", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    const user = (await options.store.listUsers()).find((candidate) => candidate.id === auth.userId);

    return {
      user: {
        id: auth.userId,
        orgId: auth.orgId,
        roles: auth.roles,
        displayName: user?.displayName ?? "Local reviewer",
        email: user?.email
      }
    };
  });
}
