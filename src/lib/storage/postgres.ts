import pg from "pg";
import type {
  ConnectorAccountRecord,
  EvidenceChunkRecord,
  SkillStatus,
  SkillVersionRecord,
  SourceRecord,
  SourceType,
} from "@/lib/domain/types";
import type { SkillLayerRepository } from "@/lib/storage/repository";

const { Pool } = pg;

interface PostgresRepositoryArgs {
  connectionString: string;
  workspaceId: string;
}

function sourceRowToRecord(row: Record<string, unknown>): SourceRecord {
  return {
    id: String(row.id),
    type: row.type as SourceType,
    displayName: String(row.display_name),
    status: row.status as SourceRecord["status"],
    scope: row.scope as string[],
    objectCount: Number(row.object_count),
    permissionsMode: "source_acl",
    lastSyncAt: row.last_sync_at ? new Date(String(row.last_sync_at)).toISOString() : null,
    rateLimitedUntil: row.rate_limited_until ? new Date(String(row.rate_limited_until)).toISOString() : null,
  };
}

function accountRowToRecord(row: Record<string, unknown>): ConnectorAccountRecord {
  return {
    id: String(row.id),
    source: row.source as SourceType,
    externalAccountId: String(row.external_account_id),
    externalAccountName: String(row.external_account_name),
    encryptedAccessToken: String(row.encrypted_access_token),
    encryptedRefreshToken: String(row.encrypted_refresh_token),
    scopes: row.scopes as string[],
    expiresAt: new Date(String(row.expires_at)).toISOString(),
    createdAt: new Date(String(row.created_at)).toISOString(),
    updatedAt: new Date(String(row.updated_at)).toISOString(),
  };
}

function evidenceRowToRecord(row: Record<string, unknown>): EvidenceChunkRecord {
  return {
    id: String(row.id),
    sourceObjectId: String(row.source_object_id),
    sourceType: row.source_type as SourceType,
    sourceUrl: String(row.source_url),
    title: String(row.title),
    author: String(row.author),
    text: String(row.text),
    capturedAt: new Date(String(row.captured_at)).toISOString(),
    acl: row.acl as string[],
    status: row.status as EvidenceChunkRecord["status"],
  };
}

function skillVersionRowToRecord(row: Record<string, unknown>): SkillVersionRecord {
  return {
    id: String(row.id),
    skillId: String(row.skill_id),
    version: String(row.version),
    status: row.status as SkillStatus,
    ownerId: String(row.owner_id),
    compiledYamlUri: String(row.compiled_yaml_uri),
    approvedAt: row.approved_at ? new Date(String(row.approved_at)).toISOString() : null,
    expiresAt: row.expires_at ? new Date(String(row.expires_at)).toISOString() : null,
    skill: row.skill_json as SkillVersionRecord["skill"],
  };
}

export function createPostgresRepository(args: PostgresRepositoryArgs): SkillLayerRepository {
  const pool = new Pool({ connectionString: args.connectionString });

  return {
    async listSources(): Promise<SourceRecord[]> {
      const result = await pool.query("select * from sources where workspace_id = $1 order by type", [
        args.workspaceId,
      ]);
      return result.rows.map(sourceRowToRecord);
    },
    async saveConnectorAccount(account: ConnectorAccountRecord): Promise<ConnectorAccountRecord> {
      const result = await pool.query(
        `insert into connector_accounts (
          id, workspace_id, source, external_account_id, external_account_name,
          encrypted_access_token, encrypted_refresh_token, scopes, expires_at, created_at, updated_at
        ) values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
        on conflict (workspace_id, source) do update set
          external_account_id = excluded.external_account_id,
          external_account_name = excluded.external_account_name,
          encrypted_access_token = excluded.encrypted_access_token,
          encrypted_refresh_token = excluded.encrypted_refresh_token,
          scopes = excluded.scopes,
          expires_at = excluded.expires_at,
          updated_at = excluded.updated_at
        returning *`,
        [
          account.id,
          args.workspaceId,
          account.source,
          account.externalAccountId,
          account.externalAccountName,
          account.encryptedAccessToken,
          account.encryptedRefreshToken,
          account.scopes,
          account.expiresAt,
          account.createdAt,
          account.updatedAt,
        ],
      );
      return accountRowToRecord(result.rows[0]);
    },
    async getConnectorAccount(source: SourceType): Promise<ConnectorAccountRecord | null> {
      const result = await pool.query(
        "select * from connector_accounts where workspace_id = $1 and source = $2",
        [args.workspaceId, source],
      );
      return result.rows[0] ? accountRowToRecord(result.rows[0]) : null;
    },
    async listSkillVersions(): Promise<SkillVersionRecord[]> {
      const result = await pool.query(
        "select * from skill_versions where workspace_id = $1 order by created_at desc",
        [args.workspaceId],
      );
      return result.rows.map(skillVersionRowToRecord);
    },
    async getSkillVersion(skillId: string): Promise<SkillVersionRecord | null> {
      const result = await pool.query(
        `select * from skill_versions
         where workspace_id = $1 and skill_id = $2 and status = 'approved'
         order by approved_at desc nulls last, created_at desc
         limit 1`,
        [args.workspaceId, skillId],
      );
      return result.rows[0] ? skillVersionRowToRecord(result.rows[0]) : null;
    },
    async saveSkillVersion(version: SkillVersionRecord): Promise<SkillVersionRecord> {
      const result = await pool.query(
        `insert into skill_versions (
          id, workspace_id, skill_id, version, status, owner_id, compiled_yaml_uri,
          skill_json, approved_at, expires_at
        ) values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
        on conflict (skill_id, version) do update set
          status = excluded.status,
          owner_id = excluded.owner_id,
          compiled_yaml_uri = excluded.compiled_yaml_uri,
          skill_json = excluded.skill_json,
          approved_at = excluded.approved_at,
          expires_at = excluded.expires_at
        returning *`,
        [
          version.id,
          args.workspaceId,
          version.skillId,
          version.version,
          version.status,
          version.ownerId,
          version.compiledYamlUri,
          version.skill,
          version.approvedAt,
          version.expiresAt,
        ],
      );
      return skillVersionRowToRecord(result.rows[0]);
    },
    async setSkillStatus(skillId: string, status: SkillStatus): Promise<void> {
      await pool.query(
        "update skill_versions set status = $1, skill_json = jsonb_set(skill_json, '{skill,status}', to_jsonb($1::text)) where workspace_id = $2 and skill_id = $3",
        [status, args.workspaceId, skillId],
      );
    },
    async listEvidenceByIds(evidenceIds: string[]): Promise<EvidenceChunkRecord[]> {
      if (evidenceIds.length === 0) {
        return [];
      }
      const result = await pool.query(
        "select * from evidence_chunks where workspace_id = $1 and id = any($2::text[])",
        [args.workspaceId, evidenceIds],
      );
      return result.rows.map(evidenceRowToRecord);
    },
    async listEvidence(): Promise<EvidenceChunkRecord[]> {
      const result = await pool.query("select * from evidence_chunks where workspace_id = $1", [
        args.workspaceId,
      ]);
      return result.rows.map(evidenceRowToRecord);
    },
  };
}
