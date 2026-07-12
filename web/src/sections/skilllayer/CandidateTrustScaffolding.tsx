"use client";

import { useEffect, useState } from "react";
import { Button, Text } from "@opal/components";
import { SvgX } from "@opal/icons";

import {
  CANDIDATE_TRUST_TERMS,
  dismissCandidateScaffolding,
  isCandidateScaffoldingDismissed,
} from "@/lib/trustPacket/candidateStatus";

export default function CandidateTrustScaffolding() {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    setVisible(!isCandidateScaffoldingDismissed());
  }, []);

  if (!visible) {
    return null;
  }

  return (
    <section
      role="note"
      aria-label="How to read this candidate"
      className="flex min-w-0 flex-col gap-2 rounded-08 border border-border-02 bg-background-tint-02 p-4"
    >
      <div className="flex items-start justify-between gap-3">
        <Text as="h2" font="main-ui-action" color="text-05">
          How to read this candidate
        </Text>
        <Button
          prominence="tertiary"
          size="2xs"
          icon={SvgX}
          aria-label="Dismiss explainer"
          onClick={() => {
            dismissCandidateScaffolding();
            setVisible(false);
          }}
        />
      </div>
      <ul className="flex min-w-0 flex-col gap-1">
        {CANDIDATE_TRUST_TERMS.map(({ term, definition }) => (
          <li key={term}>
            <Text font="secondary-action" color="text-04">
              {term}
            </Text>
            <Text font="secondary-body" color="text-03">
              {` — ${definition}`}
            </Text>
          </li>
        ))}
      </ul>
    </section>
  );
}
