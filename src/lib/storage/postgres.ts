import pg from "pg";
import type {
  ConnectorAccountRecord,
  EvidenceChunkRecord,
  SkillStatus,
  SkillVersionRecord,
  SourceObjectRecord,
  SourceRecord,
  SourceType,
  SyncJobRecord,
} from "@/lib/domain/types";
import { ValidationFailureError } from "@/lib/domain/errors";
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

function sourceObjectRowToRecord(row: Record<string, unknown>): SourceObjectRecord {
  return {
    id: String(row.id),
    sourceId: String(row.source_id),
    externalId: String(row.external_id),
    type: row.type as SourceObjectRecord["type"],
    url: String(row.url),
    title: String(row.title),
    author: String(row.author),
    createdAt: new Date(String(row.created_at)).toISOString(),
    updatedAt: new Date(String(row.updated_at)).toISOString(),
    acl: row.acl as string[],
    contentHash: String(row.content_hash),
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

function syncJobRowToRecord(row: Record<string, unknown>): SyncJobRecord {
  return {
    id: String(row.id),
    sourceId: row.source_id ? String(row.source_id) : null,
    status: row.status as SyncJobRecord["status"],
    startedAt: new Date(String(row.started_at)).toISOString(),
    completedAt: row.completed_at ? new Date(String(row.completed_at)).toISOString() : null,
    objectsIndexed: Number(row.objects_indexed),
    message: String(row.message),
  };
}

function skillVersionRowToRecord(row: Record<string, unknown>): SkillVersionRecord {
  return {
    id: String(row.id),
    skillId: String(row.skill_id),
    version: String(row.version),
    status: row.status as SkillStatus,
    ownerId: row.owner_id ? String(row.owner_id) : null,
    compiledYaml: String(row.compiled_yaml),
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
    async saveSourceRecord(source: SourceRecord): Promise<SourceRecord> {
      const result = await pool.query(
        `insert into sources (
          id, workspace_id, type, display_name, status, scope, object_count,
          permissions_mode, last_sync_at, rate_limited_until
        ) values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
        on conflict (id) do update set
          display_name = excluded.display_name,
          status = excluded.status,
          scope = excluded.scope,
          object_count = excluded.object_count,
          permissions_mode = excluded.permissions_mode,
          last_sync_at = excluded.last_sync_at,
          rate_limited_until = excluded.rate_limited_until
        returning *`,
        [
          source.id,
          args.workspaceId,
          source.type,
          source.displayName,
          source.status,
          source.scope,
          source.objectCount,
          source.permissionsMode,
          source.lastSyncAt,
          source.rateLimitedUntil,
        ],
      );
      return sourceRowToRecord(result.rows[0]);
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
    async saveSourceObject(sourceObject: SourceObjectRecord): Promise<SourceObjectRecord> {
      const result = await pool.query(
        `insert into source_objects (
          id, workspace_id, source_id, external_id, type, url, title, author,
          created_at, updated_at, acl, content_hash
        ) values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)
        on conflict (id) do update set
          source_id = excluded.source_id,
          external_id = excluded.external_id,
          type = excluded.type,
          url = excluded.url,
          title = excluded.title,
          author = excluded.author,
          created_at = excluded.created_at,
          updated_at = excluded.updated_at,
          acl = excluded.acl,
          content_hash = excluded.content_hash
        returning *`,
        [
          sourceObject.id,
          args.workspaceId,
          sourceObject.sourceId,
          sourceObject.externalId,
          sourceObject.type,
          sourceObject.url,
          sourceObject.title,
          sourceObject.author,
          sourceObject.createdAt,
          sourceObject.updatedAt,
          sourceObject.acl,
          sourceObject.contentHash,
        ],
      );
      return sourceObjectRowToRecord(result.rows[0]);
    },
    async saveEvidenceChunk(evidence: EvidenceChunkRecord): Promise<EvidenceChunkRecord> {
      const result = await pool.query(
        `insert into evidence_chunks (
          id, workspace_id, source_object_id, source_type, source_url, title,
          author, text, captured_at, acl, status
        ) values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
        on conflict (id) do update set
          source_object_id = excluded.source_object_id,
          source_type = excluded.source_type,
          source_url = excluded.source_url,
          title = excluded.title,
          author = excluded.author,
          text = excluded.text,
          captured_at = excluded.captured_at,
          acl = excluded.acl,
          status = excluded.status
        returning *`,
        [
          evidence.id,
          args.workspaceId,
          evidence.sourceObjectId,
          evidence.sourceType,
          evidence.sourceUrl,
          evidence.title,
          evidence.author,
          evidence.text,
          evidence.capturedAt,
          evidence.acl,
          evidence.status,
        ],
      );
      return evidenceRowToRecord(result.rows[0]);
    },
    async saveSyncJob(job: SyncJobRecord): Promise<SyncJobRecord> {
      const result = await pool.query(
        `insert into sync_jobs (
          id, workspace_id, source_id, status, started_at, completed_at,
          objects_indexed, message
        ) values ($1,$2,$3,$4,$5,$6,$7,$8)
        on conflict (id) do update set
          source_id = excluded.source_id,
          status = excluded.status,
          completed_at = excluded.completed_at,
          objects_indexed = excluded.objects_indexed,
          message = excluded.message
        returning *`,
        [
          job.id,
          args.workspaceId,
          job.sourceId,
          job.status,
          job.startedAt,
          job.completedAt,
          job.objectsIndexed,
          job.message,
        ],
      );
      return syncJobRowToRecord(result.rows[0]);
    },
    async countSourceObjects(sourceId: string): Promise<number> {
      const result = await pool.query(
        "select count(*)::integer as count from source_objects where workspace_id = $1 and source_id = $2",
        [args.workspaceId, sourceId],
      );
      return Number(result.rows[0]?.count ?? 0);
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
      const client = await pool.connect();
      try {
        await client.query("begin");
        await client.query(
          `insert into skills (id, workspace_id, title, domain, owner_id)
           values ($1,$2,$3,$4,$5)
           on conflict (workspace_id, id) do update set
             title = excluded.title,
             domain = excluded.domain,
             owner_id = excluded.owner_id`,
          [
            version.skillId,
            args.workspaceId,
            version.skill.skill.title,
            version.skill.skill.domain,
            version.ownerId,
          ],
        );
        const result = await client.query(
          `insert into skill_versions (
            id, workspace_id, skill_id, version, status, owner_id, compiled_yaml,
            skill_json, approved_at, expires_at
          ) values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
          on conflict (workspace_id, skill_id, version) do update set
            status = excluded.status,
            owner_id = excluded.owner_id,
            compiled_yaml = excluded.compiled_yaml,
            skill_json = excluded.skill_json,
            approved_at = excluded.approved_at,
            expires_at = excluded.expires_at
          where excluded.version = 'draft'
          returning *`,
          [
            version.id,
            args.workspaceId,
            version.skillId,
            version.version,
            version.status,
            version.ownerId,
            version.compiledYaml,
            version.skill,
            version.approvedAt,
            version.expiresAt,
          ],
        );
        if (!result.rows[0]) {
          throw new ValidationFailureError(
            "Skill version already exists and approved versions are immutable",
            {
              skillId: version.skillId,
              version: version.version,
            },
          );
        }
        await client.query("commit");
        return skillVersionRowToRecord(result.rows[0]);
      } catch (error) {
        await client.query("rollback").catch(() => undefined);
        throw error;
      } finally {
        client.release();
      }
    },
    async deleteSkillVersion(skillId: string, version: string): Promise<void> {
      await pool.query(
        "delete from skill_versions where workspace_id = $1 and skill_id = $2 and version = $3",
        [args.workspaceId, skillId, version],
      );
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
