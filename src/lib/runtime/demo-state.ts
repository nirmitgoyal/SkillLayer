import { discoverCustomerOpsKnowledge, resolveSkillConflict } from "@/lib/extraction/customer-ops";
import { buildRefundSkill, compileSkillToYaml } from "@/lib/skills/schema";
import { createDemoRepository } from "@/lib/storage/demo-repository";
import type {
  ReviewItemRecord,
  SkillStatus,
  SkillVersionRecord,
  SourceType,
} from "@/lib/domain/types";
import type { SkillLayerRepository } from "@/lib/storage/repository";

export interface RegistrySkillRow {
  id: string;
  title: string;
  domain: string;
  version: string;
  status: SkillStatus;
  owner: string;
  retrievable: boolean;
  usage: string;
  freshness: "Current" | "Stale";
}

export interface SyncJobRecord {
  id: string;
  status: "started" | "completed" | "paused";
  startedAt: string;
  completedAt: string | null;
  objectsIndexed: number;
  message: string;
}

interface DemoRuntime {
  repository: SkillLayerRepository;
  reviewItems: ReviewItemRecord[];
  registryOverrides: Map<string, Partial<RegistrySkillRow>>;
  syncJobs: SyncJobRecord[];
}

function createRuntime(): DemoRuntime {
  const repository = createDemoRepository();
  const seededEvidence = [
    {
      id: "ev_refund_policy_doc_002",
      sourceObjectId: "obj_notion_refund",
      sourceType: "notion" as const,
      sourceUrl: "https://notion.example/refund",
      title: "Refund Policy",
      author: "Support Ops",
      text: "Refunds above $1 require manager approval. Enterprise refunds always require approval.",
      capturedAt: "2026-04-29T00:00:00Z",
      acl: ["support_team"],
      status: "current" as const,
    },
    {
      id: "ev_slack_refunds_014",
      sourceObjectId: "obj_slack_refund",
      sourceType: "slack" as const,
      sourceUrl: "https://slack.example/billing/14",
      title: "Old refund threshold note",
      author: "@taylor",
      text: "We've been bumping anything > $500 to managers.",
      capturedAt: "2024-06-01T00:00:00Z",
      acl: ["support_team"],
      status: "conflicting" as const,
    },
  ];
  const discovery = discoverCustomerOpsKnowledge(seededEvidence);
  return {
    repository,
    reviewItems: discovery.reviewItems,
    registryOverrides: new Map<string, Partial<RegistrySkillRow>>(),
    syncJobs: [],
  };
}

let runtime = createRuntime();

export function resetDemoRuntime(): void {
  runtime = createRuntime();
}

export function getDemoRepository(): SkillLayerRepository {
  return runtime.repository;
}

export function listReviewItems(): ReviewItemRecord[] {
  return structuredClone(runtime.reviewItems);
}

export function resolveRefundReviewConflict(): ReviewItemRecord {
  const index = runtime.reviewItems.findIndex(
    (item) => item.id === "customer_ops.refunds.handle_refund_request",
  );
  const item = runtime.reviewItems[index];
  if (!item) {
    throw new Error("Refund review item was not seeded.");
  }
  const conflict = item.conflicts[0];
  if (!conflict) {
    return structuredClone(item);
  }
  const resolved = resolveSkillConflict(item, conflict.id, "keep_doc_rule");
  runtime.reviewItems[index] = resolved;
  return structuredClone(resolved);
}

export async function approveRefundSkill(): Promise<SkillVersionRecord> {
  const item = runtime.reviewItems.find(
    (reviewItem) => reviewItem.id === "customer_ops.refunds.handle_refund_request",
  );
  if (!item || !item.canApprove) {
    throw new Error("Approval blocked: resolve source conflicts before approval.");
  }
  const skill = buildRefundSkill("approved", "1.0.0");
  const version: SkillVersionRecord = {
    id: "skillver_refund_v1",
    skillId: skill.skill.id,
    version: "1.0.0",
    status: "approved",
    ownerId: "user_support_ops_lead",
    compiledYaml: compileSkillToYaml(skill),
    approvedAt: new Date().toISOString(),
    expiresAt: skill.skill.freshness.expires_at,
    skill,
  };
  const existingVersion = await runtime.repository.getSkillVersion(skill.skill.id);
  const approvedVersion =
    existingVersion?.version === version.version
      ? existingVersion
      : await runtime.repository.saveSkillVersion(version);
  runtime.registryOverrides.set(skill.skill.id, {
    version: "1.0.0",
    status: "approved",
    retrievable: true,
  });
  return structuredClone(approvedVersion);
}

function baseRegistryRows(): RegistrySkillRow[] {
  return [
    {
      id: "customer_ops.refunds.handle_refund_request",
      title: "Handle customer refund request",
      domain: "Customer Operations",
      version: "draft",
      status: "draft",
      owner: "Support Ops Lead",
      retrievable: false,
      usage: "0 retrievals",
      freshness: "Current",
    },
    {
      id: "customer_ops.escalation.route_customer_escalation",
      title: "Route customer escalation",
      domain: "Customer Operations",
      version: "1.0.0",
      status: "approved",
      owner: "CX Manager",
      retrievable: true,
      usage: "92 retrievals · 14 reviews",
      freshness: "Current",
    },
    {
      id: "customer_ops.handoff.technical_handoff",
      title: "Technical handoff to engineering / product",
      domain: "Customer Operations",
      version: "0.9.0",
      status: "draft",
      owner: "—",
      retrievable: false,
      usage: "Not retrievable by agents",
      freshness: "Current",
    },
    {
      id: "customer_ops.pricing.exception_request",
      title: "Pricing exception request",
      domain: "Customer Operations",
      version: "1.2.0",
      status: "stale",
      owner: "Billing Lead",
      retrievable: false,
      usage: "31 retrievals · 5 reviews",
      freshness: "Stale",
    },
  ];
}

export function listRegistrySkills(): RegistrySkillRow[] {
  return baseRegistryRows().map((row) => {
    const override = runtime.registryOverrides.get(row.id);
    return {
      ...row,
      ...override,
    };
  });
}

export async function saveSkillAsDraft(
  skillId: string,
  values: { title: string; owner: string; domain: string; yaml: string },
): Promise<RegistrySkillRow> {
  runtime.registryOverrides.set(skillId, {
    title: values.title,
    owner: values.owner,
    domain: values.domain,
    status: "draft",
    version: "draft",
    retrievable: false,
  });
  await runtime.repository.setSkillStatus(skillId, "draft");
  const row = listRegistrySkills().find((item) => item.id === skillId);
  if (!row) {
    throw new Error(`Skill not found: ${skillId}`);
  }
  return row;
}

export async function commitSkillVersion(
  skillId: string,
  values: { title: string; owner: string; domain: string },
): Promise<RegistrySkillRow> {
  const skill = buildRefundSkill("approved", "1.0.0");
  const yaml = compileSkillToYaml(skill);
  await runtime.repository.saveSkillVersion({
    id: `skillver_${skillId.replaceAll(".", "_")}_1_0_0`,
    skillId,
    version: "1.0.0",
    status: "approved",
    ownerId: "user_support_ops_lead",
    compiledYaml: yaml,
    approvedAt: new Date().toISOString(),
    expiresAt: skill.skill.freshness.expires_at,
    skill,
  });
  runtime.registryOverrides.set(skillId, {
    title: values.title,
    owner: values.owner,
    domain: values.domain,
    version: "1.0.0",
    status: "approved",
    retrievable: true,
    usage: "0 retrievals · newly committed",
  });
  const row = listRegistrySkills().find((item) => item.id === skillId);
  if (!row) {
    throw new Error(`Skill not found: ${skillId}`);
  }
  return {
    ...row,
    usage: `${row.usage} · YAML bytes ${yaml.length}`,
  };
}

export function runIncrementalSync(): SyncJobRecord {
  const job: SyncJobRecord = {
    id: `sync_${Date.now()}`,
    status: "completed",
    startedAt: new Date().toISOString(),
    completedAt: new Date().toISOString(),
    objectsIndexed: 12,
    message: "Sync complete — 12 new objects indexed with source_acl preserved.",
  };
  runtime.syncJobs.push(job);
  return structuredClone(job);
}

export function assertSupportedSource(source: string): SourceType {
  if (source === "slack" || source === "notion" || source === "gmail" || source === "linear") {
    return source;
  }
  throw new Error(`Unsupported connector source: ${source}`);
}
