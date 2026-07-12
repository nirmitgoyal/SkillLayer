"use client";

import { useState } from "react";
import { Button, Text } from "@opal/components";

import Modal from "@/refresh-components/Modal";
import { CandidateDismissReason } from "@/lib/trustPacket/candidates";

interface DismissDialogProps {
  open: boolean;
  skillName: string;
  onOpenChange: (open: boolean) => void;
  onConfirm: (reason: CandidateDismissReason, notes: string | null) => void;
}

const REASON_OPTIONS: { value: CandidateDismissReason; label: string }[] = [
  { value: CandidateDismissReason.IRRELEVANT, label: "Irrelevant" },
  { value: CandidateDismissReason.DUPLICATE, label: "Duplicate" },
  { value: CandidateDismissReason.WRONG_POLICY, label: "Wrong policy" },
  {
    value: CandidateDismissReason.CONFLICTING_EVIDENCE,
    label: "Conflicting evidence",
  },
  {
    value: CandidateDismissReason.GOOD_BUT_DEFERRED,
    label: "Good but deferred",
  },
  { value: CandidateDismissReason.OFF_DOMAIN, label: "Off-domain" },
];

export default function DismissDialog({
  open,
  skillName,
  onOpenChange,
  onConfirm,
}: DismissDialogProps) {
  const [reason, setReason] = useState<CandidateDismissReason | null>(null);
  const [notes, setNotes] = useState("");

  function reset() {
    setReason(null);
    setNotes("");
  }

  return (
    <Modal
      open={open}
      onOpenChange={(next) => {
        if (!next) {
          reset();
        }
        onOpenChange(next);
      }}
    >
      <Modal.Content width="sm">
        <div className="flex flex-col gap-4 p-4">
          <Text as="h2" font="heading-h3" color="text-04">
            {`Dismiss "${skillName}"`}
          </Text>
          <fieldset className="flex flex-col gap-2">
            <legend className="sr-only">Dismiss reason</legend>
            {REASON_OPTIONS.map((option) => (
              <label
                key={option.value}
                className="flex items-center gap-2"
                htmlFor={`dismiss-${option.value}`}
              >
                <input
                  id={`dismiss-${option.value}`}
                  type="radio"
                  name="dismiss-reason"
                  value={option.value}
                  checked={reason === option.value}
                  onChange={() => setReason(option.value)}
                />
                <Text font="main-ui-body" color="text-04">
                  {option.label}
                </Text>
              </label>
            ))}
          </fieldset>
          <label className="flex flex-col gap-1" htmlFor="dismiss-notes">
            <Text font="secondary-action" color="text-03">
              Notes (optional, reviewer-only)
            </Text>
            <textarea
              id="dismiss-notes"
              className="min-h-20 rounded-04 border border-border-02 bg-background-tint-00 p-2"
              value={notes}
              maxLength={2000}
              onChange={(event) => setNotes(event.target.value)}
            />
          </label>
          <div className="flex justify-end gap-2">
            <Button
              prominence="tertiary"
              onClick={() => {
                reset();
                onOpenChange(false);
              }}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              prominence="primary"
              disabled={reason === null}
              onClick={() => {
                if (reason === null) {
                  return;
                }
                onConfirm(reason, notes.trim() ? notes.trim() : null);
                reset();
              }}
            >
              Dismiss candidate
            </Button>
          </div>
        </div>
      </Modal.Content>
    </Modal>
  );
}
