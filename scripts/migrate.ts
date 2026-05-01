import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import pg from "pg";
import type { Client as PgClient } from "pg";
import { loadScriptEnv, scriptDatabaseUrl } from "./runtime-env";
import { compileSkillToYaml, validateSkillFile } from "@/lib/skills/schema";

const { Client } = pg;

const workspaceScopedSkillConstraintSql = `
ALTER TABLE skill_versions DROP CONSTRAINT IF EXISTS skill_versions_skill_id_fkey;
ALTER TABLE skill_versions DROP CONSTRAINT IF EXISTS skill_versions_workspace_skill_fkey;
ALTER TABLE skill_reviews DROP CONSTRAINT IF EXISTS skill_reviews_skill_id_fkey;
ALTER TABLE skill_reviews DROP CONSTRAINT IF EXISTS skill_reviews_workspace_skill_fkey;
ALTER TABLE skill_conflicts DROP CONSTRAINT IF EXISTS skill_conflicts_skill_id_fkey;
ALTER TABLE skill_conflicts DROP CONSTRAINT IF EXISTS skill_conflicts_workspace_skill_fkey;

ALTER TABLE skill_versions DROP CONSTRAINT IF EXISTS skill_versions_skill_id_version_key;
ALTER TABLE skill_versions DROP CONSTRAINT IF EXISTS skill_versions_workspace_skill_version_key;
ALTER TABLE skill_versions DROP CONSTRAINT IF EXISTS skill_versions_pkey;
ALTER TABLE skills DROP CONSTRAINT IF EXISTS skills_pkey;

WITH referenced_skills AS (
  SELECT
    workspace_id,
    skill_id AS id,
    skill_json -> 'skill' ->> 'title' AS title,
    skill_json -> 'skill' ->> 'domain' AS domain,
    owner_id
  FROM skill_versions
  UNION ALL
  SELECT workspace_id, skill_id AS id, NULL AS title, NULL AS domain, owner_id
  FROM skill_reviews
  UNION ALL
  SELECT workspace_id, skill_id AS id, NULL AS title, NULL AS domain, NULL AS owner_id
  FROM skill_conflicts
),
missing_skills AS (
  SELECT DISTINCT ON (referenced_skills.workspace_id, referenced_skills.id)
    referenced_skills.workspace_id,
    referenced_skills.id,
    COALESCE(referenced_skills.title, template_skills.title, referenced_skills.id) AS title,
    COALESCE(referenced_skills.domain, template_skills.domain, 'Unknown') AS domain,
    COALESCE(referenced_skills.owner_id, template_skills.owner_id) AS owner_id,
    COALESCE(template_skills.created_at, now()) AS created_at
  FROM referenced_skills
  LEFT JOIN skills existing_skills
    ON existing_skills.workspace_id = referenced_skills.workspace_id
   AND existing_skills.id = referenced_skills.id
  LEFT JOIN skills template_skills
    ON template_skills.id = referenced_skills.id
  WHERE existing_skills.id IS NULL
  ORDER BY referenced_skills.workspace_id, referenced_skills.id
)
INSERT INTO skills (workspace_id, id, title, domain, owner_id, created_at)
SELECT workspace_id, id, title, domain, owner_id, created_at
FROM missing_skills;

ALTER TABLE skills ADD CONSTRAINT skills_pkey PRIMARY KEY (workspace_id, id);
ALTER TABLE skill_versions ADD CONSTRAINT skill_versions_pkey PRIMARY KEY (workspace_id, id);
ALTER TABLE skill_versions
  ADD CONSTRAINT skill_versions_workspace_skill_fkey
  FOREIGN KEY (workspace_id, skill_id) REFERENCES skills(workspace_id, id) ON DELETE CASCADE;
ALTER TABLE skill_versions
  ADD CONSTRAINT skill_versions_workspace_skill_version_key
  UNIQUE (workspace_id, skill_id, version);
ALTER TABLE skill_reviews
  ADD CONSTRAINT skill_reviews_workspace_skill_fkey
  FOREIGN KEY (workspace_id, skill_id) REFERENCES skills(workspace_id, id) ON DELETE CASCADE;
ALTER TABLE skill_conflicts
  ADD CONSTRAINT skill_conflicts_workspace_skill_fkey
  FOREIGN KEY (workspace_id, skill_id) REFERENCES skills(workspace_id, id) ON DELETE CASCADE;
`;

async function columnExists(
  client: PgClient,
  tableName: string,
  columnName: string,
): Promise<boolean> {
  const result = await client.query<{ exists: boolean }>(
    `select exists (
      select 1
      from information_schema.columns
      where table_schema = 'public' and table_name = $1 and column_name = $2
    )`,
    [tableName, columnName],
  );
  return Boolean(result.rows[0]?.exists);
}

async function replaceSkillStorageConstraints(client: PgClient): Promise<void> {
  await client.query("begin");
  try {
    await client.query(workspaceScopedSkillConstraintSql);
    await client.query("commit");
  } catch (error) {
    await client.query("rollback").catch(() => undefined);
    throw error;
  }
}

async function backfillCompiledSkillYaml(client: PgClient): Promise<void> {
  if (!(await columnExists(client, "skill_versions", "compiled_yaml"))) {
    return;
  }
  const compiledUriColumn = ["compiled", "yaml", "uri"].join("_");
  const sourceUriColumn = ["raw", "snapshot", "uri"].join("_");
  await client.query("begin");
  try {
    const rows = await client.query<{ workspace_id: string; id: string; skill_json: unknown }>(
      "select workspace_id, id, skill_json from skill_versions where compiled_yaml is null",
    );
    for (const row of rows.rows) {
      const skill = validateSkillFile(row.skill_json);
      await client.query(
        "update skill_versions set compiled_yaml = $1 where workspace_id = $2 and id = $3",
        [compileSkillToYaml(skill), row.workspace_id, row.id],
      );
    }
    await client.query("alter table skill_versions alter column compiled_yaml set not null");
    await client.query(`alter table skill_versions drop column if exists ${compiledUriColumn}`);
    await client.query(`alter table source_objects drop column if exists ${sourceUriColumn}`);
    await client.query("commit");
  } catch (error) {
    await client.query("rollback").catch(() => undefined);
    throw error;
  }
}

async function main(): Promise<void> {
  const env = await loadScriptEnv(process.cwd(), process.env);
  const databaseUrl = scriptDatabaseUrl(env);
  const migrationsDir = path.join(process.cwd(), "migrations");
  const files = (await readdir(migrationsDir)).filter((file) => file.endsWith(".sql")).sort();
  const client = new Client({ connectionString: databaseUrl });
  await client.connect();
  try {
    await client.query("create table if not exists schema_migrations (filename text primary key, applied_at timestamptz not null default now())");
    const applied = await client.query<{ filename: string }>("select filename from schema_migrations");
    const appliedFiles = new Set(applied.rows.map((row) => row.filename));
    for (const file of files) {
      if (appliedFiles.has(file)) {
        continue;
      }
      const sql = await readFile(path.join(migrationsDir, file), "utf8");
      await client.query("begin");
      await client.query(sql);
      await client.query("insert into schema_migrations (filename) values ($1)", [file]);
      await client.query("commit");
      console.log("migration_applied", { file });
    }
    await replaceSkillStorageConstraints(client);
    await backfillCompiledSkillYaml(client);
  } catch (error) {
    await client.query("rollback").catch(() => undefined);
    throw error;
  } finally {
    await client.end();
  }
}

await main();
