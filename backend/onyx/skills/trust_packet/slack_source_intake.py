"""Explicit Slack source-bundle intake for trust packets."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from datetime import UTC
from enum import StrEnum
from typing import Any
from typing import Mapping
from typing import Protocol
from typing import Self
from urllib.parse import parse_qs
from urllib.parse import urlparse

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import model_validator

from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.disclosure import disclosure_block_error
from onyx.skills.trust_packet.disclosure import DisclosureDecision
from onyx.skills.trust_packet.disclosure import evaluate_disclosure_text
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.schema import SourceType
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshotEntry

SLACK_WORKSPACE_DOMAIN_PATTERN = r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
SLACK_CHANNEL_ID_PATTERN = r"^[A-Z][A-Z0-9]+$"
SLACK_MESSAGE_TS_PATTERN = r"^\d{10}\.\d{6}$"

_SLACK_PERMALINK_RE = re.compile(
    r"^/archives/(?P<channel_id>[A-Z][A-Z0-9]+)/p(?P<message_ts>\d{16})$"
)


class SlackSourceIntakeBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    def model_copy(
        self, *, update: Mapping[str, Any] | None = None, deep: bool = False
    ) -> Self:
        copied = super().model_copy(update=update, deep=deep)
        if update is None:
            return copied
        return self.__class__.model_validate(copied.model_dump(mode="python"))


class SlackDisclosureStatus(StrEnum):
    ALLOW = "allow"
    REDACT = "redact"


class SlackSourceIdentity(SlackSourceIntakeBase):
    workspace_id: str | None = Field(default=None, min_length=1)
    workspace_domain: str | None = Field(
        default=None, min_length=1, pattern=SLACK_WORKSPACE_DOMAIN_PATTERN
    )
    channel_id: str = Field(pattern=SLACK_CHANNEL_ID_PATTERN)
    channel_name: str | None = Field(default=None, min_length=1)
    message_ts: str = Field(pattern=SLACK_MESSAGE_TS_PATTERN)
    thread_ts: str | None = Field(default=None, pattern=SLACK_MESSAGE_TS_PATTERN)
    permalink: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _validate_workspace_identity(self) -> SlackSourceIdentity:
        if self.workspace_id is None and self.workspace_domain is None:
            raise ValueError("workspace_id or workspace_domain is required")
        return self


class SlackSourceInput(SlackSourceIntakeBase):
    permalink: str | None = Field(default=None, min_length=1)
    identity: SlackSourceIdentity | None = None

    @model_validator(mode="after")
    def _validate_exactly_one_source(self) -> SlackSourceInput:
        if (self.permalink is None) == (self.identity is None):
            raise ValueError("exactly one of permalink or identity is required")
        return self

    def to_identity(self) -> SlackSourceIdentity:
        if self.identity is not None:
            return self.identity
        if self.permalink is None:
            raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
        return parse_slack_permalink(self.permalink)


class SlackSourceMetadata(SlackSourceIntakeBase):
    source_kind: str = Field(pattern=r"^slack_message$")
    workspace_id: str | None = Field(default=None, min_length=1)
    workspace_domain: str | None = Field(
        default=None, min_length=1, pattern=SLACK_WORKSPACE_DOMAIN_PATTERN
    )
    channel_id: str = Field(pattern=SLACK_CHANNEL_ID_PATTERN)
    channel_name: str | None = Field(default=None, min_length=1)
    message_ts: str = Field(pattern=SLACK_MESSAGE_TS_PATTERN)
    thread_ts: str | None = Field(default=None, pattern=SLACK_MESSAGE_TS_PATTERN)
    permalink: str = Field(min_length=1)
    author_user_id: str | None = Field(default=None, min_length=1)
    author_display_name: str | None = Field(default=None, min_length=1)
    disclosure_status: SlackDisclosureStatus = SlackDisclosureStatus.ALLOW

    @model_validator(mode="after")
    def _validate_workspace_identity(self) -> SlackSourceMetadata:
        if self.workspace_id is None and self.workspace_domain is None:
            raise ValueError("workspace_id or workspace_domain is required")
        return self


class ResolvedSlackSource(SlackSourceIntakeBase):
    workspace_id: str | None = Field(default=None, min_length=1)
    workspace_domain: str | None = Field(
        default=None, min_length=1, pattern=SLACK_WORKSPACE_DOMAIN_PATTERN
    )
    channel_id: str = Field(pattern=SLACK_CHANNEL_ID_PATTERN)
    channel_name: str | None = Field(default=None, min_length=1)
    message_ts: str = Field(pattern=SLACK_MESSAGE_TS_PATTERN)
    thread_ts: str | None = Field(default=None, pattern=SLACK_MESSAGE_TS_PATTERN)
    permalink: str = Field(min_length=1)
    author_user_id: str | None = Field(default=None, min_length=1)
    author_display_name: str | None = Field(default=None, min_length=1)
    text: str = Field(min_length=1)
    is_accessible: bool = True
    is_deleted: bool = False
    conflict_reason: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _validate_workspace_identity(self) -> ResolvedSlackSource:
        if self.workspace_id is None and self.workspace_domain is None:
            raise ValueError("workspace_id or workspace_domain is required")
        return self


class ApprovedSlackSourceRequest(SlackSourceIntakeBase):
    skill_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    approved_channel_id: str = Field(pattern=SLACK_CHANNEL_ID_PATTERN)
    approved_channel_name: str | None = Field(default=None, min_length=1)
    approved_by: str = Field(min_length=1)
    approved_at: str = Field(min_length=1)
    allowed_data_points: tuple[str, ...] = Field(min_length=1)
    sources: tuple[SlackSourceInput, ...] = Field(min_length=1)
    include_author_metadata: bool = False
    expires_at: str | None = Field(default=None, min_length=1)


class SlackSourceResolver(Protocol):
    def resolve(self, identity: SlackSourceIdentity) -> ResolvedSlackSource: ...


def create_approved_slack_source_snapshot(
    request: ApprovedSlackSourceRequest,
    resolver: SlackSourceResolver,
    now: datetime | None = None,
) -> ApprovedSourceSnapshot:
    approved_at = _parse_utc_datetime(request.approved_at)
    expires_at = (
        _parse_utc_datetime(request.expires_at)
        if request.expires_at is not None
        else None
    )
    current_time = _coerce_now(now)
    if expires_at is not None and expires_at <= current_time:
        raise onyx_error_for("TP_SOURCE_REVOKED")

    seen_identity_keys: set[tuple[str, str, str]] = set()
    seen_resolved_message_keys: set[tuple[str, str, str]] = set()
    entries: list[ApprovedSourceSnapshotEntry] = []

    for source in request.sources:
        requested_identity = source.to_identity()
        identity_key = _identity_key(requested_identity)
        if identity_key in seen_identity_keys:
            raise onyx_error_for("TP_SOURCE_CONFLICT")
        seen_identity_keys.add(identity_key)

        resolved = resolver.resolve(requested_identity)
        resolved_identity = _resolved_identity(resolved)
        _verify_resolved_identity_matches_request(
            requested_identity=requested_identity,
            resolved_identity=resolved_identity,
        )

        if resolved.is_deleted or not resolved.is_accessible:
            raise onyx_error_for("TP_SOURCE_REVOKED")
        if resolved_identity.channel_id != request.approved_channel_id:
            raise onyx_error_for("TP_UNAPPROVED_SOURCE")
        if request.approved_channel_name is not None:
            if resolved_identity.channel_name != request.approved_channel_name:
                raise onyx_error_for("TP_UNAPPROVED_SOURCE")
        if resolved.conflict_reason is not None:
            raise onyx_error_for("TP_SOURCE_CONFLICT")

        resolved_message_key = _stable_message_identity(resolved_identity)
        if resolved_message_key in seen_resolved_message_keys:
            raise onyx_error_for("TP_SOURCE_CONFLICT")
        seen_resolved_message_keys.add(resolved_message_key)

        disclosure = evaluate_disclosure_text(resolved.text)
        if disclosure.decision == DisclosureDecision.BLOCK:
            raise disclosure_block_error(disclosure)

        safe_text = (
            disclosure.safe_text
            if disclosure.decision == DisclosureDecision.REDACT
            else resolved.text
        )

        entries.append(
            ApprovedSourceSnapshotEntry(
                source_id=_build_source_id(resolved_identity),
                source_type=SourceType.SLACK,
                document_id=_document_id_for_identity(resolved_identity),
                chunk_version=resolved_identity.message_ts,
                content_hash=_sha256_hash(resolved.text),
                acl_snapshot=(f"channel:{resolved_identity.channel_id}",),
                allowed_data_points=request.allowed_data_points,
                approved_excerpt=safe_text,
                approved_excerpt_hash=_sha256_hash(safe_text),
                approved_by=request.approved_by,
                approved_at=approved_at.isoformat(),
                source_metadata=_source_metadata(
                    identity=resolved_identity,
                    disclosure_status=SlackDisclosureStatus.REDACT
                    if disclosure.decision == DisclosureDecision.REDACT
                    else SlackDisclosureStatus.ALLOW,
                    include_author_metadata=request.include_author_metadata,
                    author_user_id=resolved.author_user_id,
                    author_display_name=resolved.author_display_name,
                ).model_dump(mode="json", exclude_none=True),
            )
        )

    return ApprovedSourceSnapshot(
        skill_slug=request.skill_slug,
        approved_by=request.approved_by,
        approved_at=approved_at.isoformat(),
        entries=tuple(entries),
    )


def parse_slack_permalink(permalink: str) -> SlackSourceIdentity:
    try:
        parsed = urlparse(permalink)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")

    if parsed.scheme != "https" or not hostname:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
    if parsed.username is not None or parsed.password is not None:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
    if port is not None:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
    if parsed.fragment:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")

    hostname = hostname.lower()
    if not hostname.endswith(".slack.com"):
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")

    workspace_domain = hostname.removesuffix(".slack.com")
    if not workspace_domain or "." in workspace_domain:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
    if not re.fullmatch(SLACK_WORKSPACE_DOMAIN_PATTERN, workspace_domain):
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")

    match = _SLACK_PERMALINK_RE.fullmatch(parsed.path)
    if match is None:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")

    query = parse_qs(parsed.query, keep_blank_values=True)
    if set(query) - {"thread_ts"}:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
    thread_ts_values = query.get("thread_ts", [])
    thread_ts: str | None = None
    if thread_ts_values:
        if len(thread_ts_values) != 1:
            raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
        thread_ts = thread_ts_values[0]
        if not re.fullmatch(SLACK_MESSAGE_TS_PATTERN, thread_ts):
            raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")

    message_ts = _message_ts_from_permalink(match.group("message_ts"))
    return SlackSourceIdentity(
        workspace_domain=workspace_domain,
        channel_id=match.group("channel_id"),
        message_ts=message_ts,
        thread_ts=thread_ts,
        permalink=permalink,
    )


def _message_ts_from_permalink(message_ts: str) -> str:
    return f"{message_ts[:10]}.{message_ts[10:]}"


def _identity_key(identity: SlackSourceIdentity) -> tuple[str, str, str]:
    workspace = identity.workspace_id or identity.workspace_domain
    if workspace is None:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
    return (workspace, identity.channel_id, identity.message_ts)


def _build_source_id(identity: SlackSourceIdentity) -> str:
    return (
        f"src_slack_{identity.channel_id.lower()}_"
        f"{identity.message_ts.replace('.', '')}"
    )


def _document_id_for_identity(identity: SlackSourceIdentity) -> str:
    workspace = identity.workspace_id or identity.workspace_domain
    if workspace is None:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
    return f"slack://{workspace}/{identity.channel_id}/{identity.message_ts}"


def _source_metadata(
    *,
    identity: SlackSourceIdentity,
    disclosure_status: SlackDisclosureStatus,
    include_author_metadata: bool,
    author_user_id: str | None,
    author_display_name: str | None,
) -> SlackSourceMetadata:
    return SlackSourceMetadata(
        source_kind="slack_message",
        workspace_id=identity.workspace_id,
        workspace_domain=identity.workspace_domain,
        channel_id=identity.channel_id,
        channel_name=identity.channel_name,
        message_ts=identity.message_ts,
        thread_ts=identity.thread_ts,
        permalink=_permalink_for_identity(identity),
        author_user_id=author_user_id if include_author_metadata else None,
        author_display_name=author_display_name if include_author_metadata else None,
        disclosure_status=disclosure_status,
    )


def _permalink_for_identity(identity: SlackSourceIdentity) -> str:
    if identity.permalink is not None:
        return identity.permalink
    if identity.workspace_domain is None:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
    permalink = (
        f"https://{identity.workspace_domain}.slack.com/archives/"
        f"{identity.channel_id}/p{identity.message_ts.replace('.', '')}"
    )
    if identity.thread_ts is not None:
        permalink = f"{permalink}?thread_ts={identity.thread_ts}"
    return permalink


def _parse_utc_datetime(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise _invalid_timestamp_error(value)
    if parsed.tzinfo is None:
        raise _invalid_timestamp_error(value)
    return parsed.astimezone(UTC)


def _coerce_now(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if value.tzinfo is None:
        raise _invalid_timestamp_error("now")
    return value.astimezone(UTC)


def _resolved_identity(resolved: ResolvedSlackSource) -> SlackSourceIdentity:
    return SlackSourceIdentity(
        workspace_id=resolved.workspace_id,
        workspace_domain=resolved.workspace_domain,
        channel_id=resolved.channel_id,
        channel_name=resolved.channel_name,
        message_ts=resolved.message_ts,
        thread_ts=resolved.thread_ts,
        permalink=resolved.permalink,
    )


def _stable_message_identity(identity: SlackSourceIdentity) -> tuple[str, str, str]:
    workspace = identity.workspace_id or identity.workspace_domain
    if workspace is None:
        raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
    return (workspace, identity.channel_id, identity.message_ts)


def _verify_resolved_identity_matches_request(
    *,
    requested_identity: SlackSourceIdentity,
    resolved_identity: SlackSourceIdentity,
) -> None:
    if requested_identity.channel_id != resolved_identity.channel_id:
        raise onyx_error_for("TP_UNAPPROVED_SOURCE")
    if requested_identity.message_ts != resolved_identity.message_ts:
        raise onyx_error_for("TP_UNAPPROVED_SOURCE")
    if requested_identity.thread_ts != resolved_identity.thread_ts:
        raise onyx_error_for("TP_UNAPPROVED_SOURCE")

    if requested_identity.workspace_id is not None:
        if resolved_identity.workspace_id != requested_identity.workspace_id:
            raise onyx_error_for("TP_UNAPPROVED_SOURCE")
    if requested_identity.workspace_domain is not None:
        if resolved_identity.workspace_domain != requested_identity.workspace_domain:
            raise onyx_error_for("TP_UNAPPROVED_SOURCE")


def _invalid_timestamp_error(field_name: str) -> OnyxError:
    return OnyxError(
        OnyxErrorCode.INVALID_INPUT,
        f"Invalid timestamp for {field_name}.",
    )


def _sha256_hash(value: str) -> str:
    return f"sha256:{hashlib.sha256(value.encode('utf-8')).hexdigest()}"
