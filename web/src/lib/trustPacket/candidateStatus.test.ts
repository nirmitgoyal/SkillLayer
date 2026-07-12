import {
  getCandidateBannerSpec,
  getCandidateViewPrAction,
} from "@/lib/trustPacket/candidateStatus";
import { CandidateSkillStatus } from "@/lib/trustPacket/candidates";
import type { CandidateReviewProjection } from "@/lib/trustPacket/candidates";
import { ReadinessStatus } from "@/lib/trustPacket/types";

function projection(
  overrides: Partial<CandidateReviewProjection> = {}
): CandidateReviewProjection {
  return {
    id: "c1",
    name: "Refund eligibility",
    status: ReadinessStatus.READY,
    candidate_status: CandidateSkillStatus.OPENED,
    blockers: [],
    source_snapshot_hash: null,
    run_id: null,
    last_refreshed: "2026-06-11T12:00:00Z",
    behavior_md: "## What\n\nx",
    sources: [],
    tests: { pass_count: 0, fail_count: 0, edge_cases: 0, rows: [] },
    runtime: { existing_skill: null, similarity_pct: null },
    cost: null,
    conflicts: [],
    pr_url: "https://github.com/swish-skilllayer/agent-skills/pull/17",
    ...overrides,
  };
}

describe("getCandidateViewPrAction", () => {
  it("shows the link only when OPENED with a pr_url", () => {
    expect(getCandidateViewPrAction(projection()).show).toBe(true);
  });
  it("omits the link when not OPENED", () => {
    expect(
      getCandidateViewPrAction(
        projection({ candidate_status: CandidateSkillStatus.PENDING_PR })
      ).show
    ).toBe(false);
  });
  it("omits the link when pr_url is null", () => {
    expect(getCandidateViewPrAction(projection({ pr_url: null })).show).toBe(
      false
    );
  });
});

describe("getCandidateBannerSpec", () => {
  it("returns a neutral stale banner with a re-run recovery", () => {
    const spec = getCandidateBannerSpec(
      projection({ status: ReadinessStatus.STALE })
    );
    expect(spec?.tier).toBe("neutral");
    expect(spec?.recoveryLabel).toBe("Re-run detection");
  });
  it("returns no banner for READY", () => {
    expect(getCandidateBannerSpec(projection())).toBeNull();
  });
  it("returns an error banner for VALIDATION_FAILED", () => {
    const spec = getCandidateBannerSpec(
      projection({ status: ReadinessStatus.VALIDATION_FAILED })
    );
    expect(spec?.tier).toBe("error");
  });
});
