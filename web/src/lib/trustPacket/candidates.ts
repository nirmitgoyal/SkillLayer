import type { ReadinessStatus } from "@/lib/trustPacket/types";

export enum CandidateSkillStatus {
  DETECTED = "detected",
  // Phase 18: a re-detected cluster that materially contradicts a published
  // skill. A second rank-0 entry state parallel to DETECTED — its only
  // forward move is PENDING_GENERATION (same readiness "draft" on the wire).
  DRIFT_DETECTED = "drift_detected",
  PENDING_GENERATION = "pending_generation",
  PENDING_PR = "pending_pr",
  OPENED = "opened",
  FAILED = "failed",
}

export interface CandidateSourceRow {
  author: string | null;
  channel: string | null;
  date: string | null;
  approval_state: string;
  evidence_ref: string;
  changed_at: string | null;
  preview_token: string | null;
  preview_token_expires_at: string | null;
}

export interface SourcePreview {
  author: string | null;
  channel: string | null;
  source_type: string;
  timestamp: string | null;
  quoted_message: string;
  permalink: string | null;
}

export enum CandidateDismissReason {
  IRRELEVANT = "irrelevant",
  DUPLICATE = "duplicate",
  WRONG_POLICY = "wrong_policy",
  CONFLICTING_EVIDENCE = "conflicting_evidence",
  GOOD_BUT_DEFERRED = "good_but_deferred",
  OFF_DOMAIN = "off_domain",
}

export interface CandidateTestSummary {
  pass_count: number;
  fail_count: number;
  edge_cases: number;
  rows: Record<string, unknown>[];
}

export interface CandidateRuntimeComparison {
  existing_skill: string | null;
  similarity_pct: number | null;
}

export interface CandidateCostSummary {
  generate_usd: number | null;
  est_monthly_usd: number | null;
  per_call_usd: number | null;
}

export interface CandidateConflictPair {
  claim_a: string;
  claim_b: string;
}

export interface CandidateReviewProjection {
  id: string;
  name: string;
  status: ReadinessStatus;
  candidate_status: CandidateSkillStatus;
  blockers: string[];
  source_snapshot_hash: string | null;
  run_id: string | null;
  last_refreshed: string;
  behavior_md: string;
  sources: CandidateSourceRow[];
  tests: CandidateTestSummary;
  runtime: CandidateRuntimeComparison;
  cost: CandidateCostSummary | null;
  conflicts: CandidateConflictPair[];
  pr_url: string | null;
}

export interface PlaygroundRunRequest {
  input: Record<string, unknown>;
}

export interface PlaygroundRunResult {
  verdict: string;
  summary: string;
  reasoning: string;
  grounded_source_count: number;
}
