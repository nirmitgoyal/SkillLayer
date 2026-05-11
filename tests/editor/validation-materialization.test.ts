import { lstat, readdir, readFile } from "node:fs/promises";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { requiredFolderFiles, type FileSnapshot } from "../../packages/contracts/src/index.js";
import { validateLeadQualificationFolder } from "../../src/lead-qualification/validator.js";
import {
  validateStoredFileSnapshot,
  validateStoredFileSnapshotWithOptions
} from "../../apps/api/src/workflow/validation.js";

describe("stored snapshot validation materialization", () => {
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

    expect(Object.keys(result).sort()).toEqual(["blockerCodes", "generatedAt", "status"]);
    expect(result.status).toBe(expected.status);
    expect(result.blockerCodes).toEqual([]);
    expect(result.generatedAt).toEqual(expect.any(String));
    expect(JSON.stringify(result)).not.toContain("skilllayer-review-");
  });

  it("writes only the required files to a temp folder and removes it after validation", async () => {
    const snapshot = await readValidSnapshot();
    snapshot["scenarios.json"] = "{\n";
    let materializedFolder: string | undefined;

    const result = await validateStoredFileSnapshotWithOptions(snapshot, {
      validateFolder: async (folderPath) => {
        materializedFolder = folderPath;
        const entries = await readdir(folderPath);

        expect(entries.sort()).toEqual([...requiredFolderFiles].sort());
        await Promise.all(
          requiredFolderFiles.map(async (file) => {
            await expect(readFile(join(folderPath, file), "utf8")).resolves.toBe(snapshot[file]);
          })
        );

        return validateLeadQualificationFolder(folderPath);
      }
    });

    expect(Object.keys(result).sort()).toEqual(["blockerCodes", "generatedAt", "status"]);
    expect(result).toEqual({
      status: "failed",
      generatedAt: expect.any(String),
      blockerCodes: ["ValidationFailed", "StaleContentHash"]
    });
    expect(materializedFolder).toBeDefined();
    await expect(lstat(materializedFolder!)).rejects.toMatchObject({ code: "ENOENT" });
    expect(JSON.stringify(result)).not.toContain("skilllayer-review-");
  });

  it("removes the materialized temp folder when validation throws", async () => {
    const snapshot = await readValidSnapshot();
    let materializedFolder: string | undefined;

    await expect(
      validateStoredFileSnapshotWithOptions(snapshot, {
        validateFolder: (folderPath) => {
          materializedFolder = folderPath;
          throw new Error("synthetic validator failure");
        }
      })
    ).rejects.toThrow("synthetic validator failure");

    expect(materializedFolder).toBeDefined();
    await expect(lstat(materializedFolder!)).rejects.toMatchObject({ code: "ENOENT" });
  });
});
