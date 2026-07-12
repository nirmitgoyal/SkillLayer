from __future__ import annotations

import datetime
import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.server.features.trust_packet import api as tp_api
from onyx.skills.trust_packet.source_preview_token import mint_source_preview_token

_CANDIDATE_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
_EVIDENCE_REF = "slack__C1__1700000000.5"
_NOW = datetime.datetime(2026, 6, 11, 12, 0, tzinfo=datetime.timezone.utc)
_TENANT = "tenant-a"


def _candidate_row() -> SimpleNamespace:
    return SimpleNamespace(
        id=_CANDIDATE_ID,
        evidence_refs=[{"document_id": _EVIDENCE_REF, "channel_name": "support"}],
    )


def _indexed_doc() -> SimpleNamespace:
    return SimpleNamespace(
        document_id=_EVIDENCE_REF,
        channel_name="support",
        message_ts="1700000000.5",
        permalink="https://acme.slack.com/p",
        content="Refunds over $500 need manager sign-off.",
        primary_owners=["Dana"],
    )


@pytest.fixture(autouse=True)
def _patch_common(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "onyx.skills.trust_packet.source_preview_token.USER_AUTH_SECRET", "secret"
    )
    monkeypatch.setattr(tp_api, "_now", lambda: _NOW)
    monkeypatch.setattr(tp_api, "get_current_tenant_id", lambda: _TENANT)
    monkeypatch.setattr(
        tp_api,
        "get_candidate_skill_by_id",
        lambda _db, _cid: _candidate_row(),
    )
    monkeypatch.setattr(
        tp_api, "_load_indexed_evidence", lambda **_k: (_indexed_doc(),)
    )


def _valid_token() -> str:
    return mint_source_preview_token(
        tenant_id=_TENANT,
        candidate_id=str(_CANDIDATE_ID),
        evidence_ref=_EVIDENCE_REF,
        now=_NOW,
    ).token


def test_preview_happy_path() -> None:
    result = tp_api.get_trust_packet_source_preview(
        candidate_id=_CANDIDATE_ID,
        evidence_ref=_EVIDENCE_REF,
        token=_valid_token(),
        db_session=Mock(spec=Session),
        _=Mock(spec=User),
    )
    assert result.quoted_message == "Refunds over $500 need manager sign-off."
    assert result.channel == "support"


def test_preview_wrong_tenant_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    token = _valid_token()
    monkeypatch.setattr(tp_api, "get_current_tenant_id", lambda: "tenant-b")
    with pytest.raises(OnyxError) as exc:
        tp_api.get_trust_packet_source_preview(
            candidate_id=_CANDIDATE_ID,
            evidence_ref=_EVIDENCE_REF,
            token=token,
            db_session=Mock(spec=Session),
            _=Mock(spec=User),
        )
    assert exc.value.error_code is OnyxErrorCode.UNAUTHORIZED


def test_preview_wrong_candidate_rejected() -> None:
    other = uuid.UUID("99999999-9999-4999-8999-999999999999")
    token = mint_source_preview_token(
        tenant_id=_TENANT,
        candidate_id=str(other),
        evidence_ref=_EVIDENCE_REF,
        now=_NOW,
    ).token
    with pytest.raises(OnyxError) as exc:
        tp_api.get_trust_packet_source_preview(
            candidate_id=_CANDIDATE_ID,
            evidence_ref=_EVIDENCE_REF,
            token=token,
            db_session=Mock(spec=Session),
            _=Mock(spec=User),
        )
    assert exc.value.error_code is OnyxErrorCode.UNAUTHORIZED


def test_preview_expired_token_rejected() -> None:
    expired = mint_source_preview_token(
        tenant_id=_TENANT,
        candidate_id=str(_CANDIDATE_ID),
        evidence_ref=_EVIDENCE_REF,
        now=_NOW - datetime.timedelta(days=2),
    ).token
    with pytest.raises(OnyxError) as exc:
        tp_api.get_trust_packet_source_preview(
            candidate_id=_CANDIDATE_ID,
            evidence_ref=_EVIDENCE_REF,
            token=expired,
            db_session=Mock(spec=Session),
            _=Mock(spec=User),
        )
    assert exc.value.error_code is OnyxErrorCode.TOKEN_EXPIRED


def test_preview_unknown_candidate_is_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tp_api, "get_candidate_skill_by_id", lambda _db, _cid: None)
    with pytest.raises(OnyxError) as exc:
        tp_api.get_trust_packet_source_preview(
            candidate_id=_CANDIDATE_ID,
            evidence_ref=_EVIDENCE_REF,
            token=_valid_token(),
            db_session=Mock(spec=Session),
            _=Mock(spec=User),
        )
    assert exc.value.error_code is OnyxErrorCode.NOT_FOUND


def test_remint_returns_fresh_token() -> None:
    minted = tp_api.remint_trust_packet_source_preview_token(
        candidate_id=_CANDIDATE_ID,
        body=tp_api.SourcePreviewTokenRequest(evidence_ref=_EVIDENCE_REF),
        db_session=Mock(spec=Session),
        _=Mock(spec=User),
    )
    assert minted.token
    assert minted.expires_at > _NOW


def test_remint_unknown_evidence_rejected() -> None:
    with pytest.raises(OnyxError) as exc:
        tp_api.remint_trust_packet_source_preview_token(
            candidate_id=_CANDIDATE_ID,
            body=tp_api.SourcePreviewTokenRequest(evidence_ref="slack__OTHER__1.0"),
            db_session=Mock(spec=Session),
            _=Mock(spec=User),
        )
    assert exc.value.error_code is OnyxErrorCode.UNAUTHORIZED
