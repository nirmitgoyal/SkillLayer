from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest
from sqlalchemy.orm import Session

from onyx.auth.schemas import UserRole
from onyx.configs.constants import DocumentSource
from onyx.context.search.models import IndexFilters
from onyx.db.models import SearchSettings
from onyx.db.models import User
from onyx.document_index.interfaces_new import DocumentIndex
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.slack_source_intake import SlackSourceIdentity
from onyx.skills.trust_packet.slack_source_resolver import IndexedSlackSourceResolver


def test_indexed_slack_source_resolver_reads_access_scoped_chunks() -> None:
    class CapturingDocumentIndex:
        def __init__(self) -> None:
            self.required_document_ids: list[str] | None = None
            self.source_type: list[DocumentSource] | None = None
            self.access_control_list: list[str] | None = None

        def id_based_retrieval(self, **kwargs: object) -> list[SimpleNamespace]:
            filters = cast(IndexFilters, kwargs["filters"])
            self.required_document_ids = filters.required_document_ids
            self.source_type = filters.source_type
            self.access_control_list = filters.access_control_list
            return [
                SimpleNamespace(
                    chunk_id=2,
                    content="Maintain standard pricing for low-fit leads.",
                    source_links={
                        0: "https://trace-search.slack.com/archives/C0B61LNFK7W/p1779701501116789"
                    },
                    metadata={"Channel": "marketing"},
                ),
                SimpleNamespace(
                    chunk_id=1,
                    content="Offer a targeted 10% discount to qualified customers.",
                    source_links={
                        0: "https://trace-search.slack.com/archives/C0B61LNFK7W/p1779701501116789"
                    },
                    metadata={"Channel": "marketing"},
                ),
            ]

    document_index = CapturingDocumentIndex()
    resolver = IndexedSlackSourceResolver(
        db_session=cast(Session, SimpleNamespace()),
        user=cast(User, SimpleNamespace(role=UserRole.ADMIN)),
        search_settings_provider=lambda _db_session: cast(
            SearchSettings,
            SimpleNamespace(),
        ),
        document_index_provider=lambda _search_settings, _db_session: cast(
            DocumentIndex,
            document_index,
        ),
        access_filter_builder=lambda _user, _db_session: ["PUBLIC"],
    )

    resolved = resolver.resolve(
        SlackSourceIdentity(
            workspace_domain="trace-search",
            channel_id="C0B61LNFK7W",
            channel_name="marketing",
            message_ts="1779701501.116789",
        )
    )

    assert resolved.workspace_domain == "trace-search"
    assert resolved.channel_id == "C0B61LNFK7W"
    assert resolved.channel_name == "marketing"
    assert resolved.permalink == (
        "https://trace-search.slack.com/archives/C0B61LNFK7W/p1779701501116789"
    )
    assert resolved.text == (
        "Offer a targeted 10% discount to qualified customers.\n"
        "Maintain standard pricing for low-fit leads."
    )
    assert document_index.required_document_ids == ["C0B61LNFK7W__1779701501.116789"]
    assert document_index.source_type == [DocumentSource.SLACK]
    assert document_index.access_control_list == ["PUBLIC"]


def _resolver_with_chunks(chunks: list[SimpleNamespace]) -> IndexedSlackSourceResolver:
    class StaticDocumentIndex:
        def id_based_retrieval(self, **_kwargs: object) -> list[SimpleNamespace]:
            return chunks

    return IndexedSlackSourceResolver(
        db_session=cast(Session, SimpleNamespace()),
        user=cast(User, SimpleNamespace(role=UserRole.ADMIN)),
        search_settings_provider=lambda _db_session: cast(
            SearchSettings,
            SimpleNamespace(),
        ),
        document_index_provider=lambda _search_settings, _db_session: cast(
            DocumentIndex,
            StaticDocumentIndex(),
        ),
        access_filter_builder=lambda _user, _db_session: ["PUBLIC"],
    )


def test_indexed_slack_source_resolver_rejects_revoked_source() -> None:
    resolver = _resolver_with_chunks([])

    with pytest.raises(OnyxError, match="TP_SOURCE_REVOKED"):
        resolver.resolve(
            SlackSourceIdentity(
                workspace_domain="trace-search",
                channel_id="C0B61LNFK7W",
                channel_name="marketing",
                message_ts="1779701501.116789",
            )
        )


def test_indexed_slack_source_resolver_rejects_empty_content() -> None:
    resolver = _resolver_with_chunks(
        [
            SimpleNamespace(
                chunk_id=1,
                content="   ",
                source_links={
                    0: "https://trace-search.slack.com/archives/C0B61LNFK7W/p1779701501116789"
                },
                metadata={"Channel": "marketing"},
            )
        ]
    )

    with pytest.raises(OnyxError, match="TP_SOURCE_REVOKED"):
        resolver.resolve(
            SlackSourceIdentity(
                workspace_domain="trace-search",
                channel_id="C0B61LNFK7W",
                channel_name="marketing",
                message_ts="1779701501.116789",
            )
        )


def test_indexed_slack_source_resolver_requires_permalink_identity() -> None:
    resolver = _resolver_with_chunks(
        [
            SimpleNamespace(
                chunk_id=1,
                content="Offer a targeted 10% discount to qualified customers.",
                source_links={},
                metadata={},
            )
        ]
    )

    with pytest.raises(OnyxError, match="TP_SOURCE_MISSING_IDENTITY"):
        resolver.resolve(
            SlackSourceIdentity(
                workspace_id="TTRACE",
                channel_id="C0B61LNFK7W",
                message_ts="1779701501.116789",
            )
        )
