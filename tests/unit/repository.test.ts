import { beforeEach, describe, expect, it, vi } from "vitest";
import type { SkillFile, SkillStatus, SkillVersionRecord } from "@/lib/domain/types";
import { buildRefundSkill, compileSkillToYaml } from "@/lib/skills/schema";
import { createPostgresRepository } from "@/lib/storage/postgres";

interface SkillVersionRow {
  id: string;
  workspace_id: string;
  skill_id: string;
  version: string;
  status: SkillStatus;
  owner_id: string | null;
  compiled_yaml: string;
  skill_json: SkillFile;
  approved_at: string | null;
  expires_at: string | null;
  created_at: string;
}

interface PgQueryResult<Row extends Record<string, unknown>> {
  rows: Row[];
}

const pgMock = vi.hoisted(() => {
  const savedSkillVersions = new Map<string, SkillVersionRow>();
  const skillUpsertSql: string[] = [];
  const skillVersionUpsertSql: string[] = [];
  const release = vi.fn();

  function emptyResult(): PgQueryResult<Record<string, unknown>> {
    return { rows: [] };
  }

  function queryParams(params: unknown): unknown[] {
    return Array.isArray(params) ? params : [];
  }

  function skillVersionConflictKey(sql: string, row: SkillVersionRow): string {
    if (sql.includes("on conflict (workspace_id, skill_id, version)")) {
      return [row.workspace_id, row.skill_id, row.version].join(":");
    }
    return [row.skill_id, row.version].join(":");
  }

  function skillVersionRowFromParams(params: unknown[]): SkillVersionRow {
    return {
      id: String(params[0]),
      workspace_id: String(params[1]),
      skill_id: String(params[2]),
      version: String(params[3]),
      status: params[4] as SkillStatus,
      owner_id: params[5] ? String(params[5]) : null,
      compiled_yaml: String(params[6]),
      skill_json: params[7] as SkillFile,
      approved_at: params[8] ? String(params[8]) : null,
      expires_at: params[9] ? String(params[9]) : null,
      created_at: "2026-04-30T00:00:00.000Z",
    };
  }

  const clientQuery = vi.fn(
    async (
      sql: unknown,
      params?: unknown,
    ): Promise<PgQueryResult<Record<string, unknown>>> => {
      const text = String(sql);
      if (text.includes("insert into skills")) {
        skillUpsertSql.push(text);
        return emptyResult();
      }
      if (text.includes("insert into skill_versions")) {
        skillVersionUpsertSql.push(text);
        const row = skillVersionRowFromParams(queryParams(params));
        const key = skillVersionConflictKey(text, row);
        if (savedSkillVersions.has(key) && row.version !== "draft") {
          return emptyResult();
        }
        savedSkillVersions.set(key, row);
        return { rows: [row as unknown as Record<string, unknown>] };
      }
      return emptyResult();
    },
  );

  const poolQuery = vi.fn(
    async (
      sql: unknown,
      params?: unknown,
    ): Promise<PgQueryResult<Record<string, unknown>>> => {
      const text = String(sql);
      if (text.includes("select * from skill_versions")) {
        const workspaceId = String(queryParams(params)[0]);
        const rows = [...savedSkillVersions.values()].filter(
          (row) => row.workspace_id === workspaceId,
        );
        return { rows: rows as unknown as Record<string, unknown>[] };
      }
      return emptyResult();
    },
  );

  const connect = vi.fn(async () => ({
    query: clientQuery,
    release,
  }));

  const Pool = vi.fn(function createPool(): { query: typeof poolQuery; connect: typeof connect } {
    return {
      query: poolQuery,
      connect,
    };
  });

  function reset(): void {
    savedSkillVersions.clear();
    skillUpsertSql.length = 0;
    skillVersionUpsertSql.length = 0;
    release.mockClear();
    clientQuery.mockClear();
    poolQuery.mockClear();
    connect.mockClear();
    Pool.mockClear();
  }

  return {
    Pool,
    reset,
    skillUpsertSql,
    skillVersionUpsertSql,
  };
});

vi.mock("pg", () => ({
  default: {
    Pool: pgMock.Pool,
  },
}));

const connectionString = "postgres://skilllayer:skilllayer@localhost:5432/skilllayer";
const refundSkillId = "customer_ops.refunds.handle_refund_request";

function createSkillVersionRecord(args: {
  id: string;
  title: string;
  version: string;
  status: SkillStatus;
  approvedAt: string | null;
}): SkillVersionRecord {
  const skill = buildRefundSkill(args.status, args.version);
  const titledSkill: SkillFile = {
    skill: {
      ...skill.skill,
      title: args.title,
    },
  };
  return {
    id: args.id,
    skillId: refundSkillId,
    version: args.version,
    status: args.status,
    ownerId: null,
    compiledYaml: compileSkillToYaml(titledSkill),
    approvedAt: args.approvedAt,
    expiresAt: titledSkill.skill.freshness.expires_at,
    skill: titledSkill,
  };
}

describe("repository implementations", () => {
  beforeEach(() => {
    pgMock.reset();
  });

  it("exposes operational persistence methods for Postgres-backed Slack sync", () => {
    const repository = createPostgresRepository({
      connectionString,
      workspaceId: "ws_pilot_1",
    });

    expect(typeof repository.saveSourceRecord).toBe("function");
    expect(typeof repository.saveSourceObject).toBe("function");
    expect(typeof repository.saveEvidenceChunk).toBe("function");
    expect(typeof repository.saveSyncJob).toBe("function");
    expect(typeof repository.countSourceObjects).toBe("function");
  });

  it("scopes skill versions by workspace while preserving public skill ids", async () => {
    const firstRepository = createPostgresRepository({
      connectionString,
      workspaceId: "ws_first",
    });
    const secondRepository = createPostgresRepository({
      connectionString,
      workspaceId: "ws_second",
    });

    await firstRepository.saveSkillVersion(
      createSkillVersionRecord({
        id: "skillver_first_approved",
        title: "Workspace first approved",
        version: "1.0.1",
        status: "approved",
        approvedAt: "2026-04-30T00:00:00.000Z",
      }),
    );
    await secondRepository.saveSkillVersion(
      createSkillVersionRecord({
        id: "skillver_second_approved",
        title: "Workspace second approved",
        version: "1.0.1",
        status: "approved",
        approvedAt: "2026-04-30T00:00:00.000Z",
      }),
    );
    await firstRepository.saveSkillVersion(
      createSkillVersionRecord({
        id: "skillver_first_draft",
        title: "Workspace first draft",
        version: "draft",
        status: "draft",
        approvedAt: null,
      }),
    );
    await secondRepository.saveSkillVersion(
      createSkillVersionRecord({
        id: "skillver_second_draft",
        title: "Workspace second draft",
        version: "draft",
        status: "draft",
        approvedAt: null,
      }),
    );

    const firstVersions = await firstRepository.listSkillVersions();
    const secondVersions = await secondRepository.listSkillVersions();

    expect(firstVersions.map((version) => version.skill.skill.title)).toEqual([
      "Workspace first approved",
      "Workspace first draft",
    ]);
    expect(secondVersions.map((version) => version.skill.skill.title)).toEqual([
      "Workspace second approved",
      "Workspace second draft",
    ]);
    expect(
      pgMock.skillUpsertSql.every((sql) => sql.includes("on conflict (workspace_id, id)")),
    ).toBe(true);
    expect(
      pgMock.skillVersionUpsertSql.every((sql) =>
        sql.includes("on conflict (workspace_id, skill_id, version)"),
      ),
    ).toBe(true);
  });
});
