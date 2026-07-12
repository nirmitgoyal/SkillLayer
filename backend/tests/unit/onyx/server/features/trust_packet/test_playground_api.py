from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from onyx.db.models import User
from onyx.error_handling.exceptions import OnyxError
from onyx.server.features.trust_packet.api import run_trust_packet_candidate_playground
from onyx.skills.trust_packet.playground import PlaygroundRunRequest

_CANDIDATE_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")


def _row() -> SimpleNamespace:
    return SimpleNamespace(
        id=_CANDIDATE_ID,
        skill_slug="refund_eligibility",
        skill_summary="Decide refund eligibility.",
        candidate_payload={"likely_trigger": "x"},
        evidence_refs=[{"document_id": "doc-1"}],
    )


def _patch(
    monkeypatch: pytest.MonkeyPatch,
    *,
    row: Any,
    evidence: tuple[str, ...] = ("policy",),
) -> None:
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_candidate_skill_by_id",
        lambda _db, _id: row,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api._load_indexed_evidence",
        lambda **_k: tuple(SimpleNamespace(content=e) for e in evidence),
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_default_llm",
        lambda *_a, **_k: Mock(),
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.run_candidate_playground",
        lambda **_k: SimpleNamespace(
            verdict="eligible",
            summary="within window",
            reasoning="grounded",
            grounded_source_count=1,
        ),
    )


def test_play_returns_grounded_result(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch(monkeypatch, row=_row())
    result = run_trust_packet_candidate_playground(
        candidate_id=_CANDIDATE_ID,
        body=PlaygroundRunRequest(input={"order_id": "A1"}),
        db_session=Mock(spec=Session),
        user=Mock(spec=User),
    )
    assert result.verdict == "eligible"
    assert result.grounded_source_count == 1


def test_play_tenant_b_candidate_is_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Tenant A's session (schema search-path) does not contain Tenant B's
    # candidate, so the lookup returns None -> 404. No cross-tenant run occurs.
    _patch(monkeypatch, row=None)
    with pytest.raises(OnyxError) as exc:
        run_trust_packet_candidate_playground(
            candidate_id=_CANDIDATE_ID,
            body=PlaygroundRunRequest(input={"x": 1}),
            db_session=Mock(spec=Session),
            user=Mock(spec=User),
        )
    assert exc.value.error_code.code == "NOT_FOUND"


def test_play_does_not_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch(monkeypatch, row=_row())
    session = Mock(spec=Session)
    run_trust_packet_candidate_playground(
        candidate_id=_CANDIDATE_ID,
        body=PlaygroundRunRequest(input={"x": 1}),
        db_session=session,
        user=Mock(spec=User),
    )
    session.commit.assert_not_called()
