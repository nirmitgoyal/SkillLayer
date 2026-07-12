"use client";

import { Text } from "@opal/components";

import type { TrustPacketProjection } from "@/lib/trustPacket/types";
import OpenPrButton from "@/sections/skilllayer/OpenPrButton";
import StatusPill from "@/sections/skilllayer/StatusPill";

interface SkilllayerReviewStatusHeaderProps {
  projection: TrustPacketProjection;
}

export default function SkilllayerReviewStatusHeader({
  projection,
}: SkilllayerReviewStatusHeaderProps) {
  return (
    <section className="flex min-w-0 flex-col gap-4 rounded-08 border border-border-01 bg-background-tint-00 p-4 md:flex-row md:items-start md:justify-between">
      <div className="flex min-w-0 flex-col gap-2">
        <Text as="h2" font="heading-h3" color="text-04">
          Status
        </Text>
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <StatusPill status={projection.readiness} />
        </div>
      </div>

      <OpenPrButton projection={projection} />
    </section>
  );
}
