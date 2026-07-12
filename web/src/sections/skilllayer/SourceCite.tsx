import { Text } from "@opal/components";
import { cn } from "@opal/utils";

import type { CandidateSourceRow } from "@/lib/trustPacket/candidates";

interface SourceCiteProps {
  source: CandidateSourceRow;
  className?: string;
}

function citeLabel(source: CandidateSourceRow): string {
  const parts = [source.channel, source.date].filter(Boolean);
  return parts.length > 0 ? parts.join(" · ") : "source";
}

export default function SourceCite({ source, className }: SourceCiteProps) {
  const label = citeLabel(source);
  return (
    <span
      tabIndex={0}
      aria-label={`source: ${label}`}
      title={label}
      className={cn(
        "inline-flex max-w-full items-center gap-1 rounded-04 border px-1.5 py-0.5",
        "border-action-link-02 bg-action-link-00 text-action-link-05",
        className
      )}
    >
      <Text font="secondary-action" color="inherit" nowrap>
        {label}
      </Text>
    </span>
  );
}
