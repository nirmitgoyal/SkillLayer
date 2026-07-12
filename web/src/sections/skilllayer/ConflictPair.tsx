import { Text } from "@opal/components";

import type { CandidateConflictPair } from "@/lib/trustPacket/candidates";

interface ConflictPairProps {
  conflict: CandidateConflictPair;
}

export default function ConflictPair({ conflict }: ConflictPairProps) {
  return (
    <div className="grid min-w-0 gap-3 md:grid-cols-2">
      <div className="min-w-0 break-words rounded-08 border-l-[3px] border-l-status-warning-05 bg-background-neutral-01 p-3">
        <Text as="p" font="secondary-body" color="text-04">
          {conflict.claim_a}
        </Text>
      </div>
      <div className="min-w-0 break-words rounded-08 border-l-[3px] border-l-action-link-05 bg-background-neutral-01 p-3">
        <Text as="p" font="secondary-body" color="text-04">
          {conflict.claim_b}
        </Text>
      </div>
    </div>
  );
}
