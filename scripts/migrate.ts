import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import pg from "pg";

const { Client } = pg;

function requiredEnv(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`${name} is required to run migrations.`);
  }
  return value;
}

async function main(): Promise<void> {
  const databaseUrl = requiredEnv("DATABASE_URL");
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
  } catch (error) {
    await client.query("rollback").catch(() => undefined);
    throw error;
  } finally {
    await client.end();
  }
}

await main();
