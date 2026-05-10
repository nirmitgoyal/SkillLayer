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
      "fixtures:lead-qualification": "tsx scripts/dev/write-lead-qualification-fixtures.ts",
      "validate:lead-qualification": "tsx scripts/lead-qualification/validate.ts",
      "assert:no-customer-artifacts": "tsx scripts/security/assert-no-tracked-customer-artifacts.ts",
      "scan:customer-artifacts": "tsx scripts/security/scan-customer-artifacts.ts"
    });
  });
});
