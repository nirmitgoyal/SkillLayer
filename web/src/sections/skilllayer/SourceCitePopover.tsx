"use client";

import { useEffect, useRef, useState } from "react";
import { Button, Popover, Text } from "@opal/components";
import { SvgShield } from "@opal/icons";

import type { CandidateSourceRow } from "@/lib/trustPacket/candidates";
import {
  remintSourcePreviewToken,
  useSourcePreview,
} from "@/lib/trustPacket/svc";
import SourceCite from "@/sections/skilllayer/SourceCite";

interface SourceCitePopoverProps {
  candidateId: string;
  source: CandidateSourceRow;
  className?: string;
}

function isExpiredError(error: unknown): boolean {
  if (typeof error !== "object" || error === null) {
    return false;
  }
  const status = (error as { status?: number }).status;
  const code = (error as { info?: { error_code?: string } }).info?.error_code;
  return status === 401 && code === "TOKEN_EXPIRED";
}

export default function SourceCitePopover({
  candidateId,
  source,
  className,
}: SourceCitePopoverProps) {
  const [open, setOpen] = useState(false);
  const [token, setToken] = useState<string | null>(source.preview_token);
  const [reminting, setReminting] = useState(false);
  const closeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  function cancelClose() {
    if (closeTimer.current !== null) {
      clearTimeout(closeTimer.current);
      closeTimer.current = null;
    }
  }

  function scheduleClose() {
    cancelClose();
    closeTimer.current = setTimeout(() => setOpen(false), 120);
  }

  // Clear any pending close timer when the component unmounts.
  useEffect(() => cancelClose, []);

  const { data, error, isLoading, mutate } = useSourcePreview(
    candidateId,
    source.evidence_ref,
    token,
    open
  );

  async function handleRefresh() {
    setReminting(true);
    try {
      const fresh = await remintSourcePreviewToken(
        candidateId,
        source.evidence_ref
      );
      setToken(fresh.token);
      await mutate();
    } catch {
      // Leave the error state; "Try again" path covers re-fetch.
    } finally {
      setReminting(false);
    }
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <span
          onMouseEnter={() => {
            cancelClose();
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onMouseLeave={scheduleClose}
        >
          <SourceCite source={source} className={className} />
        </span>
      </Popover.Trigger>
      <Popover.Content
        align="start"
        sideOffset={8}
        onMouseEnter={cancelClose}
        onMouseLeave={scheduleClose}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
        }}
      >
        <div className="w-[340px] p-3">
          {isLoading ? (
            <Text font="secondary-body" color="text-03">
              Loading source…
            </Text>
          ) : error ? (
            isExpiredError(error) ? (
              <div className="flex flex-col gap-2">
                <Text font="main-ui-action" color="text-04">
                  Source link expired
                </Text>
                <Text font="secondary-body" color="text-03">
                  Previews use a 24-hour signed link. The evidence is still
                  indexed and approved — refresh to view.
                </Text>
                <Button
                  prominence="secondary"
                  size="sm"
                  onClick={handleRefresh}
                  disabled={reminting}
                >
                  Refresh link
                </Button>
              </div>
            ) : (
              <div className="flex flex-col gap-2">
                <Text font="main-ui-action" color="text-04">
                  Couldn&apos;t load this source
                </Text>
                <Text font="secondary-body" color="text-03">
                  The cited evidence is still indexed and approved — only the
                  preview request failed.
                </Text>
                <Button
                  prominence="secondary"
                  size="sm"
                  onClick={() => {
                    void mutate();
                  }}
                >
                  Try again
                </Button>
              </div>
            )
          ) : data ? (
            <div className="flex flex-col gap-2">
              <div className="flex items-center justify-between gap-2">
                <Text font="main-ui-action" color="text-04">
                  {data.author ?? data.channel ?? "Source"}
                </Text>
                <span className="rounded-04 border border-border-02 px-1.5 py-0.5">
                  <Text font="secondary-action" color="text-03" nowrap>
                    {data.source_type}
                  </Text>
                </span>
              </div>
              {(data.channel || data.timestamp) && (
                <Text font="secondary-action" color="text-03">
                  {[data.channel, data.timestamp].filter(Boolean).join(" · ")}
                </Text>
              )}
              <div className="rounded-04 bg-background-tint-00 p-2">
                <Text font="secondary-body" color="text-04">
                  {data.quoted_message}
                </Text>
              </div>
              <div className="flex items-center gap-1">
                <SvgShield className="h-3 w-3 text-text-03" />
                <Text font="secondary-action" color="text-03">
                  Server-verified source · signed link, expires in 24h
                </Text>
              </div>
            </div>
          ) : null}
        </div>
      </Popover.Content>
    </Popover>
  );
}
