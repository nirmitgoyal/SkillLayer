"use client";

import { useCallback, useState } from "react";
import { useRouter } from "next/navigation";

import { useGitHubConnectStatus } from "@/lib/trustPacket/githubConnect";

// The admin panel that owns the GitHub App install / connect UX. The gate only
// routes here; the panel handles install, callback outcomes, and admin-gating.
export const GITHUB_CONNECT_PATH = "/admin/skills/github";

export interface ConnectGitHubGate {
  // True only when the status endpoint has told us GitHub is NOT connected.
  // While status is loading or errored this is false (fail-open) so a slow
  // status fetch never blocks a connected reviewer's generation.
  isKnownDisconnected: boolean;
  // Stash `onProceed` and open the modal. Callers invoke this only after they
  // have checked `isKnownDisconnected`.
  requestGate: (onProceed: () => void) => void;
  isGateOpen: boolean;
  // Route to the connect panel and close the modal (drops the stashed action).
  connectGitHub: () => void;
  // Close the modal and run the stashed action.
  proceedAnyway: () => void;
  // Close the modal without proceeding (X / backdrop / dismiss).
  closeGate: () => void;
}

export function useConnectGitHubGate(): ConnectGitHubGate {
  const router = useRouter();
  const { data } = useGitHubConnectStatus();
  const isKnownDisconnected = data?.connected === false;

  const [isGateOpen, setIsGateOpen] = useState(false);
  const [pendingAction, setPendingAction] = useState<(() => void) | null>(null);

  const requestGate = useCallback((onProceed: () => void) => {
    // Wrap in a thunk so React's setState never treats the action as an updater.
    setPendingAction(() => onProceed);
    setIsGateOpen(true);
  }, []);

  const closeGate = useCallback(() => {
    setIsGateOpen(false);
    setPendingAction(null);
  }, []);

  const proceedAnyway = useCallback(() => {
    setIsGateOpen(false);
    setPendingAction(null);
    pendingAction?.();
  }, [pendingAction]);

  const connectGitHub = useCallback(() => {
    setIsGateOpen(false);
    setPendingAction(null);
    router.push(GITHUB_CONNECT_PATH);
  }, [router]);

  return {
    isKnownDisconnected,
    requestGate,
    isGateOpen,
    connectGitHub,
    proceedAnyway,
    closeGate,
  };
}
