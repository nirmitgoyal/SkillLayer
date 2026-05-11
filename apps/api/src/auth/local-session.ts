import type { AuthContext } from "../../../../packages/contracts/src/index.js";

declare module "fastify" {
  interface FastifyRequest {
    auth?: AuthContext;
  }
}

const sessions: Record<string, AuthContext> = {
  "local-dev": { userId: "user.dev", orgId: "org.synthetic", roles: ["dev"] },
  "local-manager": { userId: "user.manager", orgId: "org.synthetic", roles: ["manager"] },
  "local-admin": { userId: "user.admin", orgId: "org.synthetic", roles: ["admin"] }
};

export function verifyLocalSession(authorization: string | undefined): AuthContext | undefined {
  if (authorization === undefined || !authorization.startsWith("Bearer ")) {
    return undefined;
  }

  const token = authorization.slice("Bearer ".length);
  const session = sessions[token];

  if (session === undefined) {
    return undefined;
  }

  return {
    userId: session.userId,
    orgId: session.orgId,
    roles: [...session.roles]
  };
}
