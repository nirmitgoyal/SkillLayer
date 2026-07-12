from __future__ import annotations

from onyx.context.search.models import IndexFilters
from onyx.document_index.interfaces_new import TenantState
from onyx.document_index.opensearch.search import DocumentQuery
from onyx.document_index.vespa.shared_utils.vespa_request_builders import (
    build_vespa_filters,
)


def test_opensearch_filters_and_required_document_ids() -> None:
    filters = DocumentQuery._get_search_filters(
        tenant_state=TenantState(tenant_id="tenant_swish", multitenant=False),
        include_hidden=False,
        access_control_list=[],
        source_types=[],
        tags=[],
        document_sets=[],
        project_id_filter=None,
        persona_id_filter=None,
        time_cutoff=None,
        min_chunk_index=None,
        max_chunk_index=None,
        required_document_ids=["doc-approved-a", "doc-approved-b"],
    )

    assert {"terms": {"document_id": ["doc-approved-a", "doc-approved-b"]}} in filters


def test_vespa_filters_and_required_document_ids() -> None:
    filters = IndexFilters(
        access_control_list=[],
        required_document_ids=["doc-approved-a", "doc-approved-b"],
    )

    assert (
        '(document_id contains "doc-approved-a" or document_id contains "doc-approved-b")'
        in build_vespa_filters(filters)
    )
