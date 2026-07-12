import { Text } from "@opal/components";
import { markdown } from "@opal/utils";

import type { CandidateSourceRow } from "@/lib/trustPacket/candidates";
import SourceCitePopover from "@/sections/skilllayer/SourceCitePopover";

interface BehaviorBlockProps {
  candidateId: string;
  behaviorMd: string;
  sources: CandidateSourceRow[];
}

export default function BehaviorBlock({
  candidateId,
  behaviorMd,
  sources,
}: BehaviorBlockProps) {
  return (
    <div className="flex min-w-0 flex-col gap-3 rounded-08 border-l-[3px] border-l-action-link-05 bg-background-tint-00 p-4">
      <div className="min-w-0 whitespace-pre-wrap break-words">
        <Text as="p" font="secondary-mono" color="text-04">
          {markdown(behaviorMd)}
        </Text>
      </div>
      {sources.length > 0 && (
        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
          {sources.map((source) => (
            <SourceCitePopover
              key={source.evidence_ref}
              candidateId={candidateId}
              source={source}
            />
          ))}
        </div>
      )}
    </div>
  );
}
