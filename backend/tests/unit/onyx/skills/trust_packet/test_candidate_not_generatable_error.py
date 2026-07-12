from __future__ import annotations

from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.skills.trust_packet.errors import get_error_spec
from onyx.skills.trust_packet.errors import onyx_error_for


def test_not_generatable_spec_exists() -> None:
    spec = get_error_spec("TP_CANDIDATE_NOT_GENERATABLE")
    assert spec.code == "TP_CANDIDATE_NOT_GENERATABLE"
    assert spec.retryable is False


def test_not_generatable_maps_to_invalid_input() -> None:
    err = onyx_error_for("TP_CANDIDATE_NOT_GENERATABLE")
    assert err.error_code is OnyxErrorCode.INVALID_INPUT


def test_spec_only_spec_exists() -> None:
    spec = get_error_spec("TP_CANDIDATE_SPEC_ONLY")
    assert spec.code == "TP_CANDIDATE_SPEC_ONLY"
    assert spec.retryable is False


def test_spec_only_maps_to_invalid_input() -> None:
    err = onyx_error_for("TP_CANDIDATE_SPEC_ONLY")
    assert err.error_code is OnyxErrorCode.INVALID_INPUT
    assert "TP_CANDIDATE_SPEC_ONLY" in err.detail
