import { mkdtemp, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { inspectLeadQualificationFolder } from "../../src/lead-qualification/index.js";

describe("folder path boundary", () => {
  it("rejects a symlinked folder path before reading files", async () => {
    const root = await mkdtemp(join(tmpdir(), "sl-path-"));
    const realFolder = join(root, "real");
    const linkFolder = join(root, "link");
    await writeFile(join(root, "marker"), "x");
    await symlink(realFolder, linkFolder);

    const result = await inspectLeadQualificationFolder(linkFolder);

    expect(result.ok).toBe(false);
    if (result.ok) {
      throw new Error("Expected symlinked folder path to be rejected.");
    }
    expect(result.errors[0]?.error_code).toBe("FolderPathSymlink");
  });
});
