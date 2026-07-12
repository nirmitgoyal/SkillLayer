"""Candidate-skill review state machine and the deterministic evidence-strength
auto-PR gate signal.

Pure logic only — no DB, no LLM. Mirrors the layout of
``onyx.skills.trust_packet.jobs`` (generation status) for the candidate side.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from onyx.skills.trust_packet.errors import onyx_error_for


class CandidateSkillStatus(StrEnum):
    DETECTED = "detected"
    # Phase 18: a re-detected cluster that materially contradicts a published
    # (OPENED) skill's evidence. A second entry state, parallel to DETECTED;
    # its only forward move is PENDING_GENERATION.
    DRIFT_DETECTED = "drift_detected"
    PENDING_GENERATION = "pending_generation"
    PENDING_PR = "pending_pr"
    OPENED = "opened"
    # Terminal failure. Off the linear ladder below: set when the candidate's
    # generation run reaches a terminal-failure status so the cycle stops
    # re-processing it and surfaces it instead of silently looping forever.
    FAILED = "failed"


class CandidateDismissReason(StrEnum):
    """Structured reviewer dismiss taxonomy (FEEDBACK-01). Persisted as the
    string value in ``candidate_skills.dismissed_reason``."""

    IRRELEVANT = "irrelevant"
    DUPLICATE = "duplicate"
    WRONG_POLICY = "wrong_policy"
    CONFLICTING_EVIDENCE = "conflicting_evidence"
    GOOD_BUT_DEFERRED = "good_but_deferred"
    OFF_DOMAIN = "off_domain"


CANDIDATE_DISMISS_REASON_VALUES: tuple[str, ...] = tuple(
    reason.value for reason in CandidateDismissReason
)


# Linear forward order for the happy path. DETECTED is the rank-0 entry rung;
# DRIFT_DETECTED is an alternate rank-0 entry (normalized in
# candidate_status_rank) that also advances only to PENDING_GENERATION. FAILED
# is excluded — it is a terminal branch, not a rung.
CANDIDATE_SKILL_STATUS_ORDER: tuple[CandidateSkillStatus, ...] = (
    CandidateSkillStatus.DETECTED,
    CandidateSkillStatus.PENDING_GENERATION,
    CandidateSkillStatus.PENDING_PR,
    CandidateSkillStatus.OPENED,
)

# Entry states: rank-0 origins whose single forward step is PENDING_GENERATION.
ENTRY_CANDIDATE_STATUSES: frozenset[CandidateSkillStatus] = frozenset(
    {CandidateSkillStatus.DETECTED, CandidateSkillStatus.DRIFT_DETECTED}
)

# States with no outbound transition (other than the no-op to themselves).
TERMINAL_CANDIDATE_STATUSES: frozenset[CandidateSkillStatus] = frozenset(
    {CandidateSkillStatus.OPENED, CandidateSkillStatus.FAILED}
)

# In-flight states from which a candidate may be parked at FAILED.
_FAILABLE_FROM: frozenset[CandidateSkillStatus] = frozenset(
    {CandidateSkillStatus.PENDING_GENERATION, CandidateSkillStatus.PENDING_PR}
)

# States from which an explicit RESET back to DETECTED is allowed. DETECTED is
# excluded (reset there is a no-op handled in reset_candidate_status); DRIFT_DETECTED
# is excluded — it is a distinct entry state that must not collapse to DETECTED.
RESETTABLE_CANDIDATE_STATUSES: frozenset[CandidateSkillStatus] = frozenset(
    {
        CandidateSkillStatus.FAILED,
        CandidateSkillStatus.PENDING_GENERATION,
        CandidateSkillStatus.PENDING_PR,
        CandidateSkillStatus.OPENED,
    }
)


def candidate_status_rank(status: CandidateSkillStatus) -> int:
    """Rank along the linear ladder. DRIFT_DETECTED is normalized to DETECTED's
    rank (both are rank-0 entry states). FAILED is a terminal branch and has no
    rank (callers must special-case it)."""
    if status == CandidateSkillStatus.DRIFT_DETECTED:
        return CANDIDATE_SKILL_STATUS_ORDER.index(CandidateSkillStatus.DETECTED)
    return CANDIDATE_SKILL_STATUS_ORDER.index(status)


def is_terminal_candidate_status(status: CandidateSkillStatus) -> bool:
    return status in TERMINAL_CANDIDATE_STATUSES


def next_candidate_status(
    current: CandidateSkillStatus,
    requested: CandidateSkillStatus,
) -> CandidateSkillStatus:
    """Validate a single candidate transition.

    Allowed: a no-op (``requested == current``); one forward step along the
    linear ladder; or a move to ``FAILED`` from an in-flight state
    (``PENDING_GENERATION`` / ``PENDING_PR``). Any skip (e.g.
    ``DETECTED -> OPENED``), backward move, or transition out of a terminal
    state raises ``TP_CANDIDATE_INVALID_TRANSITION``.
    """
    if requested == current:
        return requested
    if requested == CandidateSkillStatus.FAILED:
        if current in _FAILABLE_FROM:
            return requested
        raise onyx_error_for("TP_CANDIDATE_INVALID_TRANSITION")
    if current in TERMINAL_CANDIDATE_STATUSES:
        # No forward move out of a terminal state (only the no-op handled above).
        raise onyx_error_for("TP_CANDIDATE_INVALID_TRANSITION")
    current_rank = candidate_status_rank(current)
    requested_rank = candidate_status_rank(requested)
    if requested_rank == current_rank + 1:
        return requested
    raise onyx_error_for("TP_CANDIDATE_INVALID_TRANSITION")


def reset_candidate_status(current: CandidateSkillStatus) -> CandidateSkillStatus:
    """Validate an explicit RESET back to DETECTED.

    Allowed from FAILED, PENDING_GENERATION, PENDING_PR, OPENED. Reset from
    DETECTED is an idempotent no-op. Any other source state (notably
    DRIFT_DETECTED) raises ``TP_CANDIDATE_INVALID_TRANSITION``. This is a
    deliberate, separate transition — the linear ``next_candidate_status``
    ladder is unchanged.
    """
    if current == CandidateSkillStatus.DETECTED:
        return CandidateSkillStatus.DETECTED
    if current in RESETTABLE_CANDIDATE_STATUSES:
        return CandidateSkillStatus.DETECTED
    raise onyx_error_for("TP_CANDIDATE_INVALID_TRANSITION")


# Weights for the deterministic evidence-strength signal (T7 / decision 4).
# Breadth (distinct evidence docs) dominates; recurrence (how many raw
# candidates merged into the cluster) is a secondary booster.
_EVIDENCE_STRENGTH_W_DOCS = 0.5
_EVIDENCE_STRENGTH_W_RECUR = 0.25


def evidence_strength(*, distinct_evidence_docs: int, recurrence: int) -> float:
    """Deterministic grounding strength on a ``0.0 .. <1.0`` scale.

    Replaces LLM self-reported ``confidence`` as the auto-PR gate signal
    (decision 4): the LLM number still rides on the row for display, but the
    gate keys on this clock-free, monotonic function of *observed* evidence.

    Inputs (both clamped to a floor of 1 — the candidate schema guarantees at
    least one evidence doc, and a cluster always has at least one member):

    - ``distinct_evidence_docs``: count of distinct source documents backing
      the candidate (breadth).
    - ``recurrence``: number of raw candidates merged into the cluster across
      detection windows / channels (how often the workflow recurred).

    ``strength = 1 - 1 / (1 + W_DOCS*(docs-1) + W_RECUR*(recur-1))`` — a single
    doc seen once is the weakest grounding (0.0) and the score saturates toward
    1.0 as breadth and recurrence grow.

    **Recency is deliberately excluded.** Decision 4 lists it, but a clock term
    would make the gate time-dependent and could starve an old-but-strong
    candidate from ever auto-opening. Breadth + recurrence are both monotonic
    and already persisted on the row, so the gate stays stable and replayable.
    """
    docs = max(distinct_evidence_docs, 1)
    recur = max(recurrence, 1)
    denom = (
        1.0
        + _EVIDENCE_STRENGTH_W_DOCS * (docs - 1)
        + _EVIDENCE_STRENGTH_W_RECUR * (recur - 1)
    )
    return 1.0 - 1.0 / denom


def evidence_strength_for_row(
    *,
    evidence_refs: list[dict[str, Any]],
    member_candidate_ids: list[str],
) -> float:
    """``evidence_strength`` derived from a candidate row's stored signals.

    Breadth = distinct non-blank ``document_id`` across ``evidence_refs``;
    recurrence = number of merged ``member_candidate_ids``. Operates on the raw
    JSONB-shaped fields (not the ORM model) so both the auto-PR gate and the
    retention prune can share it without importing ``db`` here.
    """
    distinct_docs = len(
        {ref.get("document_id") for ref in evidence_refs if ref.get("document_id")}
    )
    return evidence_strength(
        distinct_evidence_docs=distinct_docs,
        recurrence=len(member_candidate_ids),
    )
