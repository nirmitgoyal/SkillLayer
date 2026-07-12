"use client";

// The composed "Suggest Skills" floor (WIRE/T19/T23/T24).
//
// Owns the floor SWR + read-time compose into the view-model, the grounding
// banner, hide/unhide with an undo affordance, the first-run trust framing, and
// the empty/all-hidden states. The page hands it the selected business types,
// the settle flag, and the generate/re-ground handlers (which both route to the
// candidate generate endpoint). The floor never approves, imports, or executes —
// it is a reviewer surface only.

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Button, Text } from "@opal/components";

import { toast } from "@/hooks/useToast";
import { trustPacketErrorDetail } from "@/lib/trustPacket/errors";
import { composeFloorViewModel } from "@/lib/trustPacket/floorViewModel";
import {
  hideSuggestion,
  unhideSuggestion,
  useSuggestionFloor,
} from "@/lib/trustPacket/suggestionFloor.svc";
import { useTrustPacketSkills } from "@/lib/trustPacket/svc";
import type {
  BusinessType,
  SuggestionFloorWire,
} from "@/lib/trustPacket/suggestionFloor.interfaces";
import type { TrustPacketSkillIndexItem } from "@/lib/trustPacket/types";
import CandidateBanner from "@/sections/skilllayer/CandidateBanner";
import CandidateTrustScaffolding from "@/sections/skilllayer/CandidateTrustScaffolding";
import SkilllayerFloorBanner from "@/sections/skilllayer/SkilllayerFloorBanner";
import SkilllayerFloorGroup from "@/sections/skilllayer/SkilllayerFloorGroup";
import SkilllayerHiddenRow from "@/sections/skilllayer/SkilllayerHiddenRow";

// Mirror the skills-index poll cadence (SkilllayerSkillsPage owns the canonical
// constant; redeclared here to avoid a page↔floor import cycle).
const FLOOR_POLL_INTERVAL_MS = 8000;
const UNDO_VISIBLE_MS = 8000;

// DR8/T24: the floor's day-one job is to build trust, not read as broken — the
// "nothing is missing" framing is a persistent subtitle, not just a grounding
// message.
const FLOOR_SUBTITLE =
  "This list is complete — nothing is missing; cards fill in as we find evidence.";

// The admin page that owns Slack connector setup; the banner only routes there.
export const SLACK_CONNECT_PATH = "/admin/connectors/slack";

interface SkilllayerFloorProps {
  businessTypes: BusinessType[];
  /** True while the page is in the bounded post-"Suggest Skills" settle window. */
  settling: boolean;
  generatingId: string | null;
  onGenerate: (candidateId: string) => void;
  onReground: (candidateId: string) => void;
}

export default function SkilllayerFloor({
  businessTypes,
  settling,
  generatingId,
  onGenerate,
  onReground,
}: SkilllayerFloorProps) {
  const router = useRouter();
  const [undoSlug, setUndoSlug] = useState<string | null>(null);
  const undoTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Poll while settling or any row is still grounding; stop (0) otherwise so the
  // floor never polls — or spins — indefinitely (T19 termination).
  const refreshInterval = useCallback(
    (latest: SuggestionFloorWire | undefined): number =>
      settling || (latest?.rows ?? []).some((row) => row.state === "grounding")
        ? FLOOR_POLL_INTERVAL_MS
        : 0,
    [settling]
  );

  const { data, error, mutate } = useSuggestionFloor(
    businessTypes,
    refreshInterval
  );
  const { data: skillsData } = useTrustPacketSkills();

  const skillsBySlug = useMemo(() => {
    const map = new Map<string, TrustPacketSkillIndexItem>();
    for (const skill of skillsData?.skills ?? []) {
      map.set(skill.skill_slug, skill);
    }
    return map;
  }, [skillsData]);

  const floor = useMemo(() => {
    if (!data) {
      return null;
    }
    return composeFloorViewModel(data, skillsBySlug, { settling });
  }, [data, skillsBySlug, settling]);

  useEffect(() => {
    return () => {
      if (undoTimerRef.current) {
        clearTimeout(undoTimerRef.current);
      }
    };
  }, []);

  const handleHide = useCallback(
    async (slug: string): Promise<void> => {
      // Only the hide POST decides success/failure copy; a follow-up revalidation
      // failure must not masquerade as a failed hide (the POST already persisted).
      try {
        await hideSuggestion(slug);
      } catch (hideError: unknown) {
        toast.error(
          trustPacketErrorDetail(hideError, "Could not hide this suggestion.")
        );
        return;
      }
      setUndoSlug(slug);
      if (undoTimerRef.current) {
        clearTimeout(undoTimerRef.current);
      }
      undoTimerRef.current = setTimeout(
        () => setUndoSlug(null),
        UNDO_VISIBLE_MS
      );
      // A stale floor self-heals on the next poll, so a revalidation blip is silent.
      try {
        await mutate();
      } catch {
        /* next poll reconciles */
      }
    },
    [mutate]
  );

  const handleUnhide = useCallback(
    async (slug: string): Promise<void> => {
      try {
        await unhideSuggestion(slug);
      } catch (unhideError: unknown) {
        toast.error(
          trustPacketErrorDetail(
            unhideError,
            "Could not restore this suggestion."
          )
        );
        return;
      }
      // Clear the floating undo only after the unhide actually succeeded, so a
      // failed unhide keeps the affordance the reviewer was looking at.
      if (undoSlug === slug) {
        setUndoSlug(null);
      }
      try {
        await mutate();
      } catch {
        /* next poll reconciles */
      }
    },
    [mutate, undoSlug]
  );

  // Auth/permission failures aren't retryable — surface them in the banner's
  // error tier (role=alert) rather than the soft warning tier with a no-op retry.
  // Duck-type the status (not `instanceof FetchError`): transpiled Error
  // subclasses break instanceof, which is why the fetcher's own retry guard
  // reads `.status` too.
  const errorStatus =
    error != null && typeof error === "object" && "status" in error
      ? (error as { status?: unknown }).status
      : undefined;
  const composeError =
    error != null
      ? {
          message: trustPacketErrorDetail(
            error,
            "Couldn't load grounding for this catalog."
          ),
          recoverable: !(errorStatus === 401 || errorStatus === 403),
        }
      : null;

  // Empty selection is the page's concern (it shows the picker / blocked panel).
  if (businessTypes.length === 0) {
    return null;
  }

  // First load with no data and no error: a quiet placeholder, not a spinner the
  // banner would otherwise own.
  if (!floor && !composeError) {
    return (
      <section className="flex min-h-32 items-center rounded-08 border border-border-01 bg-background-tint-00 p-6">
        <Text font="main-ui-body" color="text-03">
          Loading suggestions…
        </Text>
      </section>
    );
  }

  const rows = floor?.rows ?? [];
  const hiddenSlugs = floor?.hidden_slugs ?? [];
  const sweep = floor?.sweep ?? {
    running: false,
    grounded_count: 0,
    total_count: 0,
    failure: null,
  };
  const decisionRows = rows.filter((row) => row.kind === "decision");
  const actionRows = rows.filter((row) => row.kind === "action");
  const allHidden = rows.length === 0 && hiddenSlugs.length > 0;

  return (
    <section className="flex flex-col gap-4">
      <CandidateTrustScaffolding />

      {floor?.slack_connected === false && (
        <CandidateBanner
          tier="warning"
          title="Connect Slack to get skill suggestions"
          body="Suggestions are mined from your Slack workspace. Connect Slack and let it index, then run Suggest Skills."
          recoveryLabel="Connect Slack"
          onRecover={() => router.push(SLACK_CONNECT_PATH)}
        />
      )}

      <SkilllayerFloorBanner
        sweep={sweep}
        composeError={composeError}
        onRetry={() => {
          void mutate();
        }}
      />

      {(rows.length > 0 || allHidden) && (
        <div className="flex flex-col gap-1">
          <Text as="h2" font="main-ui-action" color="text-05">
            Catalog checklist
          </Text>
          <Text as="p" font="secondary-body" color="text-03">
            {FLOOR_SUBTITLE}
          </Text>
        </div>
      )}

      {allHidden && (
        <Text as="p" font="secondary-body" color="text-03">
          All catalog skills are hidden — show them again below.
        </Text>
      )}

      <SkilllayerFloorGroup
        kind="decision"
        rows={decisionRows}
        generatingId={generatingId}
        onGenerate={onGenerate}
        onReground={onReground}
        onHide={(slug) => {
          void handleHide(slug);
        }}
      />
      <SkilllayerFloorGroup
        kind="action"
        rows={actionRows}
        generatingId={generatingId}
        onGenerate={onGenerate}
        onReground={onReground}
        onHide={(slug) => {
          void handleHide(slug);
        }}
      />

      <SkilllayerHiddenRow
        hiddenSlugs={hiddenSlugs}
        onUnhide={(slug) => {
          void handleUnhide(slug);
        }}
      />

      {undoSlug && (
        <div
          role="status"
          className="fixed bottom-6 left-1/2 z-50 flex -translate-x-1/2 items-center gap-3 rounded-08 border border-border-02 bg-background-neutral-00 px-4 py-2 shadow-md"
        >
          <Text font="main-ui-body" color="text-04">
            {`Hid ${undoSlug} from this catalog`}
          </Text>
          <Button
            prominence="secondary"
            size="sm"
            onClick={() => {
              void handleUnhide(undoSlug);
            }}
          >
            Undo
          </Button>
        </div>
      )}
    </section>
  );
}
