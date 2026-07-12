from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.source_preview import resolve_source_preview
from onyx.skills.trust_packet.source_preview import SourcePreview

_EVIDENCE_REF = "slack__C123__1700000000.5"


def _candidate(evidence_refs: list[dict[str, object]]) -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid4(), evidence_refs=evidence_refs)


def _indexed_doc() -> SimpleNamespace:
    return SimpleNamespace(
        document_id=_EVIDENCE_REF,
        channel_name="support",
        message_ts="1700000000.5",
        permalink="https://acme.slack.com/archives/C123/p170",
        content="Refunds over $500 require a manager sign-off.",
        primary_owners=["Dana Reviewer"],
    )


def test_resolves_indexed_preview() -> None:
    candidate = _candidate([{"document_id": _EVIDENCE_REF, "channel_name": "support"}])
    preview = resolve_source_preview(
        db_session=Mock(spec=Session),
        user=Mock(spec=User),
        candidate=candidate,
        evidence_ref=_EVIDENCE_REF,
        loader=lambda **_kwargs: (_indexed_doc(),),
    )
    assert isinstance(preview, SourcePreview)
    assert preview.quoted_message == "Refunds over $500 require a manager sign-off."
    assert preview.channel == "support"
    assert preview.source_type == "SLACK"
    assert preview.author == "Dana Reviewer"


def test_evidence_ref_outside_candidate_is_rejected_before_load() -> None:
    candidate = _candidate([{"document_id": "slack__OTHER__1.0"}])
    called = {"loaded": False}

    def _loader(**_kwargs: object) -> tuple[object, ...]:
        called["loaded"] = True
        return ()

    with pytest.raises(OnyxError) as exc:
        resolve_source_preview(
            db_session=Mock(spec=Session),
            user=Mock(spec=User),
            candidate=candidate,
            evidence_ref=_EVIDENCE_REF,
            loader=_loader,
        )
    assert exc.value.error_code is OnyxErrorCode.UNAUTHORIZED
    assert called["loaded"] is False


def test_unresolvable_evidence_raises_not_found() -> None:
    candidate = _candidate([{"document_id": _EVIDENCE_REF}])
    with pytest.raises(OnyxError) as exc:
        resolve_source_preview(
            db_session=Mock(spec=Session),
            user=Mock(spec=User),
            candidate=candidate,
            evidence_ref=_EVIDENCE_REF,
            loader=lambda **_kwargs: (),
        )
    assert exc.value.error_code is OnyxErrorCode.DOCUMENT_NOT_FOUND
