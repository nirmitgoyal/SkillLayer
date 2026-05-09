import { readFileSync } from "node:fs";
import { mkdir, mkdtemp, readFile, realpath, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach } from "vitest";
import { describe, expect, it } from "vitest";
import {
  requiredFolderFiles,
  validateLeadQualificationFolder,
  type CheckId,
  type RequiredFolderFile,
  type ValidationReport
} from "../../src/lead-qualification/index.js";

const cleanupPaths: string[] = [];
type PackTexts = Record<RequiredFolderFile, string>;

afterEach(async () => {
  for (const path of cleanupPaths.splice(0).reverse()) {
    await rm(path, { recursive: true, force: true });
  }
});

async function createPack(modify?: (texts: PackTexts) => void | Promise<void>): Promise<string> {
  const root = await mkdtemp(join(await realpath(tmpdir()), "lead-qualification-validator-"));
  const folder = join(root, "Lead_Qualification_Skill");
  cleanupPaths.push(root);
  await mkdir(folder, { recursive: true });

  const texts = {} as PackTexts;
  for (const file of requiredFolderFiles) {
    texts[file] = await readFile(join("fixtures/lead-qualification/valid", file), "utf8");
  }
  await modify?.(texts);

  for (const file of requiredFolderFiles) {
    await writeFile(join(folder, file), texts[file]);
  }

  return folder;
}

async function createPackWithSourceSummaryId(sourceSummaryId: string): Promise<string> {
  return createPack((texts) => {
    const scenarioSet = JSON.parse(texts["scenarios.json"]) as { scenarios: Array<{ source_summary_ids: string[] }> };
    const firstScenario = scenarioSet.scenarios[0];
    if (!firstScenario) {
      throw new Error("Expected valid fixture to contain at least one scenario.");
    }
    firstScenario.source_summary_ids = [sourceSummaryId];
    texts["scenarios.json"] = `${JSON.stringify(scenarioSet, null, 2)}\n`;
  });
}

function checkStatus(report: ValidationReport, checkId: CheckId): string | undefined {
  return report.checks.find((check) => check.check_id === checkId)?.status;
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
    expect(report.errors.map((error) => error.error_code)).toEqual(["UnsafeCustomerData"]);
    expect(checkStatus(report, "pii_scan")).toBe("failed");
    expect(checkStatus(report, "canonical_references")).toBe("passed");
    expect(checkStatus(report, "scenario_matrix")).toBe("passed");
    expect(checkStatus(report, "parity_pairs")).toBe("passed");
    expect(checkStatus(report, "content_lock")).toBe("passed");
    expect(checkStatus(report, "approval_state")).toBe("passed");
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

  it("marks checks that depend on folder inspection skipped for nonexistent folders", async () => {
    const report = await validateLeadQualificationFolder("fixtures/lead-qualification/missing-folder");

    expect(report.errors[0]?.error_code).toBe("FolderNotFound");
    expect(checkStatus(report, "folder_path")).toBe("failed");
    for (const checkId of [
      "required_files",
      "allowed_files",
      "file_size",
      "json_parse",
      "contract_schema",
      "scenario_schema",
      "canonical_references",
      "scenario_matrix",
      "parity_pairs",
      "pii_scan",
      "content_lock",
      "approval_state"
    ] satisfies CheckId[]) {
      expect(checkStatus(report, checkId)).toBe("skipped");
    }
    expect(checkStatus(report, "report_contract")).toBe("passed");
  });

  it("marks scenario-dependent checks skipped when scenarios JSON is malformed", async () => {
    const folder = await createPack((texts) => {
      texts["scenarios.json"] = "{\n";
    });
    const report = await validateLeadQualificationFolder(folder);

    expect(report.errors.some((error) => error.error_code === "MalformedJson" && error.file === "scenarios.json")).toBe(true);
    expect(checkStatus(report, "json_parse")).toBe("failed");
    expect(checkStatus(report, "scenario_schema")).toBe("skipped");
    expect(checkStatus(report, "canonical_references")).toBe("skipped");
    expect(checkStatus(report, "scenario_matrix")).toBe("skipped");
    expect(checkStatus(report, "parity_pairs")).toBe("skipped");
  });

  it("marks scenario-dependent checks skipped when scenarios schema is invalid", async () => {
    const folder = await createPack((texts) => {
      texts["scenarios.json"] = `${JSON.stringify(
        {
          schema_version: "lead_qualification_scenarios.v0.1",
          scenarios: []
        },
        null,
        2
      )}\n`;
    });
    const report = await validateLeadQualificationFolder(folder);

    expect(report.errors.some((error) => error.error_code === "InvalidScenarios")).toBe(true);
    expect(checkStatus(report, "json_parse")).toBe("passed");
    expect(checkStatus(report, "scenario_schema")).toBe("failed");
    expect(checkStatus(report, "canonical_references")).toBe("skipped");
    expect(checkStatus(report, "scenario_matrix")).toBe("skipped");
    expect(checkStatus(report, "parity_pairs")).toBe("skipped");
  });

  it("marks canonical references skipped when the skill contract schema is invalid", async () => {
    const folder = await createPack((texts) => {
      const contract = JSON.parse(texts["skill_contract.json"]) as { fields: unknown[] };
      contract.fields = [];
      texts["skill_contract.json"] = `${JSON.stringify(contract, null, 2)}\n`;
    });
    const report = await validateLeadQualificationFolder(folder);

    expect(report.errors.some((error) => error.error_code === "InvalidSkillContract")).toBe(true);
    expect(checkStatus(report, "contract_schema")).toBe("failed");
    expect(checkStatus(report, "canonical_references")).toBe("skipped");
    expect(checkStatus(report, "scenario_matrix")).toBe("skipped");
    expect(checkStatus(report, "parity_pairs")).toBe("skipped");
  });

  it("allows multiple complete parity pairs for a required scenario class", async () => {
    const folder = await createPack((texts) => {
      const scenarioSet = JSON.parse(texts["scenarios.json"]) as { scenarios: Array<Record<string, unknown>> };
      const vaguePair = scenarioSet.scenarios.filter((scenario) =>
        Array.isArray(scenario.class_tags) && scenario.class_tags.includes("vague_university")
      );
      const [chatScenario, voiceScenario] = vaguePair;
      if (!chatScenario || !voiceScenario) {
        throw new Error("Expected valid fixture to contain a vague university parity pair.");
      }
      scenarioSet.scenarios.push(
        { ...chatScenario, id: "scenario.vague.chat.2", parity_group_id: "parity.vague_university.2" },
        { ...voiceScenario, id: "scenario.vague.voice.2", parity_group_id: "parity.vague_university.2" }
      );
      texts["scenarios.json"] = `${JSON.stringify(scenarioSet, null, 2)}\n`;
    });
    const report = await validateLeadQualificationFolder(folder);

    expect(checkStatus(report, "parity_pairs")).toBe("passed");
    expect(report.errors.some((error) => error.error_code === "MissingParityPair")).toBe(false);
  });

  it("rejects parity pairs with divergent expected behavior", async () => {
    const folder = await createPack((texts) => {
      const scenarioSet = JSON.parse(texts["scenarios.json"]) as { scenarios: Array<{ id: string; expected: { action_id: string } }> };
      const voiceScenario = scenarioSet.scenarios.find((scenario) => scenario.id === "scenario.vague.voice.1");
      if (!voiceScenario) {
        throw new Error("Expected valid fixture to contain vague voice scenario.");
      }
      voiceScenario.expected.action_id = "action.human_fallback";
      texts["scenarios.json"] = `${JSON.stringify(scenarioSet, null, 2)}\n`;
    });
    const report = await validateLeadQualificationFolder(folder);

    expect(checkStatus(report, "parity_pairs")).toBe("failed");
    expect(report.errors.some((error) => error.error_code === "MissingParityPair" && error.path === "parity_group_id")).toBe(true);
  });

  it("fails explicitly blocked approval states", async () => {
    const folder = await createPack((texts) => {
      texts["approval.md"] = texts["approval.md"].replace("Approval state: draft", "Approval state: approved_with_changes");
    });
    const report = await validateLeadQualificationFolder(folder);

    expect(checkStatus(report, "approval_state")).toBe("failed");
    expect(report.errors.some((error) => error.error_code === "ApprovalStateBlocked")).toBe(true);
  });

  it("normalizes allowed approval state case and whitespace", async () => {
    const folder = await createPack((texts) => {
      texts["approval.md"] = texts["approval.md"].replace("Approval state: draft", "Approval state:  DRAFT  ");
    });
    const report = await validateLeadQualificationFolder(folder);

    expect(checkStatus(report, "approval_state")).toBe("passed");
  });

  it("fails multiple approval state declarations instead of trusting the first one", async () => {
    const folder = await createPack((texts) => {
      texts["approval.md"] = `${texts["approval.md"]}\nApproval state: blocked\n`;
    });
    const report = await validateLeadQualificationFolder(folder);

    expect(checkStatus(report, "approval_state")).toBe("failed");
    expect(report.errors.some((error) => error.error_code === "ApprovalStateBlocked" && error.problem.includes("Multiple"))).toBe(true);
  });

  it.each(["approved with changes", "approved-with-changes", "changes requested", "drfat"] as const)(
    "blocks unsupported approval state variant: %s",
    async (approvalState) => {
      const folder = await createPack((texts) => {
        texts["approval.md"] = texts["approval.md"].replace("Approval state: draft", `Approval state: ${approvalState}`);
      });
      const report = await validateLeadQualificationFolder(folder);
      const serialized = JSON.stringify(report);

      expect(checkStatus(report, "approval_state")).toBe("failed");
      expect(report.errors.some((error) => error.error_code === "ApprovalStateBlocked")).toBe(true);
      expect(serialized).not.toContain(approvalState);
    }
  );

  it("fails content-lock mismatches at validator level", async () => {
    const folder = await createPack((texts) => {
      texts["README.md"] = `${texts["README.md"]}\nSanitized extra line.\n`;
    });
    const report = await validateLeadQualificationFolder(folder);

    expect(checkStatus(report, "content_lock")).toBe("failed");
    expect(
      report.errors.some((error) => error.error_code === "ContentLockMismatch" && error.path === "content_lock.README.md")
    ).toBe(true);
  });
});
