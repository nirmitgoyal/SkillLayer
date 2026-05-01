import { createNeonAuth } from "@neondatabase/auth/next/server";
import { loadNeonAuthServerConfig } from "@/lib/auth/config";

const config = loadNeonAuthServerConfig(process.env);

export const auth = createNeonAuth({
  baseUrl: config.baseUrl,
  cookies: {
    secret: config.cookieSecret,
  },
});
