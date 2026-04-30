import { describe, expect, it } from "vitest";
import { createPostgresRepository } from "@/lib/storage/postgres";

describe("repository implementations", () => {
  it("exposes operational persistence methods for Postgres-backed Slack sync", () => {
    const repository = createPostgresRepository({
      connectionString: "postgres://skilllayer:skilllayer@localhost:5432/skilllayer",
      workspaceId: "ws_pilot_1",
    });

    expect(typeof repository.saveSourceRecord).toBe("function");
    expect(typeof repository.saveSourceObject).toBe("function");
    expect(typeof repository.saveEvidenceChunk).toBe("function");
    expect(typeof repository.saveSyncJob).toBe("function");
    expect(typeof repository.countSourceObjects).toBe("function");
  });
});
