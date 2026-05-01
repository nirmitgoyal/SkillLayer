import { authorizeApiRequest } from "@/lib/auth/api-guard";

export async function rejectUnauthorizedApiRequest(request: Request): Promise<Response | null> {
  const { auth } = await import("@/lib/auth/server");
  const result = await authorizeApiRequest(request, {
    env: process.env,
    getSession: () => auth.getSession(),
  });
  if (result instanceof Response) {
    return result;
  }
  return null;
}
