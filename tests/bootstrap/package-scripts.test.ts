import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

type PackageJson = {
  engines?: Record<string, string>;
  scripts?: Record<string, string>;
};

function readPackageJson(): PackageJson {
  return JSON.parse(readFileSync("package.json", "utf8")) as PackageJson;
}

describe("repo bootstrap", () => {
  it("pins the supported local runtime", () => {
    const pkg = readPackageJson();
    expect(pkg.engines).toEqual({ node: "24.x", npm: "11.x" });
  });

  it("exposes the core verification commands", () => {
    const pkg = readPackageJson();
    expect(pkg.scripts).toMatchObject({
      typecheck: "tsc --build --pretty false",
      test: "vitest run",
      "dev:api": "tsx apps/api/src/dev.ts",
      "dev:web": "vite --config apps/web/vite.config.ts --host 127.0.0.1",
      "build:api": "tsc -p apps/api/tsconfig.build.json",
      "build:web": "vite build --config apps/web/vite.config.ts",
      "test:unit": "vitest run tests/contracts tests/workflow tests/editor tests/read-models",
      "test:api": "vitest run tests/api",
      "test:e2e": "playwright test",
      "fixtures:lead-qualification": "tsx scripts/dev/write-lead-qualification-fixtures.ts",
      "validate:lead-qualification": "tsx scripts/lead-qualification/validate.ts",
      "assert:no-customer-artifacts": "tsx scripts/security/assert-no-tracked-customer-artifacts.ts",
      "scan:customer-artifacts": "tsx scripts/security/scan-customer-artifacts.ts"
    });
  });
});
