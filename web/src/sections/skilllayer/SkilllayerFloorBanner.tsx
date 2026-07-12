"use client";

// Single status banner for the "Suggest Skills" floor (DR3/T19).
// Exactly ONE spinner for the whole floor (no per-card motion); a compose/fetch
// failure reuses CandidateBanner with a retry. Termination is the caller's job:
// it stops driving `sweep.running` once the bounded settle window expires, so
// this never becomes an eternal spinner.

import { Text } from "@opal/components";
import { SvgLoader } from "@opal/icons";

import CandidateBanner from "@/sections/skilllayer/CandidateBanner";
import type {
  ComposeError,
  FloorSweepStatus,
} from "@/lib/trustPacket/suggestionFloor.interfaces";

interface SkilllayerFloorBannerProps {
  sweep: FloorSweepStatus;
  composeError: ComposeError | null;
  onRetry: () => void;
}

export default function SkilllayerFloorBanner({
  sweep,
  composeError,
  onRetry,
}: SkilllayerFloorBannerProps) {
  // A read-time compose failure takes precedence: the floor still renders from
  // whatever rows we have, but the reviewer needs the non-blocking retry path.
  if (composeError) {
    return (
      <CandidateBanner
        tier={composeError.recoverable ? "warning" : "error"}
        title="Couldn't load grounding"
        body={composeError.message}
        recoveryLabel="Retry"
        onRecover={onRetry}
      />
    );
  }

  if (!sweep.running) {
    return null;
  }

  return (
    <div className="flex items-center gap-2" role="status" aria-live="polite">
      <SvgLoader
        className="h-4 w-4 animate-spin text-text-03"
        aria-hidden="true"
      />
      <Text font="secondary-body" color="text-03">
        {`Grounding in progress — ${sweep.grounded_count} of ${sweep.total_count} grounded`}
      </Text>
    </div>
  );
}
