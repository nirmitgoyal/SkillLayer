"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Button, Text } from "@opal/components";
import { SvgExternalLink, SvgShield, SvgTerminal } from "@opal/icons";

import * as SettingsLayouts from "@/layouts/settings-layouts";
import { trustPacketErrorDetail } from "@/lib/trustPacket/errors";
import {
  getCandidateBannerSpec,
  getCandidateViewPrAction,
  VIEW_DRAFT_PR_BUTTON_LABEL,
} from "@/lib/trustPacket/candidateStatus";
import { dismissCandidate, useCandidateReview } from "@/lib/trustPacket/svc";
import type {
  CandidateDismissReason,
  CandidateReviewProjection,
} from "@/lib/trustPacket/candidates";
import BehaviorBlock from "@/sections/skilllayer/BehaviorBlock";
import CandidateBanner from "@/sections/skilllayer/CandidateBanner";
import CandidateDismissToast from "@/sections/skilllayer/CandidateDismissToast";
import CandidateSection from "@/sections/skilllayer/CandidateSection";
import CandidateSummary from "@/sections/skilllayer/CandidateSummary";
import CandidateTrustScaffolding from "@/sections/skilllayer/CandidateTrustScaffolding";
import ConflictPair from "@/sections/skilllayer/ConflictPair";
import DismissDialog from "@/sections/skilllayer/DismissDialog";
import SourceCitePopover from "@/sections/skilllayer/SourceCitePopover";
import StatusPill from "@/sections/skilllayer/StatusPill";

const DISMISS_UNDO_MS = 5000;

type DismissPhase = "undo" | "submitting" | "error";

interface DismissState {
  reason: CandidateDismissReason;
  notes: string | null;
  phase: DismissPhase;
}

interface SkilllayerCandidateDetailProps {
  candidateId: string;
}

const CANDIDATE_ERROR_FALLBACK =
  "The candidate projection did not return a readable error.";

interface CandidateBodyProps {
  candidateId: string;
  candidate: CandidateReviewProjection;
  onRecover: () => void;
}

function CandidateBody({
  candidateId,
  candidate,
  onRecover,
}: CandidateBodyProps) {
  const banner = getCandidateBannerSpec(candidate);
  return (
    <div className="mx-auto flex w-full max-w-[1080px] flex-col gap-6">
      <CandidateTrustScaffolding />
      {banner && (
        <CandidateBanner
          tier={banner.tier}
          title={banner.title}
          body={banner.body}
          recoveryLabel={banner.recoveryLabel}
          onRecover={onRecover}
        />
      )}
      <CandidateSummary
        sourceCount={candidate.sources.length}
        testsPass={candidate.tests.pass_count}
        testsFail={candidate.tests.fail_count}
        similarityPct={candidate.runtime.similarity_pct}
        contradictions={candidate.conflicts.length}
      />
      <CandidateSection title="Skill behavior" summary="" defaultOpen>
        <BehaviorBlock
          candidateId={candidateId}
          behaviorMd={candidate.behavior_md}
          sources={candidate.sources}
        />
      </CandidateSection>
      <CandidateSection
        title="Source citations"
        summary={`${candidate.sources.length} source${candidate.sources.length === 1 ? "" : "s"}`}
        defaultOpen
      >
        <ul className="flex min-w-0 flex-col divide-y divide-border-02">
          {candidate.sources.map((source) => (
            <li
              key={source.evidence_ref}
              className="flex min-w-0 items-center justify-between gap-3 py-2"
            >
              <span className="flex min-w-0 items-center gap-2">
                <SourceCitePopover candidateId={candidateId} source={source} />
                <Text font="secondary-action" color="text-03" nowrap>
                  {source.author ?? "—"}
                </Text>
              </span>
              <Text font="secondary-action" color="text-03">
                {source.approval_state}
              </Text>
            </li>
          ))}
        </ul>
      </CandidateSection>
      <CandidateSection
        title="Generated tests"
        summary={
          candidate.tests.rows.length === 0
            ? "—"
            : `${candidate.tests.pass_count} pass · ${candidate.tests.fail_count} fail`
        }
      >
        <Text font="secondary-body" color="text-03">
          {candidate.tests.rows.length === 0
            ? "No generated tests for this candidate yet."
            : `${candidate.tests.rows.length} tests`}
        </Text>
      </CandidateSection>
      <CandidateSection title="Runtime comparison" summary="Informational">
        {candidate.runtime.existing_skill ? (
          <Button
            href={`https://github.com/swish-skilllayer/agent-skills/tree/main/${candidate.runtime.existing_skill}`}
            target="_blank"
            rightIcon={SvgExternalLink}
            prominence="secondary"
            size="sm"
          >
            View existing skill
          </Button>
        ) : (
          <Text font="secondary-body" color="text-03">
            No overlapping skill detected.
          </Text>
        )}
      </CandidateSection>
      {candidate.conflicts.length > 0 && (
        <CandidateSection
          title="Source conflict"
          summary="Resolve before merge"
        >
          {candidate.conflicts.map((conflict, index) => (
            <ConflictPair key={index} conflict={conflict} />
          ))}
        </CandidateSection>
      )}
      <CandidateSection
        title="Cost"
        summary={candidate.cost === null ? "—" : ""}
      >
        <Text font="secondary-body" color="text-03">
          {candidate.cost === null
            ? "Cost estimates are not available for this candidate."
            : `Generate ${candidate.cost.generate_usd ?? "—"} · monthly ${candidate.cost.est_monthly_usd ?? "—"}`}
        </Text>
      </CandidateSection>
    </div>
  );
}

export default function SkilllayerCandidateDetail({
  candidateId,
}: SkilllayerCandidateDetailProps) {
  const router = useRouter();
  const { data, error, mutate } = useCandidateReview(candidateId);
  const prAction = data ? getCandidateViewPrAction(data) : null;

  const [dialogOpen, setDialogOpen] = useState(false);
  const [dismissState, setDismissState] = useState<DismissState | null>(null);
  const dismissStateRef = useRef<DismissState | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  function setDismiss(next: DismissState | null) {
    dismissStateRef.current = next;
    setDismissState(next);
  }

  function clearTimer() {
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }

  useEffect(() => clearTimer, []);

  function submit() {
    const current = dismissStateRef.current;
    if (!current) return;
    void dismissCandidate(candidateId, current.reason, current.notes)
      .then(() => router.push("/app/skills"))
      .catch(() => {
        if (dismissStateRef.current) {
          setDismiss({ ...dismissStateRef.current, phase: "error" });
        }
      });
  }

  function handleConfirmDismiss(
    reason: CandidateDismissReason,
    notes: string | null
  ) {
    setDialogOpen(false);
    setDismiss({ reason, notes, phase: "undo" });
    clearTimer();
    timerRef.current = setTimeout(() => {
      timerRef.current = null;
      if (!dismissStateRef.current) return;
      setDismiss({ ...dismissStateRef.current, phase: "submitting" });
      submit();
    }, DISMISS_UNDO_MS);
  }

  function handleUndo() {
    if (dismissStateRef.current?.phase !== "undo") return;
    clearTimer();
    setDismiss(null);
  }

  function handleRetry() {
    if (!dismissStateRef.current) return;
    setDismiss({ ...dismissStateRef.current, phase: "submitting" });
    submit();
  }

  return (
    <SettingsLayouts.Root width="full">
      <SettingsLayouts.Header
        icon={SvgShield}
        title={data?.name ?? "Candidate"}
        description={
          data
            ? "Read-only candidate review. Approval happens in GitHub."
            : error
              ? "Candidate details unavailable."
              : "Loading candidate..."
        }
        backButton
        onBack={() => router.push("/app/skills")}
        divider
        rightChildren={
          <div className="flex items-center gap-3">
            {data ? <StatusPill status={data.status} /> : null}
            <Button
              prominence="secondary"
              size="md"
              icon={SvgTerminal}
              onClick={() =>
                router.push(
                  `/app/skills/candidates/${candidateId}/play` as Parameters<
                    typeof router.push
                  >[0]
                )
              }
            >
              Open playground
            </Button>
            {prAction?.show && prAction.href ? (
              <Button
                href={prAction.href}
                target="_blank"
                rightIcon={SvgExternalLink}
                prominence="secondary"
                size="md"
              >
                {VIEW_DRAFT_PR_BUTTON_LABEL}
              </Button>
            ) : null}
            {data ? (
              <Button
                variant="danger"
                prominence="secondary"
                size="md"
                onClick={() => setDialogOpen(true)}
              >
                Dismiss
              </Button>
            ) : null}
          </div>
        }
      />

      <SettingsLayouts.Body>
        {error ? (
          <section className="flex min-h-64 flex-col items-start justify-center gap-3 rounded-08 border border-border-01 bg-background-tint-00 p-6">
            <Text as="h2" font="heading-h3" color="text-04">
              Candidate review unavailable
            </Text>
            <Text as="p" font="secondary-body" color="text-03">
              {trustPacketErrorDetail(error, CANDIDATE_ERROR_FALLBACK)}
            </Text>
            <Button
              prominence="secondary"
              onClick={() => {
                void mutate();
              }}
            >
              Retry
            </Button>
          </section>
        ) : !data ? (
          <section className="flex min-h-64 items-center rounded-08 border border-border-01 bg-background-tint-00 p-6">
            <Text as="p" font="main-ui-body" color="text-03">
              Loading candidate review...
            </Text>
          </section>
        ) : (
          <CandidateBody
            candidateId={candidateId}
            candidate={data}
            onRecover={() => router.push("/app/skills")}
          />
        )}
      </SettingsLayouts.Body>
      {data ? (
        <DismissDialog
          open={dialogOpen}
          skillName={data.name}
          onOpenChange={setDialogOpen}
          onConfirm={handleConfirmDismiss}
        />
      ) : null}
      {dismissState && data ? (
        <CandidateDismissToast
          skillName={data.name}
          phase={dismissState.phase}
          onUndo={handleUndo}
          onRetry={handleRetry}
        />
      ) : null}
    </SettingsLayouts.Root>
  );
}
