import { render, screen } from "@tests/setup/test-utils";
import userEvent from "@testing-library/user-event";

import SkilllayerSkillRecord from "@/sections/skilllayer/SkilllayerSkillRecord";
import { ReadinessStatus } from "@/lib/trustPacket/types";
import type { TrustPacketSkillIndexItem } from "@/lib/trustPacket/types";

const READY_SKILL: TrustPacketSkillIndexItem = {
  skill_slug: "refund_eligibility",
  source_bundle_hash:
    "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  run_id: "22222222-2222-4222-8222-222222222222",
  readiness: ReadinessStatus.READY,
  pr_url: "https://github.com/swish/agent-skills/pull/17",
  last_refreshed_at: "2026-05-19T12:00:00Z",
  stale_after: "2026-05-19T12:01:00Z",
  blocker_count: 0,
  ui_copy: "Trust packet is ready for review",
};

describe("SkilllayerSkillRecord", () => {
  it("renders the reviewer skill index record", () => {
    render(<SkilllayerSkillRecord skill={READY_SKILL} />);

    expect(
      screen.getByRole("link", { name: "/refund_eligibility" })
    ).toHaveAttribute(
      "href",
      "/app/skills/refund_eligibility?source_bundle_hash=sha256%3A" +
        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" +
        "&run_id=22222222-2222-4222-8222-222222222222"
    );
    expect(screen.getByText("Ready")).toBeInTheDocument();
    expect(screen.getByText("PR #17 linked")).toBeInTheDocument();
    expect(
      screen.getByText("Last refreshed May 19, 2026, 12:00 PM UTC")
    ).toBeInTheDocument();
    expect(screen.getByText("sha256:aaaaaaaa")).toBeInTheDocument();
    expect(screen.getByText("22222222")).toBeInTheDocument();
    expect(
      screen.getByText("Trust packet is ready for review")
    ).toBeInTheDocument();
    expect(
      screen.queryByText(
        "Answer whether a customer is eligible, ineligible, or needs escalation."
      )
    ).not.toBeInTheDocument();
  });

  it("renders blocked reviewer state with plural blockers", () => {
    render(
      <SkilllayerSkillRecord
        skill={{
          ...READY_SKILL,
          readiness: ReadinessStatus.BLOCKED,
          blocker_count: 3,
        }}
      />
    );

    expect(screen.getByText("Blocked")).toBeInTheDocument();
    expect(screen.getByText("3 blockers")).toBeInTheDocument();
  });

  // Regression: ISSUE-002 — a validation_failed skill whose PR was merged
  // rendered the green "Ready to use" badge, masking the failure on the approval
  // surface (publish_state=pr_merged overrode readiness in StatusPill).
  // Found by /qa on 2026-06-22
  // Report: .gstack/qa-reports/qa-report-vertical-catalog-2026-06-22.md
  it("shows the real readiness, not 'Ready to use', for a merged but validation-failed skill", () => {
    render(
      <SkilllayerSkillRecord
        skill={{
          ...READY_SKILL,
          readiness: ReadinessStatus.VALIDATION_FAILED,
          publish_state: "pr_merged",
          blocker_count: 4,
        }}
      />
    );

    expect(screen.getByText("Validation failed")).toBeInTheDocument();
    expect(screen.queryByText("Ready to use")).not.toBeInTheDocument();
    expect(screen.getByText("4 blockers")).toBeInTheDocument();
  });

  it("keeps the legacy detail href when source identity is absent", () => {
    render(
      <SkilllayerSkillRecord
        skill={{
          ...READY_SKILL,
          source_bundle_hash: null,
          run_id: null,
        }}
      />
    );

    expect(
      screen.getByRole("link", { name: "/refund_eligibility" })
    ).toHaveAttribute("href", "/app/skills/refund_eligibility");
  });

  it("renders a delete action for reviewers who can remove the skill", async () => {
    const user = userEvent.setup();
    const onDelete = jest.fn();

    render(
      <SkilllayerSkillRecord
        skill={READY_SKILL}
        canDelete
        onDelete={onDelete}
      />
    );

    await user.click(
      screen.getByRole("button", { name: "Delete /refund_eligibility" })
    );

    expect(onDelete).toHaveBeenCalledTimes(1);
  });

  it("labels the disabled delete action with the active operation", () => {
    render(
      <SkilllayerSkillRecord
        skill={READY_SKILL}
        canDelete
        isDeleting
        onDelete={jest.fn()}
      />
    );

    expect(
      screen.getByRole("button", { name: "Deleting /refund_eligibility" })
    ).toHaveAttribute(
      "title",
      "Delete is disabled while this skill is being removed."
    );
    expect(screen.getByText("Deleting...")).toBeInTheDocument();
  });
});
