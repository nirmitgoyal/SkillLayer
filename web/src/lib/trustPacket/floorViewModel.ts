// Floor view-model adapter (WIRE/T19/T22/T26).
//
// The backend (#259) returns a LEAN floor: `SuggestionFloorWire` with lean rows
// (slug/title/kind/summary/state/is_generatable/candidate_id/confidence/
// evidence_count) + catalog_version + hidden_slugs. The floor components were
// built against a richer `SuggestionRow`. This pure adapter bridges the two
// client-side — no server change:
//   - confidence (float) → evidence_strength bucket label (M3/T26)
//   - already_generated rows → slug-reconciled against the skills index for the
//     real readiness + a READY-gated GitHub URL (DR5/T22)
//   - sweep status derived from row states + the bounded-poll settle flag (DR3)
//
// Keep these functions pure (no React, no fetch) so they unit-test in isolation.

import { ReadinessStatus } from "@/lib/trustPacket/types";
import type { TrustPacketSkillIndexItem } from "@/lib/trustPacket/types";
import type {
  EvidenceStrength,
  FloorSweepStatus,
  SuggestionFloor,
  SuggestionFloorWire,
  SuggestionRow,
  SuggestionRowWire,
} from "@/lib/trustPacket/suggestionFloor.interfaces";

// Frontend presentation buckets for the mined confidence score (M3). The
// backend exposes raw `confidence`; the floor shows a coarse strength label so
// the reviewer reads "Strong/Some/Thin evidence" instead of a false-precision %.
const STRONG_THRESHOLD = 0.75;
const MODERATE_THRESHOLD = 0.45;

export function confidenceToEvidenceStrength(
  confidence: number | null
): EvidenceStrength | null {
  if (confidence == null || confidence <= 0) {
    return null;
  }
  if (confidence >= STRONG_THRESHOLD) {
    return "strong";
  }
  if (confidence >= MODERATE_THRESHOLD) {
    return "moderate";
  }
  return "weak";
}

// States that count as "grounded" for the progress banner: a slug is covered
// once it has a current candidate or an already-generated skill.
const GROUNDED_STATES: ReadonlySet<SuggestionRowWire["state"]> = new Set<
  SuggestionRowWire["state"]
>(["grounded", "already_generated"]);

/**
 * Derive the grounding banner status from row states + the settle window.
 * `running` stays true while the page is in the bounded post-"Suggest Skills"
 * settle window OR any row is still mid-grounding — so the banner terminates
 * (caller flips `settling` false after the window) instead of spinning forever.
 * No server `failure` field exists; quarantine surfaces via the compose error.
 */
export function deriveSweep(
  rows: readonly SuggestionRowWire[],
  opts: { settling: boolean }
): FloorSweepStatus {
  const groundedCount = rows.filter((row) =>
    GROUNDED_STATES.has(row.state)
  ).length;
  const anyGrounding = rows.some((row) => row.state === "grounding");
  return {
    running: opts.settling || anyGrounding,
    grounded_count: groundedCount,
    total_count: rows.length,
    failure: null,
  };
}

function enrichRow(
  wire: SuggestionRowWire,
  skillsBySlug: Map<string, TrustPacketSkillIndexItem>
): SuggestionRow {
  const generated =
    wire.state === "already_generated"
      ? skillsBySlug.get(wire.slug)
      : undefined;

  // DR5/T22: the floor's GitHub link is READY-gated — a generated skill is
  // reachable on GitHub only once it is merged/READY; a non-READY draft keeps
  // its always-present in-app "View skill" anchor (→ the skill detail page,
  // which carries the open-PR link), so it is never an in-app dead-end. This
  // gate is deliberate and overrides the earlier T4 "link any URL" note.
  const generatedReadiness = generated?.readiness ?? null;
  const generatedSkillUrl =
    generated?.readiness === ReadinessStatus.READY ? generated.pr_url : null;
  // Carry publish_state through so the row's StatusPill matches the skills index
  // (e.g. a merged skill reads "Ready to use", not the generic "Ready") (bug_009).
  const generatedPublishState = generated?.publish_state ?? null;

  // DX review T5: distinguish a deliberate v1 action spec from a not-yet-supported
  // decision structure so the row's "coming soon" copy is specific.
  const displayOnlyReason =
    wire.state === "display_only"
      ? wire.kind === "action"
        ? "action_spec_only"
        : "unsupported_structure"
      : null;

  return {
    slug: wire.slug,
    title: wire.title,
    kind: wire.kind,
    state: wire.state,
    summary: wire.summary,
    candidate_id: wire.candidate_id,
    evidence_strength: confidenceToEvidenceStrength(wire.confidence),
    evidence_count: wire.evidence_count,
    is_generatable: wire.is_generatable,
    display_only_reason: displayOnlyReason,
    generated_readiness: generatedReadiness,
    generated_skill_url: generatedSkillUrl,
    generated_publish_state: generatedPublishState,
  };
}

/**
 * Compose the client floor view-model from the lean wire payload, the skills
 * index (for already_generated slug-reconcile), and the settle flag. Pure.
 */
export function composeFloorViewModel(
  wire: SuggestionFloorWire,
  skillsBySlug: Map<string, TrustPacketSkillIndexItem>,
  opts: { settling: boolean }
): SuggestionFloor {
  return {
    rows: wire.rows.map((row) => enrichRow(row, skillsBySlug)),
    catalog_version: wire.catalog_version,
    hidden_slugs: wire.hidden_slugs,
    // Fail-open: only an explicit false engages the connect-Slack gate.
    slack_connected: wire.slack_connected !== false,
    sweep: deriveSweep(wire.rows, opts),
    compose_error: null,
  };
}
