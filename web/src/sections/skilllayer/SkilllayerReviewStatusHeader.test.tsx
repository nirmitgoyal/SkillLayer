import { render, screen } from "@tests/setup/test-utils";

import SkilllayerReviewStatusHeader from "@/sections/skilllayer/SkilllayerReviewStatusHeader";
import {
  ProjectionCheckStatus,
  ProjectionFreshnessStatus,
  ReadinessStatus,
} from "@/lib/trustPacket/types";
import type { TrustPacketProjection } from "@/lib/trustPacket/types";

const SAFE_PR_URL = "https://github.com/swish/agent-skills/pull/17";
const SAFE_SKILL_DIRECTORY_URL =
  "https://github.com/swish/agent-skills/tree/main/refund_eligibility";
const SKILL_DESCRIPTION =
  "Decide whether a Swish customer is eligible, ineligible, or needs escalation for a refund request.";
const DIRECTORY_ENTRIES = [{ path: "SKILL.md", entry_type: "file" }] as const;

const PROJECTION: TrustPacketProjection = {
  projection_kind: "artifact",
  skill_slug: "refund_eligibility",
  skill_description: SKILL_DESCRIPTION,
  directory_entries: [...DIRECTORY_ENTRIES],
  source_bundle_hash:
    "sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe",
  run_id: "22222222-2222-4222-8222-222222222222",
  readiness: ReadinessStatus.READY,
  is_ready: true,
  ui_copy: "Trust packet is ready for review",
  ready_blockers: [],
  runtime_locked: true,
  runtime_import_eligible: false,
  runtime_gate_id: null,
  runtime_lock_copy:
    "ElevenLabs import/use remains locked until reviewed/import verification passes.",
  pr: {
    url: SAFE_PR_URL,
    is_safe_url: true,
    skill_directory_url: SAFE_SKILL_DIRECTORY_URL,
    head_sha: "head123",
    validated_head_sha: "abc123",
    publish_state: "updated",
    check_status: ProjectionCheckStatus.PASSED,
  },
  freshness: {
    status: ProjectionFreshnessStatus.FRESH,
    last_refreshed_at: "2026-05-19T12:00:00Z",
    stale_after: "2026-05-19T12:01:00Z",
    etag: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  },
  approved_source_count: 2,
  claim_count: 2,
  test_count: 2,
  blocker_count: 0,
  runtime_profiles: ["elevenlabs"],
  claim_evidence_test_rows: [],
};

describe("SkilllayerReviewStatusHeader", () => {
  it("renders only status and the merged skill link for ready skills", () => {
    render(<SkilllayerReviewStatusHeader projection={PROJECTION} />);

    expect(screen.getByRole("heading", { name: "Status" })).toBeVisible();
    expect(screen.getByText("Ready")).toBeVisible();
    expect(screen.getByRole("link", { name: "View skill" })).toHaveAttribute(
      "href",
      SAFE_SKILL_DIRECTORY_URL
    );
    expect(
      screen.queryByText("Trust packet is ready for review")
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Source snapshot")).not.toBeInTheDocument();
    expect(screen.queryByText("PR head")).not.toBeInTheDocument();
    expect(screen.queryByText("Check status")).not.toBeInTheDocument();
    expect(screen.queryByText("Validated head")).not.toBeInTheDocument();
    expect(
      screen.queryByText("Opens the merged skill directory on GitHub.")
    ).not.toBeInTheDocument();
  });

  it("renders the merged skill directory as a native new-tab link", () => {
    render(<SkilllayerReviewStatusHeader projection={PROJECTION} />);

    const openPrLink = screen.getByRole("link", { name: "View skill" });

    expect(openPrLink).toHaveAttribute("href", SAFE_SKILL_DIRECTORY_URL);
    expect(openPrLink).toHaveAttribute("target", "_blank");
    expect(openPrLink).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("does not render runtime gate internals", () => {
    render(<SkilllayerReviewStatusHeader projection={PROJECTION} />);

    expect(screen.queryByLabelText("Runtime gate")).not.toBeInTheDocument();
    expect(screen.queryByText("Runtime locked")).not.toBeInTheDocument();
    expect(
      screen.queryByText(
        "ElevenLabs import/use remains locked until reviewed/import verification passes."
      )
    ).not.toBeInTheDocument();
  });

  it("does not add runtime controls for reviewed import eligible projections", () => {
    render(
      <SkilllayerReviewStatusHeader
        projection={{
          ...PROJECTION,
          runtime_locked: false,
          runtime_import_eligible: true,
          runtime_gate_id: "33333333-3333-4333-8333-333333333333",
          runtime_lock_copy:
            "Reviewed/import verification passed. Runtime import is eligible, but this read-only projection still does not install, activate, sandbox-push, or execute the skill.",
        }}
      />
    );

    expect(screen.getByRole("heading", { name: "Status" })).toBeVisible();
    expect(screen.getByRole("link", { name: "View skill" })).toBeVisible();
    expect(
      screen.queryByRole("button", { name: /import/i })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /activate/i })
    ).not.toBeInTheDocument();
  });

  it("does not render a skill link when the skill is not ready", () => {
    render(
      <SkilllayerReviewStatusHeader
        projection={{
          ...PROJECTION,
          readiness: ReadinessStatus.BLOCKED,
          is_ready: false,
          pr: {
            ...PROJECTION.pr,
            url: "https://example.com/swish/agent-skills/pull/17",
            is_safe_url: false,
          },
        }}
      />
    );

    expect(screen.getByText("Blocked")).toBeVisible();
    expect(
      screen.queryByRole("link", { name: "View skill" })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Open PR" })
    ).not.toBeInTheDocument();
  });
});
