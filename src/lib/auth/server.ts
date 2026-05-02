import { createNeonAuth } from "@neondatabase/auth/next/server";
import type { NeonAuth } from "@neondatabase/auth/next/server";
import { loadNeonAuthServerConfig } from "@/lib/auth/config";

let cachedAuth: NeonAuth | null = null;

export function getAuth(): NeonAuth {
  if (cachedAuth) {
    return cachedAuth;
  }
  const config = loadNeonAuthServerConfig(process.env);
  cachedAuth = createNeonAuth({
    baseUrl: config.baseUrl,
    cookies: {
      secret: config.cookieSecret,
    },
  });
  return cachedAuth;
}
