from __future__ import annotations

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.context.search.enums import QueryType
from onyx.context.search.models import IndexFilters
from onyx.document_index.interfaces_new import TenantState
from onyx.document_index.opensearch import opensearch_document_index
from onyx.document_index.opensearch.constants import OpenSearchSearchType
from onyx.document_index.opensearch.opensearch_document_index import (
    OpenSearchDocumentIndex,
)
from onyx.document_index.opensearch.opensearch_document_index import set_cluster_state


def test_set_cluster_state_skips_search_pipeline_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = MagicMock()
    client.put_cluster_settings.return_value = True
    monkeypatch.setattr(
        opensearch_document_index, "OPENSEARCH_SEARCH_PIPELINES_ENABLED", False
    )

    set_cluster_state(client)

    client.put_cluster_settings.assert_called_once()
    client.create_search_pipeline.assert_not_called()


def test_set_cluster_state_skips_cluster_settings_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = MagicMock()
    monkeypatch.setattr(
        opensearch_document_index, "OPENSEARCH_CLUSTER_SETTINGS_ENABLED", False
    )
    monkeypatch.setattr(
        opensearch_document_index, "OPENSEARCH_SEARCH_PIPELINES_ENABLED", False
    )

    set_cluster_state(client)

    client.put_cluster_settings.assert_not_called()
    client.create_search_pipeline.assert_not_called()


def test_hybrid_retrieval_omits_search_pipeline_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = MagicMock()
    client.search.return_value = []
    index = OpenSearchDocumentIndex.__new__(OpenSearchDocumentIndex)
    index._index_name = "test_index"
    index._client = client
    index._tenant_state = TenantState(tenant_id="test_tenant", multitenant=False)
    monkeypatch.setattr(
        opensearch_document_index, "OPENSEARCH_SEARCH_PIPELINES_ENABLED", False
    )

    with patch.object(
        opensearch_document_index.DocumentQuery,
        "get_hybrid_search_query",
        return_value={"query": {"match_all": {}}},
    ):
        results = index.hybrid_retrieval(
            query="test query",
            query_embedding=[0.1] * 10,
            final_keywords=None,
            query_type=QueryType.SEMANTIC,
            filters=IndexFilters(access_control_list=None),
            num_to_retrieve=3,
        )

    assert results == []
    client.search.assert_called_once_with(
        body={"query": {"match_all": {}}},
        search_pipeline_id=None,
        search_type=OpenSearchSearchType.HYBRID,
    )
