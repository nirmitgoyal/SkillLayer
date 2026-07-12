"use client";

import { useRouter } from "next/navigation";
import { Button, Text } from "@opal/components";
import { SvgShield } from "@opal/icons";

import * as SettingsLayouts from "@/layouts/settings-layouts";
import { trustPacketErrorDetail } from "@/lib/trustPacket/errors";
import { isLifecycleProjection } from "@/lib/trustPacket/status";
import { skillSlugToDisplayName } from "@/lib/trustPacket/status";
import { useTrustPacketSkill } from "@/lib/trustPacket/svc";
import type { TrustPacketDirectoryEntry } from "@/lib/trustPacket/types";
import { SkilllayerActionScriptReview } from "@/sections/skilllayer/SkilllayerActionScriptReview";
import SkilllayerReviewStatusHeader from "@/sections/skilllayer/SkilllayerReviewStatusHeader";

interface SkilllayerSkillDetailPageProps {
  skillSlug: string;
  sourceBundleHash?: string | null;
  runId?: string | null;
}

const PROJECTION_ERROR_FALLBACK =
  "The trust-packet projection did not return a readable error.";

function DirectoryOverview({
  entries,
}: {
  entries: TrustPacketDirectoryEntry[];
}) {
  return (
    <section
      aria-labelledby="skilllayer-directory-overview-heading"
      className="flex min-w-0 flex-col gap-3 rounded-08 border border-border-01 bg-background-tint-00 p-4"
    >
      <Text
        as="h2"
        font="heading-h3"
        color="text-04"
        id="skilllayer-directory-overview-heading"
      >
        Directory overview
      </Text>
      <ul className="min-w-0 divide-y divide-border-02 rounded-08 border border-border-02 bg-background-neutral-01">
        {entries.map((entry) => (
          <li
            key={`${entry.entry_type}:${entry.path}`}
            className="flex min-w-0 items-center justify-between gap-3 px-3 py-2"
          >
            <span className="min-w-0 break-all">
              <Text font="secondary-mono" color="text-04">
                {entry.entry_type === "directory"
                  ? `${entry.path}/`
                  : entry.path}
              </Text>
            </span>
            <Text font="secondary-action" color="text-03">
              {entry.entry_type}
            </Text>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function SkilllayerSkillDetailPage({
  skillSlug,
  sourceBundleHash,
  runId,
}: SkilllayerSkillDetailPageProps) {
  const router = useRouter();
  const { data, error, mutate } = useTrustPacketSkill(skillSlug, {
    sourceBundleHash,
    runId,
  });
  const displayName = skillSlugToDisplayName(skillSlug);
  const headerDescription =
    data && !isLifecycleProjection(data)
      ? data.is_ready
        ? (data.skill_description ?? data.ui_copy)
        : data.ui_copy
      : (data?.ui_copy ??
        (error ? "Skill details unavailable." : "Loading skill details..."));

  return (
    <SettingsLayouts.Root width="full">
      <h1 className="sr-only">{displayName}</h1>
      <SettingsLayouts.Header
        icon={SvgShield}
        title={displayName}
        description={headerDescription}
        backButton
        onBack={() => router.push("/app/skills")}
        divider
      />

      <SettingsLayouts.Body>
        {error ? (
          <section className="flex min-h-64 flex-col items-start justify-center gap-3 rounded-08 border border-border-01 bg-background-tint-00 p-6">
            <Text as="h2" font="heading-h3" color="text-04">
              Review status unavailable
            </Text>
            <Text as="p" font="secondary-body" color="text-03">
              {trustPacketErrorDetail(error, PROJECTION_ERROR_FALLBACK)}
            </Text>
            <Button
              prominence="secondary"
              onClick={() => {
                void mutate();
              }}
            >
              Retry projection
            </Button>
          </section>
        ) : !data ? (
          <section className="flex min-h-64 items-center rounded-08 border border-border-01 bg-background-tint-00 p-6">
            <Text as="p" font="main-ui-body" color="text-03">
              Loading review status...
            </Text>
          </section>
        ) : data.projection_kind === "lifecycle" ? (
          <section className="flex min-w-0 flex-col gap-4 rounded-08 border border-border-01 bg-background-tint-00 p-4">
            <Text as="h2" font="heading-h3" color="text-04">
              {data.ui_copy}
            </Text>
            <Text as="p" font="main-ui-body" color="text-03">
              {data.runtime_lock_copy}
            </Text>
            <dl className="grid min-w-0 gap-3 md:grid-cols-3">
              <div className="flex min-w-0 flex-col gap-1 rounded-08 border border-border-02 bg-background-neutral-01 p-3">
                <dt>
                  <Text font="secondary-action" color="text-03">
                    Source bundle
                  </Text>
                </dt>
                <dd className="min-w-0 break-all">
                  <Text font="main-ui-mono" color="text-04">
                    {data.source_bundle_hash}
                  </Text>
                </dd>
              </div>
              <div className="flex min-w-0 flex-col gap-1 rounded-08 border border-border-02 bg-background-neutral-01 p-3">
                <dt>
                  <Text font="secondary-action" color="text-03">
                    Run
                  </Text>
                </dt>
                <dd className="min-w-0 break-all">
                  <Text font="main-ui-mono" color="text-04">
                    {data.run_id}
                  </Text>
                </dd>
              </div>
              <div className="flex min-w-0 flex-col gap-1 rounded-08 border border-border-02 bg-background-neutral-01 p-3">
                <dt>
                  <Text font="secondary-action" color="text-03">
                    Runtime
                  </Text>
                </dt>
                <dd>
                  <Text font="main-ui-body" color="text-04">
                    Locked
                  </Text>
                </dd>
              </div>
            </dl>
          </section>
        ) : (
          <>
            <SkilllayerReviewStatusHeader projection={data} />
            <DirectoryOverview entries={data.directory_entries} />
            {data.script_artifacts?.length ? (
              <SkilllayerActionScriptReview projection={data} />
            ) : null}
          </>
        )}
      </SettingsLayouts.Body>
    </SettingsLayouts.Root>
  );
}
