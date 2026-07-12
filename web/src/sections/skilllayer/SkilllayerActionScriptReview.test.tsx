import { render, screen } from "@tests/setup/test-utils";

import {
  ProjectionCheckStatus,
  ProjectionFreshnessStatus,
  ReadinessStatus,
} from "@/lib/trustPacket/types";
import type { TrustPacketProjection } from "@/lib/trustPacket/types";
import { SkilllayerActionScriptReview } from "@/sections/skilllayer/SkilllayerActionScriptReview";

const XSS = "<script>alert(1)</script><img src=x onerror=alert(2)>";

function projection(
  overrides: Partial<TrustPacketProjection> = {}
): TrustPacketProjection {
  return {
    projection_kind: "artifact",
    skill_slug: "refund_eligibility",
    skill_description: "Decide refund eligibility.",
    directory_entries: [],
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
      url: "https://github.com/swish/agent-skills/pull/17",
      is_safe_url: true,
      skill_directory_url:
        "https://github.com/swish/agent-skills/tree/main/refund_eligibility",
      head_sha: "abc123",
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
    approved_source_count: 1,
    claim_count: 1,
    test_count: 1,
    blocker_count: 0,
    runtime_profiles: ["elevenlabs"],
    claim_evidence_test_rows: [],
    script_artifacts: [
      { path: "scripts/refund.py", language: "python", body: XSS },
    ],
    capability_manifest: { action: "razorpay.refund.create" },
    scan_verdict: { status: "passed", findings: [] },
    egress_summary: {
      action: "razorpay.refund.create",
      reversible: true,
      allowed_hosts: ["api.razorpay.com"],
      allowed_endpoints: ["POST /v1/payments/{payment_id}/refund"],
      required_env_vars: ["RAZORPAY_KEY_ID"],
      required_scopes: [],
    },
    ...overrides,
  } as TrustPacketProjection;
}

describe("SkilllayerActionScriptReview", () => {
  it("renders the egress summary and script body", () => {
    render(<SkilllayerActionScriptReview projection={projection()} />);
    expect(screen.getByText("api.razorpay.com")).toBeVisible();
    expect(screen.getByText("RAZORPAY_KEY_ID")).toBeVisible();
  });

  it("renders the script body as ESCAPED TEXT — never parses HTML (HR-X)", () => {
    const { container } = render(
      <SkilllayerActionScriptReview projection={projection()} />
    );
    // The literal string appears as a text node...
    expect(screen.getByText(XSS)).toBeInTheDocument();
    // ...and NO <script>/<img> element was ever created from it.
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
  });

  it("shows a flagged badge when the scan verdict is flagged", () => {
    render(
      <SkilllayerActionScriptReview
        projection={projection({
          scan_verdict: { status: "flagged", findings: [] },
        })}
      />
    );
    expect(screen.getByText(/flagged/i)).toBeVisible();
  });

  it("returns null when there are no script artifacts", () => {
    const { container } = render(
      <SkilllayerActionScriptReview
        projection={projection({ script_artifacts: [] })}
      />
    );
    expect(container).toBeEmptyDOMElement();
  });
});
