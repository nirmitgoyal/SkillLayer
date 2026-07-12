from __future__ import annotations

import pytest

from onyx.configs.constants import DocumentSource
from onyx.context.search.models import BaseFilters
from onyx.context.search.models import InferenceChunk
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.retrieval import build_source_snapshot_filters
from onyx.skills.trust_packet.retrieval import verify_chunks_within_snapshot
from onyx.skills.trust_packet.schema import SourceType
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshotEntry


def _entry(
    *,
    source_id: str = "src_notion_refund_policy",
    tenant_id: str | None = "tenant_swish",
    document_id: str = "doc-approved",
    chunk_id: int | None = 3,
    acl_snapshot: tuple[str, ...] = ("group:swish-support",),
) -> ApprovedSourceSnapshotEntry:
    return ApprovedSourceSnapshotEntry(
        source_id=source_id,
        source_type=SourceType.NOTION,
        tenant_id=tenant_id,
        connector_id=11,
        credential_id=22,
        document_id=document_id,
        chunk_id=chunk_id,
        chunk_version="2026-05-18T00:00:00Z",
        content_hash="sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        acl_snapshot=acl_snapshot,
        allowed_data_points=("refund window",),
        approved_excerpt="Refunds are available within 24 hours.",
        approved_excerpt_hash="sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        approved_by="lead@swish.example",
        approved_at="2026-05-18T00:00:00Z",
    )


def _snapshot(
    entries: tuple[ApprovedSourceSnapshotEntry, ...] | None = None,
) -> ApprovedSourceSnapshot:
    if entries is None:
        entries = (_entry(),)

    return ApprovedSourceSnapshot(
        skill_slug="refund_eligibility",
        approved_by="lead@swish.example",
        approved_at="2026-05-18T00:00:00Z",
        entries=entries,
    )


def _chunk(document_id: str, *, chunk_id: int = 3) -> InferenceChunk:
    return InferenceChunk(
        document_id=document_id,
        chunk_id=chunk_id,
        content="Refunds are available within 24 hours.",
        source_type=DocumentSource.NOTION,
        semantic_identifier="Refund policy",
        title="Refund policy",
        boost=1,
        score=0.9,
        hidden=False,
        metadata={},
        match_highlights=[],
        doc_summary="",
        chunk_context="",
        updated_at=None,
        image_file_id=None,
        source_links={},
        section_continuation=False,
        blurb="Refund policy",
        file_id=None,
    )


def test_build_source_snapshot_filters_sets_hard_required_documents() -> None:
    filters = build_source_snapshot_filters(_snapshot(), BaseFilters())

    assert filters.required_document_ids == ["doc-approved"]
    assert filters.access_control_list == ["group:swish-support"]
    assert filters.tenant_id == "tenant_swish"


def test_build_source_snapshot_filters_uses_trusted_system_path_without_acl() -> None:
    filters = build_source_snapshot_filters(
        _snapshot((_entry(acl_snapshot=()),)), BaseFilters()
    )

    assert filters.access_control_list is None
    assert filters.tenant_id == "tenant_swish"


def test_build_source_snapshot_filters_blocks_missing_tenant_id() -> None:
    snapshot = _snapshot((_entry(tenant_id=None),))

    with pytest.raises(OnyxError, match="TP_SOURCE_MISSING_IDENTITY"):
        build_source_snapshot_filters(snapshot, BaseFilters())


def test_build_source_snapshot_filters_blocks_empty_entries() -> None:
    snapshot = ApprovedSourceSnapshot.model_construct(
        skill_slug="refund_eligibility",
        approved_by="lead@swish.example",
        approved_at="2026-05-18T00:00:00Z",
        entries=(),
    )

    with pytest.raises(OnyxError, match="TP_SOURCE_MISSING_IDENTITY"):
        build_source_snapshot_filters(snapshot, BaseFilters())


def test_build_source_snapshot_filters_blocks_conflicting_tenant_ids() -> None:
    snapshot = _snapshot(
        (
            _entry(),
            _entry(
                source_id="src_notion_refund_policy_override",
                tenant_id="tenant_other",
                document_id="doc-approved-override",
                chunk_id=4,
            ),
        )
    )

    with pytest.raises(OnyxError, match="TP_SOURCE_CONFLICT"):
        build_source_snapshot_filters(snapshot, BaseFilters())


def test_verify_chunks_within_snapshot_allows_approved_chunk() -> None:
    verify_chunks_within_snapshot(
        _snapshot(), [_chunk("doc-approved")], tenant_id="tenant_swish"
    )


def test_verify_chunks_within_snapshot_blocks_wrong_tenant() -> None:
    with pytest.raises(OnyxError, match="TP_RETRIEVAL_OUTSIDE_SNAPSHOT"):
        verify_chunks_within_snapshot(
            _snapshot(), [_chunk("doc-approved")], tenant_id="tenant_other"
        )


def test_verify_chunks_within_snapshot_blocks_unapproved_chunk() -> None:
    with pytest.raises(OnyxError, match="TP_RETRIEVAL_OUTSIDE_SNAPSHOT"):
        verify_chunks_within_snapshot(
            _snapshot(), [_chunk("doc-unapproved")], tenant_id="tenant_swish"
        )


def test_verify_chunks_within_snapshot_blocks_unapproved_chunk_id() -> None:
    with pytest.raises(OnyxError, match="TP_RETRIEVAL_OUTSIDE_SNAPSHOT"):
        verify_chunks_within_snapshot(
            _snapshot(), [_chunk("doc-approved", chunk_id=4)], tenant_id="tenant_swish"
        )


def test_verify_chunks_within_snapshot_allows_whole_document_approval() -> None:
    snapshot = _snapshot((_entry(chunk_id=None),))

    verify_chunks_within_snapshot(
        snapshot, [_chunk("doc-approved", chunk_id=4)], tenant_id="tenant_swish"
    )
