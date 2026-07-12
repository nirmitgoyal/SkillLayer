from __future__ import annotations

import datetime
import uuid
from types import SimpleNamespace

from onyx.skills.trust_packet.candidate_projection import (
    build_candidate_review_projection,
)
from onyx.skills.trust_packet.candidate_projection import CANDIDATE_FRESHNESS_WINDOW
from onyx.skills.trust_packet.candidate_projection import candidate_review_status
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.status import ReadinessStatus

# The tenant's server-resolved GitHub target. Matches the repo in the default
# ``_row`` pr_url so safe-URL pass-through is exercised against the tenant repo
# rather than the vendor constant.
_TENANT_TARGET = GitHubRepoTarget(owner="swish-skilllayer", repo="agent-skills")


def test_lifecycle_maps_to_readiness() -> None:
    assert (
        candidate_review_status(
            CandidateSkillStatus.DETECTED, blockers=[], conflicts=[], is_stale=False
        )
        is ReadinessStatus.DRAFT
    )
    # Phase 18: DRIFT_DETECTED is a rank-0 entry state parallel to DETECTED
    # and surfaces with the same DRAFT readiness on the reviewer projection.
    assert (
        candidate_review_status(
            CandidateSkillStatus.DRIFT_DETECTED,
            blockers=[],
            conflicts=[],
            is_stale=False,
        )
        is ReadinessStatus.DRAFT
    )
    assert (
        candidate_review_status(
            CandidateSkillStatus.PENDING_GENERATION,
            blockers=[],
            conflicts=[],
            is_stale=False,
        )
        is ReadinessStatus.GENERATION_IN_PROGRESS
    )
    assert (
        candidate_review_status(
            CandidateSkillStatus.PENDING_PR, blockers=[], conflicts=[], is_stale=False
        )
        is ReadinessStatus.CI_PENDING
    )
    assert (
        candidate_review_status(
            CandidateSkillStatus.OPENED, blockers=[], conflicts=[], is_stale=False
        )
        is ReadinessStatus.READY
    )
    assert (
        candidate_review_status(
            CandidateSkillStatus.FAILED, blockers=[], conflicts=[], is_stale=False
        )
        is ReadinessStatus.VALIDATION_FAILED
    )


def test_overrides_take_priority() -> None:
    assert (
        candidate_review_status(
            CandidateSkillStatus.OPENED,
            blockers=["x"],
            conflicts=["c"],
            is_stale=True,
        )
        is ReadinessStatus.SOURCE_CONFLICT
    )
    assert (
        candidate_review_status(
            CandidateSkillStatus.OPENED, blockers=["x"], conflicts=[], is_stale=True
        )
        is ReadinessStatus.BLOCKED
    )
    assert (
        candidate_review_status(
            CandidateSkillStatus.DETECTED, blockers=[], conflicts=[], is_stale=True
        )
        is ReadinessStatus.STALE
    )


def test_freshness_window_is_just_past_the_hourly_horizon() -> None:
    assert CANDIDATE_FRESHNESS_WINDOW == datetime.timedelta(hours=26)


def _row(**overrides: object) -> SimpleNamespace:
    base: dict[str, object] = dict(
        id=uuid.UUID("11111111-1111-4111-8111-111111111111"),
        title="Refund eligibility",
        skill_slug="refund_eligibility",
        skill_summary="Decide refund eligibility.",
        status=CandidateSkillStatus.OPENED.value,
        status_updated_at=datetime.datetime(2026, 6, 11, tzinfo=datetime.timezone.utc),
        updated_at=datetime.datetime(2026, 6, 11, tzinfo=datetime.timezone.utc),
        generation_run_id=uuid.UUID("22222222-2222-4222-8222-222222222222"),
        source_bundle_hash="sha256:" + "a" * 64,
        pr_url="https://github.com/swish-skilllayer/agent-skills/pull/17",
        channel_name="support",
        evidence_refs=[
            {
                "rank": 1,
                "source_id": "src_1",
                "document_id": "slack://C1/msg1",
                "channel_id": "C1",
                "channel_name": "support",
                "message_ts": "1716400000.000100",
                "permalink": None,
                "content_hash": "sha256:" + "9" * 64,
                "excerpt": "Refund excerpt.",
                "summary": "Decisive refund guidance.",
            }
        ],
        candidate_payload={
            "structure_reference_slug": "refund_eligibility_structure",
            "likely_trigger": "customer asks for a refund",
            "required_inputs": ["customer_id"],
            "runtime_hint": "python",
        },
    )
    base.update(overrides)
    return SimpleNamespace(**base)


_NOW = datetime.datetime(2026, 6, 11, 12, 0, tzinfo=datetime.timezone.utc)


def test_builder_maps_core_fields_and_sources() -> None:
    proj = build_candidate_review_projection(
        _row(), now=_NOW, expected_target=_TENANT_TARGET
    )
    assert proj.id == "11111111-1111-4111-8111-111111111111"
    assert proj.name == "Refund eligibility"
    assert proj.candidate_status is CandidateSkillStatus.OPENED
    assert proj.status is ReadinessStatus.READY
    assert proj.source_snapshot_hash == "sha256:" + "a" * 64
    assert proj.run_id == "22222222-2222-4222-8222-222222222222"
    assert len(proj.sources) == 1
    src = proj.sources[0]
    assert src.channel == "support"
    assert src.date == "1716400000.000100"
    assert src.approval_state == "approved"
    assert src.evidence_ref == "slack://C1/msg1"
    assert src.author is None and src.changed_at is None
    # Contract: source preview bodies are NOT embedded — Phase 15 fetches them
    # via signed token. The projection must carry no excerpt/summary body.
    assert not hasattr(src, "snippet")
    assert "Decisive refund guidance." not in src.model_dump_json()
    assert "Refund excerpt." not in src.model_dump_json()
    assert "Decide refund eligibility." in proj.behavior_md
    assert "customer asks for a refund" in proj.behavior_md
    assert proj.tests.pass_count == 0 and proj.tests.rows == ()
    assert proj.cost is None
    assert proj.conflicts == ()
    assert proj.runtime.existing_skill == "refund_eligibility_structure"
    assert proj.runtime.similarity_pct is None
    # Tenant-aware pass-through: a PR URL on the tenant's own repo survives.
    assert proj.pr_url == "https://github.com/swish-skilllayer/agent-skills/pull/17"


def test_builder_nulls_unsafe_pr_url_and_omits_for_non_opened() -> None:
    proj = build_candidate_review_projection(
        _row(pr_url="https://github.com/attacker/agent-skills/pull/1"),
        now=_NOW,
        expected_target=_TENANT_TARGET,
    )
    assert proj.pr_url is None


def test_builder_gates_pr_url_when_no_install_target() -> None:
    # No tenant install row resolved -> PR URL stays gated even for OPENED.
    proj = build_candidate_review_projection(_row(), now=_NOW, expected_target=None)
    assert proj.pr_url is None


def test_builder_marks_detected_candidate_stale_past_window() -> None:
    stale_updated = _NOW - datetime.timedelta(hours=27)
    proj = build_candidate_review_projection(
        _row(
            status=CandidateSkillStatus.DETECTED.value,
            updated_at=stale_updated,
            generation_run_id=None,
            source_bundle_hash=None,
            pr_url=None,
        ),
        now=_NOW,
        expected_target=_TENANT_TARGET,
    )
    assert proj.status is ReadinessStatus.STALE
    assert proj.run_id is None and proj.source_snapshot_hash is None
    assert proj.pr_url is None


def test_builder_runtime_overlap_is_none_when_structure_equals_slug() -> None:
    proj = build_candidate_review_projection(
        _row(candidate_payload={"structure_reference_slug": "refund_eligibility"}),
        now=_NOW,
        expected_target=_TENANT_TARGET,
    )
    assert proj.runtime.existing_skill is None


def test_source_rows_default_preview_token_fields_to_none() -> None:
    proj = build_candidate_review_projection(
        _row(), now=_NOW, expected_target=_TENANT_TARGET
    )
    assert proj.sources[0].preview_token is None
    assert proj.sources[0].preview_token_expires_at is None
