import { mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { loadScriptEnv, scriptDatabaseUrl } from "../../scripts/runtime-env";

describe("script runtime env", () => {
  it("loads .env.local over .env while preserving shell overrides", async () => {
    const tempDir = await mkdtemp(path.join(os.tmpdir(), "skilllayer-env-"));
    try {
      await writeFile(path.join(tempDir, ".env"), "DATABASE_URL=postgres://from-env\nVALUE=from-env\n");
      await writeFile(
        path.join(tempDir, ".env.local"),
        "DATABASE_URL=postgres://from-local\nLOCAL_ONLY=\"local value\"\n",
      );

      const env = await loadScriptEnv(tempDir, {
        VALUE: "from-shell",
      });

      expect(env.DATABASE_URL).toBe("postgres://from-local");
      expect(env.VALUE).toBe("from-shell");
      expect(env.LOCAL_ONLY).toBe("local value");
    } finally {
      await rm(tempDir, { force: true, recursive: true });
    }
  });

  it("accepts NEON_DATABASE_URL for database scripts", () => {
    const databaseUrl = scriptDatabaseUrl({
      DATABASE_URL: "",
      NEON_DATABASE_URL: "postgres://neon-host/skilllayer",
    });

    expect(databaseUrl).toBe("postgres://neon-host/skilllayer");
  });
});
