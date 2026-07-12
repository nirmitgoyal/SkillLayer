jest.mock("@sentry/nextjs", () => ({
  withSentryConfig: (config: unknown) => config,
}));

type Rewrite = {
  source: string;
  destination: string;
};

type RewriteConfig =
  | Rewrite[]
  | {
      beforeFiles?: Rewrite[];
      afterFiles?: Rewrite[];
      fallback?: Rewrite[];
    };

const ORIGINAL_ENV = process.env;

async function loadRewrites(env: NodeJS.ProcessEnv): Promise<RewriteConfig> {
  jest.resetModules();
  process.env = { ...ORIGINAL_ENV, ...env };

  const nextConfig = require("../../next.config.js");
  return nextConfig.rewrites();
}

afterEach(() => {
  process.env = ORIGINAL_ENV;
});

describe("next.config rewrites", () => {
  it("routes production API paths through the runtime proxy before filesystem routes", async () => {
    const rewrites = await loadRewrites({
      NODE_ENV: "production",
      INTERNAL_URL: "http://api.internal:8080",
    });

    expect(Array.isArray(rewrites)).toBe(false);
    expect(
      (rewrites as { beforeFiles?: Rewrite[] }).beforeFiles
    ).toContainEqual({
      source: "/api/:path*",
      destination: "/api-proxy/:path*",
    });
    expect(
      (rewrites as { beforeFiles?: Rewrite[] }).beforeFiles
    ).toContainEqual({
      source: "/openapi.json",
      destination: "/api-proxy/openapi.json",
    });
  });

  it("keeps the development rewrite list shape for the route-handler proxy", async () => {
    const rewrites = await loadRewrites({
      NODE_ENV: "development",
      INTERNAL_URL: "http://api.internal:8080",
    });

    expect(rewrites).toEqual(
      expect.arrayContaining([
        {
          source: "/api/docs",
          destination: "http://api.internal:8080/docs",
        },
        {
          source: "/openapi.json",
          destination: "http://api.internal:8080/openapi.json",
        },
      ])
    );
  });
});
