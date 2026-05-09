import { readFileSync } from "node:fs";
import { mkdir, mkdtemp, readFile, realpath, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach } from "vitest";
import { describe, expect, it } from "vitest";
import { requiredFolderFiles, validateLeadQualificationFolder } from "../../src/lead-qualification/index.js";

const cleanupPaths: string[] = [];

afterEach(async () => {
  for (const path of cleanupPaths.splice(0).reverse()) {
    await rm(path, { recursive: true, force: true });
  }
});

async function createPackWithSourceSummaryId(sourceSummaryId: string): Promise<string> {
  const root = await mkdtemp(join(await realpath(tmpdir()), "lead-qualification-validator-"));
  const folder = join(root, "Lead_Qualification_Skill");
  cleanupPaths.push(root);
  await mkdir(folder, { recursive: true });

  for (const file of requiredFolderFiles) {
    const text = await readFile(join("fixtures/lead-qualification/valid", file), "utf8");
    if (file !== "scenarios.json") {
      await writeFile(join(folder, file), text);
      continue;
    }

    const scenarioSet = JSON.parse(text) as { scenarios: Array<{ source_summary_ids: string[] }> };
    const firstScenario = scenarioSet.scenarios[0];
    if (!firstScenario) {
      throw new Error("Expected valid fixture to contain at least one scenario.");
    }
    firstScenario.source_summary_ids = [sourceSummaryId];
    await writeFile(join(folder, file), `${JSON.stringify(scenarioSet, null, 2)}\n`);
  }

  return folder;
}

describe("lead qualification validator", () => {
  it("passes the committed synthetic fixture without mutating files", async () => {
    const before = readFileSync("fixtures/lead-qualification/valid/approval.md", "utf8");
    const report = await validateLeadQualificationFolder("fixtures/lead-qualification/valid");
    const after = readFileSync("fixtures/lead-qualification/valid/approval.md", "utf8");

    expect(report.status).toBe("passed");
    expect(report.errors).toEqual([]);
    expect(after).toBe(before);
  });

  it("does not echo unsafe values when reporting PII patterns", async () => {
    const report = await validateLeadQualificationFolder("fixtures/lead-qualification/invalid/pii");
    const serialized = JSON.stringify(report);

    expect(report.status).toBe("failed");
    expect(serialized).toContain("UnsafeCustomerData");
    expect(serialized).not.toContain("test.student@example.com");
  });

  it("does not echo unknown canonical IDs", async () => {
    const report = await validateLeadQualificationFolder("fixtures/lead-qualification/invalid/bad-reference");
    const serialized = JSON.stringify(report);

    expect(report.status).toBe("failed");
    expect(report.errors.some((error) => error.error_code === "UnknownCanonicalReference")).toBe(true);
    expect(serialized).not.toContain("action.missing");
  });

  it("accepts exact declared source summary IDs", async () => {
    const report = await validateLeadQualificationFolder("fixtures/lead-qualification/valid");

    expect(
      report.errors.some((error) => error.error_code === "UnknownCanonicalReference" && error.path?.includes("source_summary_ids"))
    ).toBe(false);
  });

  it("rejects source summary ID prefixes without echoing the unknown value", async () => {
    const folder = await createPackWithSourceSummaryId("source.summary");
    const report = await validateLeadQualificationFolder(folder);
    const serialized = JSON.stringify(report);

    expect(report.status).toBe("failed");
    expect(
      report.errors.some((error) => error.error_code === "UnknownCanonicalReference" && error.path === "scenarios[0].source_summary_ids[0]")
    ).toBe(true);
    expect(serialized).not.toContain('"source.summary"');
  });
});
