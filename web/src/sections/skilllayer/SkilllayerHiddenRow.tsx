"use client";

// Hidden-suggestions return path for the "Suggest Skills" floor (DR4/T23).
// Hidden slugs collapse to a quiet "Hidden (N) · Show all" line with per-slug
// unhide — the floor stays sacred (never a blank surface; this is always the
// way back). Keyboard-reachable expander + Opal-only buttons.

import { useState } from "react";
import { Button, Text } from "@opal/components";
import { SvgChevronRight, SvgEye } from "@opal/icons";
import { cn } from "@opal/utils";

interface SkilllayerHiddenRowProps {
  hiddenSlugs: string[];
  onUnhide: (slug: string) => void;
}

export default function SkilllayerHiddenRow({
  hiddenSlugs,
  onUnhide,
}: SkilllayerHiddenRowProps) {
  const [open, setOpen] = useState(false);

  if (hiddenSlugs.length === 0) {
    return null;
  }

  return (
    <section className="flex flex-col">
      <button
        type="button"
        className="flex items-center gap-2 rounded-04 py-2 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-action-link-05"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
      >
        <SvgChevronRight
          aria-hidden="true"
          className={cn(
            "h-3.5 w-3.5 text-text-03 transition-transform",
            open && "rotate-90"
          )}
        />
        <Text font="secondary-body" color="text-03">
          {`Hidden (${hiddenSlugs.length}) · Show all`}
        </Text>
      </button>

      {open && (
        <ul className="flex flex-col gap-1.5 pl-5">
          {hiddenSlugs.map((slug) => (
            <li
              key={slug}
              className="flex items-center justify-between gap-3 py-1"
            >
              <Text font="main-ui-action" color="text-04">
                {slug}
              </Text>
              <Button
                prominence="tertiary"
                size="sm"
                icon={SvgEye}
                onClick={() => onUnhide(slug)}
                aria-label={`Unhide ${slug}`}
              >
                Unhide
              </Button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
