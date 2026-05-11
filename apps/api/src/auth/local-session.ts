import type { AuthContext } from "../../../../packages/contracts/src/index.js";

declare module "fastify" {
  interface FastifyRequest {
    auth?: AuthContext;
  }
}

if (process.env.NODE_ENV !== "development" && process.env.NODE_ENV !== "test" && process.env.LOCAL_DEV !== "true" && process.env.LOCAL_DEV !== "1") {
  throw new Error("Local session tokens can only be used in development (NODE_ENV=development or NODE_ENV=test or LOCAL_DEV=true)");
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

  if (!Object.hasOwn(sessions, token)) {
    return undefined;
  }

  const session = sessions[token];

  if (session === undefined) {
    return undefined;
  }

  return {
    userId: session.userId,
    orgId: session.orgId,
    roles: Array.isArray(session.roles) ? [...session.roles] : []
  };
}
