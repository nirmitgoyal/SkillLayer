import { spawnSync } from "node:child_process";
import { describe, expect, it } from "vitest";

describe("validate:lead-qualification CLI", () => {
  it("prints JSON-only stdout for the valid fixture", () => {
    const result = spawnSync("npm", ["--silent", "run", "validate:lead-qualification", "--", "fixtures/lead-qualification/valid"], {
      encoding: "utf8"
    });

    expect(result.status).toBe(0);
    expect(() => JSON.parse(result.stdout)).not.toThrow();
    expect(result.stdout.trim()).toMatch(/^\{/);
    expect(result.stderr).toContain("lead qualification validation passed");
  });

  it("returns usage exit code for a missing folder argument", () => {
    const result = spawnSync("npm", ["--silent", "run", "validate:lead-qualification", "--"], {
      encoding: "utf8"
    });

    expect(result.status).toBe(2);
    expect(JSON.parse(result.stdout).errors[0].error_code).toBe("MissingFolderPath");
  });
});
