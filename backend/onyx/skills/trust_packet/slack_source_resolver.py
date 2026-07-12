"""Resolve approved Slack source identities from indexed Slack knowledge."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from typing import Protocol
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from onyx.configs.constants import DocumentSource
from onyx.context.search.models import IndexFilters
from onyx.context.search.preprocessing.access_filters import (
    build_access_filters_for_user,
)
from onyx.db.models import SearchSettings
from onyx.db.models import User
from onyx.db.search_settings import get_current_search_settings
from onyx.document_index.factory import get_default_document_index
from onyx.document_index.interfaces_new import DocumentIndex
from onyx.document_index.interfaces_new import DocumentSectionRequest
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.slack_source_intake import ResolvedSlackSource
from onyx.skills.trust_packet.slack_source_intake import SlackSourceIdentity


class ChunkWithMetadata(Protocol):
    metadata: dict[str, Any]


class IndexedSlackSourceResolver:
    def __init__(
        self,
        *,
        db_session: Session,
        user: User,
        search_settings_provider: Callable[[Session], SearchSettings] | None = None,
        document_index_provider: Callable[[SearchSettings, Session], DocumentIndex]
        | None = None,
        access_filter_builder: Callable[[User, Session], list[str]] | None = None,
    ) -> None:
        self._db_session = db_session
        self._user = user
        self._search_settings_provider = (
            search_settings_provider or get_current_search_settings
        )
        self._document_index_provider = document_index_provider or (
            lambda search_settings, db_session: get_default_document_index(
                search_settings,
                None,
                db_session,
            )
        )
        self._access_filter_builder = (
            access_filter_builder or build_access_filters_for_user
        )

    def resolve(self, identity: SlackSourceIdentity) -> ResolvedSlackSource:
        document_id = _document_id_for_identity(identity)
        search_settings = self._search_settings_provider(self._db_session)
        document_index = self._document_index_provider(
            search_settings,
            self._db_session,
        )
        chunks = document_index.id_based_retrieval(
            chunk_requests=[DocumentSectionRequest(document_id=document_id)],
            filters=IndexFilters(
                access_control_list=self._access_filter_builder(
                    self._user,
                    self._db_session,
                ),
                source_type=[DocumentSource.SLACK],
                required_document_ids=[document_id],
            ),
            batch_retrieval=True,
        )
        if not chunks:
            raise onyx_error_for("TP_SOURCE_REVOKED")

        chunks.sort(key=lambda chunk: chunk.chunk_id)
        content = "\n".join(chunk.content for chunk in chunks).strip()
        if not content:
            raise onyx_error_for("TP_SOURCE_REVOKED")

        first_chunk = chunks[0]
        permalink = (
            identity.permalink
            or _first_source_link(first_chunk.source_links)
            or _permalink_for_identity(identity)
        )
        workspace_domain = (
            identity.workspace_domain or _workspace_domain_from_permalink(permalink)
        )

        return ResolvedSlackSource(
            workspace_id=identity.workspace_id,
            workspace_domain=workspace_domain,
            channel_id=identity.channel_id,
            channel_name=identity.channel_name or _channel_name_from_chunk(first_chunk),
            message_ts=identity.message_ts,
            thread_ts=identity.thread_ts,
            permalink=permalink,
            text=content,
            is_accessible=True,
            is_deleted=False,
        )


def _document_id_for_identity(identity: SlackSourceIdentity) -> str:
    return f"{identity.channel_id}__{identity.message_ts}"


def _first_source_link(source_links: dict[int, str] | None) -> str | None:
    if not source_links:
        return None
    return source_links[min(source_links)]


def _workspace_domain_from_permalink(permalink: str) -> str | None:
    parsed = urlparse(permalink)
    hostname = parsed.hostname
    if hostname is None or not hostname.endswith(".slack.com"):
        return None
    return hostname.removesuffix(".slack.com")


def _channel_name_from_chunk(chunk: ChunkWithMetadata) -> str | None:
    metadata = getattr(chunk, "metadata", {})
    if not isinstance(metadata, dict):
        return None
    channel_name = metadata.get("Channel")
    if isinstance(channel_name, str) and channel_name:
        return channel_name.removeprefix("#")
    return None


def _permalink_for_identity(identity: SlackSourceIdentity) -> str:
    if identity.workspace_domain is None:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
    permalink = (
        f"https://{identity.workspace_domain}.slack.com/archives/"
        f"{identity.channel_id}/p{identity.message_ts.replace('.', '')}"
    )
    if identity.thread_ts is not None:
        permalink = f"{permalink}?thread_ts={identity.thread_ts}"
    return permalink


__all__ = ["IndexedSlackSourceResolver"]
