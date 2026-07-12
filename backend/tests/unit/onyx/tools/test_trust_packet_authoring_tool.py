from __future__ import annotations

import json
from types import SimpleNamespace
from typing import cast
from unittest.mock import MagicMock

from pydantic import BaseModel

from onyx.auth.schemas import UserRole
from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.server.query_and_chat.placement import Placement
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringIntentRequest
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringResult
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringState
from onyx.skills.trust_packet.authoring_service import TrustPacketAuthoringService
from onyx.skills.trust_packet.errors import TrustPacketErrorOwner
from onyx.tools.tool_implementations.trust_packet_authoring.trust_packet_authoring_tool import (
    TrustPacketAuthoringTool,
)


def _tool(service: object | None = None) -> TrustPacketAuthoringTool:
    return TrustPacketAuthoringTool(
        tool_id=101,
        emitter=MagicMock(),
        user=cast(
            User, SimpleNamespace(role=UserRole.ADMIN, email="admin@example.com")
        ),
        service=cast(TrustPacketAuthoringService | None, service),
    )


def _valid_args() -> dict[str, object]:
    return {
        "skill_name": "offer eligibility",
        "source_bundle_hash": "sha256:" + "1" * 64,
    }


class _FakeService(BaseModel):
    result: TrustPacketAuthoringResult
    seen_user_role: str | None = None
    seen_intent_source_bundle_hash: str | None = None

    model_config = {"arbitrary_types_allowed": True}

    def author_intent(
        self, *, user: User, intent: TrustPacketAuthoringIntentRequest
    ) -> TrustPacketAuthoringResult:
        self.seen_user_role = user.role.value
        self.seen_intent_source_bundle_hash = intent.source_bundle_hash
        return self.result


def test_tool_definition_uses_llm_facing_name() -> None:
    definition = _tool().tool_definition()

    assert definition["function"]["name"] == "trust_packet_authoring"
    assert "explicit skill_name or skill_slug" in definition["function"]["description"]
    assert "author the draft directly" in definition["function"]["description"]
    assert (
        definition["function"]["parameters"]["title"]
        == "TrustPacketAuthoringIntentRequest"
    )


def test_run_returns_serialized_structured_result() -> None:
    service = _FakeService(
        result=TrustPacketAuthoringResult(
            state=TrustPacketAuthoringState.RUNTIME_LOCKED,
            human_message=(
                "A draft PR is ready for review, but runtime import remains locked."
            ),
            next_action="Ask a reviewer to inspect the draft PR in GitHub.",
            issue_code="TP_AUTHORING_RUNTIME_LOCKED",
            retryable=False,
            owner=TrustPacketErrorOwner.REVIEWER,
            run_id=None,
            source_bundle_hash="sha256:" + "1" * 64,
            pr_url="https://github.com/parthgupta812/Skills/pull/12",
            projection_url=None,
        )
    )
    tool = _tool(service=service)

    response = tool.run(
        placement=Placement(turn_index=0, tab_index=0),
        override_kwargs=MagicMock(),
        **_valid_args(),
    )

    assert service.seen_user_role == UserRole.ADMIN.value
    assert service.seen_intent_source_bundle_hash == "sha256:" + "1" * 64
    payload = json.loads(cast(str, response.rich_response))
    assert payload["state"] == "runtime_locked"
    assert payload["issue_code"] == "TP_AUTHORING_RUNTIME_LOCKED"
    assert response.llm_facing_response.startswith("[runtime_locked]")


def test_run_maps_permission_denial_to_structured_result() -> None:
    service = MagicMock()
    service.author_intent.side_effect = OnyxError(
        OnyxErrorCode.INSUFFICIENT_PERMISSIONS,
        "User does not have trust-packet authoring permission.",
    )
    tool = _tool(service=service)

    response = tool.run(
        placement=Placement(turn_index=0, tab_index=0),
        override_kwargs=MagicMock(),
        **_valid_args(),
    )

    payload = json.loads(cast(str, response.rich_response))
    assert payload["state"] == "permission_denied"
    assert payload["issue_code"] == "TP_AUTHORING_PERMISSION_DENIED"
    assert payload["run_id"] is None


def test_run_maps_missing_fields_to_missing_info() -> None:
    tool = _tool()
    invalid_args = _valid_args()
    invalid_args.pop("source_bundle_hash")

    response = tool.run(
        placement=Placement(turn_index=0, tab_index=0),
        override_kwargs=MagicMock(),
        **invalid_args,
    )

    payload = json.loads(cast(str, response.rich_response))
    assert payload["state"] == "missing_info"
    assert payload["issue_code"] == "TP_AUTHORING_MISSING_INFO"
    assert "approved source" in payload["next_action"]


def test_run_maps_multiple_authoring_sources_to_missing_info() -> None:
    tool = _tool()
    invalid_args = _valid_args()
    invalid_args["slack_channel_discovery"] = {
        "channel": {"channel_name": "skill-requests"}
    }

    response = tool.run(
        placement=Placement(turn_index=0, tab_index=0),
        override_kwargs=MagicMock(),
        **invalid_args,
    )

    payload = json.loads(cast(str, response.rich_response))
    assert payload["state"] == "missing_info"
    assert payload["issue_code"] == "TP_AUTHORING_MISSING_INFO"
    assert "approved source" in payload["next_action"]


def test_run_maps_catalog_source_error_to_structured_result() -> None:
    service = MagicMock()
    service.author_intent.side_effect = OnyxError(
        OnyxErrorCode.INVALID_INPUT,
        "TP_SOURCE_REVOKED: Approved source access was revoked.",
    )
    tool = _tool(service=service)

    response = tool.run(
        placement=Placement(turn_index=0, tab_index=0),
        override_kwargs=MagicMock(),
        **_valid_args(),
    )

    payload = json.loads(cast(str, response.rich_response))
    assert payload["state"] == "source_rejected"
    assert payload["issue_code"] == "TP_SOURCE_REVOKED"


def test_run_maps_catalog_source_missing_identity_to_missing_info() -> None:
    service = MagicMock()
    service.author_intent.side_effect = OnyxError(
        OnyxErrorCode.INVALID_INPUT,
        "TP_SOURCE_MISSING_IDENTITY: Missing approved source identity.",
    )
    tool = _tool(service=service)

    response = tool.run(
        placement=Placement(turn_index=0, tab_index=0),
        override_kwargs=MagicMock(),
        **_valid_args(),
    )

    payload = json.loads(cast(str, response.rich_response))
    assert payload["state"] == "missing_info"
    assert payload["issue_code"] == "TP_SOURCE_MISSING_IDENTITY"


def test_run_maps_non_catalog_onyx_error_to_invalid_request() -> None:
    service = MagicMock()
    service.author_intent.side_effect = OnyxError(
        OnyxErrorCode.INVALID_INPUT,
        "Some non-catalog validation failed.",
    )
    tool = _tool(service=service)

    response = tool.run(
        placement=Placement(turn_index=0, tab_index=0),
        override_kwargs=MagicMock(),
        **_valid_args(),
    )

    payload = json.loads(cast(str, response.rich_response))
    assert payload["state"] == "validation_failed"
    assert payload["issue_code"] == "TP_AUTHORING_INVALID_REQUEST"


def test_run_maps_unknown_tp_error_to_invalid_request() -> None:
    service = MagicMock()
    service.author_intent.side_effect = OnyxError(
        OnyxErrorCode.INVALID_INPUT,
        "TP_NONEXISTENT_CODE: Unknown issue code from upstream.",
    )
    tool = _tool(service=service)

    response = tool.run(
        placement=Placement(turn_index=0, tab_index=0),
        override_kwargs=MagicMock(),
        **_valid_args(),
    )

    payload = json.loads(cast(str, response.rich_response))
    assert payload["state"] == "validation_failed"
    assert payload["issue_code"] == "TP_AUTHORING_INVALID_REQUEST"


def test_run_maps_shape_validation_to_invalid_request() -> None:
    tool = _tool()
    invalid_args = _valid_args()
    invalid_args["unexpected"] = "nope"

    response = tool.run(
        placement=Placement(turn_index=0, tab_index=0),
        override_kwargs=MagicMock(),
        **invalid_args,
    )

    payload = json.loads(cast(str, response.rich_response))
    assert payload["state"] == "validation_failed"
    assert payload["issue_code"] == "TP_AUTHORING_INVALID_REQUEST"
