export type SourceType = "slack" | "notion" | "gmail" | "linear";

export type SkillStatus = "draft" | "approved" | "stale" | "disabled";

export type EvidenceStatus = "current" | "conflicting" | "stale" | "deleted";

export type RiskLevel = "low" | "medium" | "high";

export type ReviewState =
  | "conflict_detected"
  | "stale"
  | "needs_owner"
  | "needs_evidence"
  | "ready_for_review";

export type ConflictResolution = "keep_doc_rule";

export type RetrievalStatus = "matched" | "fail_closed";

export type ActionVerdict = "pass" | "warn" | "block" | "needs_human";

export interface SourceRecord {
  id: string;
  type: SourceType;
  displayName: string;
  status: "connected" | "syncing" | "paused" | "error";
  scope: string[];
  objectCount: number;
  permissionsMode: "source_acl";
  lastSyncAt: string | null;
  rateLimitedUntil: string | null;
}

export interface ConnectorAccountRecord {
  id: string;
  source: SourceType;
  externalAccountId: string;
  externalAccountName: string;
  encryptedAccessToken: string;
  encryptedRefreshToken: string;
  scopes: string[];
  expiresAt: string;
  createdAt: string;
  updatedAt: string;
}

export interface SourceObjectRecord {
  id: string;
  sourceId: string;
  externalId: string;
  type: "message" | "document" | "email" | "ticket";
  url: string;
  title: string;
  author: string;
  createdAt: string;
  updatedAt: string;
  acl: string[];
  contentHash: string;
  rawSnapshotUri: string | null;
}

export interface EvidenceChunkRecord {
  id: string;
  sourceObjectId: string;
  sourceType: SourceType;
  sourceUrl: string;
  title: string;
  author: string;
  text: string;
  capturedAt: string;
  acl: string[];
  status: EvidenceStatus;
}

export interface OwnerRecord {
  name: string;
  team: string;
  contact: string;
}

export interface RequiredInputRecord {
  name: string;
  type: string;
  required: boolean;
  description: string;
}

export interface DecisionRuleRecord {
  id: string;
  if: string;
  then: string;
  rationale: string;
  risk_level: RiskLevel;
  evidence_ids: string[];
}

export interface ProcedureStepRecord {
  step: number;
  instruction: string;
  tool_allowed: string | null;
  evidence_ids: string[];
}

export interface SkillFile {
  skill: {
    id: string;
    title: string;
    domain: string;
    version: string;
    status: SkillStatus;
    owner: OwnerRecord;
    summary: string;
    scope: {
      applies_when: string[];
      does_not_apply_when: string[];
    };
    triggers: string[];
    required_inputs: RequiredInputRecord[];
    decision_rules: DecisionRuleRecord[];
    procedure: ProcedureStepRecord[];
    constraints: {
      do: string[];
      do_not: string[];
    };
    escalation: {
      required_when: string[];
      target: string;
      sla: string;
    };
    output_contract: {
      format: string;
      required_fields: string[];
    };
    allowed_tools: Array<{
      name: string;
      scope: string;
    }>;
    freshness: {
      review_interval_days: number;
      last_reviewed_at: string;
      expires_at: string;
    };
    tests: {
      positive: Array<{
        input: Record<string, unknown>;
        expected: Record<string, unknown>;
      }>;
      negative: Array<{
        input: Record<string, unknown>;
        expected_block_reason: string;
      }>;
    };
    evidence: Array<{
      id: string;
      source_type: SourceType | "google_drive" | "ticket" | "database" | "manual";
      source_url: string;
      title: string;
      author: string;
      captured_at: string;
      quote: string;
    }>;
    changelog: Array<{
      version: string;
      changed_at: string;
      changed_by: string;
      summary: string;
    }>;
  };
}

export interface SkillVersionRecord {
  id: string;
  skillId: string;
  version: string;
  status: SkillStatus;
  ownerId: string;
  compiledYamlUri: string;
  approvedAt: string | null;
  expiresAt: string | null;
  skill: SkillFile;
}

export interface SkillConflictRecord {
  id: string;
  skillId: string;
  docEvidenceId: string;
  slackEvidenceId: string;
  sourceOfTruth: SourceType;
  staleSource: SourceType;
  recommendedResolution: ConflictResolution;
  resolved: boolean;
  resolvedAt: string | null;
}

export interface ReviewItemRecord {
  id: string;
  title: string;
  reviewState: ReviewState;
  risk: RiskLevel;
  owner: string;
  skill: SkillFile;
  conflicts: SkillConflictRecord[];
  canApprove: boolean;
}

export interface IngestionResult {
  source: SourceType;
  objects: SourceObjectRecord[];
  evidence: EvidenceChunkRecord[];
  rateLimitedUntil: string | null;
}

export interface SyncJobRecord {
  id: string;
  sourceId: string | null;
  status: "started" | "completed" | "paused" | "error";
  startedAt: string;
  completedAt: string | null;
  objectsIndexed: number;
  message: string;
}

export interface RetrieveContextRequest {
  actor: {
    id: string;
    role: string;
    acl: string[];
  };
  task: string;
  context: Record<string, unknown>;
}

export interface RetrieveContextResponse {
  status: RetrievalStatus;
  failureReason: string | null;
  skill: {
    id: string;
    version: string;
    title: string;
    status: SkillStatus;
  } | null;
  matchScore: number;
  requiredInputsMissing: string[];
  citations: string[];
  aclDecision: "allowed" | "denied";
  actionGuidance: {
    verdict: ActionVerdict;
    reason: string;
    escalationTarget: string | null;
  };
}
