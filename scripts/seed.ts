import pg from "pg";
import { buildRefundSkill, compileSkillToYaml } from "@/lib/skills/schema";

const { Client } = pg;

function requiredEnv(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`${name} is required to seed SkillLayer.`);
  }
  return value;
}

async function main(): Promise<void> {
  const databaseUrl = requiredEnv("DATABASE_URL");
  const client = new Client({ connectionString: databaseUrl });
  const skill = buildRefundSkill("approved", "1.0.0");
  const yaml = compileSkillToYaml(skill);
  await client.connect();
  try {
    await client.query("begin");
    await client.query(
      `insert into workspaces (id, name) values ($1, $2)
       on conflict (id) do update set name = excluded.name`,
      ["ws_pilot_1", "Pilot Workspace 1"],
    );
    await client.query(
      `insert into users (id, workspace_id, display_name, email, role) values ($1,$2,$3,$4,$5)
       on conflict (id) do update set display_name = excluded.display_name, email = excluded.email, role = excluded.role`,
      ["user_support_ops_lead", "ws_pilot_1", "Support Ops Lead", "support-ops@example.com", "owner"],
    );
    await client.query(
      `insert into skills (id, workspace_id, title, domain, owner_id) values ($1,$2,$3,$4,$5)
       on conflict (id) do update set title = excluded.title, domain = excluded.domain, owner_id = excluded.owner_id`,
      [skill.skill.id, "ws_pilot_1", skill.skill.title, skill.skill.domain, "user_support_ops_lead"],
    );
    await client.query(
      `insert into skill_versions (
        id, workspace_id, skill_id, version, status, owner_id, compiled_yaml_uri,
        skill_json, approved_at, expires_at
      ) values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
      on conflict (skill_id, version) do update set
        status = excluded.status,
        skill_json = excluded.skill_json,
        compiled_yaml_uri = excluded.compiled_yaml_uri`,
      [
        "skillver_refund_v1",
        "ws_pilot_1",
        skill.skill.id,
        "1.0.0",
        "approved",
        "user_support_ops_lead",
        "s3://skilllayer/skills/customer_ops/refunds/1.0.0.yaml",
        skill,
        "2026-04-29T00:00:00Z",
        "2026-05-29T00:00:00Z",
      ],
    );
    await client.query("commit");
    console.log("skilllayer_seed_complete", {
      workspaceId: "ws_pilot_1",
      skillId: skill.skill.id,
      yamlBytes: yaml.length,
    });
  } catch (error) {
    await client.query("rollback").catch(() => undefined);
    throw error;
  } finally {
    await client.end();
  }
}

await main();
