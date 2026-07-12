import Link from "next/link";
import type { Route } from "next";
import { Button, Text } from "@opal/components";
import { SvgTrash } from "@opal/icons";

import {
  formatBlockerLabel,
  formatDateTimeForReviewer,
  skillSlugToDisplayName,
} from "@/lib/trustPacket/status";
import type { TrustPacketSkillIndexItem } from "@/lib/trustPacket/types";
import StatusPill from "@/sections/skilllayer/StatusPill";

function shortSourceHash(sourceBundleHash: string | null): string | null {
  if (!sourceBundleHash) {
    return null;
  }

  const [algorithm, hash] = sourceBundleHash.split(":");
  if (!algorithm || !hash) {
    return sourceBundleHash;
  }

  return `${algorithm}:${hash.slice(0, 8)}`;
}

function shortRunId(runId: string | null): string | null {
  return runId ? runId.slice(0, 8) : null;
}

function formatPrStateText(prUrl: string | null): string {
  if (!prUrl) {
    return "PR not opened";
  }

  const pullRequestNumber = prUrl.match(/\/pull\/([1-9][0-9]*)\/?$/)?.[1];
  return pullRequestNumber ? `PR #${pullRequestNumber} linked` : "PR linked";
}

interface SkilllayerSkillRecordProps {
  skill: TrustPacketSkillIndexItem;
  canDelete?: boolean;
  isDeleting?: boolean;
  onDelete?: () => void;
}

export default function SkilllayerSkillRecord({
  skill,
  canDelete = false,
  isDeleting = false,
  onDelete,
}: SkilllayerSkillRecordProps) {
  const params = new URLSearchParams();
  if (skill.source_bundle_hash) {
    params.set("source_bundle_hash", skill.source_bundle_hash);
  }
  if (skill.run_id) {
    params.set("run_id", skill.run_id);
  }
  const queryString = params.toString();
  const detailHref = `/app/skills/${skill.skill_slug}${
    queryString ? `?${queryString}` : ""
  }` as Route;
  const displayName = skillSlugToDisplayName(skill.skill_slug);
  const prStateText = formatPrStateText(skill.pr_url);
  const sourceIdentity = shortSourceHash(skill.source_bundle_hash);
  const runIdentity = shortRunId(skill.run_id);
  const deleteLabel = isDeleting
    ? `Deleting ${displayName}`
    : `Delete ${displayName}`;

  return (
    <article className="flex min-w-0 flex-col gap-3 rounded-08 border border-border-01 bg-background-tint-00 p-3">
      <div className="flex min-w-0 flex-col gap-2 md:flex-row md:items-start md:justify-between">
        <div className="flex min-w-0 flex-col gap-1">
          <Link
            href={detailHref}
            className="min-w-0 max-w-full rounded-04 text-action-link-04 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:ring-2 focus-visible:ring-border-04"
          >
            <Text font="main-ui-action" color="inherit">
              {displayName}
            </Text>
          </Link>
          <Text as="p" font="secondary-body" color="text-03">
            {skill.ui_copy}
          </Text>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <StatusPill
            status={skill.readiness}
            publishState={skill.publish_state}
            className="shrink-0"
          />
          {canDelete && onDelete && (
            <Button
              variant="danger"
              prominence="tertiary"
              size="sm"
              icon={SvgTrash}
              onClick={onDelete}
              disabled={isDeleting}
              aria-label={deleteLabel}
              title={
                isDeleting
                  ? "Delete is disabled while this skill is being removed."
                  : undefined
              }
            >
              {isDeleting ? "Deleting..." : "Delete"}
            </Button>
          )}
        </div>
      </div>

      <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
        <Text font="secondary-body" color="text-03">
          {prStateText}
        </Text>
        <Text font="secondary-body" color="text-03">
          {formatBlockerLabel(skill.blocker_count)}
        </Text>
        <Text font="secondary-body" color="text-03">
          {`Last refreshed ${formatDateTimeForReviewer(
            skill.last_refreshed_at
          )}`}
        </Text>
      </div>

      {(sourceIdentity || runIdentity) && (
        <div
          aria-label="Skill review identity"
          className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1"
        >
          {sourceIdentity && (
            <span className="flex min-w-0 items-baseline gap-1">
              <Text as="span" font="secondary-body" color="text-03">
                Source
              </Text>
              <span className="min-w-0 break-all">
                <Text as="span" font="secondary-mono" color="text-04">
                  {sourceIdentity}
                </Text>
              </span>
            </span>
          )}
          {runIdentity && (
            <span className="flex min-w-0 items-baseline gap-1">
              <Text as="span" font="secondary-body" color="text-03">
                Run
              </Text>
              <span className="min-w-0 break-all">
                <Text as="span" font="secondary-mono" color="text-04">
                  {runIdentity}
                </Text>
              </span>
            </span>
          )}
        </div>
      )}
    </article>
  );
}
