import { authorizeApiRequest } from "@/lib/auth/api-guard";

export async function rejectUnauthorizedApiRequest(request: Request): Promise<Response | null> {
  const result = await authorizeApiRequest(request, {
    env: process.env,
    getSession: async () => {
      const { getAuth } = await import("@/lib/auth/server");
      return getAuth().getSession();
    },
  });
  if (result instanceof Response) {
    return result;
  }
  return null;
}
