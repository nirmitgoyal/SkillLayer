from __future__ import annotations

from datetime import datetime
from datetime import timedelta
from datetime import UTC

import pytest

from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.errors import get_error_spec
from onyx.skills.trust_packet.jobs import can_claim_generation_lock
from onyx.skills.trust_packet.jobs import derive_generation_idempotency_key
from onyx.skills.trust_packet.jobs import ensure_generation_can_continue
from onyx.skills.trust_packet.jobs import next_generation_status
from onyx.skills.trust_packet.jobs import TrustPacketGenerationState
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.jobs import TrustPacketRetryClassification


def _assert_onyx_error(exc: OnyxError, expected_code: str) -> None:
    assert exc.error_code == OnyxErrorCode.INVALID_INPUT
    assert expected_code in exc.detail


def test_derive_generation_idempotency_key_is_order_independent() -> None:
    first = derive_generation_idempotency_key(
        skill_slug="refund_eligibility",
        source_bundle_hash="sha256:"
        "1111111111111111111111111111111111111111111111111111111111111111",
        eval_case_ids=("case-b", "case-a", "case-c"),
    )
    second = derive_generation_idempotency_key(
        skill_slug="refund_eligibility",
        source_bundle_hash="sha256:"
        "1111111111111111111111111111111111111111111111111111111111111111",
        eval_case_ids=("case-c", "case-b", "case-a"),
    )

    assert first == second
    assert first.startswith("sha256:")
    assert len(first) == len("sha256:") + 64


def test_derive_generation_idempotency_key_changes_with_artifact_version() -> None:
    first = derive_generation_idempotency_key(
        skill_slug="refund_eligibility",
        source_bundle_hash="sha256:"
        "1111111111111111111111111111111111111111111111111111111111111111",
        eval_case_ids=("case-a", "case-b"),
        artifact_version="trust_packet.v1",
    )
    second = derive_generation_idempotency_key(
        skill_slug="refund_eligibility",
        source_bundle_hash="sha256:"
        "1111111111111111111111111111111111111111111111111111111111111111",
        eval_case_ids=("case-a", "case-b"),
        artifact_version="trust_packet.v2",
    )

    assert second != first


def test_can_claim_generation_lock_respects_expiry() -> None:
    now = datetime(2026, 5, 19, 10, 0, tzinfo=UTC)

    assert can_claim_generation_lock(
        TrustPacketGenerationState(
            idempotency_key="sha256:"
            "2222222222222222222222222222222222222222222222222222222222222222",
            status=TrustPacketGenerationStatus.RUNNING,
            lock_expires_at=now - timedelta(seconds=1),
        ),
        now=now,
    )
    assert not can_claim_generation_lock(
        TrustPacketGenerationState(
            idempotency_key="sha256:"
            "3333333333333333333333333333333333333333333333333333333333333333",
            status=TrustPacketGenerationStatus.RUNNING,
            lock_expires_at=now + timedelta(seconds=1),
        ),
        now=now,
    )


def test_generation_state_hydrates_string_status() -> None:
    state = TrustPacketGenerationState.model_validate(
        {
            "idempotency_key": "sha256:"
            "5555555555555555555555555555555555555555555555555555555555555555",
            "status": "running",
        }
    )

    assert state.status == TrustPacketGenerationStatus.RUNNING


def test_next_generation_status_rejects_terminal_transition() -> None:
    with pytest.raises(ValueError, match="terminal generation status"):
        next_generation_status(
            TrustPacketGenerationStatus.CANCELLED,
            TrustPacketGenerationStatus.SUCCEEDED,
        )


def test_next_generation_status_converts_cancel_requested_to_cancelled() -> None:
    assert (
        next_generation_status(
            TrustPacketGenerationStatus.CANCEL_REQUESTED,
            TrustPacketGenerationStatus.SUCCEEDED,
        )
        == TrustPacketGenerationStatus.CANCELLED
    )
    assert (
        next_generation_status(
            TrustPacketGenerationStatus.CANCEL_REQUESTED,
            TrustPacketGenerationStatus.RUNNING,
        )
        == TrustPacketGenerationStatus.CANCELLED
    )


def test_ensure_generation_can_continue_rejects_expired_deadline() -> None:
    now = datetime(2026, 5, 19, 10, 0, tzinfo=UTC)

    with pytest.raises(OnyxError) as exc_info:
        ensure_generation_can_continue(
            TrustPacketGenerationState(
                idempotency_key="sha256:"
                "4444444444444444444444444444444444444444444444444444444444444444",
                status=TrustPacketGenerationStatus.RUNNING,
                internal_deadline_at=now,
            ),
            now=now,
        )
    _assert_onyx_error(exc_info.value, "TP_GENERATION_DEADLINE_EXCEEDED")


@pytest.mark.parametrize(
    ("status", "expected_code"),
    [
        (
            TrustPacketGenerationStatus.CANCEL_REQUESTED,
            "TP_GENERATION_CANCELLED",
        ),
        (
            TrustPacketGenerationStatus.CANCELLED,
            "TP_GENERATION_CANCELLED",
        ),
        (
            TrustPacketGenerationStatus.DEADLINE_EXCEEDED,
            "TP_GENERATION_DEADLINE_EXCEEDED",
        ),
        (
            TrustPacketGenerationStatus.SUCCEEDED,
            "TP_GENERATION_ARTIFACT_INVALID",
        ),
        (
            TrustPacketGenerationStatus.FAILED,
            "TP_GENERATION_ARTIFACT_INVALID",
        ),
    ],
)
def test_ensure_generation_can_continue_rejects_terminal_statuses(
    status: TrustPacketGenerationStatus,
    expected_code: str,
) -> None:
    now = datetime(2026, 5, 19, 10, 0, tzinfo=UTC)

    with pytest.raises(OnyxError) as exc_info:
        ensure_generation_can_continue(
            TrustPacketGenerationState(
                idempotency_key="sha256:"
                "6666666666666666666666666666666666666666666666666666666666666666",
                status=status,
            ),
            now=now,
        )
    _assert_onyx_error(exc_info.value, expected_code)


def test_ensure_generation_can_continue_rejects_cancel_requested_at() -> None:
    now = datetime(2026, 5, 19, 10, 0, tzinfo=UTC)

    with pytest.raises(OnyxError) as exc_info:
        ensure_generation_can_continue(
            TrustPacketGenerationState(
                idempotency_key="sha256:"
                "7777777777777777777777777777777777777777777777777777777777777777",
                status=TrustPacketGenerationStatus.RUNNING,
                cancel_requested_at=now,
            ),
            now=now,
        )
    _assert_onyx_error(exc_info.value, "TP_GENERATION_CANCELLED")


def test_retry_classification_values_are_stable() -> None:
    assert TrustPacketRetryClassification.RETRYABLE.value == "retryable"
    assert TrustPacketRetryClassification.TERMINAL.value == "terminal"


def test_generation_error_catalog_entries_are_resolvable() -> None:
    required_codes = {
        "TP_GENERATION_ALREADY_RUNNING",
        "TP_GENERATION_CANCELLED",
        "TP_GENERATION_DEADLINE_EXCEEDED",
        "TP_GENERATION_ARTIFACT_INVALID",
        "TP_LLM_OUTPUT_INVALID",
        "TP_DRAFT_SKILL_INSTALL_BLOCKED",
        "TP_PROMPT_INJECTION_BLOCKED",
    }

    for code in required_codes:
        spec = get_error_spec(code)
        assert spec.problem
        assert spec.fix
        assert spec.ui_copy
