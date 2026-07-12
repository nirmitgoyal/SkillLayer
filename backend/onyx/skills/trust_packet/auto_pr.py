"""Phase 13 auto-PR orchestration: drive well-grounded candidates (by
deterministic evidence_strength, T7 / decision 4) from DETECTED to a draft
GitHub PR, reusing the Phase 5 generation/publish pipeline.

Pure orchestration: dependency-injected collaborators, no module-level access to
Celery/GitHub/LLM. All LLM usage is delegated to the injected discovery service
(traced under LLMFlow.TRUST_PACKET_SPEC_SYNTHESIS). Tenant isolation comes from
the caller's tenant-scoped session.
"""

from __future__ import annotations

import datetime
from collections.abc import Callable
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from onyx.background.celery.apps.app_base import task_logger
from onyx.db.github_install import get_github_install
from onyx.db.models import CandidateSkill
from onyx.db.models import GitHubInstall
from onyx.db.models import TrustPacketGenerationRun
from onyx.db.models import TrustPacketProjectionCache
from onyx.db.models import User
from onyx.db.trust_packet_candidate import list_candidate_skills_by_status
from onyx.db.trust_packet_candidate import list_detected_candidates
from onyx.db.trust_packet_candidate import list_orphan_sweep_candidates
from onyx.db.trust_packet_candidate import reset_candidate_to_detected
from onyx.db.trust_packet_candidate import update_candidate_status
from onyx.db.trust_packet_generation import create_generation_run
from onyx.db.trust_packet_generation import get_generation_run_by_id
from onyx.db.trust_packet_projection import get_projection_cache_entry_by_run_id
from onyx.db.trust_packet_source_snapshot import get_or_create_source_snapshot
from onyx.db.users import get_detection_actor_user
from onyx.skills.trust_packet.authoring_lifecycle import AUTHORING_ARTIFACT_VERSION
from onyx.skills.trust_packet.authoring_lifecycle import (
    build_authoring_generation_payload,
)
from onyx.skills.trust_packet.authoring_schema import SlackChannelReference
from onyx.skills.trust_packet.authoring_schema import SlackSkillCandidate
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryRequest
from onyx.skills.trust_packet.candidate_state import candidate_status_rank
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.candidate_state import evidence_strength_for_row
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.github_publisher import is_safe_github_pr_url
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.slack_skill_discovery import (
    IndexedSlackSkillDiscoveryService,
)


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(tz=datetime.timezone.utc)


def candidate_evidence_strength(candidate: CandidateSkill) -> float:
    """Deterministic auto-PR gate signal for a candidate row.

    Thin model-typed wrapper over ``evidence_strength_for_row``; see
    ``candidate_state.evidence_strength`` for the scale and the recency rationale.
    """
    return evidence_strength_for_row(
        evidence_refs=candidate.evidence_refs,
        member_candidate_ids=candidate.member_candidate_ids,
    )


# The publish states that mean a draft PR is actually open on the target repo.
_PR_OPEN_PUBLISH_STATES = frozenset(
    {GitHubPublishState.CREATED.value, GitHubPublishState.UPDATED.value}
)

# Publish states that are transient/recoverable: a revoked or rate-limited App
# can be reconnected and the publish re-driven. Terminal states (pr_merged,
# pr_closed, branch_deleted, repo_moved, permission_denied, unsafe_pr_url, ...)
# are NOT retried — re-enqueuing them would loop forever.
_RETRYABLE_PUBLISH_STATES = frozenset(
    {
        GitHubPublishState.APP_UNINSTALLED.value,
        GitHubPublishState.RATE_LIMITED.value,
    }
)

# Generation-run statuses that are permanently failed: there is no recovery, so
# a candidate linked to one of these must be parked at the terminal FAILED state
# rather than looping at PENDING_GENERATION forever.
_TERMINAL_FAILURE_RUN_STATUSES = frozenset(
    {
        TrustPacketGenerationStatus.FAILED.value,
        TrustPacketGenerationStatus.CANCELLED.value,
        TrustPacketGenerationStatus.DEADLINE_EXCEEDED.value,
    }
)


@dataclass(frozen=True, slots=True)
class AutoPrCycleSummary:
    tenant_id: str
    actor_email: str | None
    detected_considered: int
    advanced: int
    reconciled: int
    opened: int
    failed: int
    errors: int
    orphans_reset: int = 0


def _slack_candidate_from_payload(payload: Mapping[str, Any]) -> SlackSkillCandidate:
    """Validate a stored ``candidate_payload`` back into a ``SlackSkillCandidate``.

    ``candidate_payload`` is the ``SlackSkillCandidate`` dump PLUS an optional
    ``catalog_version`` metadata key stamped by the writer for catalog-fill rows
    (T15). ``SlackSkillCandidate`` is ``extra="forbid"``, so that known metadata
    key must be stripped before validation — otherwise EVERY catalog-fill
    candidate (which always carries ``catalog_version``) would raise
    ``extra_forbidden`` here and could never bridge to generation.
    """
    cleaned = {key: value for key, value in payload.items() if key != "catalog_version"}
    return SlackSkillCandidate.model_validate(cleaned)


def bridge_candidate_to_generation(
    db_session: Session,
    *,
    candidate: CandidateSkill,
    user: User,
    discovery_service: IndexedSlackSkillDiscoveryService,
    actor: str,
    now: datetime.datetime,
    enqueue_generation: Callable[[UUID], None],
) -> UUID:
    """Re-resolve the candidate's evidence server-side, build the approved
    snapshot + authoring payload, create an idempotent generation run, enqueue
    it, and return the run id. Raises if the candidate cannot be re-resolved."""
    if candidate.channel_id is None:
        raise ValueError("candidate has no channel_id; cannot re-resolve evidence")

    slack_candidate = _slack_candidate_from_payload(candidate.candidate_payload)
    discovery_request = SlackSkillDiscoveryRequest(
        channel=SlackChannelReference(channel_id=candidate.channel_id)
    )
    prepared = discovery_service.prepare_discovered_authoring_request(
        db_session=db_session,
        user=user,
        request=discovery_request,
        candidate=slack_candidate,
        actor=actor,
    )
    snapshot_row, _created = get_or_create_source_snapshot(
        db_session, snapshot=prepared.snapshot
    )
    source_bundle_hash = snapshot_row.source_bundle_hash
    payload = build_authoring_generation_payload(
        request=prepared.request,
        source_bundle_hash=source_bundle_hash,
        expected_head_sha=None,
    )
    run = create_generation_run(
        db_session=db_session,
        skill_slug=prepared.request.skill_slug,
        source_bundle_hash=source_bundle_hash,
        eval_case_ids=payload.eval_case_ids,
        artifact_version=AUTHORING_ARTIFACT_VERSION,
        request_payload=payload.model_dump(mode="json"),
        artifact_root=str(payload.artifact_root_path),
        created_by=actor,
        now=now,
    )
    enqueue_generation(run.id)
    return run.id


def _target_status_from_run(
    *,
    run: TrustPacketGenerationRun | None,
    projection: TrustPacketProjectionCache | None,
    expected_target: GitHubRepoTarget | None,
) -> CandidateSkillStatus:
    """Compute the candidate state implied by the linked generation run +
    projection cache. Never returns DETECTED (we only reconcile in-flight rows).

    ``expected_target`` is the active tenant's server-resolved GitHub target
    (from the install row). If ``None`` (no install configured), OPENED is
    unreachable — the candidate degrades to PENDING_PR until the App is
    installed."""
    if run is not None and run.status in _TERMINAL_FAILURE_RUN_STATUSES:
        return CandidateSkillStatus.FAILED
    if run is None or run.status != TrustPacketGenerationStatus.SUCCEEDED.value:
        return CandidateSkillStatus.PENDING_GENERATION
    if (
        projection is not None
        and expected_target is not None
        and projection.publish_state in _PR_OPEN_PUBLISH_STATES
        and is_safe_github_pr_url(projection.pr_url, expected_target)
    ):
        return CandidateSkillStatus.OPENED
    return CandidateSkillStatus.PENDING_PR


_NEXT_STATUS_NAME: dict[CandidateSkillStatus, str] = {
    CandidateSkillStatus.DETECTED: CandidateSkillStatus.PENDING_GENERATION.name,
    CandidateSkillStatus.PENDING_GENERATION: CandidateSkillStatus.PENDING_PR.name,
    CandidateSkillStatus.PENDING_PR: CandidateSkillStatus.OPENED.name,
}


def reconcile_candidate(
    db_session: Session,
    *,
    candidate: CandidateSkill,
    now: datetime.datetime,
    run_provider: Callable[[Session, UUID], TrustPacketGenerationRun | None],
    projection_provider: Callable[[Session, UUID], TrustPacketProjectionCache | None],
    expected_target: GitHubRepoTarget | None,
    status_updater: Callable[..., CandidateSkill] = update_candidate_status,
    republish_fn: Callable[[UUID, str], None] | None = None,
    tenant_id: str = "",
) -> CandidateSkillStatus:
    """Advance one in-flight candidate forward (one step per state) toward the
    state implied by its generation run + projection. Idempotent."""
    # A dismissed candidate is out of automation: never advance it, even if it is
    # still in an in-flight state with a successful run + open-able PR. This is the
    # authoritative stop — without it, a reviewer dismissing a PENDING_PR candidate
    # would be silently overridden by the next cycle opening its GitHub PR.
    if candidate.dismissed_at is not None:
        return CandidateSkillStatus(candidate.status)
    if candidate.generation_run_id is None:
        return CandidateSkillStatus(candidate.status)
    run = run_provider(db_session, candidate.generation_run_id)
    projection = projection_provider(db_session, candidate.generation_run_id)
    target = _target_status_from_run(
        run=run, projection=projection, expected_target=expected_target
    )

    # Terminal failure is off the linear ladder: park the candidate at FAILED in
    # a single transition (from any in-flight state) and stop. Subsequent cycles
    # never re-list a FAILED candidate, so this fires at most once.
    if target == CandidateSkillStatus.FAILED:
        if CandidateSkillStatus(candidate.status) != CandidateSkillStatus.FAILED:
            status_updater(
                db_session,
                candidate=candidate,
                requested_status=CandidateSkillStatus.FAILED,
                now=now,
            )
        return CandidateSkillStatus(candidate.status)

    # D-07: a candidate stuck at PENDING_PR whose publish failed transiently
    # (App revoked / rate-limited) is re-enqueued for republish instead of
    # wedging the backlog. WARNING so a revoked App alerts.
    if (
        republish_fn is not None
        and CandidateSkillStatus(candidate.status) == CandidateSkillStatus.PENDING_PR
        and target == CandidateSkillStatus.PENDING_PR
        and projection is not None
        and projection.publish_state in _RETRYABLE_PUBLISH_STATES
    ):
        task_logger.warning(
            "Auto-PR re-enqueue republish for wedged PENDING_PR tenant_id=%s "
            "cluster_hash=%s publish_state=%s",
            tenant_id,
            candidate.cluster_hash,
            projection.publish_state,
        )
        republish_fn(candidate.generation_run_id, tenant_id)

    target_rank = candidate_status_rank(target)
    while candidate_status_rank(CandidateSkillStatus(candidate.status)) < target_rank:
        current = CandidateSkillStatus(candidate.status)
        next_status = CandidateSkillStatus.__members__[_NEXT_STATUS_NAME[current]]
        pr_url = (
            projection.pr_url
            if (next_status == CandidateSkillStatus.OPENED and projection is not None)
            else None
        )
        status_updater(
            db_session,
            candidate=candidate,
            requested_status=next_status,
            now=now,
            pr_url=pr_url,
        )
    return CandidateSkillStatus(candidate.status)


def _default_in_flight_provider(db_session: Session) -> list[CandidateSkill]:
    """Candidates mid-flight: PENDING_GENERATION + PENDING_PR, excluding any the
    reviewer has dismissed — dismissal removes a candidate from automation."""
    return [
        *list_candidate_skills_by_status(
            db_session,
            CandidateSkillStatus.PENDING_GENERATION,
            include_dismissed=False,
        ),
        *list_candidate_skills_by_status(
            db_session, CandidateSkillStatus.PENDING_PR, include_dismissed=False
        ),
    ]


def run_auto_pr_cycle_for_tenant(
    *,
    db_session: Session,
    tenant_id: str,
    threshold: float,
    # DEMO ONLY: candidates whose skill_slug is in this set bypass the
    # evidence-strength gate and advance regardless of strength. Empty in normal
    # operation, so the gate is unchanged. Used by the demo force-refund flag to
    # advance ONLY the forced refund slug — never a blanket gate removal.
    force_advance_slugs: frozenset[str] = frozenset(),
    discovery_service: IndexedSlackSkillDiscoveryService,
    enqueue_generation: Callable[[UUID], None],
    now_fn: Callable[[], datetime.datetime] = _utc_now,
    actor_provider: Callable[[Session], User | None] = get_detection_actor_user,
    detected_provider: Callable[
        [Session], list[CandidateSkill]
    ] = list_detected_candidates,
    in_flight_provider: Callable[
        [Session], list[CandidateSkill]
    ] = _default_in_flight_provider,
    orphan_provider: Callable[
        [Session], list[CandidateSkill]
    ] = list_orphan_sweep_candidates,
    reset_fn: Callable[..., CandidateSkill] = reset_candidate_to_detected,
    run_provider: Callable[
        [Session, UUID], TrustPacketGenerationRun | None
    ] = get_generation_run_by_id,
    projection_provider: Callable[
        [Session, UUID], TrustPacketProjectionCache | None
    ] = get_projection_cache_entry_by_run_id,
    status_updater: Callable[..., CandidateSkill] = update_candidate_status,
    bridge_fn: Callable[..., UUID] = bridge_candidate_to_generation,
    install_provider: Callable[[Session], GitHubInstall | None] = get_github_install,
    # republish_fn wraps enqueue_trust_packet_republish(app, run_id, tenant_id);
    # injected by the Celery task layer so auto_pr stays Celery-free (DI rule).
    republish_fn: Callable[[UUID, str], None] | None = None,
) -> AutoPrCycleSummary:
    """One per-tenant auto-PR cycle:

    1. Reconcile in-flight candidates (advance toward OPENED as generation +
       publish complete from prior cycles).
    2. Gate DETECTED candidates by deterministic evidence_strength (decision 4);
       bridge well-grounded ones into a generation run and advance DETECTED ->
       PENDING_GENERATION. ``threshold`` is the evidence-strength boundary
       (inclusive ``>=``), not the legacy LLM-confidence value.

    Commits per candidate so one failure does not roll back the rest.
    """
    actor = actor_provider(db_session)
    if actor is None:
        task_logger.info(
            "Auto-PR cycle skipped: no eligible actor tenant_id=%s", tenant_id
        )
        return AutoPrCycleSummary(
            tenant_id=tenant_id,
            actor_email=None,
            detected_considered=0,
            advanced=0,
            reconciled=0,
            opened=0,
            failed=0,
            errors=0,
        )

    actor_str = actor.email or str(actor.id)
    # Resolve the tenant's expected GitHub target once per cycle from the
    # install row. None means the App isn't installed yet — OPENED is
    # unreachable until install_provider returns a row.
    install = install_provider(db_session)
    expected_target = (
        GitHubRepoTarget(owner=install.target_owner, repo=install.target_repo)
        if install is not None
        else None
    )
    reconciled = 0
    opened = 0
    failed = 0
    advanced = 0
    errors = 0
    orphans_reset = 0

    # Orphan sweep: a candidate parked in a post-detection state whose generation
    # run no longer exists (NULL run id, or an id that no longer resolves — e.g.
    # FK ON DELETE SET NULL after a skill delete) can never advance. Reset it to
    # DETECTED so it re-enters the funnel. FAILED with an intact run is left alone
    # (manual retry only) to avoid infinite fail loops.
    for candidate in orphan_provider(db_session):
        try:
            run = (
                run_provider(db_session, candidate.generation_run_id)
                if candidate.generation_run_id is not None
                else None
            )
            is_orphan = candidate.generation_run_id is None or run is None
            if not is_orphan:
                continue
            prev_status = candidate.status
            reset_fn(db_session, candidate=candidate, now=now_fn())
            db_session.commit()
            orphans_reset += 1
            task_logger.info(
                "Auto-PR orphan reset to DETECTED tenant_id=%s cluster_hash=%s "
                "prev_status=%s",
                tenant_id,
                candidate.cluster_hash,
                prev_status,
            )
        except Exception:
            db_session.rollback()
            errors += 1
            task_logger.exception(
                "Auto-PR orphan reset failed tenant_id=%s cluster_hash=%s",
                tenant_id,
                candidate.cluster_hash,
            )

    for candidate in in_flight_provider(db_session):
        try:
            final_status = reconcile_candidate(
                db_session,
                candidate=candidate,
                now=now_fn(),
                run_provider=run_provider,
                projection_provider=projection_provider,
                expected_target=expected_target,
                status_updater=status_updater,
                republish_fn=republish_fn,
                tenant_id=tenant_id,
            )
            db_session.commit()
            reconciled += 1
            if final_status == CandidateSkillStatus.OPENED:
                opened += 1
            elif final_status == CandidateSkillStatus.FAILED:
                failed += 1
                # Surface the terminal failure: a generation run died and the
                # candidate will never reach OPENED. WARNING so it alerts instead
                # of being masked as a routine reconcile.
                task_logger.warning(
                    "Auto-PR candidate parked at FAILED tenant_id=%s "
                    "cluster_hash=%s generation_run_id=%s",
                    tenant_id,
                    candidate.cluster_hash,
                    candidate.generation_run_id,
                )
        except Exception:
            db_session.rollback()
            errors += 1
            task_logger.exception(
                "Auto-PR reconcile failed tenant_id=%s cluster_hash=%s",
                tenant_id,
                candidate.cluster_hash,
            )

    detected = detected_provider(db_session)
    detected_considered = len(detected)
    # Entry candidates: both DETECTED (fresh) and DRIFT_DETECTED (Phase 18).
    # Gate on deterministic evidence_strength (decision 4), not LLM self-report.
    for candidate in detected:
        if (
            candidate.skill_slug not in force_advance_slugs
            and candidate_evidence_strength(candidate) < threshold
        ):
            continue
        try:
            now = now_fn()
            run_id = bridge_fn(
                db_session,
                candidate=candidate,
                user=actor,
                discovery_service=discovery_service,
                actor=actor_str,
                now=now,
                enqueue_generation=enqueue_generation,
            )
            status_updater(
                db_session,
                candidate=candidate,
                requested_status=CandidateSkillStatus.PENDING_GENERATION,
                now=now,
                generation_run_id=run_id,
            )
            db_session.commit()
            advanced += 1
        except Exception:
            db_session.rollback()
            errors += 1
            task_logger.exception(
                "Auto-PR advance failed tenant_id=%s cluster_hash=%s",
                tenant_id,
                candidate.cluster_hash,
            )

    task_logger.info(
        "Auto-PR cycle complete tenant_id=%s actor=%s detected=%s advanced=%s "
        "reconciled=%s opened=%s failed=%s errors=%s orphans_reset=%s",
        tenant_id,
        actor.email,
        detected_considered,
        advanced,
        reconciled,
        opened,
        failed,
        errors,
        orphans_reset,
    )
    return AutoPrCycleSummary(
        tenant_id=tenant_id,
        actor_email=actor.email,
        detected_considered=detected_considered,
        advanced=advanced,
        reconciled=reconciled,
        opened=opened,
        failed=failed,
        errors=errors,
        orphans_reset=orphans_reset,
    )
