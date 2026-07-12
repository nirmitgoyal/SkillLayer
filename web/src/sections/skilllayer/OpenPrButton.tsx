"use client";

import { Button } from "@opal/components";
import { SvgExternalLink } from "@opal/icons";

import { getOpenPrAction } from "@/lib/trustPacket/status";
import type { TrustPacketProjection } from "@/lib/trustPacket/types";

interface OpenPrButtonProps {
  projection: TrustPacketProjection;
}

export default function OpenPrButton({ projection }: OpenPrButtonProps) {
  const action = getOpenPrAction(projection);
  const href = action.enabled ? action.href : undefined;

  if (!href) {
    return null;
  }

  return (
    <Button
      href={href}
      target="_blank"
      rightIcon={SvgExternalLink}
      size="md"
      prominence="secondary"
    >
      {action.label}
    </Button>
  );
}
