"""Server-rendered source-preview body for the reviewer popover (Phase 15).

The preview is built ONLY from server-approved indexed evidence — the original
Slack message resolved through the document index — never from client-supplied
candidate metadata. ``evidence_ref`` is first checked against the candidate's
own ``evidence_refs`` (server-side), then resolved through an injected loader so
this module stays unit-testable without Vespa.
"""

from __future__ import annotations

from typing import Any
from typing import Protocol

from pydantic import BaseModel
from pydantic import ConfigDict
from sqlalchemy.orm import Session

from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError

_SOURCE_TYPE_SLACK = "SLACK"


class SourcePreview(BaseModel):
    """Reviewer-safe preview body. No reviewer-only / client-supplied fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    author: str | None
    channel: str | None
    source_type: str
    timestamp: str | None
    quoted_message: str
    permalink: str | None


class _IndexedEvidenceLoader(Protocol):
    def __call__(
        self,
        *,
        db_session: Session,
        user: User,
        document_ids: tuple[str, ...],
    ) -> tuple[Any, ...]: ...


def _candidate_evidence_refs(candidate: Any) -> set[str]:
    refs: set[str] = set()
    for ref in candidate.evidence_refs or []:
        document_id = str((ref or {}).get("document_id") or "").strip()
        if document_id:
            refs.add(document_id)
    return refs


def resolve_source_preview(
    *,
    db_session: Session,
    user: User,
    candidate: Any,
    evidence_ref: str,
    loader: _IndexedEvidenceLoader,
) -> SourcePreview:
    """Resolve a cited claim's original indexed message.

    Fails closed: an ``evidence_ref`` that is not one of the candidate's own
    cited refs raises 403 ``UNAUTHORIZED`` *before* the index is touched; an
    evidence ref that the index cannot resolve (deleted/reindexed/no access)
    raises 404 ``DOCUMENT_NOT_FOUND``.
    """
    normalized = evidence_ref.strip()
    if not normalized or normalized not in _candidate_evidence_refs(candidate):
        raise OnyxError(
            OnyxErrorCode.UNAUTHORIZED,
            "Evidence reference is not cited by this candidate",
        )

    documents = loader(
        db_session=db_session,
        user=user,
        document_ids=(normalized,),
    )
    document = next((doc for doc in documents if doc.document_id == normalized), None)
    if document is None:
        raise OnyxError(
            OnyxErrorCode.DOCUMENT_NOT_FOUND,
            "Source evidence could not be resolved from approved indexed storage",
        )

    owners = getattr(document, "primary_owners", None) or []
    author = str(owners[0]) if owners else None
    return SourcePreview(
        author=author,
        channel=getattr(document, "channel_name", None),
        source_type=_SOURCE_TYPE_SLACK,
        timestamp=getattr(document, "message_ts", None),
        quoted_message=document.content,
        permalink=getattr(document, "permalink", None),
    )
