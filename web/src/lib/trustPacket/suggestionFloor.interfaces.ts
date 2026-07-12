// Vertical-catalog "Suggest Skills" floor — shared types.
// Design provenance: DR1–DR10 in nirmit-main-design-20260620 + floor-wireframe-v2.
// Presentational scaffolds (SkilllayerFloorRow/Group/BusinessTypePicker) consume
// these; the read-time compose endpoint (T3/T19) produces SuggestionFloor.

import type {
  GitHubPublishState,
  ReadinessStatus,
} from "@/lib/trustPacket/types";

/**
 * One row of the deterministic catalog floor. The floor is composed read-time as
 * CATALOG[business_type] LEFT JOIN candidate_skills by slug (eng decision #1), so a
 * row may have NO candidate_id (skeleton / display-only) — render those id-less:
 * no detail link, no generate (codex C2 / DR1).
 */
export interface SuggestionRow {
  slug: string;
  title: string;
  /** decision skills can ground+generate; action skills are spec-only (DR7). */
  kind: CatalogSkillKind;
  state: SuggestionRowState;
  summary: string;
  /** Present only for rows backed by a candidate_skills row. */
  candidate_id?: string | null;
  /** Deterministic evidence_strength() bucket — drives the label (M3), NOT membership. */
  evidence_strength?: EvidenceStrength | null;
  /** Distinct evidence-doc count, for the meta line. */
  evidence_count?: number | null;
  /** e.g. ["#support", "#returns"] — reviewer context, not approval evidence. */
  channels?: string[] | null;
  updated_at?: string | null;
  /**
   * True only when the catalog entry's structure is generatable today
   * (SUPPORTED_STRUCTURE_REFERENCE_SLUG === "refund_eligibility"). DR2 / eng finding 4.
   * has evidence + not generatable → display_only ("Spec preview", no Generate).
   */
  is_generatable: boolean;
  /**
   * display_only rows: WHY generation is unavailable (DX review T5). Lets the row
   * state a deliberate v1 action-skill spec apart from a not-yet-supported
   * decision structure, instead of one ambiguous "coming soon".
   */
  display_only_reason?: DisplayOnlyReason | null;
  /** already_generated rows: the real readiness of the generated skill (DR5). */
  generated_readiness?: ReadinessStatus | null;
  /**
   * already_generated rows: the GitHub publish state of the generated skill
   * (e.g. "pr_merged"), threaded so the row's StatusPill matches the skills
   * index ("Ready to use" for a merged skill, not the generic "Ready").
   */
  generated_publish_state?: GitHubPublishState | null;
  /**
   * already_generated rows: the GitHub URL for the generated skill, set by the
   * adapter ONLY once the skill is READY/merged (DR5/T22 READY-gate). A non-READY
   * draft is reached via the always-present in-app "View skill" anchor (→ the
   * skill detail page, which carries the open-PR link), so it is never a dead-end.
   */
  generated_skill_url?: string | null;
  /** failed rows: why generation failed, surfaced in the row (DX review T1). */
  failure_reason?: string | null;
}

export type CatalogSkillKind = "decision" | "action";

/**
 * Mirror of the server-side BusinessType enum (CEO 3A, server-only, admin-gated).
 * v1 ships e-commerce; saas/fintech are catalog sketches; eng_support is grounded
 * against engineering + customer-support Slack evidence. Reader tolerates
 * empty/legacy/unknown → treat as unset → block the button (eng finding 8).
 */
export type BusinessType = "ecommerce" | "saas" | "fintech" | "eng_support";

/**
 * The card states (DR1/DR2). Precedence when a row qualifies for several
 * (codex C6): already_generated > grounding > failed > stale > grounded >
 * display_only > skeleton. Resolved server-side; the row arrives in exactly
 * one state. `failed` = a prior generation attempt failed and is retryable
 * (DX review T1) — the floor must never leave a failed generate as a silent
 * stuck "Generating…".
 */
export type SuggestionRowState =
  | "grounded"
  | "display_only"
  | "grounding"
  | "stale"
  | "failed"
  | "already_generated"
  | "skeleton";

export type EvidenceStrength = "strong" | "moderate" | "weak";

/** Why a display_only row can't be generated yet (DX review T5). */
export type DisplayOnlyReason = "action_spec_only" | "unsupported_structure";

/** Server sweep status on the compose response — drives the banner + grounding pills (DR3). */
export interface FloorSweepStatus {
  running: boolean;
  grounded_count: number;
  total_count: number;
  /** Set when a channel's fill failed/quarantined — drives the CandidateBanner failure path. */
  failure?: { channels: string[]; message: string } | null;
}

/**
 * Read-time compose/fetch failure for the whole floor (DX review T1). When set,
 * the page must render an error+retry banner instead of a silently empty floor.
 * NOT a wire field — derived client-side from the floor SWR error.
 */
export interface ComposeError {
  message: string;
  /** true → a Retry/refresh may succeed; false → needs config or support. */
  recoverable: boolean;
}

/**
 * The client floor view-model the page renders. Composed by
 * `composeFloorViewModel()` from the lean wire payload (`SuggestionFloorWire`)
 * plus the skills index (for already_generated slug-reconcile, DR5) and the
 * bounded-poll settle flag. `rows` are enriched `SuggestionRow`s; `sweep` and
 * `compose_error` are DERIVED client-side (the backend has no sweep/error field).
 */
export interface SuggestionFloor {
  rows: SuggestionRow[];
  /** Catalog version backing this floor (wire field). */
  catalog_version: string;
  hidden_slugs: string[];
  /** Fail-open: false only when the server explicitly said so. Gates the floor banner + Suggest button. */
  slack_connected: boolean;
  /** Derived from row states + the settle window (DR3) — not a wire field. */
  sweep: FloorSweepStatus;
  /** Derived from the floor SWR error (DX review T1) — not a wire field. */
  compose_error: ComposeError | null;
}

// ── Wire shapes (exactly what the backend #259 endpoints return) ──────────────
// The compose endpoint returns the lean `SuggestionFloorWire`; the client
// enriches it into `SuggestionFloor` above. Keep these byte-exact with
// backend/onyx/skills/trust_packet/compose.py.

/** One row as returned by GET /trust-packet/suggestions (the lean wire row). */
export interface SuggestionRowWire {
  slug: string;
  title: string;
  kind: CatalogSkillKind;
  summary: string;
  state: SuggestionRowState;
  is_generatable: boolean;
  /** None for id-less rows (skeleton / display_only / pure-catalog already_*). */
  candidate_id: string | null;
  /** Mined confidence; bucketed client-side into evidence_strength (M3/T26). */
  confidence: number | null;
  evidence_count: number;
}

/** The whole floor payload as returned by GET /trust-packet/suggestions. */
export interface SuggestionFloorWire {
  rows: SuggestionRowWire[];
  catalog_version: string;
  hidden_slugs: string[];
  /**
   * Tenant has at least one Slack connector (discovery mines Slack evidence
   * only). Optional: payloads from older servers omit it - the adapter treats
   * missing as connected (fail-open).
   */
  slack_connected?: boolean;
}

/** GET/PUT /trust-packet/business-types response (and PUT request) body. */
export interface BusinessTypeSelection {
  business_types: BusinessType[];
}

/** POST /trust-packet/suggestions/{slug}/hide|unhide response. */
export interface HiddenSlugsResponse {
  hidden_slugs: string[];
}
