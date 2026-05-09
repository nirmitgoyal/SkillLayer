import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { errorCodes, fileSizeCaps } from "../../src/lead-qualification/index.js";

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

describe("developer docs", () => {
  it("documents the copy-paste quickstart", () => {
    const readme = readFileSync("README.md", "utf8");
    expect(readme).toContain("npm ci");
    expect(readme).toContain("npm run typecheck");
    expect(readme).toContain("npm test");
    expect(readme).toContain("npm run assert:no-customer-artifacts");
    expect(readme).toContain("npm run scan:customer-artifacts");
    expect(readme).toContain("npm run validate:lead-qualification -- fixtures/lead-qualification/valid");
    expect(readme).toContain("npm --silent run validate:lead-qualification -- fixtures/lead-qualification/valid");
  });

  it("documents error fields and migration policy", () => {
    expect(readFileSync("docs/validator.md", "utf8")).toContain("error_code");
    expect(readFileSync("docs/validator.md", "utf8")).toContain("docs_url");
    expect(readFileSync("docs/validator.md", "utf8")).toContain("non-fixture folders");
    expect(readFileSync("docs/schema-migrations.md", "utf8")).toContain("lead_qualification_skill_contract.v0.1");
  });

  it("documents customer artifact safety guards", () => {
    const security = readFileSync("SECURITY.md", "utf8");

    expect(security).toContain("artifacts/customers/");
    expect(security).toContain("npm run assert:no-customer-artifacts");
    expect(security).toContain("npm run scan:customer-artifacts");
    expect(security).toContain("must never contain real customer data");
  });

  it("keeps validator error-code docs aligned with the closed registry", () => {
    const validatorDocs = readFileSync("docs/validator.md", "utf8");

    for (const errorCode of errorCodes) {
      expect(validatorDocs).toMatch(new RegExp(`^###\\s+${escapeRegExp(errorCode)}\\s*$`, "m"));
    }
  });

  it("documents file-size caps from the implementation", () => {
    const validatorDocs = readFileSync("docs/validator.md", "utf8");

    for (const [file, cap] of Object.entries(fileSizeCaps)) {
      expect(validatorDocs).toContain(`| \`${file}\` | ${cap} bytes |`);
    }
  });

  it("does not overpromise callable API or runtime integration", () => {
    const docs = [
      "README.md",
      "SECURITY.md",
      "docs/validator.md",
      "docs/lead-qualification-folder.md",
      "docs/schema-migrations.md"
    ]
      .map((file) => readFileSync(file, "utf8"))
      .join("\n");

    const forbiddenPromises = [
      /\bbuilds? (?:a )?callable (?:lead[- ]qualification )?API\b/i,
      /\bimplements? (?:a )?callable (?:lead[- ]qualification )?API\b/i,
      /\bprovides? (?:a )?callable (?:lead[- ]qualification )?API\b/i,
      /\bcallable API (?:is|will be) (?:available|supported|implemented|included)\b/i,
      /\bruntime integration (?:is|will be) (?:available|supported|implemented|included)\b/i,
      /\bconnects? to (?:a )?(?:CRM|chatbot platform|voice platform|LLM|database|network service)\b/i
    ];

    for (const phrase of forbiddenPromises) {
      expect(docs).not.toMatch(phrase);
    }
  });
});
