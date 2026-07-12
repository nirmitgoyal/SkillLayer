from typing import Any

from onyx.document_index.interfaces_new import TenantState
from onyx.document_index.opensearch.client import OpenSearchIndexClient
from onyx.document_index.opensearch.schema import TENANT_ID_FIELD_NAME


class _FakeRawClient:
    """Stand-in for the opensearch-py client; records the count() body."""

    def __init__(self) -> None:
        self.last_index: str | None = None
        self.last_body: dict[str, Any] | None = None

    def count(self, index: str, body: dict[str, Any]) -> dict[str, Any]:
        self.last_index = index
        self.last_body = body
        return {"count": 7}

    def close(self) -> None:
        pass


def _client_with_fake() -> tuple[OpenSearchIndexClient, _FakeRawClient]:
    # Construction is offline (opensearch-py connects lazily); we immediately
    # swap the underlying client for a fake so no network call happens.
    client = OpenSearchIndexClient(index_name="test_index")
    fake = _FakeRawClient()
    client._client = fake  # ty: ignore[invalid-assignment]
    return client, fake


def test_count_chunks_multitenant_applies_tenant_filter() -> None:
    client, fake = _client_with_fake()
    result = client.count_chunks(TenantState(tenant_id="tenant_abc", multitenant=True))
    assert result == 7
    assert fake.last_index == "test_index"
    assert fake.last_body == {
        "query": {
            "bool": {
                "filter": [{"term": {TENANT_ID_FIELD_NAME: {"value": "tenant_abc"}}}]
            }
        }
    }


def test_count_chunks_single_tenant_uses_match_all() -> None:
    client, fake = _client_with_fake()
    result = client.count_chunks(TenantState(tenant_id="tenant_abc", multitenant=False))
    assert result == 7
    assert fake.last_body == {"query": {"match_all": {}}}
