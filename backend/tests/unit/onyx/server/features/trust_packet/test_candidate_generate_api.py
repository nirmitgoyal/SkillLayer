from __future__ import annotations

import datetime
import uuid
from types import SimpleNamespace
from typing import Callable
from typing import cast
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.server.features.trust_packet import api as tp_api
from onyx.server.features.trust_packet.api import TrustPacketCandidateGenerateResponse
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus

_CANDIDATE_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")
_RUN_ID = uuid.UUID("33333333-3333-4333-8333-333333333333")
_NOW = datetime.datetime(2026, 6, 13, 12, 0, tzinfo=datetime.timezone.utc)
_TENANT = "tenant_acme"
_USER = cast(User, SimpleNamespace(email="dana@acme.test", id=uuid.uuid4()))


def _row(
    status: str, *, dismissed: bool = False, slug: str = "custom_freeform_slug"
) -> SimpleNamespace:
    # Default slug is intentionally NOT in any catalog so the T11 spec-only gate
    # falls through and the lifecycle-state behavior under test is exercised.
    return SimpleNamespace(
        id=_CANDIDATE_ID,
        status=status,
        skill_slug=slug,
        dismissed_at=_NOW if dismissed else None,
    )


@pytest.fixture
def _wired(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    calls: dict[str, object] = {
        "bridge": 0,
        "reset": 0,
        "requeue": 0,
        "advance": None,
        "enqueue": [],
    }
    monkeypatch.setattr(tp_api, "_now", lambda: _NOW)
    monkeypatch.setattr(tp_api, "get_current_tenant_id", lambda: _TENANT)
    monkeypatch.setattr(tp_api, "IndexedSlackSkillDiscoveryService", lambda: object())

    def _bridge(*_args: object, **kwargs: object) -> uuid.UUID:
        calls["bridge"] = cast(int, calls["bridge"]) + 1
        cast(Callable[[uuid.UUID], None], kwargs["enqueue_generation"])(_RUN_ID)
        return _RUN_ID

    def _reset(db, *, candidate, now):  # noqa: ANN001, ANN202, ARG001
        calls["reset"] = cast(int, calls["reset"]) + 1
        candidate.status = CandidateSkillStatus.DETECTED.value
        return candidate

    def _advance(db, *, candidate, requested_status, now, generation_run_id=None, **kw):  # noqa: ANN001, ANN202, ARG001
        calls["advance"] = (requested_status, generation_run_id)
        candidate.status = requested_status.value
        return candidate

    def _enqueue(app, run_id, tenant_id):  # noqa: ANN001, ANN202
        cast(list, calls["enqueue"]).append((app, run_id, tenant_id))

    def _requeue(*, db_session, run_id, now):  # noqa: ANN001, ANN202, ARG001
        calls["requeue"] = cast(int, calls["requeue"]) + 1
        return None

    monkeypatch.setattr(tp_api, "bridge_candidate_to_generation", _bridge)
    monkeypatch.setattr(tp_api, "reset_candidate_to_detected", _reset)
    monkeypatch.setattr(tp_api, "update_candidate_status", _advance)
    monkeypatch.setattr(tp_api, "enqueue_trust_packet_generation", _enqueue)
    monkeypatch.setattr(tp_api, "requeue_terminal_generation_run", _requeue)
    return calls


def _invoke(
    row: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> TrustPacketCandidateGenerateResponse:
    monkeypatch.setattr(tp_api, "get_candidate_skill_by_id", lambda _db, _cid: row)
    session = Mock(spec=Session)
    return tp_api.generate_trust_packet_candidate(
        candidate_id=_CANDIDATE_ID,
        db_session=session,
        user=_USER,
    )


@pytest.mark.parametrize(
    "status",
    [CandidateSkillStatus.DETECTED.value, CandidateSkillStatus.DRIFT_DETECTED.value],
)
def test_generate_bridges_entry_states(
    status: str, _wired: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    response = _invoke(_row(status), monkeypatch)
    assert _wired["bridge"] == 1
    assert _wired["reset"] == 0
    assert _wired["advance"] == (CandidateSkillStatus.PENDING_GENERATION, _RUN_ID)
    assert _wired["enqueue"] == [(tp_api.celery_app, _RUN_ID, _TENANT)]
    assert response.generation_run_id == str(_RUN_ID)
    assert response.status is CandidateSkillStatus.PENDING_GENERATION


def test_generate_resets_then_bridges_failed(
    _wired: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    response = _invoke(_row(CandidateSkillStatus.FAILED.value), monkeypatch)
    assert _wired["reset"] == 1
    assert _wired["bridge"] == 1
    # FAILED retry must reset the colliding terminal run back to QUEUED and
    # re-enqueue, so a transient-failure retry actually regenerates instead of
    # no-opping on a dead run.
    assert _wired["requeue"] == 1
    assert _wired["enqueue"] == [
        (tp_api.celery_app, _RUN_ID, _TENANT),
        (tp_api.celery_app, _RUN_ID, _TENANT),
    ]
    assert _wired["advance"] == (CandidateSkillStatus.PENDING_GENERATION, _RUN_ID)
    assert response.status is CandidateSkillStatus.PENDING_GENERATION


def test_generate_entry_state_does_not_requeue(
    _wired: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    _invoke(_row(CandidateSkillStatus.DETECTED.value), monkeypatch)
    # Fresh entry-state promotion creates a QUEUED run; no requeue/extra enqueue.
    assert _wired["requeue"] == 0
    assert _wired["enqueue"] == [(tp_api.celery_app, _RUN_ID, _TENANT)]


def test_generate_maps_unresolved_evidence_to_onyx_error(
    _wired: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    def _bridge_raises(*_args: object, **_kwargs: object) -> uuid.UUID:
        raise ValueError("candidate has no channel_id; cannot re-resolve evidence")

    monkeypatch.setattr(tp_api, "bridge_candidate_to_generation", _bridge_raises)
    with pytest.raises(OnyxError) as exc:
        _invoke(_row(CandidateSkillStatus.DETECTED.value), monkeypatch)
    assert exc.value.error_code is OnyxErrorCode.INVALID_INPUT
    assert "TP_CANDIDATE_EVIDENCE_UNRESOLVED" in exc.value.detail


@pytest.mark.parametrize(
    "status",
    [
        CandidateSkillStatus.PENDING_GENERATION.value,
        CandidateSkillStatus.PENDING_PR.value,
        CandidateSkillStatus.OPENED.value,
    ],
)
def test_generate_rejects_in_flight_and_opened(
    status: str, _wired: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(OnyxError) as exc:
        _invoke(_row(status), monkeypatch)
    assert exc.value.error_code is OnyxErrorCode.INVALID_INPUT
    assert "TP_CANDIDATE_NOT_GENERATABLE" in exc.value.detail
    assert _wired["bridge"] == 0


def test_generate_rejects_dismissed(
    _wired: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(OnyxError) as exc:
        _invoke(_row(CandidateSkillStatus.DETECTED.value, dismissed=True), monkeypatch)
    assert "TP_CANDIDATE_NOT_GENERATABLE" in exc.value.detail
    assert _wired["bridge"] == 0
    assert _wired["reset"] == 0


def test_generate_rejects_action_spec_only_slug(
    _wired: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    # T11: an action catalog slug is spec-only and must be rejected server-side
    # even from a generatable lifecycle state, before any bridge.
    with pytest.raises(OnyxError) as exc:
        _invoke(
            _row(CandidateSkillStatus.DETECTED.value, slug="execute_refund"),
            monkeypatch,
        )
    assert exc.value.error_code is OnyxErrorCode.INVALID_INPUT
    assert "TP_CANDIDATE_SPEC_ONLY" in exc.value.detail
    assert _wired["bridge"] == 0


def test_generate_rejects_unsupported_structure_decision_slug(
    _wired: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    # A decision skill whose structure is not yet supported is also spec-only
    # (refund_eligibility is the one supported structure in v1).
    with pytest.raises(OnyxError) as exc:
        _invoke(
            _row(CandidateSkillStatus.DETECTED.value, slug="order_status_lookup"),
            monkeypatch,
        )
    assert "TP_CANDIDATE_SPEC_ONLY" in exc.value.detail
    assert _wired["bridge"] == 0


def test_generate_allows_generatable_catalog_slug(
    _wired: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    # refund_eligibility is the one generatable catalog slug in v1 — the gate
    # must let it through to the bridge.
    response = _invoke(
        _row(CandidateSkillStatus.DETECTED.value, slug="refund_eligibility"),
        monkeypatch,
    )
    assert _wired["bridge"] == 1
    assert response.status is CandidateSkillStatus.PENDING_GENERATION


def test_generate_unknown_candidate_is_not_found(
    _wired: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tp_api, "get_candidate_skill_by_id", lambda _db, _cid: None)
    with pytest.raises(OnyxError) as exc:
        tp_api.generate_trust_packet_candidate(
            candidate_id=_CANDIDATE_ID,
            db_session=Mock(spec=Session),
            user=_USER,
        )
    assert exc.value.error_code is OnyxErrorCode.NOT_FOUND
