from __future__ import annotations

from pydantic import ValidationError

from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.errors import get_error_spec
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.errors import TRUST_PACKET_ERROR_CATALOG
from onyx.skills.trust_packet.status import compute_readiness_status
from onyx.skills.trust_packet.status import ReadinessSignals
from onyx.skills.trust_packet.status import ReadinessStatus


def test_readiness_ready_requires_pr_and_green_check() -> None:
    status = compute_readiness_status(
        ReadinessSignals(
            has_safe_pr_url=True,
            github_check_passed=True,
        )
    )

    assert status == ReadinessStatus.READY


def test_readiness_status_precedence() -> None:
    cases = [
        (
            ReadinessSignals(
                has_permission_denied=True,
                has_validation_failed=True,
                has_blocker=True,
                is_stale=True,
                ci_pending=True,
            ),
            ReadinessStatus.PERMISSION_DENIED,
        ),
        (
            ReadinessSignals(has_validation_failed=True, has_blocker=True),
            ReadinessStatus.VALIDATION_FAILED,
        ),
        (
            ReadinessSignals(has_missing_evidence=True, is_stale=True),
            ReadinessStatus.NEEDS_SOURCE,
        ),
        (
            ReadinessSignals(has_source_conflict=True, ci_pending=True),
            ReadinessStatus.SOURCE_CONFLICT,
        ),
        (
            ReadinessSignals(is_superseded=True, generation_in_progress=True),
            ReadinessStatus.STALE,
        ),
        (
            ReadinessSignals(ci_pending=True),
            ReadinessStatus.CI_PENDING,
        ),
        (
            ReadinessSignals(generation_in_progress=True),
            ReadinessStatus.GENERATION_IN_PROGRESS,
        ),
        (
            ReadinessSignals(has_safe_pr_url=True, github_check_passed=False),
            ReadinessStatus.DRAFT,
        ),
    ]

    for signals, expected in cases:
        assert compute_readiness_status(signals) == expected


def test_readiness_signals_reject_non_boolean_strings() -> None:
    payload: dict[str, object] = {"has_blocker": "true"}

    try:
        ReadinessSignals.model_validate(payload)
    except ValidationError as exc:
        assert "has_blocker" in str(exc)
    else:
        raise AssertionError("expected ValidationError")


def test_error_catalog_defines_required_developer_fields() -> None:
    required_codes = {
        "TP_MISSING_REQUIRED_FILE",
        "TP_SCHEMA_INVALID",
        "TP_UNSUPPORTED_SCHEMA_VERSION",
        "TP_UNKNOWN_EVIDENCE",
        "TP_UNAPPROVED_SOURCE",
        "TP_RUNTIME_SKILL_HAS_CITATION",
        "TP_TOO_FEW_TESTS",
        "TP_IMPOSSIBLE_READY_STATE",
        "TP_SOURCE_MISSING_IDENTITY",
        "TP_SOURCE_DRIFT",
        "TP_SOURCE_REVOKED",
        "TP_SOURCE_CONFLICT",
        "TP_MISSING_APPROVED_EVIDENCE",
        "TP_RETRIEVAL_OUTSIDE_SNAPSHOT",
        "TP_UNSAFE_DISCLOSURE",
    }

    assert required_codes.issubset(TRUST_PACKET_ERROR_CATALOG)

    for code in required_codes:
        spec = get_error_spec(code)
        assert spec.code == code
        assert spec.problem
        assert spec.cause
        assert spec.fix
        assert spec.docs_url.startswith(
            "/docs/superpowers/trust-packet-fixture-quickstart"
        )
        assert spec.owner in {"developer", "reviewer", "operator", "swish"}
        assert spec.cli_exit_code in {2, 5, 9}
        assert spec.api_json_shape == {
            "error_code": OnyxErrorCode.INVALID_INPUT.code,
            "detail": f"{spec.code}: {spec.problem}",
        }
        assert spec.ui_copy


def test_unknown_error_code_is_a_developer_error() -> None:
    try:
        get_error_spec("TP_NOT_REAL")
    except KeyError as exc:
        assert "TP_NOT_REAL" in str(exc)
    else:
        raise AssertionError("expected KeyError")


def test_error_catalog_converts_to_onyx_error() -> None:
    exc = onyx_error_for("TP_MISSING_REQUIRED_FILE")

    assert isinstance(exc, OnyxError)
    assert exc.error_code == OnyxErrorCode.INVALID_INPUT
    assert "TP_MISSING_REQUIRED_FILE" in exc.detail
