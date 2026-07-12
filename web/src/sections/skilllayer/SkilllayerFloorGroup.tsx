"use client";

// One catalog group (decision or action) of the "Suggest Skills" floor (DR1).
// Actionable cards render loud; not-yet-grounded skeletons collapse into a quiet
// "Not yet grounded (N)" expander (line-items, not cards) so the floor reads as a
// coverage checklist, not the banned "fake future skill cards" grid.

import { useState } from "react";
import { Button, Text } from "@opal/components";
import { SvgChevronRight } from "@opal/icons";
import { cn } from "@opal/utils";

import SkilllayerFloorRow from "@/sections/skilllayer/SkilllayerFloorRow";
import type {
  CatalogSkillKind,
  SuggestionRow,
} from "@/lib/trustPacket/suggestionFloor.interfaces";

interface SkilllayerFloorGroupProps {
  kind: CatalogSkillKind;
  rows: SuggestionRow[];
  generatingId: string | null;
  onGenerate: (candidateId: string) => void;
  onReground: (candidateId: string) => void;
  onHide: (slug: string) => void;
}

const GROUP_TITLE: Record<CatalogSkillKind, string> = {
  decision: "Decision skills",
  action: "Action skills",
};

export default function SkilllayerFloorGroup({
  kind,
  rows,
  generatingId,
  onGenerate,
  onReground,
  onHide,
}: SkilllayerFloorGroupProps) {
  const [skeletonsOpen, setSkeletonsOpen] = useState(false);

  if (rows.length === 0) {
    return null;
  }

  // Skeletons recede into the collapsed group; everything else renders as a card.
  const cards = rows.filter((row) => row.state !== "skeleton");
  const skeletons = rows.filter((row) => row.state === "skeleton");

  return (
    <section className="flex flex-col gap-2">
      <div className="flex items-baseline gap-2">
        <Text as="h3" font="main-ui-action" color="text-04">
          {GROUP_TITLE[kind]}
        </Text>
        <Text font="secondary-action" color="text-03">
          {String(rows.length)}
        </Text>
        {kind === "action" && (
          <span className="rounded-04 border border-status-warning-02 px-1.5 py-0.5 text-status-warning-05">
            <Text font="secondary-action" color="inherit">
              spec only
            </Text>
          </span>
        )}
      </div>

      {cards.length > 0 && (
        <div className="flex flex-col gap-2.5">
          {cards.map((row) => (
            <SkilllayerFloorRow
              key={row.slug}
              row={row}
              // Hold the lock through the async grounding phase too, so the
              // button doesn't flicker if candidate_id assignment lags (T12).
              isGenerating={
                (generatingId != null && generatingId === row.candidate_id) ||
                row.state === "grounding"
              }
              onGenerate={onGenerate}
              onReground={onReground}
              onHide={onHide}
            />
          ))}
        </div>
      )}

      {skeletons.length > 0 && (
        <div className="flex flex-col">
          <button
            type="button"
            className="flex items-center gap-2 rounded-04 py-2 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-action-link-05"
            aria-expanded={skeletonsOpen}
            onClick={() => setSkeletonsOpen((open) => !open)}
          >
            <SvgChevronRight
              aria-hidden="true"
              className={cn(
                "h-3.5 w-3.5 text-text-03 transition-transform",
                skeletonsOpen && "rotate-90"
              )}
            />
            <Text font="secondary-body" color="text-03">
              {`Not yet grounded (${skeletons.length})`}
            </Text>
            {!skeletonsOpen && (
              <Text font="secondary-action" color="text-02" nowrap>
                {`${skeletons
                  .slice(0, 3)
                  .map((row) => row.slug)
                  .join(" · ")}${skeletons.length > 3 ? " …" : ""}`}
              </Text>
            )}
          </button>

          {skeletonsOpen && (
            <ul className="flex flex-col gap-1.5 pl-5">
              {skeletons.map((row) => (
                <li
                  key={row.slug}
                  className="flex items-center justify-between gap-3 py-1"
                >
                  <span className="flex min-w-0 flex-col">
                    <Text font="main-ui-action" color="text-04">
                      {row.slug}
                    </Text>
                    <Text font="secondary-action" color="text-03">
                      {row.summary}
                    </Text>
                  </span>
                  <Button
                    prominence="tertiary"
                    size="sm"
                    onClick={() => onHide(row.slug)}
                    aria-label={`Hide ${row.slug} from this catalog`}
                  >
                    Hide
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
