import { spawnSync } from "node:child_process";
import { describe, expect, it } from "vitest";

const cliTestTimeoutMs = 15_000;
const cliProcessTimeoutMs = 10_000;

function runValidateCli(args: string[] = []) {
  const result = spawnSync(process.execPath, ["--import", "tsx", "scripts/lead-qualification/validate.ts", ...args], {
    encoding: "utf8",
    timeout: cliProcessTimeoutMs
  });
  expect(result.error).toBeUndefined();
  return result;
}

describe("validate:lead-qualification CLI", () => {
  it("prints JSON-only stdout for the valid fixture", () => {
    const result = runValidateCli(["fixtures/lead-qualification/valid"]);

    expect(result.status).toBe(0);
    expect(() => JSON.parse(result.stdout)).not.toThrow();
    expect(result.stdout.trim()).toMatch(/^\{/);
    expect(result.stderr).toContain("lead qualification validation passed");
  }, cliTestTimeoutMs);

  it("returns usage exit code for a missing folder argument", () => {
    const result = runValidateCli();

    expect(result.status).toBe(2);
    expect(JSON.parse(result.stdout).errors[0].error_code).toBe("MissingFolderPath");
  }, cliTestTimeoutMs);

  it("returns validation failure JSON for a nonexistent folder path", () => {
    const result = runValidateCli(["fixtures/lead-qualification/missing-folder"]);

    expect(result.status).toBe(1);
    expect(result.stdout.trim()).toMatch(/^\{/);
    expect(JSON.parse(result.stdout).errors[0].error_code).toBe("FolderNotFound");
  }, cliTestTimeoutMs);
});
