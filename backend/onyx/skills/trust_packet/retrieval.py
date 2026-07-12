"""Retrieval guardrails for approved source snapshots."""

from __future__ import annotations

from onyx.context.search.models import BaseFilters
from onyx.context.search.models import IndexFilters
from onyx.context.search.models import InferenceChunk
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot


def build_source_snapshot_filters(
    snapshot: ApprovedSourceSnapshot,
    base_filters: BaseFilters,
) -> IndexFilters:
    tenant_id = _tenant_id_for_snapshot(snapshot)
    access_control_list = (
        sorted({acl for entry in snapshot.entries for acl in entry.acl_snapshot})
        or None
    )

    return IndexFilters(
        source_type=base_filters.source_type,
        document_set=base_filters.document_set,
        time_cutoff=base_filters.time_cutoff,
        tags=base_filters.tags,
        access_control_list=access_control_list,
        tenant_id=tenant_id,
        required_document_ids=list(snapshot.document_ids),
    )


def verify_chunks_within_snapshot(
    snapshot: ApprovedSourceSnapshot,
    chunks: list[InferenceChunk],
    *,
    tenant_id: str,
) -> None:
    """Verify chunks and re-check tenant identity as defense-in-depth."""

    if tenant_id != _tenant_id_for_snapshot(snapshot):
        raise onyx_error_for("TP_RETRIEVAL_OUTSIDE_SNAPSHOT")

    whole_document_approvals = {
        entry.document_id for entry in snapshot.entries if entry.chunk_id is None
    }
    approved_chunk_ids = {
        (entry.document_id, entry.chunk_id)
        for entry in snapshot.entries
        if entry.chunk_id is not None
    }

    unapproved_chunks = sorted(
        {
            (chunk.document_id, chunk.chunk_id)
            for chunk in chunks
            if chunk.document_id not in whole_document_approvals
            and (chunk.document_id, chunk.chunk_id) not in approved_chunk_ids
        }
    )
    if unapproved_chunks:
        raise onyx_error_for("TP_RETRIEVAL_OUTSIDE_SNAPSHOT")


def _tenant_id_for_snapshot(snapshot: ApprovedSourceSnapshot) -> str:
    if not snapshot.entries:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")

    tenant_ids: set[str] = set()
    for entry in snapshot.entries:
        if not entry.tenant_id:
            raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
        tenant_ids.add(entry.tenant_id)

    if len(tenant_ids) > 1:
        raise onyx_error_for("TP_SOURCE_CONFLICT")

    return next(iter(tenant_ids))
