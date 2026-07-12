"""Phase 18 drift orchestration: for each published (OPENED) skill, re-run the
Phase 11 scoped detection and open a new drift candidate when re-detected
evidence materially contradicts both the published skill and every already-open
drift PR. Pure orchestration: dependency-injected collaborators, no module-level
Celery/GitHub/LLM. Tenant isolation comes from the caller's tenant-scoped
session. LLM tracing is owned by the injected discovery service (already tagged).
"""

from __future__ import annotations

import datetime
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from onyx.background.celery.apps.app_base import task_logger
from onyx.db.models import CandidateSkill
from onyx.db.trust_packet_candidate import append_drift_suppression
from onyx.db.trust_packet_candidate import insert_drift_candidate
from onyx.db.trust_packet_candidate import list_open_drift_candidates_for_skill
from onyx.db.trust_packet_candidate import list_opened_skills_due_for_drift_check
from onyx.db.trust_packet_candidate import mark_skill_drift_checked
from onyx.skills.trust_packet.evidence_jaccard import evidence_content_hashes
from onyx.skills.trust_packet.evidence_jaccard import is_material_drift
from onyx.skills.trust_packet.evidence_jaccard import jaccard_overlap


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(tz=datetime.timezone.utc)


@dataclass(frozen=True, slots=True)
class DriftCheckSummary:
    tenant_id: str
    skills_considered: int
    skills_checked: int
    evidence_refs_scanned: int
    drift_candidates_created: int
    suppressed: int
    errors: int
    deadline_exceeded: bool


def run_drift_check_for_tenant(
    *,
    db_session: Session,
    tenant_id: str,
    threshold: float,
    min_interval: datetime.timedelta,
    max_skills: int,
    redetect_fn: Callable[..., Any],
    deadline_seconds: int = 30 * 60,
    now_fn: Callable[[], datetime.datetime] = _utc_now,
    skills_provider: Callable[
        [Session, datetime.datetime, datetime.timedelta], list[CandidateSkill]
    ] = lambda db, now, mi: list_opened_skills_due_for_drift_check(
        db, now=now, min_interval=mi
    ),
    open_drift_provider: Callable[[Session, str], list[CandidateSkill]] = lambda db,
    slug: list_open_drift_candidates_for_skill(db, skill_slug=slug),
    insert_drift_fn: Callable[..., Any] = lambda **kw: insert_drift_candidate(**kw),
    suppress_fn: Callable[..., Any] = lambda **kw: append_drift_suppression(**kw),
    mark_checked_fn: Callable[..., Any] = lambda **kw: mark_skill_drift_checked(**kw),
    commit_fn: Callable[[], None] | None = None,
) -> DriftCheckSummary:
    """One per-tenant daily drift cycle. Commits per skill so one failure does
    not roll back the rest.

    ``redetect_fn(*, channel_id, candidate_skill)`` must return a
    ``MultiSourceDetectionResult``-shaped object (``.clusters``, ``.channel_id``,
    ``.channel_name``, ``.workspace_domain``, ``.documents_considered``). The
    Celery task layer binds it to ``IndexedSlackSkillDiscoveryService`` with a
    resolved actor; tests inject a fake.
    """
    commit = commit_fn if commit_fn is not None else db_session.commit

    started_at = now_fn()
    deadline_at = started_at + datetime.timedelta(seconds=deadline_seconds)

    skills = skills_provider(db_session, started_at, min_interval)
    skills_considered = len(skills)
    if skills_considered > max_skills:
        task_logger.warning(
            "Drift check skill cap truncated coverage tenant_id=%s "
            "considering=%s of due=%s",
            tenant_id,
            max_skills,
            skills_considered,
        )
    selected = skills[:max_skills]

    skills_checked = 0
    evidence_refs_scanned = 0
    created = 0
    suppressed = 0
    errors = 0
    deadline_exceeded = False

    for skill in selected:
        if now_fn() >= deadline_at:
            deadline_exceeded = True
            task_logger.warning(
                "Drift check hit internal deadline tenant_id=%s checked=%s",
                tenant_id,
                skills_checked,
            )
            break

        try:
            channel_id = skill.channel_id
            if channel_id is None:
                # Phase 18 only re-runs Phase 11 channel-scoped detection; skip
                # any published skill that is not channel-bound.
                continue

            published_hashes = evidence_content_hashes(skill.evidence_refs)
            open_drift = open_drift_provider(db_session, skill.skill_slug)
            open_drift_sets = [
                evidence_content_hashes(c.evidence_refs) for c in open_drift
            ]

            result = redetect(redetect_fn, channel_id=channel_id, candidate_skill=skill)
            now = now_fn()
            for cluster in result.clusters:
                new_hashes = evidence_content_hashes(
                    ref.model_dump(mode="json")
                    for ref in cluster.candidate.evidence_refs
                )
                evidence_refs_scanned += len(new_hashes)

                if is_material_drift(
                    new_hashes=new_hashes,
                    published_hashes=published_hashes,
                    open_drift_hash_sets=open_drift_sets,
                    threshold=threshold,
                ):
                    insert_drift_fn(
                        db_session=db_session,
                        cluster=cluster,
                        channel_id=result.channel_id,
                        channel_name=result.channel_name,
                        workspace_domain=result.workspace_domain,
                        documents_considered=result.documents_considered,
                        detected_at=now,
                    )
                    created += 1
                    # Make this freshly-inserted cluster part of the open-drift
                    # dedup base so a sibling near-duplicate cluster later in the
                    # same run is suppressed rather than emitting a second drift
                    # PR for the same drift (intra-run dedup).
                    open_drift_sets.append(new_hashes)
                    continue

                # Not material drift. If it near-duplicates an open drift PR (vs
                # the published skill it is simply "unchanged"), log a
                # suppression event against the published skill (Done #3).
                best_dup = _best_open_drift_duplicate(new_hashes, open_drift, threshold)
                if best_dup is not None:
                    dup_candidate, dup_jaccard = best_dup
                    suppress_fn(
                        db_session=db_session,
                        candidate=skill,
                        jaccard=dup_jaccard,
                        evidence_size=len(new_hashes),
                        duplicate_of_cluster_hash=dup_candidate.cluster_hash,
                        now=now,
                    )
                    suppressed += 1

            mark_checked_fn(db_session=db_session, candidate=skill, now=now)
            commit()
            skills_checked += 1
        except Exception:
            db_session.rollback()
            errors += 1
            task_logger.exception(
                "Drift check failed tenant_id=%s skill_slug=%s",
                tenant_id,
                skill.skill_slug,
            )

    task_logger.info(
        "Drift check complete tenant_id=%s considered=%s checked=%s "
        "evidence_refs=%s created=%s suppressed=%s errors=%s deadline_exceeded=%s",
        tenant_id,
        skills_considered,
        skills_checked,
        evidence_refs_scanned,
        created,
        suppressed,
        errors,
        deadline_exceeded,
    )
    return DriftCheckSummary(
        tenant_id=tenant_id,
        skills_considered=skills_considered,
        skills_checked=skills_checked,
        evidence_refs_scanned=evidence_refs_scanned,
        drift_candidates_created=created,
        suppressed=suppressed,
        errors=errors,
        deadline_exceeded=deadline_exceeded,
    )


def redetect(
    redetect_fn: Callable[..., Any],
    *,
    channel_id: str,
    candidate_skill: CandidateSkill,
) -> Any:
    """Indirection so the orchestration calls the injected re-detection function
    with stable keyword args."""
    return redetect_fn(channel_id=channel_id, candidate_skill=candidate_skill)


def _best_open_drift_duplicate(
    new_hashes: set[str],
    open_drift: list[CandidateSkill],
    threshold: float,
) -> tuple[CandidateSkill, float] | None:
    """The open drift candidate with the highest Jaccard >= threshold, or None.
    Used only to attribute a suppression event to a specific in-flight drift PR."""
    best: tuple[CandidateSkill, float] | None = None
    for candidate in open_drift:
        score = jaccard_overlap(
            new_hashes, evidence_content_hashes(candidate.evidence_refs)
        )
        if score >= threshold and (best is None or score > best[1]):
            best = (candidate, score)
    return best
