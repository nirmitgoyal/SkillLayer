import { buildRefundSkill, compileSkillToYaml } from "@/lib/skills/schema";
import { ValidationFailureError } from "@/lib/domain/errors";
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
import type { SkillLayerRepository } from "@/lib/storage/repository";

function createSources(): SourceRecord[] {
  return [
    {
      id: "src_slack_support",
      type: "slack",
      displayName: "Slack",
      status: "connected",
      scope: ["#support", "#billing", "#customer-escalations"],
      objectCount: 312,
      permissionsMode: "source_acl",
      lastSyncAt: "2026-04-29T09:42:00Z",
      rateLimitedUntil: null,
    },
    {
      id: "src_notion_policies",
      type: "notion",
      displayName: "Notion",
      status: "connected",
      scope: ["Policies", "Runbooks", "Support Templates"],
      objectCount: 18,
      permissionsMode: "source_acl",
      lastSyncAt: "2026-04-29T09:39:00Z",
      rateLimitedUntil: null,
    },
    {
      id: "src_gmail_support",
      type: "gmail",
      displayName: "Gmail",
      status: "connected",
      scope: ["support@", "billing@", "escalation threads"],
      objectCount: 247,
      permissionsMode: "source_acl",
      lastSyncAt: "2026-04-29T09:35:00Z",
      rateLimitedUntil: null,
    },
    {
      id: "src_linear_support",
      type: "linear",
      displayName: "Linear",
      status: "connected",
      scope: ["Support bugs", "product handoffs", "escalations"],
      objectCount: 126,
      permissionsMode: "source_acl",
      lastSyncAt: "2026-04-29T09:30:00Z",
      rateLimitedUntil: null,
    },
  ];
}

function createEvidence(): EvidenceChunkRecord[] {
  return [
    {
      id: "ev_refund_policy_doc_001",
      sourceObjectId: "obj_notion_refund",
      sourceType: "notion",
      sourceUrl: "https://www.notion.so/Refund_Policy-351d930d21e08034b786ee7d89fee3ff",
      title: "Refund Policy",
      author: "Support Ops",
      text: "Small refunds may be handled by frontline support when no risk flag exists.",
      capturedAt: "2026-04-29T00:00:00Z",
      acl: ["support_team"],
      status: "current",
    },
    {
      id: "ev_refund_policy_doc_002",
      sourceObjectId: "obj_notion_refund",
      sourceType: "notion",
      sourceUrl: "https://www.notion.so/Refund_Policy-351d930d21e08034b786ee7d89fee3ff",
      title: "Refund Policy - Manager approval",
      author: "Support Ops",
      text: "Refunds above $1 require manager approval. Enterprise refunds always require approval.",
      capturedAt: "2026-04-29T00:00:00Z",
      acl: ["support_team"],
      status: "current",
    },
    {
      id: "ev_refund_policy_doc_003",
      sourceObjectId: "obj_notion_refund",
      sourceType: "notion",
      sourceUrl: "https://www.notion.so/Refund_Policy-351d930d21e08034b786ee7d89fee3ff",
      title: "Refund Policy - Customer template",
      author: "Support Ops",
      text: "If approved, issue refund and send customer response using approved template.",
      capturedAt: "2026-04-29T00:00:00Z",
      acl: ["support_team"],
      status: "current",
    },
    {
      id: "ev_slack_refunds_014",
      sourceObjectId: "obj_slack_refund",
      sourceType: "slack",
      sourceUrl: "https://slack.example/billing/14",
      title: "Old refund threshold note",
      author: "@taylor",
      text: "We've been bumping anything > $500 to managers.",
      capturedAt: "2024-06-01T00:00:00Z",
      acl: ["support_team"],
      status: "conflicting",
    },
  ];
}

function createSkillVersions(): SkillVersionRecord[] {
  const skill = buildRefundSkill("approved", "1.0.0");
  return [
    {
      id: "skillver_refund_v1",
      skillId: "customer_ops.refunds.handle_refund_request",
      version: "1.0.0",
      status: "approved",
      ownerId: "user_support_ops_lead",
      compiledYaml: compileSkillToYaml(skill),
      approvedAt: "2026-04-29T00:00:00Z",
      expiresAt: "2026-05-29T00:00:00Z",
      skill,
    },
  ];
}

export function createDemoRepository(): SkillLayerRepository {
  const sources = createSources();
  const sourceObjects: SourceObjectRecord[] = [];
  const evidence = createEvidence();
  const skillVersions = createSkillVersions();
  const connectorAccounts = new Map<SourceType, ConnectorAccountRecord>();
  const syncJobs: SyncJobRecord[] = [];

  return {
    async listSources(): Promise<SourceRecord[]> {
      return structuredClone(sources);
    },
    async saveSourceRecord(source: SourceRecord): Promise<SourceRecord> {
      const index = sources.findIndex((item) => item.id === source.id);
      if (index === -1) {
        sources.push(structuredClone(source));
      } else {
        sources[index] = structuredClone(source);
      }
      return structuredClone(source);
    },
    async saveConnectorAccount(account: ConnectorAccountRecord): Promise<ConnectorAccountRecord> {
      connectorAccounts.set(account.source, structuredClone(account));
      return structuredClone(account);
    },
    async getConnectorAccount(source: SourceType): Promise<ConnectorAccountRecord | null> {
      const account = connectorAccounts.get(source);
      return account ? structuredClone(account) : null;
    },
    async saveSourceObject(sourceObject: SourceObjectRecord): Promise<SourceObjectRecord> {
      const index = sourceObjects.findIndex((item) => item.id === sourceObject.id);
      if (index === -1) {
        sourceObjects.push(structuredClone(sourceObject));
      } else {
        sourceObjects[index] = structuredClone(sourceObject);
      }
      return structuredClone(sourceObject);
    },
    async saveEvidenceChunk(evidenceChunk: EvidenceChunkRecord): Promise<EvidenceChunkRecord> {
      const index = evidence.findIndex((item) => item.id === evidenceChunk.id);
      if (index === -1) {
        evidence.push(structuredClone(evidenceChunk));
      } else {
        evidence[index] = structuredClone(evidenceChunk);
      }
      return structuredClone(evidenceChunk);
    },
    async saveSyncJob(job: SyncJobRecord): Promise<SyncJobRecord> {
      const index = syncJobs.findIndex((item) => item.id === job.id);
      if (index === -1) {
        syncJobs.push(structuredClone(job));
      } else {
        syncJobs[index] = structuredClone(job);
      }
      return structuredClone(job);
    },
    async countSourceObjects(sourceId: string): Promise<number> {
      return sourceObjects.filter((item) => item.sourceId === sourceId).length;
    },
    async listSkillVersions(): Promise<SkillVersionRecord[]> {
      return structuredClone(skillVersions);
    },
    async getSkillVersion(skillId: string): Promise<SkillVersionRecord | null> {
      const version = skillVersions
        .filter((item) => item.skillId === skillId && item.status === "approved")
        .at(-1);
      return version ? structuredClone(version) : null;
    },
    async saveSkillVersion(version: SkillVersionRecord): Promise<SkillVersionRecord> {
      const index = skillVersions.findIndex(
        (item) => item.skillId === version.skillId && item.version === version.version,
      );
      if (index === -1) {
        skillVersions.push(structuredClone(version));
      } else if (version.version === "draft") {
        skillVersions[index] = structuredClone(version);
      } else {
        throw new ValidationFailureError(
          "Skill version already exists and approved versions are immutable",
          {
            skillId: version.skillId,
            version: version.version,
          },
        );
      }
      return structuredClone(version);
    },
    async deleteSkillVersion(skillId: string, version: string): Promise<void> {
      const index = skillVersions.findIndex(
        (item) => item.skillId === skillId && item.version === version,
      );
      if (index !== -1) {
        skillVersions.splice(index, 1);
      }
    },
    async setSkillStatus(skillId: string, status: SkillStatus): Promise<void> {
      const version = skillVersions.find((item) => item.skillId === skillId);
      if (!version) {
        return;
      }
      version.status = status;
      version.skill.skill.status = status;
    },
    async listEvidenceByIds(evidenceIds: string[]): Promise<EvidenceChunkRecord[]> {
      const idSet = new Set(evidenceIds);
      return structuredClone(evidence.filter((item) => idSet.has(item.id)));
    },
    async listEvidence(): Promise<EvidenceChunkRecord[]> {
      return structuredClone(evidence);
    },
  };
}
