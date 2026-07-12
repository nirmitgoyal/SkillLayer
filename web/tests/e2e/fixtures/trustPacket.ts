import type { Page } from "@playwright/test";

import {
  ProjectionCheckStatus,
  ProjectionFreshnessStatus,
  ReadinessStatus,
} from "@/lib/trustPacket/types";
import type {
  TrustPacketProjection,
  TrustPacketSkillIndexResponse,
} from "@/lib/trustPacket/types";

const SAFE_PR_URL = "https://github.com/swish/agent-skills/pull/17";
const SAFE_SKILL_DIRECTORY_URL =
  "https://github.com/swish/agent-skills/tree/main/refund_eligibility";
const SEND_DISCOUNT_SKILL_DIRECTORY_URL =
  "https://github.com/parthgupta812/Skills/tree/main/send_discount_offer";
const REFUND_ELIGIBILITY_SKILL_DESCRIPTION =
  "Decide whether a Swish customer is eligible, ineligible, or needs escalation for a refund request.";
const SEND_DISCOUNT_SKILL_DESCRIPTION =
  "Send a targeted WhatsApp discount offer to an eligible customer segment.";
const REFUND_ELIGIBILITY_DIRECTORY_ENTRIES = [
  { path: "REVIEW.md", entry_type: "file" },
  { path: "SKILL.md", entry_type: "file" },
  { path: "approved_sources.json", entry_type: "file" },
  { path: "edge_cases.md", entry_type: "file" },
  { path: "runtimes", entry_type: "directory" },
  { path: "runtimes/elevenlabs.md", entry_type: "file" },
  { path: "sources.json", entry_type: "file" },
  { path: "tests", entry_type: "directory" },
  { path: "tests/test_refund_eligibility.py", entry_type: "file" },
  { path: "trust_packet.json", entry_type: "file" },
] as const;
const SEND_DISCOUNT_DIRECTORY_ENTRIES = [
  { path: "REVIEW.md", entry_type: "file" },
  { path: "SKILL.md", entry_type: "file" },
  { path: "runtimes", entry_type: "directory" },
  { path: "runtimes/whatsapp.md", entry_type: "file" },
  { path: "tests", entry_type: "directory" },
  { path: "tests/test_send_discount_offer.py", entry_type: "file" },
] as const;
const LAST_REFRESHED_AT = "2026-05-19T12:00:00Z";
const STALE_AFTER = "2026-05-19T12:01:00Z";

export const READY_SKILL_INDEX_RESPONSE: TrustPacketSkillIndexResponse = {
  skills: [
    {
      skill_slug: "refund_eligibility",
      source_bundle_hash:
        "sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe",
      run_id: "22222222-2222-4222-8222-222222222222",
      readiness: ReadinessStatus.READY,
      pr_url: SAFE_PR_URL,
      last_refreshed_at: LAST_REFRESHED_AT,
      stale_after: STALE_AFTER,
      blocker_count: 0,
      ui_copy: "Trust packet is ready for review",
    },
  ],
};

export const READY_PROJECTION_RESPONSE: TrustPacketProjection = {
  projection_kind: "artifact",
  skill_slug: "refund_eligibility",
  skill_description: REFUND_ELIGIBILITY_SKILL_DESCRIPTION,
  directory_entries: [...REFUND_ELIGIBILITY_DIRECTORY_ENTRIES],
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
    head_sha: "abc123",
    validated_head_sha: "validated123",
    publish_state: "updated",
    check_status: ProjectionCheckStatus.PASSED,
  },
  freshness: {
    status: ProjectionFreshnessStatus.FRESH,
    last_refreshed_at: LAST_REFRESHED_AT,
    stale_after: STALE_AFTER,
    etag: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  },
  approved_source_count: 2,
  claim_count: 2,
  test_count: 2,
  blocker_count: 0,
  runtime_profiles: ["elevenlabs"],
  claim_evidence_test_rows: [
    {
      claim_id: "claim_refund_window",
      claim_text: "Refund requests are eligible when submitted within policy.",
      evidence_count: 1,
      test_count: 1,
      blocker_count: 0,
      status: ReadinessStatus.READY,
      blocker_messages: [],
    },
    {
      claim_id: "claim-escalation",
      claim_text: "Ambiguous refund cases should be escalated for review.",
      evidence_count: 1,
      test_count: 1,
      blocker_count: 0,
      status: ReadinessStatus.READY,
      blocker_messages: [],
    },
  ],
};

export const SEND_DISCOUNT_LOCKED_PROJECTION_RESPONSE: TrustPacketProjection = {
  ...READY_PROJECTION_RESPONSE,
  skill_slug: "send_discount_offer",
  skill_description: SEND_DISCOUNT_SKILL_DESCRIPTION,
  directory_entries: [...SEND_DISCOUNT_DIRECTORY_ENTRIES],
  source_bundle_hash:
    "sha256:8888888888888888888888888888888888888888888888888888888888888888",
  ui_copy: "Trust packet is ready for review",
  runtime_locked: true,
  runtime_import_eligible: false,
  runtime_gate_id: null,
  runtime_lock_copy:
    "WhatsApp import/use remains locked until reviewed/import verification passes.",
  pr: {
    ...READY_PROJECTION_RESPONSE.pr,
    url: "https://github.com/parthgupta812/Skills/pull/21",
    skill_directory_url: SEND_DISCOUNT_SKILL_DIRECTORY_URL,
    head_sha: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    validated_head_sha: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  },
  runtime_profiles: ["whatsapp"],
  claim_evidence_test_rows: [
    {
      claim_id: "claim_discount_eligible",
      claim_text:
        "Target-segment customers with active campaigns and WhatsApp consent can be eligible.",
      evidence_count: 1,
      test_count: 2,
      blocker_count: 0,
      status: ReadinessStatus.READY,
      blocker_messages: [],
    },
    {
      claim_id: "claim_discount_escalation",
      claim_text:
        "Source conflicts or missing consent require needs_escalation.",
      evidence_count: 1,
      test_count: 3,
      blocker_count: 0,
      status: ReadinessStatus.READY,
      blocker_messages: [],
    },
  ],
};

export const SEND_DISCOUNT_ELIGIBLE_PROJECTION_RESPONSE: TrustPacketProjection =
  {
    ...SEND_DISCOUNT_LOCKED_PROJECTION_RESPONSE,
    runtime_locked: false,
    runtime_import_eligible: true,
    runtime_gate_id: "33333333-3333-4333-8333-333333333333",
    runtime_lock_copy:
      "Reviewed/import verification passed. Runtime import is eligible, but this read-only projection still does not install, activate, sandbox-push, or execute the skill.",
  };

export const PILOT_READY_PROJECTION_RESPONSE: TrustPacketProjection = {
  ...READY_PROJECTION_RESPONSE,
  ui_copy: "Trust packet is ready for Swish review",
  pr: {
    ...READY_PROJECTION_RESPONSE.pr,
    validated_head_sha: "abc123",
  },
  claim_evidence_test_rows: [
    {
      claim_id: "claim_refund_window",
      claim_text:
        "A customer can be eligible when an order was not delivered and the request is within 24 hours.",
      evidence_count: 1,
      test_count: 1,
      blocker_count: 0,
      status: ReadinessStatus.READY,
      blocker_messages: [],
    },
    {
      claim_id: "claim_duplicate_payment",
      claim_text:
        "Duplicate payments should be refunded after payment confirmation.",
      evidence_count: 1,
      test_count: 1,
      blocker_count: 0,
      status: ReadinessStatus.READY,
      blocker_messages: [],
    },
  ],
};

function getReadyProjectionBaselineRow() {
  const row = READY_PROJECTION_RESPONSE.claim_evidence_test_rows[0];

  if (row === undefined) {
    throw new Error(
      "READY_PROJECTION_RESPONSE must include at least one claim evidence test row"
    );
  }

  return row;
}

export const BLOCKED_PROJECTION_RESPONSE: TrustPacketProjection = {
  ...READY_PROJECTION_RESPONSE,
  readiness: ReadinessStatus.NEEDS_SOURCE,
  is_ready: false,
  ui_copy: "Trust packet test needs source",
  ready_blockers: ["Trust packet test needs source"],
  blocker_count: 1,
  claim_evidence_test_rows: [
    getReadyProjectionBaselineRow(),
    {
      claim_id: "claim_support_conflict",
      claim_text:
        "Policy and support-thread conflicts must be marked needs_source instead of silently merged.",
      evidence_count: 1,
      test_count: 1,
      blocker_count: 1,
      status: ReadinessStatus.NEEDS_SOURCE,
      blocker_messages: ["Trust packet test needs source"],
    },
  ],
};

export const ROW_COUNT_MISMATCH_PROJECTION_RESPONSE: TrustPacketProjection = {
  ...BLOCKED_PROJECTION_RESPONSE,
  claim_count: 99,
};

export const UNSAFE_PR_PROJECTION_RESPONSE: TrustPacketProjection = {
  ...BLOCKED_PROJECTION_RESPONSE,
  readiness: ReadinessStatus.BLOCKED,
  ui_copy: "safe GitHub PR URL is missing",
  ready_blockers: ["safe GitHub PR URL is missing"],
  pr: {
    ...BLOCKED_PROJECTION_RESPONSE.pr,
    url: null,
    is_safe_url: false,
  },
};

export const PERMISSION_DENIED_PROJECTION_RESPONSE: TrustPacketProjection = {
  ...READY_PROJECTION_RESPONSE,
  readiness: ReadinessStatus.PERMISSION_DENIED,
  is_ready: false,
  ui_copy: "GitHub permission is denied",
  ready_blockers: ["GitHub permission is denied"],
  pr: {
    ...READY_PROJECTION_RESPONSE.pr,
    url: null,
    is_safe_url: false,
    publish_state: "permission_denied",
  },
};

export const DRAFT_PROJECTION_RESPONSE: TrustPacketProjection = {
  ...READY_PROJECTION_RESPONSE,
  readiness: ReadinessStatus.DRAFT,
  is_ready: false,
  ui_copy: "Trust packet draft is not ready for review",
  ready_blockers: ["Trust packet draft is not ready for review"],
  blocker_count: 1,
  pr: {
    ...READY_PROJECTION_RESPONSE.pr,
    validated_head_sha: null,
    publish_state: "created",
    check_status: ProjectionCheckStatus.PENDING,
  },
};

export const STALE_PROJECTION_RESPONSE: TrustPacketProjection = {
  ...READY_PROJECTION_RESPONSE,
  readiness: ReadinessStatus.STALE,
  is_ready: false,
  ui_copy: "Projection cache is stale",
  ready_blockers: ["Projection cache is stale"],
  freshness: {
    ...READY_PROJECTION_RESPONSE.freshness,
    status: ProjectionFreshnessStatus.STALE,
  },
};

export const GITHUB_UNAVAILABLE_PROJECTION_RESPONSE: TrustPacketProjection = {
  ...READY_PROJECTION_RESPONSE,
  readiness: ReadinessStatus.STALE,
  is_ready: false,
  ui_copy: "GitHub projection is unavailable",
  ready_blockers: ["GitHub projection is unavailable"],
  blocker_count: 1,
  pr: {
    ...READY_PROJECTION_RESPONSE.pr,
    validated_head_sha: null,
    publish_state: "rate_limited",
    check_status: ProjectionCheckStatus.UNAVAILABLE,
  },
  freshness: {
    ...READY_PROJECTION_RESPONSE.freshness,
    status: ProjectionFreshnessStatus.GITHUB_UNAVAILABLE,
  },
};

export const VALIDATION_FAILED_PROJECTION_RESPONSE: TrustPacketProjection = {
  ...READY_PROJECTION_RESPONSE,
  readiness: ReadinessStatus.VALIDATION_FAILED,
  is_ready: false,
  ui_copy: "GitHub exact-head validation failed",
  ready_blockers: ["GitHub exact-head validation failed"],
  pr: {
    ...READY_PROJECTION_RESPONSE.pr,
    check_status: ProjectionCheckStatus.FAILED,
  },
};

export async function mockTrustPacketApi(
  page: Page,
  detailResponse = READY_PROJECTION_RESPONSE,
  indexResponse = READY_SKILL_INDEX_RESPONSE,
  skillSlug = "refund_eligibility"
) {
  await page.route("**/api/trust-packet/skills", async (route) => {
    await route.fulfill({ status: 200, json: indexResponse });
  });

  await page.route(
    (url) => url.pathname === `/api/trust-packet/skills/${skillSlug}`,
    async (route) => {
      await route.fulfill({ status: 200, json: detailResponse });
    }
  );
}
