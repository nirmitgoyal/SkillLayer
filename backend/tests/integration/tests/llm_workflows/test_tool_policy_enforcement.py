import json
from datetime import datetime
from datetime import UTC
from uuid import UUID

from sqlalchemy import select

from onyx.configs import app_configs
from onyx.configs.constants import DocumentSource
from onyx.db.engine.sql_engine import get_session_with_current_tenant
from onyx.db.models import Skill
from onyx.db.models import ToolCall
from onyx.db.models import TrustPacketGenerationRun
from onyx.db.models import TrustPacketProjectionCache
from onyx.db.models import TrustPacketSourceSnapshot
from onyx.db.trust_packet_projection import TrustPacketProjectionCacheWrite
from onyx.db.trust_packet_projection import upsert_projection_cache_entry
from onyx.db.trust_packet_source_snapshot import create_source_snapshot
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_SKILL_SLUG
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.projection import ProjectionCheckStatus
from onyx.skills.trust_packet.schema import SourceType
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshotEntry
from onyx.tools.constants import SEARCH_TOOL_ID
from onyx.tools.constants import TRUST_PACKET_AUTHORING_TOOL_ID
from tests.integration.common_utils.managers.chat import ChatSessionManager
from tests.integration.common_utils.managers.llm_provider import LLMProviderManager
from tests.integration.common_utils.managers.persona import PersonaManager
from tests.integration.common_utils.managers.tool import ToolManager
from tests.integration.common_utils.test_models import DATestUser
from tests.integration.common_utils.test_models import ToolName

_DUMMY_OPENAI_API_KEY = "sk-mock-tool-policy-tests"


def _assert_integration_mode_enabled() -> None:
    assert app_configs.INTEGRATION_TESTS_MODE is True, (
        "Integration tests require INTEGRATION_TESTS_MODE=true."
    )


def _seed_connector_for_search_tool(admin_user: DATestUser) -> None:
    from tests.integration.common_utils.managers.cc_pair import CCPairManager

    # SearchTool is only exposed when at least one non-default connector exists.
    CCPairManager.create_from_scratch(
        source=DocumentSource.INGESTION_API,
        user_performing_action=admin_user,
    )


def _get_internal_search_tool_id(admin_user: DATestUser) -> int:
    tools = ToolManager.list_tools(user_performing_action=admin_user)
    for tool in tools:
        if tool.in_code_tool_id == SEARCH_TOOL_ID:
            return tool.id
    raise AssertionError("SearchTool must exist for this test")


def _ensure_llm_provider(admin_user: DATestUser) -> None:
    LLMProviderManager.create(
        user_performing_action=admin_user,
        api_key=_DUMMY_OPENAI_API_KEY,
    )


def _get_trust_packet_authoring_tool_id(admin_user: DATestUser) -> int:
    tool = ToolManager.get_by_in_code_id(
        TRUST_PACKET_AUTHORING_TOOL_ID, user_performing_action=admin_user
    )
    assert tool is not None, "TrustPacketAuthoringTool must exist"
    return tool.id


def _authoring_request_payload(
    *,
    source_bundle_hash: str | None = "sha256:" + "1" * 64,
    slack_source_bundle: dict[str, object] | None = None,
) -> dict[str, object]:
    return {
        "skill_name": "offer eligibility",
        "source_bundle_hash": source_bundle_hash,
        "slack_source_bundle": slack_source_bundle,
    }


def _approved_source_snapshot() -> ApprovedSourceSnapshot:
    return ApprovedSourceSnapshot(
        skill_slug=SUPPORTED_SKILL_SLUG,
        approved_by="source-approver",
        approved_at="2026-05-23T00:00:00+00:00",
        entries=(
            ApprovedSourceSnapshotEntry(
                source_id="slack:marketing:1716400000.000100",
                source_type=SourceType.SLACK,
                document_id="slack-doc",
                chunk_version="1716400000.000100",
                content_hash="sha256:" + "2" * 64,
                acl_snapshot=("channel:C123MARKETING",),
                allowed_data_points=("approved_excerpt",),
                approved_excerpt="Approved excerpt",
                approved_excerpt_hash="sha256:" + "3" * 64,
                approved_by="source-approver",
                approved_at="2026-05-23T00:00:00+00:00",
                source_metadata={"workspace_domain": "acme"},
            ),
        ),
    )


def _snapshot_counts() -> tuple[int, int, int, int]:
    with get_session_with_current_tenant() as db_session:
        source_count = len(
            list(
                db_session.scalars(
                    select(TrustPacketSourceSnapshot).where(
                        TrustPacketSourceSnapshot.skill_slug == SUPPORTED_SKILL_SLUG
                    )
                ).all()
            )
        )
        generation_count = len(
            list(
                db_session.scalars(
                    select(TrustPacketGenerationRun).where(
                        TrustPacketGenerationRun.skill_slug == SUPPORTED_SKILL_SLUG
                    )
                ).all()
            )
        )
        projection_count = len(
            list(
                db_session.scalars(
                    select(TrustPacketProjectionCache).where(
                        TrustPacketProjectionCache.skill_slug == SUPPORTED_SKILL_SLUG
                    )
                ).all()
            )
        )
        skill_count = len(
            list(
                db_session.scalars(
                    select(Skill).where(Skill.slug == SUPPORTED_SKILL_SLUG)
                ).all()
            )
        )
    return source_count, generation_count, projection_count, skill_count


def _tool_call_payload(
    *,
    assistant_message_id: int,
    tool_id: int,
) -> dict[str, object]:
    with get_session_with_current_tenant() as db_session:
        tool_call = db_session.execute(
            select(ToolCall).where(
                ToolCall.parent_chat_message_id == assistant_message_id,
                ToolCall.tool_id == tool_id,
            )
        ).scalar_one()
    return json.loads(tool_call.tool_call_response)


def test_forced_tool_executes_when_available(admin_user: DATestUser) -> None:
    _assert_integration_mode_enabled()
    _seed_connector_for_search_tool(admin_user)
    _ensure_llm_provider(admin_user)

    search_tool_id = _get_internal_search_tool_id(admin_user)
    persona = PersonaManager.create(
        tool_ids=[search_tool_id], user_performing_action=admin_user
    )
    chat_session = ChatSessionManager.create(
        persona_id=persona.id, user_performing_action=admin_user
    )

    response = ChatSessionManager.send_message(
        chat_session_id=chat_session.id,
        message="force the search tool",
        user_performing_action=admin_user,
        forced_tool_ids=[search_tool_id],
        mock_llm_response='{"name":"internal_search","arguments":{"queries":["alpha"]}}',
    )

    assert response.error is None, f"Unexpected stream error: {response.error}"
    assert any(
        tool.tool_name == ToolName.INTERNAL_SEARCH for tool in response.used_tools
    )
    assert len(response.tool_call_debug) == 1
    assert response.tool_call_debug[0].tool_name == "internal_search"
    assert response.tool_call_debug[0].tool_args == {"queries": ["alpha"]}


def test_forced_tool_rejected_when_not_in_persona_tools(
    admin_user: DATestUser,
) -> None:
    _assert_integration_mode_enabled()
    _seed_connector_for_search_tool(admin_user)
    _ensure_llm_provider(admin_user)

    search_tool_id = _get_internal_search_tool_id(admin_user)
    persona = PersonaManager.create(tool_ids=[], user_performing_action=admin_user)
    chat_session = ChatSessionManager.create(
        persona_id=persona.id, user_performing_action=admin_user
    )

    response = ChatSessionManager.send_message(
        chat_session_id=chat_session.id,
        message="try forcing a missing tool",
        user_performing_action=admin_user,
        forced_tool_ids=[search_tool_id],
    )

    assert response.error is not None
    assert response.error.error == f"Forced tool {search_tool_id} not found in tools"
    assert response.used_tools == []


def test_allowed_tool_ids_excludes_tools_outside_allowlist(
    admin_user: DATestUser,
) -> None:
    _assert_integration_mode_enabled()
    _seed_connector_for_search_tool(admin_user)
    _ensure_llm_provider(admin_user)

    search_tool_id = _get_internal_search_tool_id(admin_user)
    persona = PersonaManager.create(
        tool_ids=[search_tool_id], user_performing_action=admin_user
    )
    chat_session = ChatSessionManager.create(
        persona_id=persona.id, user_performing_action=admin_user
    )

    response = ChatSessionManager.send_message(
        chat_session_id=chat_session.id,
        message="attempt tool use with empty allowlist",
        user_performing_action=admin_user,
        allowed_tool_ids=[],
        mock_llm_response='{"name":"internal_search","arguments":{"queries":["beta"]}}',
    )

    assert response.error is None, f"Unexpected stream error: {response.error}"
    assert response.used_tools == []
    assert response.tool_call_debug == []


def test_forced_and_allowlist_conflict_returns_validation_error(
    admin_user: DATestUser,
) -> None:
    _assert_integration_mode_enabled()
    _seed_connector_for_search_tool(admin_user)
    _ensure_llm_provider(admin_user)

    search_tool_id = _get_internal_search_tool_id(admin_user)
    persona = PersonaManager.create(
        tool_ids=[search_tool_id], user_performing_action=admin_user
    )
    chat_session = ChatSessionManager.create(
        persona_id=persona.id, user_performing_action=admin_user
    )

    response = ChatSessionManager.send_message(
        chat_session_id=chat_session.id,
        message="force a tool blocked by allowlist",
        user_performing_action=admin_user,
        allowed_tool_ids=[],
        forced_tool_ids=[search_tool_id],
    )

    assert response.error is not None
    assert response.error.error == f"Forced tool {search_tool_id} not found in tools"
    assert response.used_tools == []


def test_run_search_always_maps_to_forced_search_tool(admin_user: DATestUser) -> None:
    _assert_integration_mode_enabled()
    _seed_connector_for_search_tool(admin_user)
    _ensure_llm_provider(admin_user)

    search_tool_id = _get_internal_search_tool_id(admin_user)
    persona = PersonaManager.create(
        tool_ids=[search_tool_id], user_performing_action=admin_user
    )
    chat_session = ChatSessionManager.create(
        persona_id=persona.id, user_performing_action=admin_user
    )

    response = ChatSessionManager.send_message(
        chat_session_id=chat_session.id,
        message="always run search",
        user_performing_action=admin_user,
        forced_tool_ids=[search_tool_id],
        mock_llm_response='{"name":"internal_search","arguments":{"queries":["gamma"]}}',
    )

    assert response.error is None, f"Unexpected stream error: {response.error}"
    assert any(
        tool.tool_name == ToolName.INTERNAL_SEARCH for tool in response.used_tools
    )
    assert len(response.tool_call_debug) == 1
    assert response.tool_call_debug[0].tool_name == "internal_search"
    assert response.tool_call_debug[0].tool_args == {"queries": ["gamma"]}


def test_forced_trust_packet_authoring_still_denies_basic_user(
    admin_user: DATestUser,
    basic_user: DATestUser,
) -> None:
    _assert_integration_mode_enabled()
    _ensure_llm_provider(admin_user)

    tool_id = _get_trust_packet_authoring_tool_id(admin_user)
    persona = PersonaManager.create(
        tool_ids=[tool_id], user_performing_action=admin_user
    )
    chat_session = ChatSessionManager.create(
        persona_id=persona.id, user_performing_action=basic_user
    )
    payload = _authoring_request_payload(
        source_bundle_hash=None,
        slack_source_bundle={
            "approved_channel_id": "C123MARKETING",
            "approved_channel_name": "marketing",
            "sources": [
                {
                    "permalink": "https://acme.slack.com/archives/C123MARKETING/p1716400000000100"
                }
            ],
        },
    )
    before_counts = _snapshot_counts()

    response = ChatSessionManager.send_message(
        chat_session_id=chat_session.id,
        message="run the trust-packet authoring tool",
        user_performing_action=basic_user,
        forced_tool_ids=[tool_id],
        mock_llm_response=json.dumps(
            {
                "name": "trust_packet_authoring",
                "arguments": payload,
            }
        ),
    )

    assert response.error is None, f"Unexpected stream error: {response.error}"
    assert len(response.tool_call_debug) == 1
    assert response.tool_call_debug[0].tool_name == "trust_packet_authoring"
    assert response.tool_call_debug[0].tool_args == payload

    tool_payload = _tool_call_payload(
        assistant_message_id=response.assistant_message_id,
        tool_id=tool_id,
    )
    assert tool_payload["state"] == "permission_denied"
    assert tool_payload["issue_code"] == "TP_AUTHORING_PERMISSION_DENIED"
    assert tool_payload["run_id"] is None
    assert _snapshot_counts() == before_counts


def test_forced_trust_packet_authoring_returns_structured_runtime_locked_result(
    admin_user: DATestUser,
) -> None:
    _assert_integration_mode_enabled()
    _ensure_llm_provider(admin_user)

    tool_id = _get_trust_packet_authoring_tool_id(admin_user)
    persona = PersonaManager.create(
        tool_ids=[tool_id], user_performing_action=admin_user
    )
    chat_session = ChatSessionManager.create(
        persona_id=persona.id, user_performing_action=admin_user
    )
    snapshot = _approved_source_snapshot()
    snapshot_hash = snapshot.snapshot_hash
    if snapshot_hash is None:
        raise ValueError("Approved source snapshot must include a snapshot_hash")

    generation_run_id = UUID("22222222-2222-4222-8222-222222222222")

    with get_session_with_current_tenant() as db_session:
        create_source_snapshot(db_session, snapshot)
        if db_session.get(TrustPacketGenerationRun, generation_run_id) is None:
            db_session.add(
                TrustPacketGenerationRun(
                    id=generation_run_id,
                    skill_slug=SUPPORTED_SKILL_SLUG,
                    source_bundle_hash=snapshot_hash,
                    idempotency_key=f"tool-policy-{generation_run_id}",
                    status=TrustPacketGenerationStatus.SUCCEEDED.value,
                    request_payload={"seed": "tool_policy_enforcement"},
                    artifact_root="/tmp/send_discount_offer",
                    created_by="integration-test",
                    updated_at=datetime(2026, 5, 23, tzinfo=UTC),
                )
            )
            db_session.flush()
        upsert_projection_cache_entry(
            db_session,
            TrustPacketProjectionCacheWrite(
                generation_run_id=generation_run_id,
                skill_slug=SUPPORTED_SKILL_SLUG,
                source_bundle_hash=snapshot_hash,
                artifact_root="/tmp/send_discount_offer",
                github_target_owner="parthgupta812",
                github_target_repo="Skills",
                pr_url="https://github.com/parthgupta812/Skills/pull/12",
                pr_head_sha="abc123",
                validated_head_sha=None,
                check_status=ProjectionCheckStatus.PENDING,
                publish_state=GitHubPublishState.CREATED,
                generation_status=TrustPacketGenerationStatus.SUCCEEDED,
                last_refreshed_at=datetime(2026, 5, 23, tzinfo=UTC),
                github_unavailable=False,
            ),
            now=datetime(2026, 5, 23, tzinfo=UTC),
        )

    payload = _authoring_request_payload(source_bundle_hash=snapshot_hash)

    response = ChatSessionManager.send_message(
        chat_session_id=chat_session.id,
        message="run the trust-packet authoring tool",
        user_performing_action=admin_user,
        forced_tool_ids=[tool_id],
        mock_llm_response=json.dumps(
            {
                "name": "trust_packet_authoring",
                "arguments": payload,
            }
        ),
    )

    assert response.error is None, f"Unexpected stream error: {response.error}"
    assert len(response.tool_call_debug) == 1
    assert response.tool_call_debug[0].tool_name == "trust_packet_authoring"
    assert response.tool_call_debug[0].tool_args == payload

    tool_payload = _tool_call_payload(
        assistant_message_id=response.assistant_message_id,
        tool_id=tool_id,
    )
    assert tool_payload["state"] == "runtime_locked"
    assert tool_payload["issue_code"] == "TP_AUTHORING_RUNTIME_LOCKED"
    assert tool_payload["pr_url"] == "https://github.com/parthgupta812/Skills/pull/12"
    assert tool_payload["projection_url"] is None
