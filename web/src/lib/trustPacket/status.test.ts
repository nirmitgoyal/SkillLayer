import {
  filterTrustPacketSkills,
  formatDateTimeForReviewer,
  getOpenPrAction,
  hasNonTerminalSkill,
  isNonTerminalReadiness,
  getReadinessMeta,
  skillSlugToDisplayName,
  trustPacketSkillApiPath,
} from "@/lib/trustPacket/status";
import {
  ProjectionCheckStatus,
  ProjectionFreshnessStatus,
  ReadinessStatus,
} from "@/lib/trustPacket/types";
import type {
  TrustPacketProjection,
  TrustPacketSkillIndexItem,
} from "@/lib/trustPacket/types";

const SAFE_PR_URL = "https://github.com/swish/agent-skills/pull/17";
const SAFE_SKILL_DIRECTORY_URL =
  "https://github.com/swish/agent-skills/tree/main/refund_eligibility";
const SKILL_DESCRIPTION =
  "Decide whether a Swish customer is eligible, ineligible, or needs escalation for a refund request.";
const DIRECTORY_ENTRIES = [{ path: "SKILL.md", entry_type: "file" }] as const;
const THEME_PRIMARY_TOKEN = "theme-primary";

const READINESS_META_CASES = [
  {
    status: ReadinessStatus.READY,
    label: "Ready",
    expectedTokens: [
      "border-status-success-02",
      "bg-status-success-00",
      "text-status-success-05",
    ],
  },
  {
    status: ReadinessStatus.BLOCKED,
    label: "Blocked",
    expectedTokens: [
      "border-status-warning-02",
      "bg-status-warning-00",
      "text-status-warning-05",
    ],
  },
  {
    status: ReadinessStatus.NEEDS_SOURCE,
    label: "needs source",
    expectedTokens: [
      "border-status-warning-02",
      "bg-status-warning-00",
      "text-status-warning-05",
    ],
  },
  {
    status: ReadinessStatus.SOURCE_CONFLICT,
    label: "Source conflict",
    expectedTokens: [
      "border-status-warning-02",
      "bg-status-warning-00",
      "text-status-warning-05",
    ],
  },
  {
    status: ReadinessStatus.VALIDATION_FAILED,
    label: "Validation failed",
    expectedTokens: [
      "border-status-error-02",
      "bg-status-error-00",
      "text-status-error-05",
    ],
  },
  {
    status: ReadinessStatus.PERMISSION_DENIED,
    label: "Permission denied",
    expectedTokens: [
      "border-status-error-02",
      "bg-status-error-00",
      "text-status-error-05",
    ],
  },
  {
    status: ReadinessStatus.STALE,
    label: "Stale",
    expectedTokens: [
      "border-border-02",
      "bg-background-tint-02",
      "text-text-03",
    ],
  },
  {
    status: ReadinessStatus.DRAFT,
    label: "Draft",
    expectedTokens: [
      "border-border-02",
      "bg-background-tint-02",
      "text-text-03",
    ],
  },
  {
    status: ReadinessStatus.CI_PENDING,
    label: "CI pending",
    expectedTokens: [
      "border-status-info-02",
      "bg-status-info-00",
      "text-status-info-05",
    ],
  },
  {
    status: ReadinessStatus.GENERATION_IN_PROGRESS,
    label: "Generation in progress",
    expectedTokens: [
      "border-status-info-02",
      "bg-status-info-00",
      "text-status-info-05",
    ],
  },
] as const;

function skillIndexItem(
  overrides: Partial<TrustPacketSkillIndexItem> = {}
): TrustPacketSkillIndexItem {
  return {
    skill_slug: "refund_eligibility",
    source_bundle_hash:
      "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    run_id: "22222222-2222-4222-8222-222222222222",
    readiness: ReadinessStatus.READY,
    pr_url: SAFE_PR_URL,
    last_refreshed_at: "2026-05-19T12:00:00Z",
    stale_after: "2026-05-19T12:15:00Z",
    blocker_count: 0,
    ui_copy: "Ready for review.",
    ...overrides,
  };
}

function projection(
  overrides: Partial<TrustPacketProjection> = {}
): TrustPacketProjection {
  return {
    projection_kind: "artifact",
    skill_slug: "refund_eligibility",
    skill_description: SKILL_DESCRIPTION,
    directory_entries: [...DIRECTORY_ENTRIES],
    source_bundle_hash:
      "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    run_id: "22222222-2222-4222-8222-222222222222",
    readiness: ReadinessStatus.READY,
    is_ready: true,
    ui_copy: "Ready for review.",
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
      head_sha: "abc123",
      validated_head_sha: "abc123",
      publish_state: "updated",
      check_status: ProjectionCheckStatus.PASSED,
    },
    freshness: {
      status: ProjectionFreshnessStatus.FRESH,
      last_refreshed_at: "2026-05-19T12:00:00Z",
      stale_after: "2026-05-19T12:15:00Z",
      etag: "trust-packet-etag",
    },
    approved_source_count: 1,
    claim_count: 1,
    test_count: 1,
    blocker_count: 0,
    runtime_profiles: ["elevenlabs.md"],
    claim_evidence_test_rows: [],
    ...overrides,
  };
}

describe("getReadinessMeta", () => {
  it.each(READINESS_META_CASES)(
    "keeps %s on the expected semantic token family",
    ({ status, label, expectedTokens }) => {
      const meta = getReadinessMeta(status);

      expect(meta.label).toBe(label);
      for (const token of expectedTokens) {
        expect(meta.className).toContain(token);
      }
      expect(meta.className).not.toContain(THEME_PRIMARY_TOKEN);
    }
  );
});

function expectSemanticTokenFamily(
  className: string,
  expectedTokens: readonly string[]
) {
  for (const token of expectedTokens) {
    expect(className).toContain(token);
  }
  expect(className).not.toContain(THEME_PRIMARY_TOKEN);
}

describe("skillSlugToDisplayName", () => {
  it("renders the V1 skill slug as a reviewer path", () => {
    expect(skillSlugToDisplayName("refund_eligibility")).toBe(
      "/refund_eligibility"
    );
  });
});

describe("filterTrustPacketSkills", () => {
  it("keeps secondary search bounded to the real V1 skill", () => {
    const skills = [skillIndexItem()];

    expect(filterTrustPacketSkills(skills, " refund ")).toEqual(skills);
    expect(filterTrustPacketSkills(skills, "/REFUND_ELIGIBILITY")).toEqual(
      skills
    );
    expect(filterTrustPacketSkills(skills, "")).toEqual(skills);
    expect(filterTrustPacketSkills(skills, "invoice")).toEqual([]);
  });
});

describe("formatDateTimeForReviewer", () => {
  it("formats reviewer timestamps in stable UTC", () => {
    expect(formatDateTimeForReviewer("2026-05-19T12:00:00Z")).toBe(
      "May 19, 2026, 12:00 PM UTC"
    );
  });
});

describe("getOpenPrAction", () => {
  it("enables View skill for a ready projection", () => {
    expect(getOpenPrAction(projection())).toEqual({
      enabled: true,
      href: SAFE_SKILL_DIRECTORY_URL,
      label: "View skill",
      reason: "Opens the merged skill directory on GitHub.",
    });
  });

  it("uses the merged skill directory URL for merged PR projections", () => {
    expect(
      getOpenPrAction(
        projection({
          pr: {
            ...projection().pr,
            publish_state: "pr_merged",
          },
        })
      )
    ).toEqual({
      enabled: true,
      href: SAFE_SKILL_DIRECTORY_URL,
      label: "View skill",
      reason: "Opens the merged skill directory on GitHub.",
    });
  });

  it.each([
    ReadinessStatus.BLOCKED,
    ReadinessStatus.PERMISSION_DENIED,
    ReadinessStatus.VALIDATION_FAILED,
    ReadinessStatus.STALE,
    ReadinessStatus.DRAFT,
  ])("does not expose a skill link for non-ready status %s", (readiness) => {
    expect(
      getOpenPrAction(
        projection({
          readiness,
          is_ready: false,
        })
      )
    ).toEqual({
      enabled: false,
      href: null,
      label: "View skill",
      reason: "View skill is available when the skill is ready.",
    });
  });
});

test("trustPacketSkillApiPath includes source and run identity", () => {
  expect(
    trustPacketSkillApiPath("send_discount_offer", {
      sourceBundleHash: "sha256:" + "8".repeat(64),
      runId: "22222222-2222-4222-8222-222222222222",
    })
  ).toBe(
    "/api/trust-packet/skills/send_discount_offer?source_bundle_hash=sha256%3A" +
      "8".repeat(64) +
      "&run_id=22222222-2222-4222-8222-222222222222"
  );
});

test("projection pass and fail states stay represented without changing readiness tokens", () => {
  const passingProjection = projection({
    pr: {
      ...projection().pr,
      check_status: ProjectionCheckStatus.PASSED,
    },
  });
  const failingProjection = projection({
    readiness: ReadinessStatus.VALIDATION_FAILED,
    is_ready: false,
    pr: {
      ...projection().pr,
      check_status: ProjectionCheckStatus.FAILED,
    },
  });

  expect(passingProjection.pr.check_status).toBe(ProjectionCheckStatus.PASSED);
  expect(failingProjection.pr.check_status).toBe(ProjectionCheckStatus.FAILED);
  expectSemanticTokenFamily(
    getReadinessMeta(passingProjection.readiness).className,
    [
      "border-status-success-02",
      "bg-status-success-00",
      "text-status-success-05",
    ]
  );
  expectSemanticTokenFamily(
    getReadinessMeta(failingProjection.readiness).className,
    ["border-status-error-02", "bg-status-error-00", "text-status-error-05"]
  );
});

describe("isNonTerminalReadiness", () => {
  it.each([
    ReadinessStatus.GENERATION_IN_PROGRESS,
    ReadinessStatus.DRAFT,
    ReadinessStatus.CI_PENDING,
  ])(
    "treats %s as non-terminal so the reviewer surface keeps polling",
    (readiness) => {
      expect(isNonTerminalReadiness(readiness)).toBe(true);
    }
  );

  it.each([
    ReadinessStatus.READY,
    ReadinessStatus.PERMISSION_DENIED,
    ReadinessStatus.VALIDATION_FAILED,
    ReadinessStatus.NEEDS_SOURCE,
    ReadinessStatus.SOURCE_CONFLICT,
    ReadinessStatus.BLOCKED,
    ReadinessStatus.STALE,
  ])("treats %s as terminal so polling can stop", (readiness) => {
    expect(isNonTerminalReadiness(readiness)).toBe(false);
  });
});

describe("hasNonTerminalSkill", () => {
  it("is false for an empty index", () => {
    expect(hasNonTerminalSkill([])).toBe(false);
  });

  it("is false when every generated skill has settled", () => {
    expect(
      hasNonTerminalSkill([
        skillIndexItem({ readiness: ReadinessStatus.READY }),
        skillIndexItem({ readiness: ReadinessStatus.VALIDATION_FAILED }),
      ])
    ).toBe(false);
  });

  it("is true while any skill is still generating or awaiting its PR", () => {
    expect(
      hasNonTerminalSkill([
        skillIndexItem({ readiness: ReadinessStatus.READY }),
        skillIndexItem({ readiness: ReadinessStatus.DRAFT }),
      ])
    ).toBe(true);
  });
});
