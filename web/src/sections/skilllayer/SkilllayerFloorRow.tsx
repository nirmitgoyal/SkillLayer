"use client";

// Catalog-floor row for "Suggest Skills" (DR1/DR2/DR5/DR7/DR10).
// Presentational: state arrives via the SuggestionRow DTO; SWR/compose wiring lives
// in the parent (SkilllayerFloorGroup / SkilllayerSkillsPage). Lands alongside the
// legacy SkilllayerSuggestionRow; T16 swaps the floor to this and retires the old one.

import { Button, Text } from "@opal/components";
import {
  SvgSparkle,
  SvgRefreshCw,
  SvgLock,
  SvgEyeOff,
  SvgExternalLink,
} from "@opal/icons";
import { cn } from "@opal/utils";

import StatusPill from "@/sections/skilllayer/StatusPill";
import type {
  DisplayOnlyReason,
  SuggestionRow,
  SuggestionRowState,
} from "@/lib/trustPacket/suggestionFloor.interfaces";

// Rails appear ONLY on actionable/terminal states (DR10 — avoid AI-slop blacklist
// #8 "colored left-border on every card"). display_only + skeleton get NO rail.
const RAIL_BY_STATE: Partial<Record<SuggestionRowState, string>> = {
  grounded: "bg-status-success-05",
  grounding: "bg-status-info-05",
  stale: "bg-border-02",
  failed: "bg-status-error-05",
  already_generated: "bg-action-link-05",
};

// Pills carry visible text (DESIGN.md "never rely on color alone") + status tokens
// kept distinct from brand green (guardrail).
const PILL_BY_STATE: Record<
  SuggestionRowState,
  { label: string; srHint: string; className: string }
> = {
  grounded: {
    label: "Grounded",
    srHint: "Grounded from your evidence",
    className:
      "border-status-success-02 bg-status-success-00 text-status-success-05",
  },
  display_only: {
    label: "Spec preview",
    srHint: "Has evidence; generation for this skill type is coming soon",
    className: "border-border-02 bg-transparent text-text-03",
  },
  grounding: {
    label: "Grounding…",
    srHint: "Reading evidence now",
    className: "border-status-info-02 bg-status-info-00 text-status-info-05",
  },
  stale: {
    label: "Stale",
    srHint: "Previously grounded; evidence may have drifted",
    className: "border-border-02 bg-background-tint-02 text-text-03",
  },
  failed: {
    label: "Generation failed",
    srHint: "Generation failed — retry to try again",
    className: "border-status-error-02 bg-status-error-00 text-status-error-05",
  },
  already_generated: {
    label: "Already generated",
    srHint: "This skill is already in your Skills list above",
    className: "border-action-link-02 bg-action-link-00 text-action-link-05",
  },
  skeleton: {
    label: "Not grounded",
    srHint: "No evidence found in your connected sources yet",
    className: "border-border-02 bg-transparent text-text-02",
  },
};

const EVIDENCE_LABEL: Record<string, string> = {
  strong: "Strong evidence",
  moderate: "Some evidence",
  weak: "Thin evidence",
};

// display_only meta — distinct copy per reason (DX review T5), so the row never
// repeats the "Spec preview" pill with a vague "coming soon".
const DISPLAY_ONLY_META: Record<DisplayOnlyReason, string> = {
  action_spec_only: "Action skills are spec-only in v1",
  unsupported_structure: "Generation coming soon for this skill type",
};

// Long async work — set the expectation up front so the reviewer doesn't think
// it hung (DX review T7; generation is a multi-minute pipeline).
const GENERATE_WAIT_TOOLTIP =
  "Generation can take a few minutes — you can keep working.";

const SPEC_ONLY_LOCKLINE = "Reviewable spec — never runs or approves here.";

interface SkilllayerFloorRowProps {
  row: SuggestionRow;
  isGenerating: boolean;
  onGenerate: (candidateId: string) => void;
  onReground: (candidateId: string) => void;
  onHide: (slug: string) => void;
}

export default function SkilllayerFloorRow({
  row,
  isGenerating,
  onGenerate,
  onReground,
  onHide,
}: SkilllayerFloorRowProps) {
  const pill = PILL_BY_STATE[row.state];
  const rail = RAIL_BY_STATE[row.state];
  const isQuiet = row.state === "display_only" || row.state === "skeleton";
  const isAction = row.kind === "action";

  // DR2/DR7: Generate shows ONLY for a generatable decision row that is grounded.
  // Action skills are spec-only in v1 (no Generate). display_only never generates.
  const showGenerate =
    row.state === "grounded" && row.is_generatable && !isAction;
  const showReground = row.state === "stale" && row.candidate_id != null;
  // Failed generation is retryable via the same generate endpoint (DX review T1).
  const showRetry = row.state === "failed" && row.candidate_id != null;
  // Hide is allowed on every state except already_generated (don't hide real skills).
  const showHide = row.state !== "already_generated";

  return (
    <div
      className={cn(
        "relative flex items-start justify-between gap-4 overflow-hidden rounded-08 border p-4",
        isQuiet
          ? "border-dashed border-border-02 bg-background-tint-01"
          : "border-border-01 bg-background-tint-00",
        rail && "pl-5"
      )}
    >
      {rail && (
        <span
          aria-hidden="true"
          className={cn("absolute inset-y-0 left-0 w-[3px]", rail)}
        />
      )}

      <div className="flex min-w-0 flex-col gap-1.5">
        <div className="flex flex-wrap items-center gap-2">
          {/* Identity leads (DR1). Title links only when there's a candidate to open. */}
          {row.candidate_id ? (
            <Button
              prominence="tertiary"
              href={`/app/skills/candidates/${encodeURIComponent(row.candidate_id)}`}
            >
              {row.slug}
            </Button>
          ) : (
            <Text font="main-ui-action" color="text-04">
              {row.slug}
            </Text>
          )}

          {/* already_generated reuses the shipped StatusPill with the REAL readiness (DR5). */}
          {row.state === "already_generated" && row.generated_readiness ? (
            <StatusPill
              status={row.generated_readiness}
              publishState={row.generated_publish_state}
            />
          ) : (
            <span
              className={cn(
                "inline-flex max-w-full items-center rounded-04 border px-2 py-0.5",
                pill.className
              )}
            >
              <Text font="secondary-action" color="inherit">
                {pill.label}
              </Text>
              <span className="sr-only">{`: ${pill.srHint}`}</span>
            </span>
          )}
        </div>

        <Text as="p" font="secondary-body" color="text-03">
          {row.summary?.trim() ? row.summary : "No description yet."}
        </Text>

        {/* DR7: spec-only lockline on every action card. */}
        {isAction && (
          <span className="flex items-center gap-1.5">
            <SvgLock className="h-3 w-3 text-text-02" aria-hidden="true" />
            <Text font="secondary-action" color="text-03">
              {SPEC_ONLY_LOCKLINE}
            </Text>
          </span>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <RowMeta row={row} />
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2">
        {showGenerate && row.candidate_id && (
          <Button
            prominence="secondary"
            icon={SvgSparkle}
            disabled={isGenerating}
            onClick={() => onGenerate(row.candidate_id as string)}
            aria-label={`Generate ${row.slug}`}
            tooltip={GENERATE_WAIT_TOOLTIP}
          >
            {isGenerating ? "Generating..." : "Generate"}
          </Button>
        )}
        {showReground && row.candidate_id && (
          <Button
            prominence="secondary"
            icon={SvgRefreshCw}
            disabled={isGenerating}
            onClick={() => onReground(row.candidate_id as string)}
            aria-label={`Re-ground ${row.slug}`}
          >
            Re-ground
          </Button>
        )}
        {showRetry && row.candidate_id && (
          <Button
            prominence="secondary"
            icon={SvgRefreshCw}
            disabled={isGenerating}
            onClick={() => onGenerate(row.candidate_id as string)}
            aria-label={`Retry ${row.slug}`}
            tooltip={GENERATE_WAIT_TOOLTIP}
          >
            {isGenerating ? "Retrying..." : "Retry"}
          </Button>
        )}
        {/* DR5/T4: a generated skill is always reachable in-app; GitHub opens
            separately so the reviewer never loses the floor. */}
        {row.state === "already_generated" && (
          <Button
            prominence="tertiary"
            href={`/app/skills/${encodeURIComponent(row.slug)}`}
            aria-label={`View ${row.slug} in your Skills`}
          >
            View skill
          </Button>
        )}
        {/* DR5/T22: the GitHub link is READY-gated in the adapter — it only
            populates generated_skill_url once the skill is merged/READY, so this
            renders for merged skills only. Non-READY drafts keep the in-app
            "View skill" anchor above (→ detail page w/ the open-PR link). */}
        {row.state === "already_generated" && row.generated_skill_url && (
          <Button
            prominence="tertiary"
            href={row.generated_skill_url}
            target="_blank"
            rightIcon={SvgExternalLink}
            aria-label={`View skill ${row.slug} on GitHub`}
          >
            GitHub
          </Button>
        )}
        {showHide && (
          <Button
            prominence="tertiary"
            icon={SvgEyeOff}
            onClick={() => onHide(row.slug)}
            aria-label={`Hide ${row.slug} from this catalog`}
            tooltip="Hide from catalog"
          />
        )}
      </div>
    </div>
  );
}

function RowMeta({ row }: { row: SuggestionRow }) {
  if (row.state === "already_generated") {
    return (
      <Text font="secondary-action" color="text-03">
        In your Skills above
      </Text>
    );
  }
  if (row.state === "failed") {
    return (
      <span className="text-status-error-05">
        <Text font="secondary-action" color="inherit">
          {row.failure_reason ?? "Generation failed. Retry to try again."}
        </Text>
      </span>
    );
  }
  if (row.state === "grounding") {
    return (
      <Text font="secondary-action" color="text-03">
        Reading evidence from your sources… this can take a minute.
      </Text>
    );
  }
  if (row.state === "skeleton") {
    return (
      <Text font="secondary-action" color="text-03">
        No evidence found in your connected sources yet.
      </Text>
    );
  }
  // grounded / display_only / stale — show strength + counts where present.
  return (
    <>
      {row.evidence_strength && (
        <Text font="secondary-action" color="text-04">
          {EVIDENCE_LABEL[row.evidence_strength] ?? row.evidence_strength}
        </Text>
      )}
      {row.evidence_count != null && row.evidence_count > 0 && (
        <Text font="secondary-action" color="text-03">
          {`${row.evidence_count} ${row.evidence_count === 1 ? "doc" : "docs"}`}
        </Text>
      )}
      {/* T5: reason-specific copy; action skills already carry the lockline, so
          skip the meta there to avoid repeating the spec-only message. */}
      {row.state === "display_only" && row.kind !== "action" && (
        <Text font="secondary-action" color="text-03">
          {
            DISPLAY_ONLY_META[
              row.display_only_reason ?? "unsupported_structure"
            ]
          }
        </Text>
      )}
      {row.channels?.length ? (
        <Text font="secondary-action" color="text-03">
          {row.channels.join(", ")}
        </Text>
      ) : null}
    </>
  );
}
