from __future__ import annotations

import pytest

from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.candidate_state import ENTRY_CANDIDATE_STATUSES
from onyx.skills.trust_packet.candidate_state import evidence_strength
from onyx.skills.trust_packet.candidate_state import evidence_strength_for_row
from onyx.skills.trust_packet.candidate_state import is_terminal_candidate_status
from onyx.skills.trust_packet.candidate_state import next_candidate_status
from onyx.skills.trust_packet.candidate_state import reset_candidate_status
from onyx.skills.trust_packet.candidate_state import RESETTABLE_CANDIDATE_STATUSES


def test_forward_single_step_allowed() -> None:
    assert (
        next_candidate_status(
            CandidateSkillStatus.DETECTED, CandidateSkillStatus.PENDING_GENERATION
        )
        == CandidateSkillStatus.PENDING_GENERATION
    )
    assert (
        next_candidate_status(
            CandidateSkillStatus.PENDING_GENERATION, CandidateSkillStatus.PENDING_PR
        )
        == CandidateSkillStatus.PENDING_PR
    )
    assert (
        next_candidate_status(
            CandidateSkillStatus.PENDING_PR, CandidateSkillStatus.OPENED
        )
        == CandidateSkillStatus.OPENED
    )


def test_idempotent_same_state_is_noop() -> None:
    assert (
        next_candidate_status(CandidateSkillStatus.OPENED, CandidateSkillStatus.OPENED)
        == CandidateSkillStatus.OPENED
    )


def test_skip_transition_raises() -> None:
    with pytest.raises(OnyxError) as exc:
        next_candidate_status(
            CandidateSkillStatus.DETECTED, CandidateSkillStatus.OPENED
        )
    assert "TP_CANDIDATE_INVALID_TRANSITION" in exc.value.detail


def test_backward_transition_raises() -> None:
    with pytest.raises(OnyxError) as exc:
        next_candidate_status(
            CandidateSkillStatus.OPENED, CandidateSkillStatus.DETECTED
        )
    assert "TP_CANDIDATE_INVALID_TRANSITION" in exc.value.detail


def test_fail_from_in_flight_states_allowed() -> None:
    assert (
        next_candidate_status(
            CandidateSkillStatus.PENDING_GENERATION, CandidateSkillStatus.FAILED
        )
        == CandidateSkillStatus.FAILED
    )
    assert (
        next_candidate_status(
            CandidateSkillStatus.PENDING_PR, CandidateSkillStatus.FAILED
        )
        == CandidateSkillStatus.FAILED
    )


def test_fail_from_detected_raises() -> None:
    # DETECTED is pre-flight: nothing has been bridged yet, so it cannot fail.
    with pytest.raises(OnyxError) as exc:
        next_candidate_status(
            CandidateSkillStatus.DETECTED, CandidateSkillStatus.FAILED
        )
    assert "TP_CANDIDATE_INVALID_TRANSITION" in exc.value.detail


def test_no_transition_out_of_failed() -> None:
    with pytest.raises(OnyxError) as exc:
        next_candidate_status(
            CandidateSkillStatus.FAILED, CandidateSkillStatus.PENDING_PR
        )
    assert "TP_CANDIDATE_INVALID_TRANSITION" in exc.value.detail


def test_failed_is_idempotent_noop() -> None:
    assert (
        next_candidate_status(CandidateSkillStatus.FAILED, CandidateSkillStatus.FAILED)
        == CandidateSkillStatus.FAILED
    )


def test_terminal_status_predicate() -> None:
    assert is_terminal_candidate_status(CandidateSkillStatus.OPENED) is True
    assert is_terminal_candidate_status(CandidateSkillStatus.FAILED) is True
    assert is_terminal_candidate_status(CandidateSkillStatus.DETECTED) is False
    assert (
        is_terminal_candidate_status(CandidateSkillStatus.PENDING_GENERATION) is False
    )


def test_drift_detected_is_an_entry_state() -> None:
    assert CandidateSkillStatus.DRIFT_DETECTED in ENTRY_CANDIDATE_STATUSES
    assert CandidateSkillStatus.DETECTED in ENTRY_CANDIDATE_STATUSES


def test_drift_detected_advances_to_pending_generation() -> None:
    assert (
        next_candidate_status(
            CandidateSkillStatus.DRIFT_DETECTED,
            CandidateSkillStatus.PENDING_GENERATION,
        )
        == CandidateSkillStatus.PENDING_GENERATION
    )


def test_drift_detected_noop_is_allowed() -> None:
    assert (
        next_candidate_status(
            CandidateSkillStatus.DRIFT_DETECTED,
            CandidateSkillStatus.DRIFT_DETECTED,
        )
        == CandidateSkillStatus.DRIFT_DETECTED
    )


def test_drift_detected_cannot_skip_to_opened() -> None:
    with pytest.raises(OnyxError):
        next_candidate_status(
            CandidateSkillStatus.DRIFT_DETECTED,
            CandidateSkillStatus.OPENED,
        )


def test_drift_detected_cannot_move_to_detected() -> None:
    with pytest.raises(OnyxError):
        next_candidate_status(
            CandidateSkillStatus.DRIFT_DETECTED,
            CandidateSkillStatus.DETECTED,
        )


def test_reset_from_failed_returns_detected() -> None:
    assert (
        reset_candidate_status(CandidateSkillStatus.FAILED)
        == CandidateSkillStatus.DETECTED
    )


def test_reset_from_in_flight_and_opened_returns_detected() -> None:
    for status in (
        CandidateSkillStatus.PENDING_GENERATION,
        CandidateSkillStatus.PENDING_PR,
        CandidateSkillStatus.OPENED,
    ):
        assert reset_candidate_status(status) == CandidateSkillStatus.DETECTED


def test_reset_from_detected_is_idempotent_noop() -> None:
    assert (
        reset_candidate_status(CandidateSkillStatus.DETECTED)
        == CandidateSkillStatus.DETECTED
    )


def test_reset_from_drift_detected_is_invalid() -> None:
    with pytest.raises(OnyxError) as exc_info:
        reset_candidate_status(CandidateSkillStatus.DRIFT_DETECTED)
    assert exc_info.value.detail.startswith("TP_CANDIDATE_INVALID_TRANSITION")


def test_resettable_set_excludes_entry_states() -> None:
    assert CandidateSkillStatus.DETECTED not in RESETTABLE_CANDIDATE_STATUSES
    assert CandidateSkillStatus.DRIFT_DETECTED not in RESETTABLE_CANDIDATE_STATUSES
    assert RESETTABLE_CANDIDATE_STATUSES == frozenset(
        {
            CandidateSkillStatus.FAILED,
            CandidateSkillStatus.PENDING_GENERATION,
            CandidateSkillStatus.PENDING_PR,
            CandidateSkillStatus.OPENED,
        }
    )


def test_evidence_strength_weakest_single_doc_single_mention() -> None:
    # One distinct doc, seen once: the weakest possible grounding -> 0.0.
    assert evidence_strength(distinct_evidence_docs=1, recurrence=1) == 0.0


def test_evidence_strength_known_scale_points() -> None:
    # Deterministic scale used to recalibrate the auto-PR gate (default 0.4).
    assert evidence_strength(distinct_evidence_docs=2, recurrence=1) == pytest.approx(
        0.3333, abs=1e-4
    )
    assert evidence_strength(distinct_evidence_docs=2, recurrence=2) == pytest.approx(
        0.4286, abs=1e-4
    )
    assert evidence_strength(distinct_evidence_docs=3, recurrence=1) == pytest.approx(
        0.5, abs=1e-4
    )


def test_evidence_strength_monotonic_in_each_signal() -> None:
    base = evidence_strength(distinct_evidence_docs=2, recurrence=1)
    assert evidence_strength(distinct_evidence_docs=3, recurrence=1) > base
    assert evidence_strength(distinct_evidence_docs=2, recurrence=2) > base


def test_evidence_strength_clamps_degenerate_inputs_to_one() -> None:
    # Zero/negative signals are treated as the floor (1), never below 0.0.
    assert evidence_strength(distinct_evidence_docs=0, recurrence=0) == 0.0
    assert evidence_strength(distinct_evidence_docs=-5, recurrence=-5) == 0.0


def test_evidence_strength_stays_in_unit_interval() -> None:
    strong = evidence_strength(distinct_evidence_docs=50, recurrence=50)
    assert 0.0 <= strong < 1.0


def test_evidence_strength_for_row_counts_distinct_docs() -> None:
    # Two refs to the SAME document collapse to one distinct doc -> weakest.
    refs = [
        {"document_id": "D1", "content_hash": "a"},
        {"document_id": "D1", "content_hash": "b"},
    ]
    assert (
        evidence_strength_for_row(evidence_refs=refs, member_candidate_ids=["m0"])
        == 0.0
    )


def test_evidence_strength_for_row_matches_pure_signal() -> None:
    refs = [{"document_id": f"D{i}"} for i in range(3)]
    assert evidence_strength_for_row(
        evidence_refs=refs, member_candidate_ids=["m0", "m1"]
    ) == evidence_strength(distinct_evidence_docs=3, recurrence=2)


def test_evidence_strength_for_row_ignores_blank_document_ids() -> None:
    refs = [
        {"document_id": "D1"},
        {"document_id": ""},
        {"content_hash": "x"},
    ]
    assert evidence_strength_for_row(
        evidence_refs=refs, member_candidate_ids=["m0"]
    ) == evidence_strength(distinct_evidence_docs=1, recurrence=1)
