"""Read-only candidate-review projection (Phase 14).

Pure mapping logic — no DB, no LLM, no GitHub, no filesystem. Turns a
``CandidateSkill`` row into the reviewer-safe ``CandidateReviewProjection``
(HANDOFF §8 shape). Fields without Phase-13 backing (tests/runtime/cost/
conflicts) are emitted empty/nullable; ``behavior_md`` is composed from the
candidate's detection fields so it renders for every lifecycle state.
"""

from __future__ import annotations

import datetime
from typing import Any

from pydantic import BaseModel
from pydantic import ConfigDict

from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.github_publisher import is_safe_github_pr_url
from onyx.skills.trust_packet.status import ReadinessStatus

# A candidate that has stopped being re-detected for longer than the hourly
# cycle's horizon (24h, Phase 12) is treated as stale: its evidence may have
# drifted, so the reviewer should re-run detection before trusting it.
CANDIDATE_FRESHNESS_WINDOW = datetime.timedelta(hours=26)

# Detection only mines server-approved indexed evidence (DETECT-03), so every
# surfaced source is, by construction, approved.
_SOURCE_APPROVAL_STATE = "approved"

_LIFECYCLE_TO_READINESS: dict[CandidateSkillStatus, ReadinessStatus] = {
    CandidateSkillStatus.DETECTED: ReadinessStatus.DRAFT,
    # Phase 18: DRIFT_DETECTED mirrors DETECTED — both are rank-0 entry states
    # whose only forward step is PENDING_GENERATION. Reviewer reads the same
    # "draft" readiness; the lifecycle field disambiguates fresh vs. drift.
    CandidateSkillStatus.DRIFT_DETECTED: ReadinessStatus.DRAFT,
    CandidateSkillStatus.PENDING_GENERATION: ReadinessStatus.GENERATION_IN_PROGRESS,
    CandidateSkillStatus.PENDING_PR: ReadinessStatus.CI_PENDING,
    CandidateSkillStatus.OPENED: ReadinessStatus.READY,
    CandidateSkillStatus.FAILED: ReadinessStatus.VALIDATION_FAILED,
}


class CandidateSourceRow(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    author: str | None
    channel: str | None
    date: str | None
    approval_state: str
    evidence_ref: str
    changed_at: str | None
    # Minted by the API layer (build_candidate_review_projection stays
    # secret-free); None until the route fills them in.
    preview_token: str | None = None
    preview_token_expires_at: datetime.datetime | None = None


class CandidateTestSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    pass_count: int = 0
    fail_count: int = 0
    edge_cases: int = 0
    rows: tuple[dict[str, Any], ...] = ()


class CandidateRuntimeComparison(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    existing_skill: str | None = None
    similarity_pct: float | None = None


class CandidateCostSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    generate_usd: float | None = None
    est_monthly_usd: float | None = None
    per_call_usd: float | None = None


class CandidateConflictPair(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_a: str
    claim_b: str


class CandidateReviewProjection(BaseModel):
    """Reviewer-safe candidate detail. Source preview bodies are NOT embedded
    (Phase 15 fetches them via signed token)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    name: str
    status: ReadinessStatus
    candidate_status: CandidateSkillStatus
    blockers: tuple[str, ...]
    source_snapshot_hash: str | None
    run_id: str | None
    last_refreshed: datetime.datetime
    behavior_md: str
    sources: tuple[CandidateSourceRow, ...]
    tests: CandidateTestSummary
    runtime: CandidateRuntimeComparison
    cost: CandidateCostSummary | None
    conflicts: tuple[CandidateConflictPair, ...]
    pr_url: str | None


def candidate_review_status(
    lifecycle: CandidateSkillStatus,
    *,
    blockers: list[str],
    conflicts: list[Any],
    is_stale: bool,
) -> ReadinessStatus:
    """Total mapping from lifecycle + gating signals to the reviewer
    ReadinessStatus shown by ``StatusPill``. Override priority:
    conflicts > blockers > stale > lifecycle default."""
    if conflicts:
        return ReadinessStatus.SOURCE_CONFLICT
    if blockers:
        return ReadinessStatus.BLOCKED
    if is_stale:
        return ReadinessStatus.STALE
    return _LIFECYCLE_TO_READINESS[lifecycle]


def _compose_behavior_md(
    *,
    skill_summary: str,
    likely_trigger: str,
    required_inputs: list[str],
    runtime_hint: str,
) -> str:
    inputs = "\n".join(f"- `{value}`" for value in required_inputs) or "- _none_"
    return (
        f"## What this skill decides\n\n{skill_summary}\n\n"
        f"## When it runs\n\n{likely_trigger}\n\n"
        f"## Required inputs\n\n{inputs}\n\n"
        f"## Runtime\n\n{runtime_hint}\n"
    )


def _safe_pr_url(
    pr_url: str | None,
    expected_target: GitHubRepoTarget | None,
) -> str | None:
    # ``expected_target`` is the active tenant's server-resolved GitHub target.
    # None means the App isn't installed yet -> no safe target to validate
    # against, so the PR URL stays gated.
    if expected_target is not None and is_safe_github_pr_url(pr_url, expected_target):
        return pr_url
    return None


def _sources_from_evidence_refs(
    evidence_refs: list[dict[str, Any]],
) -> tuple[CandidateSourceRow, ...]:
    # Preview bodies (``summary``/``excerpt``) are deliberately NOT carried into
    # the projection — Phase 15 fetches them on demand via a signed token. Each
    # row is keyed by its ``document_id`` evidence handle (which Phase 15 uses to
    # resolve the body); refs without one are not citeable and are dropped.
    rows: list[CandidateSourceRow] = []
    for ref in evidence_refs:
        evidence_ref = str(ref.get("document_id") or "").strip()
        if not evidence_ref:
            continue
        rows.append(
            CandidateSourceRow(
                author=None,
                channel=ref.get("channel_name"),
                date=ref.get("message_ts"),
                approval_state=_SOURCE_APPROVAL_STATE,
                evidence_ref=evidence_ref,
                changed_at=None,
            )
        )
    return tuple(rows)


def _runtime_overlap(
    *,
    skill_slug: str,
    candidate_payload: dict[str, Any],
) -> CandidateRuntimeComparison:
    structure_ref = candidate_payload.get("structure_reference_slug")
    existing = (
        structure_ref
        if isinstance(structure_ref, str) and structure_ref != skill_slug
        else None
    )
    return CandidateRuntimeComparison(existing_skill=existing, similarity_pct=None)


def build_candidate_review_projection(
    row: Any,
    *,
    now: datetime.datetime,
    expected_target: GitHubRepoTarget | None,
) -> CandidateReviewProjection:
    """Pure mapper: ``CandidateSkill`` row -> reviewer-safe projection.

    ``row`` is duck-typed (any object exposing the CandidateSkill columns) so
    the mapper stays DB-free and unit-testable without an ORM session.
    ``expected_target`` is the tenant's server-resolved GitHub target, threaded
    in from the API boundary so PR-URL safety is checked against the tenant's
    repo rather than a vendor constant.
    """
    lifecycle = CandidateSkillStatus(row.status)
    payload: dict[str, Any] = dict(row.candidate_payload or {})
    # DRIFT_DETECTED mirrors DETECTED as a rank-0 entry state, so it ages into
    # staleness the same way: a drift candidate that lingers (e.g. below the
    # confidence gate, never advancing) must not read as perpetually fresh.
    is_stale = (
        lifecycle
        in (
            CandidateSkillStatus.DETECTED,
            CandidateSkillStatus.DRIFT_DETECTED,
        )
        and (now - row.updated_at) > CANDIDATE_FRESHNESS_WINDOW
    )
    blockers: list[str] = []
    conflicts: tuple[CandidateConflictPair, ...] = ()

    status = candidate_review_status(
        lifecycle,
        blockers=blockers,
        conflicts=list(conflicts),
        is_stale=is_stale,
    )
    behavior_md = _compose_behavior_md(
        skill_summary=row.skill_summary,
        likely_trigger=str(payload.get("likely_trigger") or ""),
        required_inputs=[str(v) for v in (payload.get("required_inputs") or [])],
        runtime_hint=str(payload.get("runtime_hint") or ""),
    )
    return CandidateReviewProjection(
        id=str(row.id),
        name=row.title,
        status=status,
        candidate_status=lifecycle,
        blockers=tuple(blockers),
        source_snapshot_hash=row.source_bundle_hash,
        run_id=(str(row.generation_run_id) if row.generation_run_id else None),
        last_refreshed=row.status_updated_at,
        behavior_md=behavior_md,
        sources=_sources_from_evidence_refs(list(row.evidence_refs or [])),
        tests=CandidateTestSummary(),
        runtime=_runtime_overlap(skill_slug=row.skill_slug, candidate_payload=payload),
        cost=None,
        conflicts=conflicts,
        pr_url=(
            _safe_pr_url(row.pr_url, expected_target)
            if lifecycle is CandidateSkillStatus.OPENED
            else None
        ),
    )
