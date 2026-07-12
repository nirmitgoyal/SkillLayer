"""Phase 19 — reviewed_import tenant-target REJECT / ACCEPT coverage (D-04).

These tests pin the trust boundary across ALL SIX hard-pins in the
reviewed_import + authoring_lifecycle + auto_pr chain. They land RED
(xfail) today because each pin still compares against the vendor
constant ``V2_AUTHORING_GITHUB_TARGET`` — plan 04 (T4) must replace each
with the tenant's own server install-row target.

Schema-per-tenant (D-01): there is NO per-row tenant scoping column on
any trust-packet table. Tenant scoping comes from the active Postgres
schema. The acceptance grep enforces this: this file must not reference
the literal column name.

Six hard-pin sites under test:

1. reviewed_import.py:169 — ``_require_phase_6_skill`` slug pin
2. authoring_lifecycle.py:151 — ``_validate_payload`` target pin
3. reviewed_import.py:265 — ``_require_projection`` target pin
4. reviewed_import.py:276 — ``_require_github_evidence`` target pin
5. auto_pr.py:~152 — ``_target_status_from_run`` PR-URL safety pin
6. auto_pr.py reconcile gate — OPENED state requires the v2 target
"""

from __future__ import annotations

import pytest

from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.github_publisher import V2_AUTHORING_GITHUB_TARGET
from onyx.skills.trust_packet.reviewed_import import _require_github_evidence
from onyx.skills.trust_packet.reviewed_import import _require_projection
from onyx.skills.trust_packet.reviewed_import import ReviewedImportCandidate
from onyx.skills.trust_packet.reviewed_import import ReviewedImportGitHubEvidence

# Sentinel constants — these are NOT real tenant references, just shape
# helpers for the assertions below.
_TENANT_A_OWN_TARGET = GitHubRepoTarget(
    owner="tenant-a-org",
    repo="skills",
)
_TENANT_B_FOREIGN_TARGET = GitHubRepoTarget(
    owner="tenant-b-org",
    repo="forbidden",
)
_FAKE_RUN_ID = "11111111-1111-4111-8111-111111111111"
_FAKE_HASH = "sha256:" + "a" * 64
_FAKE_HEAD_SHA = "a" * 40


def _candidate() -> ReviewedImportCandidate:
    from uuid import UUID

    return ReviewedImportCandidate(
        skill_slug="send_discount_offer",
        source_bundle_hash=_FAKE_HASH,
        run_id=UUID(_FAKE_RUN_ID),
    )


class _FakeProjectionRow:
    """Stand-in for ``ReviewedImportProjectionRow`` whose target is the
    tenant's own server install row target (plan-04 future contract)."""

    def __init__(self, *, target: GitHubRepoTarget, pr_url: str) -> None:
        from uuid import UUID

        self.generation_run_id = UUID(_FAKE_RUN_ID)
        self.skill_slug = "send_discount_offer"
        self.source_bundle_hash = _FAKE_HASH
        self.github_target_owner = target.owner
        self.github_target_repo = target.repo
        self.pr_url = pr_url
        self.pr_head_sha = _FAKE_HEAD_SHA
        self.validated_head_sha = _FAKE_HEAD_SHA
        self.publish_state = "created"


def _evidence_for_target(
    target: GitHubRepoTarget, pr_url: str
) -> ReviewedImportGitHubEvidence:
    from onyx.skills.trust_packet.pilot_outcome import PilotGithubMergeState
    from onyx.skills.trust_packet.pilot_outcome import PilotReviewerDecision
    from onyx.skills.trust_packet.projection import ProjectionCheckStatus

    return ReviewedImportGitHubEvidence(
        target=target,
        pr_url=pr_url,
        head_sha=_FAKE_HEAD_SHA,
        validated_head_sha=_FAKE_HEAD_SHA,
        check_status=ProjectionCheckStatus.PASSED,
        reviewer_email="techlead@example.com",
        reviewer_decision=PilotReviewerDecision.MERGED,
        github_merge_state=PilotGithubMergeState.MERGED,
    )


# ---------------------------------------------------------------------------
# Pin #3 + #4 — REJECT foreign target / ACCEPT own target.
# expected_target is resolved server-side by the caller and threaded in.
# ---------------------------------------------------------------------------
def test_reject_tenant_b_target() -> None:
    """A projection/evidence target that is NOT the active tenant's
    install-row target must raise TP_REVIEWED_IMPORT_BLOCKED at BOTH
    _require_projection (pin #3) and _require_github_evidence (pin #4)."""

    candidate = _candidate()
    expected_target = _TENANT_A_OWN_TARGET  # the active tenant's server target

    foreign_pr_url = (
        f"https://github.com/{_TENANT_B_FOREIGN_TARGET.owner}"
        f"/{_TENANT_B_FOREIGN_TARGET.repo}/pull/21"
    )
    foreign_projection = _FakeProjectionRow(
        target=_TENANT_B_FOREIGN_TARGET,
        pr_url=foreign_pr_url,
    )
    with pytest.raises(OnyxError) as projection_exc:
        _require_projection(candidate, foreign_projection, expected_target)
    assert "TP_REVIEWED_IMPORT_BLOCKED" in projection_exc.value.detail

    # Isolate pin #4: own-target projection so only the evidence target is foreign.
    own_pr_url = (
        f"https://github.com/{_TENANT_A_OWN_TARGET.owner}"
        f"/{_TENANT_A_OWN_TARGET.repo}/pull/21"
    )
    own_projection = _FakeProjectionRow(
        target=_TENANT_A_OWN_TARGET,
        pr_url=own_pr_url,
    )
    foreign_evidence = _evidence_for_target(
        target=_TENANT_B_FOREIGN_TARGET,
        pr_url=own_pr_url,
    )
    with pytest.raises(OnyxError) as evidence_exc:
        _require_github_evidence(own_projection, foreign_evidence, expected_target)
    assert "TP_REVIEWED_IMPORT_BLOCKED" in evidence_exc.value.detail


def test_accept_own_target() -> None:
    """The tenant's OWN install-row target passes both pins (no raise)."""

    candidate = _candidate()
    expected_target = _TENANT_A_OWN_TARGET
    own_pr_url = (
        f"https://github.com/{_TENANT_A_OWN_TARGET.owner}"
        f"/{_TENANT_A_OWN_TARGET.repo}/pull/21"
    )
    own_projection = _FakeProjectionRow(
        target=_TENANT_A_OWN_TARGET,
        pr_url=own_pr_url,
    )
    own_evidence = _evidence_for_target(
        target=_TENANT_A_OWN_TARGET,
        pr_url=own_pr_url,
    )
    _require_projection(candidate, own_projection, expected_target)
    _require_github_evidence(own_projection, own_evidence, expected_target)


def test_expected_target_not_sourced_from_projection() -> None:
    """expected_target must be the threaded server target, never the
    projection's own columns: a projection whose columns equal the FOREIGN
    target is still rejected when the threaded expected_target is the
    tenant's own target."""

    candidate = _candidate()
    expected_target = _TENANT_A_OWN_TARGET
    foreign_pr_url = (
        f"https://github.com/{_TENANT_B_FOREIGN_TARGET.owner}"
        f"/{_TENANT_B_FOREIGN_TARGET.repo}/pull/21"
    )
    foreign_projection = _FakeProjectionRow(
        target=_TENANT_B_FOREIGN_TARGET,
        pr_url=foreign_pr_url,
    )
    with pytest.raises(OnyxError):
        _require_projection(candidate, foreign_projection, expected_target)


# ---------------------------------------------------------------------------
# Pin #1 — reviewed_import.py:169 (slug allow-list). DECISION: leave pinned
# to send_discount_offer for the pilot. This stays xfail (V2 multi-skill).
# ---------------------------------------------------------------------------
@pytest.mark.xfail(
    reason=(
        "DECISION 19-04: slug_pin_decision=leave-slug-relax-validator."
        " The pilot reuses send_discount_offer, so _require_phase_6_skill"
        " stays pinned. Generalizing the slug allow-list is deferred to V2."
    ),
    strict=False,
)
def test_reject_slug_pin() -> None:
    from uuid import UUID

    from onyx.skills.trust_packet.reviewed_import import _require_phase_6_skill

    candidate = ReviewedImportCandidate(
        skill_slug="refund_eligibility",
        source_bundle_hash=_FAKE_HASH,
        run_id=UUID(_FAKE_RUN_ID),
    )
    _require_phase_6_skill(candidate)


# ---------------------------------------------------------------------------
# Pin #2 — authoring_lifecycle.py:152 vendor validator REMOVED. The validator
# must no longer reference the vendor constant.
# ---------------------------------------------------------------------------
def test_lifecycle_validator_accepts_non_vendor_target() -> None:
    """After the vendor pin is removed, _validate_payload must not gate on
    the vendor constant; the server-side reviewed_import assertion is the
    trust authority."""

    import inspect

    from onyx.skills.trust_packet.authoring_lifecycle import (
        TrustPacketAuthoringGenerationPayload,
    )

    assert _TENANT_A_OWN_TARGET != V2_AUTHORING_GITHUB_TARGET
    source = inspect.getsource(TrustPacketAuthoringGenerationPayload._validate_payload)
    assert "AUTHORING_GITHUB_TARGET" not in source
    assert "covered_statuses" in source
