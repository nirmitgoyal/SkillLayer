"use client";

import type { ReactNode } from "react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button, Divider, Text } from "@opal/components";
import { SvgGithub, SvgLoader, SvgSparkle, SvgTrash } from "@opal/icons";

import { toast } from "@/hooks/useToast";
import { useConnectGitHubGate } from "@/hooks/useConnectGitHubGate";
import InputSearch from "@/refresh-components/inputs/InputSearch";
import ConfirmationModalLayout from "@/refresh-components/layouts/ConfirmationModalLayout";
import * as SettingsLayouts from "@/layouts/settings-layouts";
import { trustPacketErrorDetail } from "@/lib/trustPacket/errors";
import {
  filterTrustPacketSkills,
  hasNonTerminalSkill,
  skillSlugToDisplayName,
} from "@/lib/trustPacket/status";
import {
  deleteTrustPacketSkill,
  generateCandidate,
  runTrustPacketDetection,
  useTrustPacketSkills,
} from "@/lib/trustPacket/svc";
import {
  setBusinessTypes as persistBusinessTypes,
  useBusinessTypes,
  useSuggestionFloor,
} from "@/lib/trustPacket/suggestionFloor.svc";
import type {
  TrustPacketSkillIndexItem,
  TrustPacketSkillIndexResponse,
} from "@/lib/trustPacket/types";
import type { BusinessType } from "@/lib/trustPacket/suggestionFloor.interfaces";
import { useUser } from "@/providers/UserProvider";
import SkilllayerBusinessTypePicker from "@/sections/skilllayer/SkilllayerBusinessTypePicker";
import SkilllayerFloor from "@/sections/skilllayer/SkilllayerFloor";
import SkilllayerSkillRecord from "@/sections/skilllayer/SkilllayerSkillRecord";

const EMPTY_SKILLS: TrustPacketSkillIndexItem[] = [];
const SKILLS_INDEX_ERROR_FALLBACK =
  "The trust-packet skills index did not return a readable error.";

// Generated-skill drafts take ~5–12 min to progress (sequential LLM calls),
// so poll the read-only index on a short interval while anything is settling.
// Exported so the polling tests assert the exact interval the page requests.
export const SKILLS_POLL_INTERVAL_MS = 8000;
// After "Suggest Skills" the index can stay empty for minutes before the first
// draft appears, so keep polling for a bounded window even with nothing
// non-terminal on screen — then give up so a no-result sweep never polls
// forever. Generous enough to cover the slowest generation run.
export const DETECTION_SETTLE_MS = 15 * 60 * 1000;

export default function SkilllayerSkillsPage() {
  const [searchQuery, setSearchQuery] = useState("");
  const [pendingDeleteSkill, setPendingDeleteSkill] =
    useState<TrustPacketSkillIndexItem | null>(null);
  const [deletingSkillSlug, setDeletingSkillSlug] = useState<string | null>(
    null
  );
  const [isSuggesting, setIsSuggesting] = useState(false);
  const [isDetectionSettling, setIsDetectionSettling] = useState(false);
  const settleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Selected catalog vertical(s) for catalog-fill. Session-local (no per-tenant
  // store yet): an empty selection blocks the sweep so the run is never an
  // open-ended legacy mine triggered by accident. Mirrors the server BusinessType
  // enum, sent verbatim in the detection POST.
  const [selectedBusinessTypes, setSelectedBusinessTypes] = useState<
    BusinessType[]
  >([]);
  const [suggestError, setSuggestError] = useState<string | null>(null);
  const { isAdmin } = useUser();
  const gitHubGate = useConnectGitHubGate();

  // Same SWR key as the floor's own fetch, so this dedupes to one request.
  // Fail-open: only an explicit false disables the button (mirrors the
  // GitHub gate's isKnownDisconnected).
  const { data: floorWire } = useSuggestionFloor(selectedBusinessTypes);
  const isKnownSlackDisconnected = floorWire?.slack_connected === false;

  // Poll the read-only skills index while a detection sweep is still settling
  // or any visible skill is non-terminal; return 0 (stop) once everything is
  // ready/terminal so the reviewer surface never polls indefinitely.
  const skillsRefreshInterval = useCallback(
    (latest: TrustPacketSkillIndexResponse | undefined): number =>
      isDetectionSettling || hasNonTerminalSkill(latest?.skills ?? [])
        ? SKILLS_POLL_INTERVAL_MS
        : 0,
    [isDetectionSettling]
  );
  const { data, error, mutate } = useTrustPacketSkills(skillsRefreshInterval);
  const [generatingCandidateId, setGeneratingCandidateId] = useState<
    string | null
  >(null);

  // Seed the selected vertical(s) from the tenant's persisted business-type
  // selection (CEO 3A / #259) so a returning reviewer sees the composed floor
  // without re-picking. One-shot: never clobber an in-progress edit.
  const { data: businessTypesData } = useBusinessTypes();
  const seededBusinessTypesRef = useRef(false);
  useEffect(() => {
    // Bail if already seeded OR the reviewer has already chosen a vertical — a
    // late-arriving initial GET must never clobber an in-progress edit (bug_018).
    if (
      seededBusinessTypesRef.current ||
      !businessTypesData ||
      selectedBusinessTypes.length > 0
    ) {
      return;
    }
    seededBusinessTypesRef.current = true;
    if (businessTypesData.business_types.length > 0) {
      setSelectedBusinessTypes(businessTypesData.business_types);
    }
  }, [businessTypesData, selectedBusinessTypes]);
  const skills = data?.skills ?? EMPTY_SKILLS;
  const isPollingSkills = isDetectionSettling || hasNonTerminalSkill(skills);

  useEffect(() => {
    return () => {
      if (settleTimerRef.current) {
        clearTimeout(settleTimerRef.current);
        settleTimerRef.current = null;
      }
    };
  }, []);

  // Keep the skills list polling through the multi-minute async detection +
  // generation window so freshly generated drafts appear without a manual
  // reload, then auto-stop after a bounded window if nothing materializes.
  function beginDetectionSettling(): void {
    if (settleTimerRef.current) {
      clearTimeout(settleTimerRef.current);
    }
    setIsDetectionSettling(true);
    settleTimerRef.current = setTimeout(() => {
      setIsDetectionSettling(false);
      settleTimerRef.current = null;
    }, DETECTION_SETTLE_MS);
  }
  const filteredSkills = useMemo(
    () => filterTrustPacketSkills(skills, searchQuery),
    [skills, searchQuery]
  );

  const hasSearchQuery = searchQuery.trim().length > 0;

  function clearSearch() {
    setSearchQuery("");
  }

  async function refreshSkillsWithFallback(): Promise<void> {
    try {
      await mutate();
    } catch (mutateError: unknown) {
      console.error("Failed to refresh trust-packet skills.", mutateError);
      toast.warning(
        "Skill deleted but the skill list could not be refreshed.",
        {
          description: trustPacketErrorDetail(
            mutateError,
            "Refresh the Skills page to confirm the current list."
          ),
        }
      );
    }
  }

  async function handleDeleteSkill(): Promise<void> {
    if (!pendingDeleteSkill) {
      return;
    }

    setDeletingSkillSlug(pendingDeleteSkill.skill_slug);
    try {
      await deleteTrustPacketSkill(pendingDeleteSkill.skill_slug);
      toast.success(
        `${skillSlugToDisplayName(pendingDeleteSkill.skill_slug)} deleted from Skills.`
      );
      setPendingDeleteSkill(null);
      await refreshSkillsWithFallback();
    } catch (deleteError: unknown) {
      toast.error(
        trustPacketErrorDetail(
          deleteError,
          "The trust-packet skill could not be deleted."
        )
      );
    } finally {
      setDeletingSkillSlug(null);
    }
  }

  async function handleSuggestSkills(
    businessTypes: BusinessType[],
    bypassGate = false
  ): Promise<void> {
    // Catalog-fill requires a vertical; an empty selection must never fall
    // through to the legacy open-ended sweep from this trigger.
    if (businessTypes.length === 0) {
      return;
    }
    // Discovery mines Slack evidence only; without a Slack connector a sweep
    // is guaranteed empty. The button is disabled too - this is the backstop.
    if (isKnownSlackDisconnected) {
      return;
    }
    if (!bypassGate && gitHubGate.isKnownDisconnected) {
      gitHubGate.requestGate(
        () => void handleSuggestSkills(businessTypes, true)
      );
      return;
    }
    setIsSuggesting(true);
    setSuggestError(null);
    try {
      await runTrustPacketDetection("full", { businessTypes });
      toast.success("Scanning for skill suggestions.", {
        description:
          "A full sweep of approved evidence is running. New and updated candidates appear below as it completes.",
      });
      beginDetectionSettling();
      await mutate();
    } catch (error: unknown) {
      const detail = trustPacketErrorDetail(
        error,
        "Skill detection could not be started."
      );
      setSuggestError(detail);
      toast.error(detail);
    } finally {
      setIsSuggesting(false);
    }
  }

  // Admin "Save & suggest skills": persist the workspace business type (CEO 3A,
  // FULL_ADMIN-only) THEN run the sweep. A non-admin never reaches this — the
  // picker shows a read-only "ask an admin" panel for them. A 403 (or any save
  // failure) surfaces inline via the picker without starting a detection run.
  async function handleSaveBusinessTypes(next: BusinessType[]): Promise<void> {
    if (next.length === 0) {
      return;
    }
    setSuggestError(null);
    // Lock the picker for the whole persist→sweep flow so a double-click can't
    // fire a second PUT + duplicate multi-minute sweep (bug_002). The picker's
    // isSaving is wired to isSuggesting.
    setIsSuggesting(true);
    try {
      await persistBusinessTypes(next);
    } catch (saveError: unknown) {
      const detail = trustPacketErrorDetail(
        saveError,
        "Couldn't save the business type. Ask an admin to set it."
      );
      setSuggestError(detail);
      toast.error(detail);
      setIsSuggesting(false);
      return;
    }
    // Only commit the selection after the server accepted it, so a rejected save
    // never mounts the floor / enables the sweep on un-persisted state (bug_004).
    setSelectedBusinessTypes(next);
    // handleSuggestSkills re-sets isSuggesting true and resets it in its finally.
    await handleSuggestSkills(next);
  }

  async function handleGenerateCandidate(
    candidateId: string,
    bypassGate = false
  ): Promise<void> {
    if (!bypassGate && gitHubGate.isKnownDisconnected) {
      gitHubGate.requestGate(
        () => void handleGenerateCandidate(candidateId, true)
      );
      return;
    }
    setGeneratingCandidateId(candidateId);
    try {
      await generateCandidate(candidateId);
      toast.success("Generating skill from candidate.", {
        description:
          "The draft trust packet is being generated. It will appear on the floor and in your Skills as it settles.",
      });
      // Generation is a multi-minute pipeline; keep the floor + skills index
      // polling through the settle window so the new draft appears without a
      // manual reload.
      beginDetectionSettling();
      await mutate();
    } catch (generateError: unknown) {
      toast.error(
        trustPacketErrorDetail(
          generateError,
          "The candidate could not be generated."
        )
      );
    } finally {
      setGeneratingCandidateId(null);
    }
  }

  let bodyContent: ReactNode;

  if (error) {
    bodyContent = (
      <section className="flex min-h-64 flex-col items-start justify-center gap-3 rounded-08 border border-border-01 bg-background-tint-00 p-6">
        <Text as="h2" font="display" color="text-04">
          Skills could not load
        </Text>
        <Text as="p" font="secondary-body" color="text-03">
          {trustPacketErrorDetail(error, SKILLS_INDEX_ERROR_FALLBACK)}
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
    );
  } else if (!data) {
    bodyContent = (
      <section className="flex min-h-64 items-center rounded-08 border border-border-01 bg-background-tint-00 p-6">
        <Text as="p" font="main-ui-body" color="text-03">
          Loading skills...
        </Text>
      </section>
    );
  } else if (filteredSkills.length > 0) {
    bodyContent = (
      <div className="flex flex-col gap-3">
        {filteredSkills.map((skill) => (
          <SkilllayerSkillRecord
            key={skill.skill_slug}
            skill={skill}
            canDelete
            isDeleting={deletingSkillSlug === skill.skill_slug}
            onDelete={() => {
              setPendingDeleteSkill(skill);
            }}
          />
        ))}
      </div>
    );
  } else if (hasSearchQuery) {
    bodyContent = (
      <section className="flex min-h-64 flex-col items-start justify-center gap-3 rounded-08 border border-border-01 bg-background-tint-00 p-6">
        <Text as="h2" font="display" color="text-04">
          No matching skills
        </Text>
        <Text as="p" font="secondary-body" color="text-03">
          Clear search to return to the generated skills index.
        </Text>
        <Button prominence="secondary" onClick={clearSearch}>
          Clear search
        </Button>
      </section>
    );
  } else {
    bodyContent = (
      <section className="flex min-h-64 flex-col items-start justify-center gap-2 rounded-08 border border-border-01 bg-background-tint-00 p-6">
        <Text as="h2" font="display" color="text-04">
          No generated skills yet
        </Text>
        <Text as="p" font="secondary-body" color="text-03">
          Generated Skill Folder trust packets will appear here.
        </Text>
      </section>
    );
  }

  return (
    <SettingsLayouts.Root width="full">
      {pendingDeleteSkill && (
        <ConfirmationModalLayout
          title="Delete skill"
          description="This removes the trust-packet reviewer state and any published PR or merged folder for this skill from the Skills repo."
          icon={SvgTrash}
          onClose={() => {
            if (deletingSkillSlug !== pendingDeleteSkill.skill_slug) {
              setPendingDeleteSkill(null);
            }
          }}
          submit={
            <Button
              variant="danger"
              onClick={() => {
                void handleDeleteSkill();
              }}
              disabled={deletingSkillSlug === pendingDeleteSkill.skill_slug}
              aria-label={
                deletingSkillSlug === pendingDeleteSkill.skill_slug
                  ? `Deleting ${skillSlugToDisplayName(pendingDeleteSkill.skill_slug)}`
                  : "Delete"
              }
              title={
                deletingSkillSlug === pendingDeleteSkill.skill_slug
                  ? "Delete is disabled while this skill is being removed."
                  : undefined
              }
            >
              {deletingSkillSlug === pendingDeleteSkill.skill_slug
                ? "Deleting..."
                : "Delete"}
            </Button>
          }
        >
          {`Delete ${skillSlugToDisplayName(
            pendingDeleteSkill.skill_slug
          )} from /app/skills? This removes the generated trust-packet projections, reviewed-import evidence, and generation history from the reviewer surface, and deletes any open PR or already-merged skill folder from the GitHub Skills repo.`}
        </ConfirmationModalLayout>
      )}
      {gitHubGate.isGateOpen && (
        <ConfirmationModalLayout
          icon={SvgGithub}
          title="Connect GitHub to publish your skills"
          description="Skills you generate open a pull request into your connected GitHub repository."
          onClose={gitHubGate.closeGate}
          hideCancel
          submit={
            <>
              <Button prominence="secondary" onClick={gitHubGate.proceedAnyway}>
                Generate anyway
              </Button>
              <Button onClick={gitHubGate.connectGitHub}>Connect GitHub</Button>
            </>
          }
        >
          Connect GitHub so the skill can be published once it&apos;s ready. You
          can generate now without connecting, but the skill won&apos;t be
          publishable until GitHub is connected.
        </ConfirmationModalLayout>
      )}
      {/* ponytail: duplicates SettingsLayouts.Header's sticky shell so the page
          title can be Fraunces display without adding a titleFont prop to the shared
          SettingsLayouts.Header (which would leak the serif title to every admin
          page — that's Slice C). Forgoes only the auto scroll-shadow. */}
      <div className="sticky top-0 z-settings-header bg-background-tint-01 pt-10 px-4">
        <div className="flex w-full items-start justify-between gap-4">
          <div className="flex flex-col gap-1 min-w-0">
            <Text as="h1" font="display" color="text-05">
              Skills
            </Text>
            <Text font="secondary-body" color="text-03">
              Review generated Skill Folder trust packets before GitHub
              approval.
            </Text>
          </div>
          <Button
            prominence="primary"
            icon={SvgSparkle}
            onClick={() => {
              void handleSuggestSkills(selectedBusinessTypes);
            }}
            disabled={
              isSuggesting ||
              selectedBusinessTypes.length === 0 ||
              isKnownSlackDisconnected
            }
            aria-label={isSuggesting ? "Suggesting skills" : "Suggest skills"}
            title={
              isSuggesting
                ? "Skill detection is already running."
                : isKnownSlackDisconnected
                  ? "Connect Slack first - suggestions are mined from your Slack workspace."
                  : selectedBusinessTypes.length === 0
                    ? "Pick a business type below to suggest skills."
                    : "Scan approved evidence for new skill suggestions."
            }
          >
            {isSuggesting ? "Suggesting..." : "Suggest Skills"}
          </Button>
        </div>
        <div className="pt-4">
          <InputSearch
            placeholder="Search skills..."
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
          />
        </div>
        <div className="pt-4">
          <Divider paddingParallel="md" paddingPerpendicular="fit" />
        </div>
      </div>

      <SettingsLayouts.Body>
        {isPollingSkills && (
          <div
            className="flex items-center gap-2"
            role="status"
            aria-live="polite"
          >
            <SvgLoader className="h-4 w-4 animate-spin text-text-03" />
            <Text font="secondary-body" color="text-03">
              Checking for new and updated skills…
            </Text>
          </div>
        )}
        {/* Unset → everyone sees the picker (admin edits, non-admin sees "ask
            an admin"). Set → only admins keep the picker to change it; everyone
            else goes straight to the floor. */}
        {(selectedBusinessTypes.length === 0 || isAdmin) && (
          <SkilllayerBusinessTypePicker
            selected={selectedBusinessTypes}
            isAdmin={isAdmin}
            isSaving={isSuggesting}
            saveError={suggestError}
            onSave={(next) => {
              void handleSaveBusinessTypes(next);
            }}
          />
        )}
        {bodyContent}
        {selectedBusinessTypes.length > 0 && (
          <SkilllayerFloor
            businessTypes={selectedBusinessTypes}
            settling={isDetectionSettling}
            generatingId={generatingCandidateId}
            onGenerate={(candidateId) => {
              void handleGenerateCandidate(candidateId);
            }}
            onReground={(candidateId) => {
              void handleGenerateCandidate(candidateId);
            }}
          />
        )}
      </SettingsLayouts.Body>
    </SettingsLayouts.Root>
  );
}
