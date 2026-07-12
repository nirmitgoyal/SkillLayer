from __future__ import annotations

from typing import Any
from typing import cast

from pydantic import BaseModel
from pydantic import ValidationError
from typing_extensions import override

from onyx.chat.emitter import Emitter
from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.server.query_and_chat.placement import Placement
from onyx.skills.trust_packet.authoring_schema import (
    AUTHORING_SOURCE_INPUT_COUNT_ERROR_TYPE,
)
from onyx.skills.trust_packet.authoring_schema import llm_facing_authoring_message
from onyx.skills.trust_packet.authoring_schema import serialize_authoring_result
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringIntentRequest
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringResult
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringState
from onyx.skills.trust_packet.authoring_service import TrustPacketAuthoringService
from onyx.skills.trust_packet.errors import get_error_spec
from onyx.skills.trust_packet.errors import TrustPacketErrorOwner
from onyx.tools.interface import Tool
from onyx.tools.models import ToolResponse

_MISSING_INFO_ISSUE_CODE = "TP_AUTHORING_MISSING_INFO"
_INVALID_REQUEST_ISSUE_CODE = "TP_AUTHORING_INVALID_REQUEST"
_PERMISSION_DENIED_ISSUE_CODE = "TP_AUTHORING_PERMISSION_DENIED"

_SOURCE_MISSING_INFO_CODES = {"TP_SOURCE_MISSING_IDENTITY"}
_SOURCE_REJECTED_CODES = {
    "TP_MISSING_APPROVED_EVIDENCE",
    "TP_PROMPT_INJECTION_BLOCKED",
    "TP_RETRIEVAL_OUTSIDE_SNAPSHOT",
    "TP_SOURCE_CONFLICT",
    "TP_SOURCE_DRIFT",
    "TP_SOURCE_REVOKED",
    "TP_UNAPPROVED_SOURCE",
    "TP_UNSAFE_DISCLOSURE",
}


class TrustPacketAuthoringToolOverrideKwargs(BaseModel):
    pass


class TrustPacketAuthoringTool(Tool[TrustPacketAuthoringToolOverrideKwargs]):
    NAME = "trust_packet_authoring"
    DISPLAY_NAME = "Trust Packet Authoring"
    DESCRIPTION = (
        "Discover or author draft trust-packet skills using an approved source "
        "bundle hash, explicit approved Slack message references, or indexed "
        "Slack channel knowledge. For Slack channel requests with an explicit "
        "skill_name or skill_slug, author the draft directly from the best "
        "matching indexed evidence instead of asking follow-up questions. Ask "
        "for candidate selection only when the user gives a vague channel "
        "request and multiple supported candidates are found. Use inferred "
        "draft metadata unless the user explicitly provides safer overrides. "
        "This tool never installs, imports, activates, or uses a runtime skill."
    )

    def __init__(
        self,
        *,
        tool_id: int,
        emitter: Emitter,
        user: User,
        service: TrustPacketAuthoringService | None = None,
    ) -> None:
        super().__init__(emitter=emitter)
        self._id = tool_id
        self._user = user
        self._service = service or TrustPacketAuthoringService()

    @property
    def id(self) -> int:
        return self._id

    @property
    def name(self) -> str:
        return self.NAME

    @property
    def description(self) -> str:
        return self.DESCRIPTION

    @property
    def display_name(self) -> str:
        return self.DISPLAY_NAME

    @override
    def tool_definition(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": TrustPacketAuthoringIntentRequest.model_json_schema(),
            },
        }

    @override
    def emit_start(self, placement: Placement) -> None:  # noqa: ARG002
        return

    @override
    def run(
        self,
        placement: Placement,  # noqa: ARG002
        override_kwargs: TrustPacketAuthoringToolOverrideKwargs,  # noqa: ARG002
        **llm_kwargs: Any,
    ) -> ToolResponse:
        try:
            intent = TrustPacketAuthoringIntentRequest.model_validate(llm_kwargs)
            result = self._service.author_intent(user=self._user, intent=intent)
        except ValidationError as exc:
            result = _validation_error_to_result(exc)
        except OnyxError as exc:
            result = _onyx_error_to_result(exc)

        return ToolResponse(
            rich_response=serialize_authoring_result(result),
            llm_facing_response=llm_facing_authoring_message(result),
        )


def _validation_error_to_result(
    error: ValidationError,
) -> TrustPacketAuthoringResult:
    missing_info = any(
        err["type"] == "missing"
        or (
            err["type"] in {"string_too_short", "too_short"}
            and err["loc"]
            and err["loc"][0]
            in {
                "required_customer_fields",
                "deterministic_tests",
                "role_metadata",
            }
        )
        or (err["type"] == AUTHORING_SOURCE_INPUT_COUNT_ERROR_TYPE and err["loc"] == ())
        for err in error.errors()
    )

    if missing_info:
        return TrustPacketAuthoringResult(
            state=TrustPacketAuthoringState.MISSING_INFO,
            human_message="The authoring request is missing an approved source.",
            next_action=(
                "Provide an approved source bundle hash, explicit approved Slack "
                "message references, or an indexed Slack channel discovery request "
                "before retrying. The draft skill metadata is inferred."
            ),
            issue_code=_MISSING_INFO_ISSUE_CODE,
            retryable=False,
            owner=TrustPacketErrorOwner.OPERATOR,
            run_id=None,
            source_bundle_hash=None,
            pr_url=None,
            projection_url=None,
        )

    first_error = error.errors()[0]
    return TrustPacketAuthoringResult(
        state=TrustPacketAuthoringState.VALIDATION_FAILED,
        human_message=(
            f"Authoring request validation failed: {_format_error(first_error)}"
        ),
        next_action=(
            "Fix the request shape and keep the input limited to the approved "
            "Phase 4 trust-packet authoring contract."
        ),
        issue_code=_INVALID_REQUEST_ISSUE_CODE,
        retryable=False,
        owner=TrustPacketErrorOwner.OPERATOR,
        run_id=None,
        source_bundle_hash=None,
        pr_url=None,
        projection_url=None,
    )


def _onyx_error_to_result(error: OnyxError) -> TrustPacketAuthoringResult:
    if error.error_code == OnyxErrorCode.INSUFFICIENT_PERMISSIONS:
        return TrustPacketAuthoringResult(
            state=TrustPacketAuthoringState.PERMISSION_DENIED,
            human_message="You do not have permission to author trust packets.",
            next_action=(
                "Ask an admin or curator to run this authoring request, or use a "
                "user account with authoring permission."
            ),
            issue_code=_PERMISSION_DENIED_ISSUE_CODE,
            retryable=False,
            owner=TrustPacketErrorOwner.OPERATOR,
            run_id=None,
            source_bundle_hash=None,
            pr_url=None,
            projection_url=None,
        )

    issue_code = _extract_trust_packet_issue_code(error)
    if issue_code is None:
        return TrustPacketAuthoringResult(
            state=TrustPacketAuthoringState.VALIDATION_FAILED,
            human_message=error.detail,
            next_action="Inspect the authoring request and retry with safe inputs.",
            issue_code=_INVALID_REQUEST_ISSUE_CODE,
            retryable=False,
            owner=TrustPacketErrorOwner.OPERATOR,
            run_id=None,
            source_bundle_hash=None,
            pr_url=None,
            projection_url=None,
        )

    spec = get_error_spec(issue_code)
    if issue_code in _SOURCE_MISSING_INFO_CODES:
        state = TrustPacketAuthoringState.MISSING_INFO
        next_action = (
            "Provide complete approved source identity details before retrying "
            "this authoring request."
        )
    elif issue_code in _SOURCE_REJECTED_CODES:
        state = TrustPacketAuthoringState.SOURCE_REJECTED
        next_action = (
            "Resolve the approved source issue or use a different approved "
            "source bundle before retrying."
        )
    else:
        state = TrustPacketAuthoringState.VALIDATION_FAILED
        next_action = "Inspect the validation blocker and retry with safe inputs."

    return TrustPacketAuthoringResult(
        state=state,
        human_message=spec.ui_copy,
        next_action=next_action,
        issue_code=issue_code,
        retryable=spec.retryable,
        owner=TrustPacketErrorOwner(spec.owner),
        run_id=None,
        source_bundle_hash=None,
        pr_url=None,
        projection_url=None,
    )


def _extract_trust_packet_issue_code(error: OnyxError) -> str | None:
    detail = error.detail.strip()
    candidate, _separator, _remainder = detail.partition(":")
    if not candidate.startswith("TP_"):
        return None
    try:
        get_error_spec(candidate)
    except KeyError:
        return None
    return candidate


def _format_error(error: object) -> str:
    if not isinstance(error, dict):
        return str(error)

    error_dict = cast(dict[str, Any], error)
    location = ".".join(str(part) for part in error_dict.get("loc", ()))
    message = str(error_dict.get("msg", "validation error"))
    return f"{location}: {message}" if location else message
