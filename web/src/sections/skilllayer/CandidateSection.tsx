"use client";

import type { ReactNode } from "react";
import { useState } from "react";
import { Text } from "@opal/components";
import { SvgChevronRight } from "@opal/icons";
import { cn } from "@opal/utils";

import StatusPill from "@/sections/skilllayer/StatusPill";
import type { ReadinessStatus } from "@/lib/trustPacket/types";

interface CandidateSectionProps {
  title: string;
  summary: string;
  statusPill?: ReadinessStatus;
  defaultOpen?: boolean;
  children: ReactNode;
}

export default function CandidateSection({
  title,
  summary,
  statusPill,
  defaultOpen = false,
  children,
}: CandidateSectionProps) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className="flex min-w-0 flex-col rounded-08 border border-border-01 bg-background-tint-00">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="flex min-w-0 items-center gap-3 px-4 py-3 text-left hover:bg-background-tint-03"
      >
        <SvgChevronRight
          aria-hidden
          className={cn(
            "h-4 w-4 shrink-0 text-text-03 transition-transform duration-150",
            open && "rotate-90"
          )}
        />
        <span className="min-w-0 flex-1">
          <Text font="main-ui-action" color="text-05">
            {title}
          </Text>
          {summary && (
            <span className="block min-w-0 truncate">
              <Text font="secondary-body" color="text-03" nowrap>
                {summary}
              </Text>
            </span>
          )}
        </span>
        {statusPill && <StatusPill status={statusPill} />}
      </button>
      {open && <div className="min-w-0 px-4 pb-4">{children}</div>}
    </section>
  );
}
