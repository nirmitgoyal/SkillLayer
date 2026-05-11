import { mkdtemp, readdir, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { requiredFolderFiles, type FileSnapshot } from "../../packages/contracts/src/index.js";
import { validateLeadQualificationFolder } from "../../src/lead-qualification/validator.js";
import { validateStoredFileSnapshot } from "../../apps/api/src/workflow/validation.js";

describe("stored snapshot validation materialization", () => {
  let root: string;

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), "skilllayer-materialization-"));
  });

  afterEach(async () => {
    await rm(root, { recursive: true, force: true });
  });

  async function readValidSnapshot(): Promise<FileSnapshot> {
    const snapshot = {} as FileSnapshot;
    for (const file of requiredFolderFiles) {
      snapshot[file] = await readFile(join("fixtures", "lead-qualification", "valid", file), "utf8");
    }
    return snapshot;
  }

  it("validates a stored FileSnapshot consistently with the lead qualification validator", async () => {
    const snapshot = await readValidSnapshot();
    const expected = await validateLeadQualificationFolder("fixtures/lead-qualification/valid");

    const result = await validateStoredFileSnapshot(snapshot);

    expect(result.status).toBe(expected.status);
    expect(result.blockerCodes).toEqual([]);
    expect(result.generatedAt).toEqual(expect.any(String));
    expect(JSON.stringify(result)).not.toContain("skilllayer-review-");
    expect(JSON.stringify(result)).not.toContain(tmpdir());
  });

  it("writes only the required files to a temp folder and removes it after validation", async () => {
    const snapshot = await readValidSnapshot();
    snapshot["scenarios.json"] = "{\n";

    const before = new Set((await readdir(tmpdir())).filter((entry) => entry.startsWith("skilllayer-review-")));
    const result = await validateStoredFileSnapshot(snapshot);
    const after = new Set((await readdir(tmpdir())).filter((entry) => entry.startsWith("skilllayer-review-")));

    expect(result).toMatchObject({
      status: "failed",
      blockerCodes: ["ValidationFailed"]
    });
    expect(after).toEqual(before);
    expect(JSON.stringify(result)).not.toContain("skilllayer-review-");
  });
});
