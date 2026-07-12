"use client";

import { Button, Text } from "@opal/components";

type DismissPhase = "undo" | "submitting" | "error";

interface CandidateDismissToastProps {
  skillName: string;
  phase: DismissPhase;
  onUndo: () => void;
  onRetry: () => void;
}

export default function CandidateDismissToast({
  skillName,
  phase,
  onUndo,
  onRetry,
}: CandidateDismissToastProps) {
  return (
    <div
      role={phase === "error" ? "alert" : "status"}
      className="fixed bottom-6 left-1/2 z-50 flex -translate-x-1/2 items-center gap-3 rounded-08 border border-border-02 bg-background-neutral-00 px-4 py-2 shadow-md"
    >
      <Text font="main-ui-body" color="text-04">
        {phase === "undo"
          ? `Dismissed ${skillName}`
          : phase === "submitting"
            ? `Dismissing ${skillName}…`
            : `Couldn't dismiss ${skillName}`}
      </Text>
      {phase === "undo" ? (
        <Button prominence="secondary" size="sm" onClick={onUndo}>
          Undo
        </Button>
      ) : null}
      {phase === "error" ? (
        <Button prominence="secondary" size="sm" onClick={onRetry}>
          Try again
        </Button>
      ) : null}
    </div>
  );
}
