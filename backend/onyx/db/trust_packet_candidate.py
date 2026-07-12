from __future__ import annotations

import datetime
from collections import defaultdict
from collections.abc import Callable
from collections.abc import Sequence
from typing import Any
from typing import TYPE_CHECKING
from uuid import UUID

from pydantic import BaseModel
from pydantic import ConfigDict
from sqlalchemy import delete
from sqlalchemy import func
from sqlalchemy import nulls_first
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from onyx.db.models import CandidateSkill
from onyx.skills.trust_packet.candidate_state import CandidateDismissReason
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.candidate_state import evidence_strength_for_row
from onyx.skills.trust_packet.candidate_state import next_candidate_status
from onyx.skills.trust_packet.candidate_state import reset_candidate_status
from onyx.skills.trust_packet.dismissal_feedback import DismissalFeedbackItem
from onyx.skills.trust_packet.dismissal_feedback import FEEDBACK_EXCLUDED_REASONS
from onyx.skills.trust_packet.dismissal_feedback import MAX_DISMISSALS_IN_PREPEND

if TYPE_CHECKING:
    from onyx.skills.trust_packet.slack_skill_discovery import DetectedCandidateCluster


def candidate_skill_values(
    *,
    cluster: DetectedCandidateCluster,
    channel_id: str | None,
    channel_name: str | None,
    workspace_domain: str | None,
    documents_considered: int,
) -> dict[str, Any]:
    """Pure mapper: detected cluster -> column values for candidate_skills."""
    candidate = cluster.candidate
    candidate_payload = candidate.model_dump(mode="json")
    # T15 / codex C7: stamp the catalog version of catalog-fill rows into the
    # candidate_payload JSONB (no schema migration) so the read-time compose can
    # flag a fill stamped against a superseded catalog version as stale rather
    # than silently reusing it. Legacy/open-ended and drift clusters carry None
    # and are left unstamped (byte-for-byte unchanged from the pre-catalog path).
    catalog_version = getattr(cluster, "catalog_version", None)
    if catalog_version is not None:
        candidate_payload["catalog_version"] = catalog_version
    return {
        "cluster_hash": cluster.cluster_hash,
        "channel_id": channel_id,
        "channel_name": channel_name,
        "workspace_domain": workspace_domain,
        "documents_considered": documents_considered,
        "title": candidate.title,
        "skill_slug": candidate.skill_slug,
        "skill_summary": candidate.skill_summary,
        "confidence": cluster.confidence,
        "member_candidate_ids": list(cluster.member_candidate_ids),
        "evidence_refs": [
            ref.model_dump(mode="json") for ref in candidate.evidence_refs
        ],
        "candidate_payload": candidate_payload,
    }


def get_candidate_skill_by_cluster_hash(
    db_session: Session,
    cluster_hash: str,
) -> CandidateSkill | None:
    return db_session.scalar(
        select(CandidateSkill).where(CandidateSkill.cluster_hash == cluster_hash)
    )


def get_candidate_skill_by_id(
    db_session: Session,
    candidate_id: UUID,
) -> CandidateSkill | None:
    return db_session.scalar(
        select(CandidateSkill).where(CandidateSkill.id == candidate_id)
    )


def list_candidate_skills(db_session: Session) -> list[CandidateSkill]:
    return list(
        db_session.scalars(
            select(CandidateSkill).order_by(CandidateSkill.detected_at.desc())
        ).all()
    )


def list_all_candidate_skills(
    db_session: Session,
    *,
    include_dismissed: bool = False,
) -> list[CandidateSkill]:
    """Every candidate row regardless of lifecycle status, newest-first
    (``detected_at DESC``) — the reviewer-surface read path. Dismissed rows are
    excluded unless ``include_dismissed`` is True. Unlike
    ``list_candidate_skills_by_status`` this filters on no status, so
    below-threshold DETECTED and terminal FAILED rows are both surfaced."""
    stmt = select(CandidateSkill)
    if not include_dismissed:
        stmt = stmt.where(CandidateSkill.dismissed_at.is_(None))
    return list(
        db_session.scalars(stmt.order_by(CandidateSkill.detected_at.desc())).all()
    )


# Upper bound on how many known-candidate identifiers are pulled into the
# detection prompt's "already tracked — do not re-propose" block. The list is
# rendered into a UserMessage on every window x every channel of a sweep, so an
# unbounded list on a mature tenant (hundreds of candidates) would inflate token
# cost and risk context bloat on every call. The most-recent N are the ones the
# LLM is most likely to re-propose, so the cap keeps the dedup signal while
# bounding prompt size.
MAX_KNOWN_CANDIDATE_IDENTIFIERS = 100


def list_known_candidate_identifiers(
    db_session: Session,
    *,
    limit: int = MAX_KNOWN_CANDIDATE_IDENTIFIERS,
) -> tuple[tuple[str, str], ...]:
    """Return (title, skill_slug) for the ``limit`` most-recently-detected
    non-dismissed candidates. Feeds the detection prompt's "already tracked — do
    not re-propose" block so the LLM stops re-proposing near-duplicate skills
    (e.g. "Targeted" vs "Qualified 10% Discount"). Dismissed candidates are
    excluded so a re-detection can still resurface a reviewer-dismissed workflow
    if it genuinely recurs. Capped (see ``MAX_KNOWN_CANDIDATE_IDENTIFIERS``)
    because the result is injected into every per-window, per-channel prompt."""
    rows = db_session.execute(
        select(CandidateSkill.title, CandidateSkill.skill_slug)
        .where(CandidateSkill.dismissed_at.is_(None))
        .order_by(CandidateSkill.detected_at.desc())
        .limit(limit)
    ).all()
    return tuple((row.title, row.skill_slug) for row in rows)


def upsert_candidate_skill(
    db_session: Session,
    *,
    cluster: DetectedCandidateCluster,
    channel_id: str | None,
    channel_name: str | None,
    workspace_domain: str | None,
    documents_considered: int,
    detected_at: datetime.datetime,
) -> CandidateSkill:
    """Insert a detected cluster, or refresh the row with the same cluster_hash
    via an atomic ``INSERT ... ON CONFLICT``. Idempotent across hourly cycles and
    safe when two runs for the same tenant overlap — the unique ``cluster_hash``
    constraint resolves the race inside Postgres instead of raising
    ``IntegrityError``. ``detected_at`` is insert-only so first-seen ordering
    survives re-detection; ``updated_at`` tracks refreshes. Does NOT commit.

    Cross-mode duplicate note (finding 3): the ``cluster_hash`` is the ONLY
    idempotency key. Catalog-fill detection folds ``skill_slug`` into the hash
    (slug-aware) while legacy/open-ended and drift detection key on the evidence
    fingerprint alone, so the SAME skill+evidence mined under different modes
    produces DIFFERENT hashes and therefore TWO rows. This is intentional —
    catalog and legacy/drift candidates are distinct lifecycle rows, and a
    legacy evidence-only-hash row may be a live drift candidate (written by
    ``insert_drift_candidate``), so this writer must NOT auto-delete or merge it
    (doing so would destroy valid drift state). When a tenant is migrated onto
    catalog-fill (pending a per-tenant business-type store; see the detection
    task), the legacy→catalog cutover should reconcile overlap deliberately via
    the existing ``duplicate_of_cluster_hash`` mark-duplicate path under review,
    NOT silently here."""
    values = candidate_skill_values(
        cluster=cluster,
        channel_id=channel_id,
        channel_name=channel_name,
        workspace_domain=workspace_domain,
        documents_considered=documents_considered,
    )
    # detected_at is intentionally excluded from the update set: it is the
    # first-seen timestamp and must not move when an existing cluster is
    # re-detected. updated_at is set explicitly because ON CONFLICT DO UPDATE
    # does not fire the column's onupdate default.
    stmt = (
        pg_insert(CandidateSkill)
        .values(detected_at=detected_at, **values)
        .on_conflict_do_update(
            index_elements=["cluster_hash"],
            set_={**values, "updated_at": func.now()},
        )
    )
    db_session.execute(stmt)
    db_session.flush()
    # populate_existing refreshes any instance already in the identity map so the
    # returned row reflects the values just written — the core ON CONFLICT
    # statement updates the DB but not ORM-tracked instances.
    return db_session.scalars(
        select(CandidateSkill)
        .where(CandidateSkill.cluster_hash == cluster.cluster_hash)
        .execution_options(populate_existing=True)
    ).one()


class CandidateSkillProjection(BaseModel):
    """Read-only candidate view consumed by the Phase 14 reviewer UI."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    cluster_hash: str
    title: str
    skill_slug: str
    skill_summary: str
    confidence: float
    status: CandidateSkillStatus
    pr_url: str | None
    channel_name: str | None
    detected_at: datetime.datetime
    status_updated_at: datetime.datetime


def candidate_skill_projection(row: CandidateSkill) -> CandidateSkillProjection:
    """Pure mapper: candidate row -> reviewer-safe projection (Phase 14)."""
    return CandidateSkillProjection(
        id=str(row.id),
        cluster_hash=row.cluster_hash,
        title=row.title,
        skill_slug=row.skill_slug,
        skill_summary=row.skill_summary,
        confidence=row.confidence,
        status=CandidateSkillStatus(row.status),
        pr_url=row.pr_url,
        channel_name=row.channel_name,
        detected_at=row.detected_at,
        status_updated_at=row.status_updated_at,
    )


def list_detected_candidates(db_session: Session) -> list[CandidateSkill]:
    """Entry candidates awaiting the confidence gate: DETECTED (fresh) and
    DRIFT_DETECTED (Phase 18 drift), not dismissed. A dismissed candidate is
    excluded so reviewer feedback removes it from automation."""
    entry_states = (
        CandidateSkillStatus.DETECTED.value,
        CandidateSkillStatus.DRIFT_DETECTED.value,
    )
    return list(
        db_session.scalars(
            select(CandidateSkill)
            .where(CandidateSkill.status.in_(entry_states))
            .where(CandidateSkill.dismissed_at.is_(None))
            .order_by(CandidateSkill.detected_at.asc())
        ).all()
    )


def list_candidate_skills_by_status(
    db_session: Session,
    status: CandidateSkillStatus,
    *,
    include_dismissed: bool = True,
) -> list[CandidateSkill]:
    """List candidates in ``status``. When ``include_dismissed`` is False,
    dismissed candidates are excluded so reviewer feedback removes them from the
    auto-PR cycle (mirrors ``list_detected_candidates``)."""
    stmt = select(CandidateSkill).where(CandidateSkill.status == status.value)
    if not include_dismissed:
        stmt = stmt.where(CandidateSkill.dismissed_at.is_(None))
    return list(
        db_session.scalars(stmt.order_by(CandidateSkill.detected_at.asc())).all()
    )


def update_candidate_status(
    db_session: Session,
    *,
    candidate: CandidateSkill,
    requested_status: CandidateSkillStatus,
    now: datetime.datetime,
    generation_run_id: UUID | None = None,
    source_bundle_hash: str | None = None,
    pr_url: str | None = None,
) -> CandidateSkill:
    """Apply one validated state transition in place. Raises
    ``TP_CANDIDATE_INVALID_TRANSITION`` on a skip/reverse. Does NOT commit.

    ``generation_run_id`` / ``source_bundle_hash`` / ``pr_url`` are only written
    when provided (non-None), so they accumulate across the lifecycle.
    """
    current = CandidateSkillStatus(candidate.status)
    resolved = next_candidate_status(current, requested_status)
    candidate.status = resolved.value
    candidate.status_updated_at = now
    if generation_run_id is not None:
        candidate.generation_run_id = generation_run_id
    if source_bundle_hash is not None:
        candidate.source_bundle_hash = source_bundle_hash
    if pr_url is not None:
        candidate.pr_url = pr_url
    db_session.flush()
    return candidate


def reset_candidate_to_detected(
    db_session: Session,
    *,
    candidate: CandidateSkill,
    now: datetime.datetime,
) -> CandidateSkill:
    """Reset a candidate back to DETECTED, clearing its lifecycle pointers so it
    re-enters the funnel as a fresh entry candidate. Validates the source state
    via ``reset_candidate_status`` (raises ``TP_CANDIDATE_INVALID_TRANSITION`` on
    an illegal source, before any mutation). Does NOT commit."""
    resolved = reset_candidate_status(CandidateSkillStatus(candidate.status))
    candidate.status = resolved.value
    candidate.status_updated_at = now
    candidate.generation_run_id = None
    candidate.source_bundle_hash = None
    candidate.pr_url = None
    db_session.flush()
    return candidate


def list_orphan_sweep_candidates(db_session: Session) -> list[CandidateSkill]:
    """The orphan-sweep pool: non-dismissed candidates parked in a
    post-detection state (PENDING_GENERATION, PENDING_PR, FAILED). The caller
    (auto-PR cycle) decides which are truly orphaned by resolving
    ``generation_run_id`` against the live generation runs — a NULL or
    no-longer-resolving run id means the candidate can never advance and must be
    reset. Ordered ``detected_at asc`` (oldest stuck rows first)."""
    sweep_states = (
        CandidateSkillStatus.PENDING_GENERATION.value,
        CandidateSkillStatus.PENDING_PR.value,
        CandidateSkillStatus.FAILED.value,
    )
    return list(
        db_session.scalars(
            select(CandidateSkill)
            .where(CandidateSkill.status.in_(sweep_states))
            .where(CandidateSkill.dismissed_at.is_(None))
            .order_by(CandidateSkill.detected_at.asc())
        ).all()
    )


def apply_candidate_dismissal(
    db_session: Session,
    *,
    candidate: CandidateSkill,
    reason: CandidateDismissReason,
    notes: str | None,
    dismissed_by: str,
    now: datetime.datetime,
) -> CandidateSkill:
    """Persist a structured dismissal in place. ``notes`` is reviewer-only audit
    text — stored verbatim (or NULL when blank) and NEVER returned to clients or
    replayed to an LLM (FEEDBACK-02). Does NOT commit."""
    cleaned_notes = (notes or "").strip() or None
    candidate.dismissed_reason = reason.value
    candidate.dismissed_notes = cleaned_notes
    candidate.dismissed_at = now
    candidate.dismissed_by = dismissed_by
    db_session.flush()
    return candidate


def list_recent_dismissals_for_feedback(
    db_session: Session,
) -> list[DismissalFeedbackItem]:
    """Newest-first feedback-eligible dismissals for the current tenant, capped
    at ``MAX_DISMISSALS_IN_PREPEND``. Excludes ``DUPLICATE`` and
    ``GOOD_BUT_DEFERRED``. Returns ONLY the structured enum and a claim excerpt
    derived from ``skill_summary`` — NEVER ``dismissed_notes`` (FEEDBACK-02)."""
    excluded = [reason.value for reason in FEEDBACK_EXCLUDED_REASONS]
    rows = db_session.scalars(
        select(CandidateSkill)
        .where(CandidateSkill.dismissed_at.is_not(None))
        .where(CandidateSkill.dismissed_reason.is_not(None))
        .where(CandidateSkill.dismissed_reason.notin_(excluded))
        .order_by(CandidateSkill.dismissed_at.desc())
        .limit(MAX_DISMISSALS_IN_PREPEND)
    ).all()
    return [
        DismissalFeedbackItem(
            reason=CandidateDismissReason(row.dismissed_reason),
            claim_excerpt=row.skill_summary,
        )
        for row in rows
    ]


def candidate_dismissal_stats(db_session: Session) -> tuple[int, int]:
    """Return ``(total_candidates, dismissed_candidates)`` for the current
    tenant — the per-tenant A/B measurability signal (dismissal rate)."""
    total = db_session.scalar(select(func.count()).select_from(CandidateSkill)) or 0
    dismissed = (
        db_session.scalar(
            select(func.count())
            .select_from(CandidateSkill)
            .where(CandidateSkill.dismissed_at.is_not(None))
        )
        or 0
    )
    return int(total), int(dismissed)


def list_opened_skills_due_for_drift_check(
    db_session: Session,
    *,
    now: datetime.datetime,
    min_interval: datetime.timedelta,
) -> list[CandidateSkill]:
    """Published skills (status OPENED, not dismissed) whose last drift check is
    older than ``min_interval`` — the drift-base for one daily run. Ordered by
    ``last_drift_checked_at asc nulls first`` (then ``detected_at`` as a stable
    tiebreak) so the never-checked / stalest skills win when the per-run skill
    cap truncates — a detected_at order would let the oldest-detected prefix
    re-qualify every run and perpetually starve newer skills past the cap."""
    cutoff = now - min_interval
    return list(
        db_session.scalars(
            select(CandidateSkill)
            .where(CandidateSkill.status == CandidateSkillStatus.OPENED.value)
            .where(CandidateSkill.dismissed_at.is_(None))
            .where(
                (CandidateSkill.last_drift_checked_at.is_(None))
                | (CandidateSkill.last_drift_checked_at < cutoff)
            )
            .order_by(
                nulls_first(CandidateSkill.last_drift_checked_at.asc()),
                CandidateSkill.detected_at.asc(),
            )
        ).all()
    )


def list_open_drift_candidates_for_skill(
    db_session: Session,
    *,
    skill_slug: str,
) -> list[CandidateSkill]:
    """In-flight drift candidates for ``skill_slug``: rows in an entry/in-flight
    drift state (DRIFT_DETECTED, PENDING_GENERATION, PENDING_PR) and not
    dismissed. OPENED/FAILED/DETECTED are excluded — only *open* drift PRs count
    toward dedup."""
    open_states = (
        CandidateSkillStatus.DRIFT_DETECTED.value,
        CandidateSkillStatus.PENDING_GENERATION.value,
        CandidateSkillStatus.PENDING_PR.value,
    )
    return list(
        db_session.scalars(
            select(CandidateSkill)
            .where(CandidateSkill.skill_slug == skill_slug)
            .where(CandidateSkill.status.in_(open_states))
            .where(CandidateSkill.dismissed_at.is_(None))
            .order_by(CandidateSkill.detected_at.asc())
        ).all()
    )


def insert_drift_candidate(
    db_session: Session,
    *,
    cluster: "DetectedCandidateCluster",
    channel_id: str | None,
    channel_name: str | None,
    workspace_domain: str | None,
    documents_considered: int,
    detected_at: datetime.datetime,
) -> CandidateSkill:
    """Insert a re-detected drift cluster as a new candidate row starting at
    DRIFT_DETECTED. Idempotent on ``cluster_hash`` (ON CONFLICT DO UPDATE of the
    denormalized fields only — never the status, so a row already advanced past
    DRIFT_DETECTED is not reset). Does NOT commit."""
    values = candidate_skill_values(
        cluster=cluster,
        channel_id=channel_id,
        channel_name=channel_name,
        workspace_domain=workspace_domain,
        documents_considered=documents_considered,
    )
    stmt = (
        pg_insert(CandidateSkill)
        .values(
            detected_at=detected_at,
            status=CandidateSkillStatus.DRIFT_DETECTED.value,
            status_updated_at=detected_at,
            **values,
        )
        .on_conflict_do_update(
            index_elements=["cluster_hash"],
            set_={**values, "updated_at": func.now()},
        )
    )
    db_session.execute(stmt)
    db_session.flush()
    return db_session.scalars(
        select(CandidateSkill)
        .where(CandidateSkill.cluster_hash == cluster.cluster_hash)
        .execution_options(populate_existing=True)
    ).one()


def mark_skill_drift_checked(
    db_session: Session,
    *,
    candidate: CandidateSkill,
    now: datetime.datetime,
) -> CandidateSkill:
    """Stamp the published skill's drift cadence guard. Does NOT commit."""
    candidate.last_drift_checked_at = now
    db_session.flush()
    return candidate


def append_drift_suppression(
    db_session: Session,
    *,
    candidate: CandidateSkill,
    jaccard: float,
    evidence_size: int,
    duplicate_of_cluster_hash: str,
    now: datetime.datetime,
) -> CandidateSkill:
    """Append a suppression event to the published skill's drift_history. Used
    when a re-detected cluster is >= threshold-similar to an already-open drift
    PR (Done #3). Reassigns the list so SQLAlchemy detects the JSONB mutation.
    Does NOT commit."""
    event = {
        "kind": "suppressed",
        "jaccard": jaccard,
        "evidence_size": evidence_size,
        "duplicate_of_cluster_hash": duplicate_of_cluster_hash,
        "at": now.astimezone(datetime.timezone.utc).isoformat(),
    }
    candidate.drift_history = [*(candidate.drift_history or []), event]
    db_session.flush()
    return candidate


def select_superseded_candidate_ids(
    candidates: Sequence[CandidateSkill], *, keep_per_slug: int
) -> list[UUID]:
    """Pure ranking: ids of same-slug rows to prune, keeping the strongest
    ``keep_per_slug`` per ``skill_slug``.

    Rows are ranked by ``(evidence_strength, detected_at, cluster_hash)``
    descending — the strongest grounding wins, ties broken toward the most
    recently detected row, and ``cluster_hash`` as a final deterministic
    tiebreaker so the keep/prune decision is reproducible even when a single
    detection sweep stamps many same-slug rows with one batch ``detected_at``.
    Everything past the cutoff for each slug is returned as superseded. No DB
    access; the caller decides what to do with the ids.
    """
    by_slug: dict[str, list[CandidateSkill]] = defaultdict(list)
    for candidate in candidates:
        by_slug[candidate.skill_slug].append(candidate)

    superseded: list[UUID] = []
    for rows in by_slug.values():
        ranked = sorted(
            rows,
            key=lambda row: (
                evidence_strength_for_row(
                    evidence_refs=row.evidence_refs,
                    member_candidate_ids=row.member_candidate_ids,
                ),
                row.detected_at,
                row.cluster_hash,
            ),
            reverse=True,
        )
        superseded.extend(row.id for row in ranked[keep_per_slug:])
    return superseded


def _list_prunable_candidate_skills(db_session: Session) -> list[CandidateSkill]:
    """Rows safe to retention-prune: fresh DETECTED candidates not yet bridged
    into a generation run and not dismissed.

    Deliberately EXCLUDES every other row: DRIFT_DETECTED (may be a live drift
    candidate keyed on the evidence fingerprint), PENDING_GENERATION / PENDING_PR
    / OPENED (in-flight or published), FAILED (kept for manual retry), and any
    dismissed row (reviewer feedback must survive). This mirrors the
    ``upsert_candidate_skill`` warning that writers must NOT auto-delete
    legacy/drift rows.
    """
    return list(
        db_session.scalars(
            select(CandidateSkill).where(
                CandidateSkill.status == CandidateSkillStatus.DETECTED.value,
                CandidateSkill.dismissed_at.is_(None),
                CandidateSkill.generation_run_id.is_(None),
            )
        ).all()
    )


def prune_superseded_candidate_skills(
    db_session: Session,
    *,
    keep_per_slug: int,
    prunable_provider: Callable[
        [Session], Sequence[CandidateSkill]
    ] = _list_prunable_candidate_skills,
) -> int:
    """Delete superseded same-slug candidate rows, keeping the strongest
    ``keep_per_slug`` per slug. Returns the number deleted. Does NOT commit.

    Catalog-fill re-mines the same slug every sweep (decision 5), and drifting
    evidence yields a new ``cluster_hash`` — hence a new row — each time, so a
    slug's prunable rows grow without bound. The read-time compose reduce hides
    the surplus from the UI but does not bound storage; this prune does, while
    leaving in-flight, published, drift, failed, and dismissed rows untouched.
    """
    if keep_per_slug < 1:
        raise ValueError("keep_per_slug must be >= 1")
    superseded = select_superseded_candidate_ids(
        prunable_provider(db_session), keep_per_slug=keep_per_slug
    )
    if not superseded:
        return 0
    # Re-assert the safety predicates inside the DELETE so a row that was
    # bridged into a generation run, dismissed, or moved off DETECTED between
    # the snapshot read and this delete (e.g. a concurrent auto-PR cycle for the
    # same tenant) is NOT removed. The id list alone is a stale snapshot; these
    # predicates make the delete atomic with respect to that race.
    result = db_session.execute(
        delete(CandidateSkill).where(
            CandidateSkill.id.in_(superseded),
            CandidateSkill.status == CandidateSkillStatus.DETECTED.value,
            CandidateSkill.dismissed_at.is_(None),
            CandidateSkill.generation_run_id.is_(None),
        )
    )
    return result.rowcount  # ty: ignore[unresolved-attribute]
