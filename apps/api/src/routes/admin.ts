import type { FastifyInstance, FastifyReply, FastifyRequest } from "fastify";
import * as z from "zod";

import { roleNames, type AuthContext } from "../../../../packages/contracts/src/index.js";
import type { LocalJsonStore } from "../store/local-json-store.js";

const userParamsSchema = z.object({ userId: z.string().min(1).max(160) }).strict();
const roleBodySchema = z.object({ roles: z.array(z.enum(roleNames)).max(roleNames.length) }).strict();

function hasRole(auth: AuthContext, role: AuthContext["roles"][number]): boolean {
  return auth.roles.includes(role);
}

function sendUnauthenticated(reply: FastifyReply): FastifyReply {
  return reply.status(401).send({ code: "Unauthenticated", message: "Authentication is required." });
}

function sendForbidden(reply: FastifyReply): FastifyReply {
  return reply.status(403).send({ code: "Forbidden", message: "Admin role is required." });
}

function sendInvalidInput(reply: FastifyReply): FastifyReply {
  return reply.status(400).send({ code: "InvalidInput", message: "Request body is invalid." });
}

function requireAdmin(request: FastifyRequest, reply: FastifyReply): AuthContext | FastifyReply {
  const auth = request.auth;

  if (auth === undefined) {
    return sendUnauthenticated(reply);
  }

  if (!hasRole(auth, "admin")) {
    return sendForbidden(reply);
  }

  return auth;
}

export function registerAdminRoutes(app: FastifyInstance, options: { store: LocalJsonStore }): void {
  app.get("/api/admin/users", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = requireAdmin(request, reply);
    if ("status" in auth) {
      return auth;
    }

    const [users, roles] = await Promise.all([options.store.listUsers(), options.store.listRoles()]);

    const usersInOrg = users.filter((user) =>
      roles.some((role) => role.userId === user.id && role.orgId === auth.orgId)
    );

    return {
      users: usersInOrg.map((user) => ({
        ...user,
        roles: roles.filter((role) => role.userId === user.id && role.orgId === auth.orgId).map((role) => role.role)
      }))
    };
  });

  app.post("/api/admin/users/:userId/roles", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = requireAdmin(request, reply);
    if ("status" in auth) {
      return auth;
    }

    const params = userParamsSchema.safeParse(request.params);
    const body = roleBodySchema.safeParse(request.body);
    if (!params.success || !body.success) {
      return sendInvalidInput(reply);
    }

    const [users, roles] = await Promise.all([options.store.listUsers(), options.store.listRoles()]);
    const userExistsInOrg = users.some((user) =>
      user.id === params.data.userId && roles.some((role) => role.userId === user.id && role.orgId === auth.orgId)
    );
    if (!userExistsInOrg) {
      return reply.status(404).send({ code: "NotFound", message: "User was not found." });
    }

    return {
      result: {
        userId: params.data.userId,
        roles: body.data.roles,
        applied: false,
        message: "Local role mutation is not persisted by this store."
      }
    };
  });
}
