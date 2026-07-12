from __future__ import annotations

import datetime

import pytest

from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.source_preview_token import mint_source_preview_token
from onyx.skills.trust_packet.source_preview_token import (
    SOURCE_PREVIEW_TOKEN_TTL_SECONDS,
)
from onyx.skills.trust_packet.source_preview_token import verify_source_preview_token

_NOW = datetime.datetime(2026, 6, 11, 12, 0, tzinfo=datetime.timezone.utc)
_SCOPE = dict(
    tenant_id="tenant-a",
    candidate_id="cand-1",
    evidence_ref="slack__C1__170.5",
)


def test_round_trip_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "onyx.skills.trust_packet.source_preview_token.USER_AUTH_SECRET", "secret"
    )
    minted = mint_source_preview_token(now=_NOW, **_SCOPE)
    verify_source_preview_token(minted.token, now=_NOW, **_SCOPE)


def test_expired_raises_token_expired(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "onyx.skills.trust_packet.source_preview_token.USER_AUTH_SECRET", "secret"
    )
    minted = mint_source_preview_token(now=_NOW, **_SCOPE)
    later = _NOW + datetime.timedelta(seconds=SOURCE_PREVIEW_TOKEN_TTL_SECONDS + 1)
    with pytest.raises(OnyxError) as exc:
        verify_source_preview_token(minted.token, now=later, **_SCOPE)
    assert exc.value.error_code is OnyxErrorCode.TOKEN_EXPIRED


@pytest.mark.parametrize("field", ["tenant_id", "candidate_id", "evidence_ref"])
def test_scope_mismatch_raises_unauthorized(
    monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    monkeypatch.setattr(
        "onyx.skills.trust_packet.source_preview_token.USER_AUTH_SECRET", "secret"
    )
    minted = mint_source_preview_token(now=_NOW, **_SCOPE)
    wrong = dict(_SCOPE)
    wrong[field] = "ATTACKER"
    with pytest.raises(OnyxError) as exc:
        verify_source_preview_token(minted.token, now=_NOW, **wrong)
    assert exc.value.error_code is OnyxErrorCode.UNAUTHORIZED


def test_forged_signature_raises_unauthorized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "onyx.skills.trust_packet.source_preview_token.USER_AUTH_SECRET", "secret"
    )
    minted = mint_source_preview_token(now=_NOW, **_SCOPE)
    expiry = minted.token.split(".", 1)[0]
    forged = f"{expiry}.{'0' * 64}"
    with pytest.raises(OnyxError) as exc:
        verify_source_preview_token(forged, now=_NOW, **_SCOPE)
    assert exc.value.error_code is OnyxErrorCode.UNAUTHORIZED


@pytest.mark.parametrize("bad", ["", "noseparator", "abc.def.ghi", "notint.sig"])
def test_malformed_token_raises_unauthorized(
    monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    monkeypatch.setattr(
        "onyx.skills.trust_packet.source_preview_token.USER_AUTH_SECRET", "secret"
    )
    with pytest.raises(OnyxError) as exc:
        verify_source_preview_token(bad, now=_NOW, **_SCOPE)
    assert exc.value.error_code is OnyxErrorCode.UNAUTHORIZED
