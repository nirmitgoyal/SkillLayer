"use client";

// Business-type picker + blocked/unset states for "Suggest Skills" (DR6).
// Presentational: selection + save come from props; admin-gating is server-enforced
// (isAdmin reflects the gate, the setter route enforces CEO 3A). Covers unset+admin
// (multi-select + save), unset+non-admin (ask an admin), pending/error, empty-guard,
// multi-select union. The header chip that opens this lives in SkilllayerSkillsPage.

import { useEffect, useRef, useState } from "react";
import { Button, Text } from "@opal/components";
import { cn } from "@opal/utils";

import type { BusinessType } from "@/lib/trustPacket/suggestionFloor.interfaces";

interface BusinessTypeOption {
  value: BusinessType;
  label: string;
}

const BUSINESS_TYPE_OPTIONS: BusinessTypeOption[] = [
  { value: "ecommerce", label: "E-commerce / Support" },
  { value: "saas", label: "SaaS" },
  { value: "fintech", label: "Fintech" },
  { value: "eng_support", label: "Engineering & Support" },
];

interface SkilllayerBusinessTypePickerProps {
  selected: BusinessType[];
  /** Server-derived: only admins can set the workspace business type (CEO 3A). */
  isAdmin: boolean;
  isSaving: boolean;
  saveError: string | null;
  onSave: (next: BusinessType[]) => void;
}

export default function SkilllayerBusinessTypePicker({
  selected,
  isAdmin,
  isSaving,
  saveError,
  onSave,
}: SkilllayerBusinessTypePickerProps) {
  const [draft, setDraft] = useState<BusinessType[]>(selected);

  // Resync the draft when the saved value actually changes (after a successful
  // save or an SWR revalidation) without clobbering an in-progress edit on every
  // parent re-render (DX review T6).
  const lastSyncedKey = useRef(selected.join(","));
  useEffect(() => {
    const key = selected.join(",");
    if (key !== lastSyncedKey.current) {
      lastSyncedKey.current = key;
      setDraft(selected);
    }
  }, [selected]);

  // Non-admin + unset: read-only "ask an admin" — never an editable picker (DR6).
  if (!isAdmin) {
    return (
      <section className="flex flex-col items-start gap-2 rounded-08 border border-border-02 bg-background-tint-02 p-5">
        <Text as="h3" font="main-ui-action" color="text-05">
          No business type set yet
        </Text>
        <Text as="p" font="secondary-body" color="text-03">
          Suggested skills appear once an admin sets this workspace&rsquo;s
          business type. Business type is an admin-only setting.
        </Text>
        <Text as="p" font="secondary-body" color="text-03">
          Once it&rsquo;s set, suggested skills appear here grouped into
          decision and action candidates &mdash; nothing runs or is approved
          from this page.
        </Text>
        <Button
          prominence="secondary"
          disabled
          tooltip="Only an admin can set the business type."
        >
          Ask an admin to set it
        </Button>
      </section>
    );
  }

  function toggle(value: BusinessType) {
    setDraft((prev) =>
      prev.includes(value)
        ? prev.filter((entry) => entry !== value)
        : [...prev, value]
    );
  }

  const emptySelection = draft.length === 0;

  return (
    <section className="flex flex-col items-start gap-3 rounded-08 border border-border-02 bg-background-tint-02 p-5">
      <Text as="h3" font="main-ui-action" color="text-05">
        Pick your business type to see suggested skills
      </Text>
      <Text as="p" font="secondary-body" color="text-03">
        Suggestions come from a catalog matched to your business type. Pick one
        or more &mdash; the catalog is the union, deduped by slug.
      </Text>

      <fieldset className="flex flex-wrap gap-2">
        <legend className="sr-only">Business type (select one or more)</legend>
        {BUSINESS_TYPE_OPTIONS.map((option) => {
          const on = draft.includes(option.value);
          return (
            <button
              key={option.value}
              type="button"
              role="checkbox"
              aria-checked={on}
              disabled={isSaving}
              onClick={() => toggle(option.value)}
              className={cn(
                "rounded-04 border px-3 py-1.5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-action-link-05",
                on
                  ? "border-theme-primary-05 bg-theme-primary-05"
                  : "border-border-02 bg-background-tint-00",
                isSaving && "cursor-not-allowed opacity-50"
              )}
            >
              <Text
                font="main-ui-action"
                color={on ? "text-inverted-05" : "text-04"}
              >
                {`${on ? "✓ " : ""}${option.label}`}
              </Text>
            </button>
          );
        })}
      </fieldset>

      {saveError && (
        <span
          id="business-type-save-error"
          role="alert"
          aria-live="assertive"
          className="flex flex-col gap-0.5 text-status-error-05"
        >
          <Text font="secondary-action" color="inherit">
            {saveError}
          </Text>
          {/* T3: the Save button below is the retry — tell the reviewer so the
              error isn't a dead-end (announced together via the alert region). */}
          <Text font="secondary-action" color="inherit">
            Try again with “Save &amp; suggest skills”.
          </Text>
        </span>
      )}

      <Button
        prominence="primary"
        disabled={emptySelection || isSaving}
        onClick={() => onSave(draft)}
        tooltip={
          emptySelection ? "Pick at least one business type." : undefined
        }
        aria-label={
          isSaving ? "Saving business type" : "Save and suggest skills"
        }
        aria-describedby={saveError ? "business-type-save-error" : undefined}
      >
        {isSaving ? "Saving..." : "Save & suggest skills"}
      </Button>
    </section>
  );
}
