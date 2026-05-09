import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

describe("developer docs", () => {
  it("documents the copy-paste quickstart", () => {
    const readme = readFileSync("README.md", "utf8");
    expect(readme).toContain("npm ci");
    expect(readme).toContain("npm run typecheck");
    expect(readme).toContain("npm test");
    expect(readme).toContain("npm run validate:lead-qualification -- fixtures/lead-qualification/valid");
  });

  it("documents error fields and migration policy", () => {
    expect(readFileSync("docs/validator.md", "utf8")).toContain("error_code");
    expect(readFileSync("docs/validator.md", "utf8")).toContain("docs_url");
    expect(readFileSync("docs/schema-migrations.md", "utf8")).toContain("lead_qualification_skill_contract.v0.1");
  });
});
