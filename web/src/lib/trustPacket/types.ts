import type { CandidateSkillStatus } from "@/lib/trustPacket/candidates";

export enum ReadinessStatus {
  PERMISSION_DENIED = "permission_denied",
  VALIDATION_FAILED = "validation_failed",
  NEEDS_SOURCE = "needs_source",
  SOURCE_CONFLICT = "source_conflict",
  BLOCKED = "blocked",
  STALE = "stale",
  CI_PENDING = "ci_pending",
  GENERATION_IN_PROGRESS = "generation_in_progress",
  DRAFT = "draft",
  READY = "ready",
}

export enum ProjectionCheckStatus {
  PASSED = "passed",
  FAILED = "failed",
  PENDING = "pending",
  STALE = "stale",
  UNAVAILABLE = "unavailable",
}

export enum ProjectionFreshnessStatus {
  FRESH = "fresh",
  STALE = "stale",
  GITHUB_UNAVAILABLE = "github_unavailable",
}

export type TrustPacketProjectionKind = "artifact" | "lifecycle";

export type GitHubPublishState =
  | "created"
  | "updated"
  | "stale_head"
  | "check_stale"
  | "locked"
  | "unsafe_pr_url"
  | "permission_denied"
  | "app_uninstalled"
  | "actions_disabled"
  | "rate_limited"
  | "pr_closed"
  | "pr_merged"
  | "branch_deleted"
  | "repo_moved"
  | "pr_inaccessible";

export interface TrustPacketSkillIndexItem {
  skill_slug: string;
  source_bundle_hash: string | null;
  run_id: string | null;
  readiness: ReadinessStatus;
  pr_url: string | null;
  publish_state?: GitHubPublishState | null;
  last_refreshed_at: string;
  stale_after: string;
  blocker_count: number;
  ui_copy: string;
}

export interface TrustPacketSkillIndexResponse {
  skills: TrustPacketSkillIndexItem[];
}

export interface TrustPacketProjectionPrState {
  url: string | null;
  is_safe_url: boolean;
  skill_directory_url: string;
  head_sha: string | null;
  validated_head_sha: string | null;
  publish_state: GitHubPublishState;
  check_status: ProjectionCheckStatus;
}

export interface TrustPacketProjectionFreshness {
  status: ProjectionFreshnessStatus;
  last_refreshed_at: string;
  stale_after: string;
  etag: string;
}

export interface ClaimEvidenceTestProjectionRow {
  claim_id: string;
  claim_text: string;
  evidence_count: number;
  test_count: number;
  blocker_count: number;
  status: ReadinessStatus;
  blocker_messages: string[];
}

export interface TrustPacketDirectoryEntry {
  path: string;
  entry_type: "directory" | "file";
}

export interface ScanFinding {
  rule_id: string;
  severity: string;
  message: string;
  line: number;
}

export interface ScanVerdict {
  status: "passed" | "flagged" | "error";
  findings: ScanFinding[];
}

export interface EgressSummary {
  action: string;
  reversible: boolean;
  allowed_hosts: string[];
  allowed_endpoints: string[];
  required_env_vars: string[];
  required_scopes: string[];
}

export interface ScriptArtifact {
  path: string;
  language: string;
  body: string;
}

export interface TrustPacketProjection {
  projection_kind: "artifact";
  skill_slug: string;
  skill_description: string | null;
  directory_entries: TrustPacketDirectoryEntry[];
  source_bundle_hash: string;
  run_id: string | null;
  readiness: ReadinessStatus;
  is_ready: boolean;
  ui_copy: string;
  ready_blockers: string[];
  runtime_locked: boolean;
  runtime_import_eligible: boolean;
  runtime_gate_id: string | null;
  runtime_lock_copy: string;
  pr: TrustPacketProjectionPrState;
  freshness: TrustPacketProjectionFreshness;
  approved_source_count: number;
  claim_count: number;
  test_count: number;
  blocker_count: number;
  runtime_profiles: string[];
  claim_evidence_test_rows: ClaimEvidenceTestProjectionRow[];
  script_artifacts?: ScriptArtifact[];
  capability_manifest?: Record<string, unknown> | null;
  scan_verdict?: ScanVerdict | null;
  egress_summary?: EgressSummary | null;
}

export interface TrustPacketLifecycleProjection {
  projection_kind: "lifecycle";
  skill_slug: string;
  source_bundle_hash: string;
  run_id: string;
  readiness: ReadinessStatus;
  is_ready: false;
  ui_copy: string;
  ready_blockers: string[];
  pr_url: string | null;
  generation_status: string;
  runtime_locked: true;
  runtime_import_eligible: false;
  runtime_gate_id: null;
  runtime_lock_copy: string;
  last_refreshed_at: string;
  stale_after: string;
}

export type TrustPacketProjectionResponse =
  | TrustPacketProjection
  | TrustPacketLifecycleProjection;

export interface OpenPrAction {
  enabled: boolean;
  href: string | null;
  label: "View skill";
  reason: string;
}

export interface TrustPacketCandidateIndexItem {
  id: string;
  title: string;
  skill_slug: string;
  skill_summary: string;
  confidence: number;
  status: CandidateSkillStatus;
  readiness: ReadinessStatus;
  evidence_count: number;
  channel_name: string | null;
  detected_at: string;
  pr_url: string | null;
  dismissed: boolean;
}

export interface TrustPacketCandidateIndexResponse {
  candidates: TrustPacketCandidateIndexItem[];
}
