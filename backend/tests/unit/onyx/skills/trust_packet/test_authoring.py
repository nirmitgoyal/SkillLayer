from __future__ import annotations

from datetime import datetime
from datetime import UTC
from types import SimpleNamespace
from typing import cast
from uuid import UUID
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from onyx.auth.schemas import UserRole
from onyx.db.models import TrustPacketGenerationRun
from onyx.db.models import TrustPacketProjectionCache
from onyx.db.models import TrustPacketSourceSnapshot
from onyx.db.models import User
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.authoring_lifecycle import AUTHORING_ARTIFACT_VERSION
from onyx.skills.trust_packet.authoring_lifecycle import (
    TrustPacketAuthoringGenerationPayload,
)
from onyx.skills.trust_packet.authoring_schema import SlackChannelReference
from onyx.skills.trust_packet.authoring_schema import SlackDiscoveryTimeWindow
from onyx.skills.trust_packet.authoring_schema import SlackSkillCandidate
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryEvidenceRef
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryRequest
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryResult
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryStatus
from onyx.skills.trust_packet.authoring_schema import SlackWorkspaceReference
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_RUNTIME_PROFILE
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_SKILL_SLUG
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_STRUCTURE_REFERENCE_SLUG
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringIntentRequest
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringRequest
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringSourceMode
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringState
from onyx.skills.trust_packet.authoring_schema import (
    TrustPacketSlackCandidateSelectionInput,
)
from onyx.skills.trust_packet.authoring_schema import TrustPacketSlackSourceBundleInput
from onyx.skills.trust_packet.authoring_service import (
    enforce_trust_packet_authoring_permission,
)
from onyx.skills.trust_packet.authoring_service import TrustPacketAuthoringService
from onyx.skills.trust_packet.authoring_service import user_can_author_trust_packet
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.schema import SourceType
from onyx.skills.trust_packet.slack_skill_discovery import (
    IndexedSlackSkillDiscoveryService,
)
from onyx.skills.trust_packet.slack_skill_discovery import (
    PreparedSlackSkillAuthoringRequest,
)
from onyx.skills.trust_packet.slack_source_intake import ResolvedSlackSource
from onyx.skills.trust_packet.slack_source_intake import SlackSourceIdentity
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshotEntry

# The vendor GitHub target (V2_AUTHORING_GITHUB_TARGET). The projection PR-URL
# safety check now resolves the tenant target from the install row, so the
# fixture below stands in a vendor-targeted install for the existing assertions.
_VENDOR_INSTALL_OWNER = "parthgupta812"
_VENDOR_INSTALL_REPO = "Skills"


@pytest.fixture(autouse=True)
def _stub_github_install(monkeypatch: pytest.MonkeyPatch) -> None:
    """Default the authoring service's install lookup to a vendor-targeted row.

    ``_author_request_in_session`` resolves ``expected_target`` from
    ``get_github_install`` to gate projection PR URLs; the unit tests use a
    bare ``SimpleNamespace`` session, so the real query would fail. Individual
    tests override this to assert tenant-aware behavior.
    """
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_github_install",
        lambda *_args, **_kwargs: SimpleNamespace(
            target_owner=_VENDOR_INSTALL_OWNER, target_repo=_VENDOR_INSTALL_REPO
        ),
    )


class FakeSlackSourceResolver:
    def __init__(
        self, resolved_by_key: dict[tuple[str, str, str], ResolvedSlackSource]
    ) -> None:
        self.resolved_by_key = resolved_by_key
        self.calls: list[tuple[str, str, str]] = []

    def resolve(self, identity: SlackSourceIdentity) -> ResolvedSlackSource:
        key = (
            identity.workspace_domain or identity.workspace_id or "",
            identity.channel_id,
            identity.message_ts,
        )
        self.calls.append(key)
        return self.resolved_by_key[key]


class FakeSlackSkillDiscoveryService:
    def __init__(
        self,
        *,
        discovery_result: SlackSkillDiscoveryResult | None = None,
        prepared_request: PreparedSlackSkillAuthoringRequest | None = None,
    ) -> None:
        self.discovery_result = discovery_result
        self.prepared_request = prepared_request
        self.discover_calls: list[SlackSkillDiscoveryRequest] = []
        self.prepare_calls: list[TrustPacketSlackCandidateSelectionInput] = []
        self.prepare_discovered_calls: list[
            tuple[
                SlackSkillDiscoveryRequest,
                SlackSkillCandidate,
                str | None,
                str | None,
                str | None,
                str | None,
            ]
        ] = []

    def discover(
        self,
        *,
        db_session: Session,  # noqa: ARG002
        user: User,  # noqa: ARG002
        request: SlackSkillDiscoveryRequest,
    ) -> SlackSkillDiscoveryResult:
        self.discover_calls.append(request)
        if self.discovery_result is None:
            raise AssertionError("discovery_result must be configured for this test")
        return self.discovery_result

    def prepare_authoring_request(
        self,
        *,
        db_session: Session,  # noqa: ARG002
        user: User,  # noqa: ARG002
        selection: TrustPacketSlackCandidateSelectionInput,
        actor: str,  # noqa: ARG002
    ) -> PreparedSlackSkillAuthoringRequest:
        self.prepare_calls.append(selection)
        if self.prepared_request is None:
            raise AssertionError("prepared_request must be configured for this test")
        return self.prepared_request

    def prepare_discovered_authoring_request(
        self,
        *,
        db_session: Session,  # noqa: ARG002
        user: User,  # noqa: ARG002
        request: SlackSkillDiscoveryRequest,
        candidate: SlackSkillCandidate,
        actor: str,  # noqa: ARG002
        skill_name: str | None = None,
        skill_slug: str | None = None,
        structure_reference_slug: str | None = None,
        runtime_profile: str | None = None,
    ) -> PreparedSlackSkillAuthoringRequest:
        self.prepare_discovered_calls.append(
            (
                request,
                candidate,
                skill_name,
                skill_slug,
                structure_reference_slug,
                runtime_profile,
            )
        )
        if self.prepared_request is None:
            raise AssertionError("prepared_request must be configured for this test")
        return self.prepared_request


def _slack_skill_discovery_service(
    service: FakeSlackSkillDiscoveryService,
) -> IndexedSlackSkillDiscoveryService:
    return cast(IndexedSlackSkillDiscoveryService, service)


class _FakeApp:
    def __init__(self) -> None:
        self.calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    def send_task(self, *args: object, **kwargs: object) -> None:
        self.calls.append((args, kwargs))


def _authoring_request(**overrides: object) -> TrustPacketAuthoringRequest:
    payload: dict[str, object] = {
        "skill_slug": SUPPORTED_SKILL_SLUG,
        "source_bundle_hash": "sha256:" + "1" * 64,
        "structure_reference_slug": SUPPORTED_STRUCTURE_REFERENCE_SLUG,
        "runtime_profile": SUPPORTED_RUNTIME_PROFILE,
        "role_metadata": {
            "source_approver": "source-approver",
            "business_approver": "business-approver",
            "technical_reviewer": "tech-lead",
            "runtime_owner": "runtime-owner",
        },
        "required_customer_fields": (
            "customer_id",
            "market",
            "whatsapp_consent",
        ),
        "deterministic_tests": (
            {
                "id": "eligible-case",
                "name": "eligible",
                "expected_behavior": "eligible",
                "summary": "eligible summary",
            },
            {
                "id": "ineligible-case",
                "name": "ineligible",
                "expected_behavior": "ineligible",
                "summary": "ineligible summary",
            },
            {
                "id": "needs-escalation-case",
                "name": "needs escalation",
                "expected_behavior": "needs_escalation",
                "summary": "needs escalation summary",
            },
            {
                "id": "eligible-repeat",
                "name": "eligible repeat",
                "expected_behavior": "eligible",
                "summary": "eligible repeat summary",
            },
            {
                "id": "ineligible-repeat",
                "name": "ineligible repeat",
                "expected_behavior": "ineligible",
                "summary": "ineligible repeat summary",
            },
        ),
        "publish_intent": "draft_pr_review",
    }
    payload.update(overrides)
    return TrustPacketAuthoringRequest.model_validate(payload)


def _user(role: UserRole) -> User:
    return cast(User, SimpleNamespace(role=role, email=f"{role.value}@example.com"))


def _db_session() -> Session:
    return cast(Session, SimpleNamespace())


def _snapshot() -> ApprovedSourceSnapshot:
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


def _snapshot_for_skill(skill_slug: str) -> ApprovedSourceSnapshot:
    payload = _snapshot().model_dump(mode="python")
    payload["skill_slug"] = skill_slug
    payload.pop("snapshot_hash", None)
    return ApprovedSourceSnapshot.model_validate(payload)


def _snapshot_hash(snapshot: ApprovedSourceSnapshot) -> str:
    snapshot_hash = snapshot.snapshot_hash
    if snapshot_hash is None:
        raise ValueError("Approved source snapshot must include a snapshot_hash")
    return snapshot_hash


def _discovery_candidate() -> SlackSkillCandidate:
    return SlackSkillCandidate(
        candidate_id="marketing_offer_gate_1",
        title="Marketing Offer Gate",
        skill_slug="marketing_offer_gate",
        structure_reference_slug="marketing_offer_policy",
        skill_summary="Evaluate whether a customer should receive a marketing offer.",
        likely_trigger="Run when a marketer asks if a customer qualifies for the latest offer.",
        required_inputs=("customer_id", "market", "consent_status"),
        runtime_hint="slack",
        confidence=0.91,
        evidence_refs=(
            SlackSkillDiscoveryEvidenceRef(
                rank=1,
                source_id="src_slack_c123_1716400000000100",
                document_id="C123MARKETING__1716400000.000100",
                channel_id="C123MARKETING",
                channel_name="marketing",
                message_ts="1716400000.000100",
                permalink="https://acme.slack.com/archives/C123MARKETING/p1716400000000100",
                content_hash="sha256:" + "9" * 64,
                excerpt="Offer approved for loyalty members with consent in India.",
                summary="Approved audience and consent requirement",
            ),
        ),
    )


def _projection_cache(
    *,
    source_bundle_hash: str,
    publish_state: GitHubPublishState,
    pr_url: str | None = "https://github.com/parthgupta812/Skills/pull/12",
    generation_run_id: UUID | None = None,
) -> TrustPacketProjectionCache:
    now = datetime.now(tz=UTC)
    return TrustPacketProjectionCache(
        id=uuid4(),
        generation_run_id=generation_run_id or uuid4(),
        skill_slug=SUPPORTED_SKILL_SLUG,
        source_bundle_hash=source_bundle_hash,
        artifact_root="/tmp/send_discount_offer",
        github_target_owner="parthgupta812",
        github_target_repo="Skills",
        pr_url=pr_url,
        pr_head_sha="abc123",
        validated_head_sha=None,
        check_status="pending",
        publish_state=publish_state.value,
        generation_status=TrustPacketGenerationStatus.SUCCEEDED.value,
        github_unavailable=False,
        last_refreshed_at=now,
        updated_at=now,
    )


def _generation_run(
    status: TrustPacketGenerationStatus, *, source_bundle_hash: str
) -> TrustPacketGenerationRun:
    return _generation_run_for_skill(
        status,
        source_bundle_hash=source_bundle_hash,
        skill_slug=SUPPORTED_SKILL_SLUG,
    )


def _generation_run_for_skill(
    status: TrustPacketGenerationStatus,
    *,
    source_bundle_hash: str,
    skill_slug: str,
) -> TrustPacketGenerationRun:
    now = datetime.now(tz=UTC)
    return TrustPacketGenerationRun(
        id=uuid4(),
        skill_slug=skill_slug,
        source_bundle_hash=source_bundle_hash,
        idempotency_key="sha256:" + "4" * 64,
        status=status.value,
        retry_classification=None,
        request_payload={"skill_slug": skill_slug},
        artifact_root="/tmp/send_discount_offer",
        owner_token=None,
        lock_expires_at=None,
        internal_deadline_at=None,
        cancel_requested_at=None,
        terminal_error_code="TP_GENERATION_ARTIFACT_INVALID",
        terminal_error_message="Artifacts failed validation.",
        created_by="admin@example.com",
        created_at=now,
        updated_at=now,
    )


def test_slack_discovery_time_window_allows_open_ended_iso_datetimes() -> None:
    window = SlackDiscoveryTimeWindow(
        start_at=None,
        end_at="2026-05-25T10:00:00Z",
    )

    assert window.start_at is None
    assert window.end_at == "2026-05-25T10:00:00Z"


def test_slack_discovery_time_window_rejects_invalid_datetime() -> None:
    with pytest.raises(ValidationError, match="start_at must be an ISO datetime"):
        SlackDiscoveryTimeWindow(start_at="not-a-date")


def test_slack_discovery_time_window_rejects_reversed_range() -> None:
    with pytest.raises(
        ValidationError,
        match="start_at must be before or equal to end_at",
    ):
        SlackDiscoveryTimeWindow(
            start_at="2026-05-25T10:00:01Z",
            end_at="2026-05-25T10:00:00Z",
        )


def test_slack_workspace_reference_requires_workspace_domain() -> None:
    with pytest.raises(ValidationError, match="Field required"):
        SlackWorkspaceReference.model_validate({"workspace_id": "T123ACME"})

    reference = SlackWorkspaceReference(
        workspace_id="T123ACME",
        workspace_domain="acme",
    )

    assert reference.workspace_domain == "acme"


def test_authoring_request_accepts_generic_skill_slug() -> None:
    request = _authoring_request(skill_slug="refund_eligibility")

    assert request.skill_slug == "refund_eligibility"


def test_authoring_request_rejects_invalid_source_input_shape() -> None:
    with pytest.raises(
        ValidationError,
        match="source_bundle_hash or slack_source_bundle is required",
    ):
        _authoring_request(
            source_bundle_hash=None,
            slack_source_bundle=None,
        )


def test_authoring_request_rejects_invalid_runtime_pattern() -> None:
    with pytest.raises(ValidationError):
        _authoring_request(runtime_profile="invalid runtime")


def test_authoring_request_rejects_invalid_structure_reference_pattern() -> None:
    with pytest.raises(ValidationError):
        _authoring_request(structure_reference_slug="Wrong Reference")


def test_authoring_request_rejects_missing_tests() -> None:
    with pytest.raises(ValidationError):
        _authoring_request(deterministic_tests=())


def test_authoring_request_requires_behavior_coverage() -> None:
    with pytest.raises(ValidationError, match="deterministic_tests must cover"):
        _authoring_request(
            deterministic_tests=(
                {
                    "id": "eligible-1",
                    "name": "eligible 1",
                    "expected_behavior": "eligible",
                    "summary": "eligible summary",
                },
                {
                    "id": "eligible-2",
                    "name": "eligible 2",
                    "expected_behavior": "eligible",
                    "summary": "eligible summary",
                },
                {
                    "id": "eligible-3",
                    "name": "eligible 3",
                    "expected_behavior": "eligible",
                    "summary": "eligible summary",
                },
                {
                    "id": "eligible-4",
                    "name": "eligible 4",
                    "expected_behavior": "eligible",
                    "summary": "eligible summary",
                },
                {
                    "id": "eligible-5",
                    "name": "eligible 5",
                    "expected_behavior": "eligible",
                    "summary": "eligible summary",
                },
            )
        )


def test_authoring_request_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        TrustPacketAuthoringRequest.model_validate(
            {
                **_authoring_request().model_dump(mode="python"),
                "unexpected_field": "nope",
            }
        )


@pytest.mark.parametrize(
    "role",
    [UserRole.ADMIN, UserRole.CURATOR, UserRole.GLOBAL_CURATOR],
)
def test_permission_helper_allows_authorized_roles(role: UserRole) -> None:
    user = _user(role)
    assert user_can_author_trust_packet(user) is True
    enforce_trust_packet_authoring_permission(user)


def test_permission_helper_rejects_basic_user() -> None:
    user = _user(UserRole.BASIC)
    assert user_can_author_trust_packet(user) is False
    with pytest.raises(OnyxError, match="trust-packet authoring permission"):
        enforce_trust_packet_authoring_permission(user)


def test_source_bundle_hash_missing_snapshot_returns_structured_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrustPacketAuthoringService(db_session=_db_session())
    request = _authoring_request()

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: None,
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.SOURCE_REJECTED
    assert result.issue_code == "TP_AUTHORING_SOURCE_BUNDLE_NOT_FOUND"
    assert result.run_id is None


def test_source_bundle_hash_with_revoked_snapshot_returns_structured_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrustPacketAuthoringService(db_session=_db_session())
    request = _authoring_request()
    revoked_snapshot = SimpleNamespace(
        snapshot_hash=request.source_bundle_hash,
        entries=[SimpleNamespace(revoked=True)],
    )

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: revoked_snapshot,
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.SOURCE_REJECTED
    assert result.issue_code == "TP_SOURCE_REVOKED"


def test_existing_snapshot_without_run_or_projection_enqueues_generation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_app = _FakeApp()
    service = TrustPacketAuthoringService(
        db_session=_db_session(),
        celery_app=fake_app,
        tenant_id_provider=lambda: "tenant_skilllayer",
    )
    snapshot = _snapshot()
    request = _authoring_request(source_bundle_hash=_snapshot_hash(snapshot))
    created_runs: list[dict[str, object]] = []

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_generation_run_by_idempotency_key",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.create_generation_run",
        lambda **kwargs: (
            created_runs.append(kwargs),
            _generation_run(
                TrustPacketGenerationStatus.QUEUED,
                source_bundle_hash=_snapshot_hash(snapshot),
            ),
        )[1],
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.QUEUED
    assert result.issue_code == "TP_AUTHORING_QUEUED"
    assert result.run_id is not None
    assert len(created_runs) == 1
    assert created_runs[0]["artifact_version"] == AUTHORING_ARTIFACT_VERSION
    payload = TrustPacketAuthoringGenerationPayload.model_validate(
        created_runs[0]["request_payload"]
    )
    assert payload.skill_slug == SUPPORTED_SKILL_SLUG
    assert payload.source_bundle_hash == _snapshot_hash(snapshot)
    assert len(fake_app.calls) == 1
    assert fake_app.calls[0][1]["kwargs"] == {
        "run_id": result.run_id,
        "tenant_id": "tenant_skilllayer",
    }
    assert result.projection_url is not None
    assert result.projection_url.startswith("/app/skills/send_discount_offer?")


def test_author_intent_infers_strict_draft_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_app = _FakeApp()
    service = TrustPacketAuthoringService(
        db_session=_db_session(),
        celery_app=fake_app,
        tenant_id_provider=lambda: "tenant_skilllayer",
    )
    snapshot = _snapshot()
    captured_payloads: list[dict[str, object]] = []

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_generation_run_by_idempotency_key",
        lambda *_args, **_kwargs: None,
    )

    def fake_create_generation_run(**kwargs: object) -> TrustPacketGenerationRun:
        captured_payloads.append(cast(dict[str, object], kwargs["request_payload"]))
        return _generation_run(
            TrustPacketGenerationStatus.QUEUED,
            source_bundle_hash=_snapshot_hash(snapshot),
        )

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.create_generation_run",
        fake_create_generation_run,
    )

    result = service.author_intent(
        user=_user(UserRole.ADMIN),
        intent=TrustPacketAuthoringIntentRequest(
            skill_name="offer eligibility",
            source_bundle_hash=_snapshot_hash(snapshot),
        ),
    )

    payload = TrustPacketAuthoringGenerationPayload.model_validate(captured_payloads[0])
    assert result.state == TrustPacketAuthoringState.QUEUED
    assert payload.skill_slug == "offer_eligibility"
    assert payload.structure_reference_slug == "offer_eligibility_policy"
    assert payload.runtime_profile == "general"
    assert payload.roles.source_approver == "admin@example.com"
    assert payload.roles.runtime_owner == "admin@example.com"
    assert len(payload.required_customer_fields) >= 1
    assert len(payload.deterministic_tests) == 5


def test_author_intent_discovery_auto_selects_single_candidate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_app = _FakeApp()
    candidate = _discovery_candidate()
    snapshot = _snapshot_for_skill(candidate.skill_slug)
    discovery_result = SlackSkillDiscoveryResult(
        state=SlackSkillDiscoveryStatus.CANDIDATES_READY,
        channel_id="C123MARKETING",
        channel_name="marketing",
        workspace_domain="acme",
        documents_considered=7,
        candidates=(candidate,),
    )
    prepared_request = PreparedSlackSkillAuthoringRequest(
        request=_authoring_request(
            skill_name=candidate.title,
            skill_slug=candidate.skill_slug,
            source_bundle_hash=_snapshot_hash(snapshot),
            source_mode=TrustPacketAuthoringSourceMode.SLACK_CHANNEL_CANDIDATE,
            discovery_candidate_id=candidate.candidate_id,
            structure_reference_slug=candidate.structure_reference_slug,
            runtime_profile="slack",
        ),
        snapshot=snapshot,
    )
    discovery_service = FakeSlackSkillDiscoveryService(
        discovery_result=discovery_result,
        prepared_request=prepared_request,
    )
    service = TrustPacketAuthoringService(
        db_session=_db_session(),
        slack_skill_discovery_service=_slack_skill_discovery_service(discovery_service),
        celery_app=fake_app,
        tenant_id_provider=lambda: "tenant_skilllayer",
    )
    captured_payloads: list[dict[str, object]] = []

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_or_create_source_snapshot",
        lambda *_args, **_kwargs: (
            SimpleNamespace(source_bundle_hash=_snapshot_hash(snapshot)),
            True,
        ),
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_generation_run_by_idempotency_key",
        lambda *_args, **_kwargs: None,
    )

    def fake_create_generation_run(**kwargs: object) -> TrustPacketGenerationRun:
        captured_payloads.append(cast(dict[str, object], kwargs["request_payload"]))
        return _generation_run_for_skill(
            TrustPacketGenerationStatus.QUEUED,
            source_bundle_hash=_snapshot_hash(snapshot),
            skill_slug=candidate.skill_slug,
        )

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.create_generation_run",
        fake_create_generation_run,
    )

    result = service.author_intent(
        user=_user(UserRole.ADMIN),
        intent=TrustPacketAuthoringIntentRequest(
            slack_channel_discovery=SlackSkillDiscoveryRequest(
                channel=SlackChannelReference(channel_name="marketing"),
            ),
        ),
    )

    payload = TrustPacketAuthoringGenerationPayload.model_validate(captured_payloads[0])
    assert result.state == TrustPacketAuthoringState.QUEUED
    assert result.source_bundle_hash == _snapshot_hash(snapshot)
    assert payload.discovery_candidate_id == candidate.candidate_id
    assert discovery_service.discover_calls[0].channel.channel_name == "marketing"
    assert (
        discovery_service.prepare_discovered_calls[0][1].candidate_id
        == candidate.candidate_id
    )
    assert discovery_service.prepare_calls == []


def test_author_intent_discovery_with_explicit_skill_queues_without_selection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_app = _FakeApp()
    generic_candidate = _discovery_candidate()
    discount_candidate = generic_candidate.model_copy(
        update={
            "candidate_id": "send_targeted_discount_offer_2",
            "title": "Send Targeted Discount Offer",
            "skill_slug": "send_targeted_discount_offer",
            "structure_reference_slug": "send_targeted_discount_offer_policy",
            "confidence": 0.7,
        }
    )
    snapshot = _snapshot_for_skill(SUPPORTED_SKILL_SLUG)
    discovery_result = SlackSkillDiscoveryResult(
        state=SlackSkillDiscoveryStatus.CANDIDATES_READY,
        channel_id="C123MARKETING",
        channel_name="marketing",
        workspace_domain="acme",
        documents_considered=7,
        candidates=(generic_candidate, discount_candidate),
    )
    prepared_request = PreparedSlackSkillAuthoringRequest(
        request=_authoring_request(
            skill_name="send discount offer",
            skill_slug=SUPPORTED_SKILL_SLUG,
            source_bundle_hash=_snapshot_hash(snapshot),
            source_mode=TrustPacketAuthoringSourceMode.SLACK_CHANNEL_CANDIDATE,
            discovery_candidate_id="send_discount_offer_stable",
            structure_reference_slug="send_discount_offer_policy",
            runtime_profile="slack",
        ),
        snapshot=snapshot,
    )
    discovery_service = FakeSlackSkillDiscoveryService(
        discovery_result=discovery_result,
        prepared_request=prepared_request,
    )
    service = TrustPacketAuthoringService(
        db_session=_db_session(),
        slack_skill_discovery_service=_slack_skill_discovery_service(discovery_service),
        celery_app=fake_app,
        tenant_id_provider=lambda: "tenant_skilllayer",
    )
    captured_payloads: list[dict[str, object]] = []

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_or_create_source_snapshot",
        lambda *_args, **_kwargs: (
            SimpleNamespace(source_bundle_hash=_snapshot_hash(snapshot)),
            True,
        ),
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_generation_run_by_idempotency_key",
        lambda *_args, **_kwargs: None,
    )

    def fake_create_generation_run(**kwargs: object) -> TrustPacketGenerationRun:
        captured_payloads.append(cast(dict[str, object], kwargs["request_payload"]))
        return _generation_run_for_skill(
            TrustPacketGenerationStatus.QUEUED,
            source_bundle_hash=_snapshot_hash(snapshot),
            skill_slug=SUPPORTED_SKILL_SLUG,
        )

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.create_generation_run",
        fake_create_generation_run,
    )

    result = service.author_intent(
        user=_user(UserRole.ADMIN),
        intent=TrustPacketAuthoringIntentRequest(
            skill_name="send discount offer",
            slack_channel_discovery=SlackSkillDiscoveryRequest(
                channel=SlackChannelReference(channel_name="marketing"),
                skill_hint="send discount offer",
            ),
        ),
    )

    payload = TrustPacketAuthoringGenerationPayload.model_validate(captured_payloads[0])
    assert result.state == TrustPacketAuthoringState.QUEUED
    assert payload.skill_slug == SUPPORTED_SKILL_SLUG
    assert payload.skill_name == "send discount offer"
    assert payload.source_mode == TrustPacketAuthoringSourceMode.SLACK_CHANNEL_CANDIDATE
    assert discovery_service.prepare_calls == []
    assert discovery_service.prepare_discovered_calls[0][1] == discount_candidate
    assert discovery_service.prepare_discovered_calls[0][2] == "send discount offer"
    assert discovery_service.prepare_discovered_calls[0][3] == SUPPORTED_SKILL_SLUG


def test_author_intent_discovery_with_unmatched_explicit_skill_requires_selection() -> (
    None
):
    first_candidate = _discovery_candidate().model_copy(
        update={
            "candidate_id": "renew_contract_terms_1",
            "title": "Renew Contract Terms",
            "skill_slug": "renew_contract_terms",
            "confidence": 0.91,
        }
    )
    second_candidate = first_candidate.model_copy(
        update={
            "candidate_id": "schedule_support_handoff_2",
            "title": "Schedule Support Handoff",
            "skill_slug": "schedule_support_handoff",
            "confidence": 0.89,
        }
    )
    discovery_result = SlackSkillDiscoveryResult(
        state=SlackSkillDiscoveryStatus.CANDIDATES_READY,
        channel_id="C123MARKETING",
        channel_name="marketing",
        workspace_domain="acme",
        documents_considered=7,
        candidates=(first_candidate, second_candidate),
    )
    discovery_service = FakeSlackSkillDiscoveryService(
        discovery_result=discovery_result
    )
    service = TrustPacketAuthoringService(
        db_session=_db_session(),
        slack_skill_discovery_service=_slack_skill_discovery_service(discovery_service),
    )

    result = service.author_intent(
        user=_user(UserRole.ADMIN),
        intent=TrustPacketAuthoringIntentRequest(
            skill_name="send discount offer",
            slack_channel_discovery=SlackSkillDiscoveryRequest(
                channel=SlackChannelReference(channel_name="marketing"),
                skill_hint="send discount offer",
            ),
        ),
    )

    assert result.state == TrustPacketAuthoringState.CANDIDATE_SELECTION_REQUIRED
    assert result.discovery == discovery_result
    assert discovery_service.prepare_calls == []
    assert discovery_service.prepare_discovered_calls == []


def test_author_intent_discovery_returns_candidate_selection_for_multiple_candidates() -> (
    None
):
    first_candidate = _discovery_candidate()
    second_candidate = first_candidate.model_copy(
        update={
            "candidate_id": "marketing_offer_gate_2",
            "title": "Marketing Offer Gate Renewal Variant",
            "skill_slug": "marketing_offer_gate_renewal",
        }
    )
    discovery_result = SlackSkillDiscoveryResult(
        state=SlackSkillDiscoveryStatus.CANDIDATES_READY,
        channel_id="C123MARKETING",
        channel_name="marketing",
        workspace_domain="acme",
        documents_considered=7,
        candidates=(first_candidate, second_candidate),
    )
    discovery_service = FakeSlackSkillDiscoveryService(
        discovery_result=discovery_result
    )
    service = TrustPacketAuthoringService(
        db_session=_db_session(),
        slack_skill_discovery_service=_slack_skill_discovery_service(discovery_service),
    )

    result = service.author_intent(
        user=_user(UserRole.ADMIN),
        intent=TrustPacketAuthoringIntentRequest(
            slack_channel_discovery=SlackSkillDiscoveryRequest(
                channel=SlackChannelReference(channel_name="marketing"),
            ),
        ),
    )

    assert result.state == TrustPacketAuthoringState.CANDIDATE_SELECTION_REQUIRED
    assert result.discovery == discovery_result
    assert discovery_service.prepare_calls == []


def test_author_intent_selected_candidate_persists_snapshot_and_queues_generation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_app = _FakeApp()
    candidate = _discovery_candidate()
    snapshot = _snapshot_for_skill(candidate.skill_slug)
    prepared_request = PreparedSlackSkillAuthoringRequest(
        request=_authoring_request(
            skill_name=candidate.title,
            skill_slug=candidate.skill_slug,
            source_bundle_hash=_snapshot_hash(snapshot),
            source_mode=TrustPacketAuthoringSourceMode.SLACK_CHANNEL_CANDIDATE,
            discovery_candidate_id=candidate.candidate_id,
            structure_reference_slug=candidate.structure_reference_slug,
            runtime_profile="slack",
        ),
        snapshot=snapshot,
    )
    discovery_service = FakeSlackSkillDiscoveryService(
        prepared_request=prepared_request
    )
    service = TrustPacketAuthoringService(
        db_session=_db_session(),
        slack_skill_discovery_service=_slack_skill_discovery_service(discovery_service),
        celery_app=fake_app,
        tenant_id_provider=lambda: "tenant_skilllayer",
    )
    captured_payloads: list[dict[str, object]] = []

    def fake_get_or_create_source_snapshot(
        *,
        db_session: object,
        snapshot: ApprovedSourceSnapshot,
    ) -> tuple[object, bool]:
        assert db_session is not None
        assert snapshot == prepared_request.snapshot
        return (
            SimpleNamespace(
                source_bundle_hash=_snapshot_hash(prepared_request.snapshot)
            ),
            True,
        )

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_or_create_source_snapshot",
        fake_get_or_create_source_snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_generation_run_by_idempotency_key",
        lambda *_args, **_kwargs: None,
    )

    def fake_create_generation_run(**kwargs: object) -> TrustPacketGenerationRun:
        captured_payloads.append(cast(dict[str, object], kwargs["request_payload"]))
        return _generation_run_for_skill(
            TrustPacketGenerationStatus.QUEUED,
            source_bundle_hash=_snapshot_hash(snapshot),
            skill_slug=candidate.skill_slug,
        )

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.create_generation_run",
        fake_create_generation_run,
    )

    result = service.author_intent(
        user=_user(UserRole.ADMIN),
        intent=TrustPacketAuthoringIntentRequest(
            slack_candidate_selection=TrustPacketSlackCandidateSelectionInput(
                discovery_request=SlackSkillDiscoveryRequest(
                    channel=SlackChannelReference(channel_name="marketing"),
                ),
                candidate=candidate,
            ),
        ),
    )

    payload = TrustPacketAuthoringGenerationPayload.model_validate(captured_payloads[0])
    assert result.state == TrustPacketAuthoringState.QUEUED
    assert result.source_bundle_hash == _snapshot_hash(snapshot)
    assert payload.source_mode == TrustPacketAuthoringSourceMode.SLACK_CHANNEL_CANDIDATE
    assert payload.discovery_candidate_id == candidate.candidate_id
    assert (
        discovery_service.prepare_calls[0].candidate.candidate_id
        == candidate.candidate_id
    )


def test_generation_status_mapping_covers_queued(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrustPacketAuthoringService(db_session=_db_session())
    snapshot = _snapshot()
    request = _authoring_request(source_bundle_hash=_snapshot_hash(snapshot))

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_generation_run_by_idempotency_key",
        lambda *_args, **_kwargs: _generation_run(
            TrustPacketGenerationStatus.QUEUED,
            source_bundle_hash=_snapshot_hash(snapshot),
        ),
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.QUEUED
    assert result.issue_code == "TP_AUTHORING_QUEUED"
    assert result.run_id is not None


def test_generation_status_mapping_covers_running(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrustPacketAuthoringService(db_session=_db_session())
    snapshot = _snapshot()
    request = _authoring_request(source_bundle_hash=_snapshot_hash(snapshot))

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_generation_run_by_idempotency_key",
        lambda *_args, **_kwargs: _generation_run(
            TrustPacketGenerationStatus.RUNNING,
            source_bundle_hash=_snapshot_hash(snapshot),
        ),
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.GENERATING
    assert result.issue_code == "TP_AUTHORING_GENERATING"


def test_generation_status_mapping_covers_terminal_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrustPacketAuthoringService(db_session=_db_session())
    snapshot = _snapshot()
    request = _authoring_request(source_bundle_hash=_snapshot_hash(snapshot))

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_generation_run_by_idempotency_key",
        lambda *_args, **_kwargs: _generation_run(
            TrustPacketGenerationStatus.FAILED,
            source_bundle_hash=_snapshot_hash(snapshot),
        ),
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.VALIDATION_FAILED
    assert result.issue_code == "TP_GENERATION_ARTIFACT_INVALID"


def test_succeeded_generation_without_projection_reports_publish_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrustPacketAuthoringService(
        db_session=_db_session(), celery_app=_FakeApp()
    )
    snapshot = _snapshot()
    source_bundle_hash = _snapshot_hash(snapshot)
    request = _authoring_request(source_bundle_hash=source_bundle_hash)
    generation_run = _generation_run(
        TrustPacketGenerationStatus.SUCCEEDED,
        source_bundle_hash=source_bundle_hash,
    )
    generation_run.terminal_error_code = None
    generation_run.terminal_error_message = None

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_generation_run_by_idempotency_key",
        lambda *_args, **_kwargs: generation_run,
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.PUBLISH_BLOCKED
    assert result.issue_code == "TP_AUTHORING_PUBLISH_NOT_CONFIGURED"
    assert result.run_id == str(generation_run.id)
    assert result.source_bundle_hash == source_bundle_hash
    assert result.pr_url is None
    assert result.projection_url is not None
    assert f"run_id={generation_run.id}" in result.projection_url
    assert result.retryable is True
    assert "TRUST_PACKET_GITHUB_TOKEN" in result.human_message


def test_projection_mapping_covers_publish_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrustPacketAuthoringService(
        db_session=_db_session(), celery_app=_FakeApp()
    )
    snapshot = _snapshot()
    request = _authoring_request(source_bundle_hash=_snapshot_hash(snapshot))

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: _projection_cache(
            source_bundle_hash=_snapshot_hash(snapshot),
            publish_state=GitHubPublishState.PUBLISH_NOT_CONFIGURED,
            pr_url=None,
        ),
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.PUBLISH_BLOCKED
    assert result.issue_code == "TP_GITHUB_PUBLISH_NOT_CONFIGURED"
    assert result.pr_url is None
    assert "TRUST_PACKET_GITHUB_TOKEN" in result.human_message
    assert result.retryable is True


def test_publish_not_configured_projection_enqueues_republish(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_app = _FakeApp()
    service = TrustPacketAuthoringService(
        db_session=_db_session(),
        celery_app=fake_app,
        tenant_id_provider=lambda: "tenant_skilllayer",
    )
    snapshot = _snapshot()
    request = _authoring_request(source_bundle_hash=_snapshot_hash(snapshot))
    projection = _projection_cache(
        source_bundle_hash=_snapshot_hash(snapshot),
        publish_state=GitHubPublishState.PUBLISH_NOT_CONFIGURED,
        pr_url=None,
    )

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: projection,
    )

    service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert len(fake_app.calls) == 1
    args, kwargs = fake_app.calls[0]
    assert "republish" in str(args[0])
    assert kwargs["kwargs"] == {
        "run_id": str(projection.generation_run_id),
        "tenant_id": "tenant_skilllayer",
    }


def test_succeeded_generation_without_projection_enqueues_republish(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_app = _FakeApp()
    service = TrustPacketAuthoringService(
        db_session=_db_session(),
        celery_app=fake_app,
        tenant_id_provider=lambda: "tenant_skilllayer",
    )
    snapshot = _snapshot()
    source_bundle_hash = _snapshot_hash(snapshot)
    request = _authoring_request(source_bundle_hash=source_bundle_hash)
    generation_run = _generation_run(
        TrustPacketGenerationStatus.SUCCEEDED,
        source_bundle_hash=source_bundle_hash,
    )
    generation_run.terminal_error_code = None
    generation_run.terminal_error_message = None

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_generation_run_by_idempotency_key",
        lambda *_args, **_kwargs: generation_run,
    )

    service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert len(fake_app.calls) == 1
    args, kwargs = fake_app.calls[0]
    assert "republish" in str(args[0])
    assert kwargs["kwargs"] == {
        "run_id": str(generation_run.id),
        "tenant_id": "tenant_skilllayer",
    }


def test_projection_mapping_covers_runtime_locked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrustPacketAuthoringService(db_session=_db_session())
    snapshot = _snapshot()
    request = _authoring_request(source_bundle_hash=_snapshot_hash(snapshot))

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: _projection_cache(
            source_bundle_hash=_snapshot_hash(snapshot),
            publish_state=GitHubPublishState.CREATED,
        ),
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.RUNTIME_LOCKED
    assert result.issue_code == "TP_AUTHORING_RUNTIME_LOCKED"
    assert result.pr_url == "https://github.com/parthgupta812/Skills/pull/12"
    assert result.projection_url is None


def test_existing_projection_success_returns_runtime_locked_state_with_safe_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot = _snapshot()
    source_bundle_hash = _snapshot_hash(snapshot)
    service = TrustPacketAuthoringService(db_session=_db_session())
    request = _authoring_request(source_bundle_hash=source_bundle_hash)

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: _projection_cache(
            source_bundle_hash=source_bundle_hash,
            publish_state=GitHubPublishState.UPDATED,
            pr_url="https://github.com/parthgupta812/Skills/pull/21",
        ),
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.RUNTIME_LOCKED
    assert result.issue_code == "TP_AUTHORING_RUNTIME_LOCKED"
    assert result.pr_url == "https://github.com/parthgupta812/Skills/pull/21"
    assert result.source_bundle_hash == source_bundle_hash
    assert result.run_id is None


def test_projection_pr_url_resolves_against_tenant_install_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A non-vendor tenant: the install row points at the tenant's own repo, so a
    # PR URL on that repo must survive the safety check (previously dropped
    # because the check was pinned to the vendor constant).
    snapshot = _snapshot()
    source_bundle_hash = _snapshot_hash(snapshot)
    service = TrustPacketAuthoringService(db_session=_db_session())
    request = _authoring_request(source_bundle_hash=source_bundle_hash)

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_github_install",
        lambda *_args, **_kwargs: SimpleNamespace(
            target_owner="tenant-b", target_repo="tenant-skills"
        ),
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: _projection_cache(
            source_bundle_hash=source_bundle_hash,
            publish_state=GitHubPublishState.UPDATED,
            pr_url="https://github.com/tenant-b/tenant-skills/pull/7",
        ),
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.RUNTIME_LOCKED
    assert result.pr_url == "https://github.com/tenant-b/tenant-skills/pull/7"


def test_projection_pr_url_gated_when_no_install_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # No install row resolved -> expected_target is None -> PR URL stays gated.
    snapshot = _snapshot()
    source_bundle_hash = _snapshot_hash(snapshot)
    service = TrustPacketAuthoringService(db_session=_db_session())
    request = _authoring_request(source_bundle_hash=source_bundle_hash)

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_github_install",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: _projection_cache(
            source_bundle_hash=source_bundle_hash,
            publish_state=GitHubPublishState.UPDATED,
            pr_url="https://github.com/parthgupta812/Skills/pull/21",
        ),
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.RUNTIME_LOCKED
    assert result.pr_url is None


def test_projection_mapping_covers_publish_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrustPacketAuthoringService(db_session=_db_session())
    snapshot = _snapshot()
    request = _authoring_request(source_bundle_hash=_snapshot_hash(snapshot))

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: _projection_cache(
            source_bundle_hash=_snapshot_hash(snapshot),
            publish_state=GitHubPublishState.PERMISSION_DENIED,
            pr_url=None,
        ),
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.PUBLISH_BLOCKED
    assert result.issue_code == "TP_GITHUB_PERMISSION_DENIED"


def test_projection_mapping_covers_stale_head(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrustPacketAuthoringService(db_session=_db_session())
    snapshot = _snapshot()
    request = _authoring_request(source_bundle_hash=_snapshot_hash(snapshot))

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: _projection_cache(
            source_bundle_hash=_snapshot_hash(snapshot),
            publish_state=GitHubPublishState.STALE_HEAD,
        ),
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.STALE_HEAD
    assert result.issue_code == "TP_GITHUB_STALE_HEAD"


def test_projection_mapping_covers_unknown_publish_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrustPacketAuthoringService(db_session=_db_session())
    snapshot = _snapshot()
    request = _authoring_request(source_bundle_hash=_snapshot_hash(snapshot))

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: SimpleNamespace(
            publish_state="legacy_unknown_state",
            pr_url="https://github.com/parthgupta812/Skills/pull/12",
        ),
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert result.state == TrustPacketAuthoringState.PROJECTION_FAILED
    assert result.issue_code == "TP_AUTHORING_PROJECTION_FAILED"


def test_missing_slack_source_bundle_raises_onyx_error() -> None:
    service = TrustPacketAuthoringService(db_session=_db_session())
    request_payload = _authoring_request().model_dump(mode="python")
    request_payload["source_bundle_hash"] = None
    request_payload["slack_source_bundle"] = None
    request = TrustPacketAuthoringRequest.model_construct(**request_payload)

    with pytest.raises(OnyxError) as exc_info:
        service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert exc_info.value.error_code == OnyxErrorCode.INVALID_INPUT
    assert "TP_AUTHORING_SLACK_SOURCE_BUNDLE_REQUIRED" in exc_info.value.detail


def test_slack_source_bundle_without_approved_channel_or_sources_raises_onyx_error() -> (
    None
):
    service = TrustPacketAuthoringService(db_session=_db_session())
    slack_source_bundle = TrustPacketSlackSourceBundleInput.model_construct(
        approved_channel_id=None,
        approved_channel_name=None,
        sources=(),
        include_author_metadata=False,
        expires_at=None,
    )
    request_payload = _authoring_request().model_dump(mode="python")
    request_payload["source_bundle_hash"] = None
    request_payload["slack_source_bundle"] = slack_source_bundle
    request = TrustPacketAuthoringRequest.model_construct(**request_payload)

    with pytest.raises(OnyxError) as exc_info:
        service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert exc_info.value.error_code == OnyxErrorCode.INVALID_INPUT
    assert "TP_AUTHORING_SLACK_SOURCE_BUNDLE_INVALID" in exc_info.value.detail


def test_slack_source_bundle_uses_indexed_resolver_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolver = FakeSlackSourceResolver(
        {
            ("acme", "C123MARKETING", "1716400000.000100"): ResolvedSlackSource(
                workspace_domain="acme",
                channel_id="C123MARKETING",
                channel_name="marketing",
                message_ts="1716400000.000100",
                thread_ts=None,
                permalink=(
                    "https://acme.slack.com/archives/C123MARKETING/p1716400000000100"
                ),
                text="Approved marketing message",
                is_accessible=True,
                is_deleted=False,
            )
        }
    )
    request = _authoring_request(
        source_bundle_hash=None,
        slack_source_bundle={
            "sources": (
                {
                    "permalink": "https://acme.slack.com/archives/C123MARKETING/p1716400000000100"
                },
            ),
        },
    )
    captured_snapshot: list[ApprovedSourceSnapshot] = []
    fake_app = _FakeApp()
    indexed_resolver_inits: list[tuple[Session, User]] = []

    class FakeIndexedSlackSourceResolver:
        def __init__(self, *, db_session: Session, user: User) -> None:
            indexed_resolver_inits.append((db_session, user))

        def resolve(self, identity: SlackSourceIdentity) -> ResolvedSlackSource:
            return resolver.resolve(identity)

    def fake_get_or_create_source_snapshot(
        *,
        db_session: Session,  # noqa: ARG001
        snapshot: ApprovedSourceSnapshot,
    ) -> tuple[TrustPacketSourceSnapshot, bool]:
        captured_snapshot.append(snapshot)
        return (
            cast(
                TrustPacketSourceSnapshot,
                SimpleNamespace(source_bundle_hash=_snapshot_hash(snapshot)),
            ),
            True,
        )

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.IndexedSlackSourceResolver",
        FakeIndexedSlackSourceResolver,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_or_create_source_snapshot",
        fake_get_or_create_source_snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_generation_run_by_idempotency_key",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.create_generation_run",
        lambda **_kwargs: _generation_run(
            TrustPacketGenerationStatus.QUEUED,
            source_bundle_hash=_snapshot_hash(captured_snapshot[-1]),
        ),
    )

    db_session = _db_session()
    user = _user(UserRole.ADMIN)
    service = TrustPacketAuthoringService(
        db_session=db_session,
        now_provider=lambda: datetime(2026, 5, 23, tzinfo=UTC),
        celery_app=fake_app,
        tenant_id_provider=lambda: "tenant_skilllayer",
    )
    result = service.author_request(user=user, request=request)
    repeated_result = service.author_request(user=user, request=request)

    assert captured_snapshot
    assert indexed_resolver_inits == [(db_session, user), (db_session, user)]
    assert resolver.calls == [
        ("acme", "C123MARKETING", "1716400000.000100"),
        ("acme", "C123MARKETING", "1716400000.000100"),
    ]
    assert result.state == TrustPacketAuthoringState.QUEUED
    assert repeated_result.state == TrustPacketAuthoringState.QUEUED
    assert len(fake_app.calls) == 2


def test_slack_source_bundle_creates_snapshot_with_fake_resolver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolver = FakeSlackSourceResolver(
        {
            ("acme", "C123MARKETING", "1716400000.000100"): ResolvedSlackSource(
                workspace_domain="acme",
                channel_id="C123MARKETING",
                channel_name="marketing",
                message_ts="1716400000.000100",
                thread_ts=None,
                permalink=(
                    "https://acme.slack.com/archives/C123MARKETING/p1716400000000100"
                ),
                text="Approved marketing message",
                is_accessible=True,
                is_deleted=False,
            )
        }
    )
    request = _authoring_request(
        source_bundle_hash=None,
        slack_source_bundle={
            "approved_channel_name": "marketing",
            "sources": (
                {
                    "permalink": "https://acme.slack.com/archives/C123MARKETING/p1716400000000100"
                },
            ),
        },
    )
    captured_snapshot: list[ApprovedSourceSnapshot] = []
    fake_app = _FakeApp()

    def fake_get_or_create_source_snapshot(
        *,
        db_session: Session,  # noqa: ARG001
        snapshot: ApprovedSourceSnapshot,
    ) -> tuple[TrustPacketSourceSnapshot, bool]:
        captured_snapshot.append(snapshot)
        return (
            cast(
                TrustPacketSourceSnapshot,
                SimpleNamespace(source_bundle_hash=_snapshot_hash(snapshot)),
            ),
            True,
        )

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_or_create_source_snapshot",
        fake_get_or_create_source_snapshot,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_projection_cache_entry_by_skill_source",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_generation_run_by_idempotency_key",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.create_generation_run",
        lambda **_kwargs: _generation_run(
            TrustPacketGenerationStatus.QUEUED,
            source_bundle_hash=_snapshot_hash(captured_snapshot[0]),
        ),
    )

    service = TrustPacketAuthoringService(
        slack_source_resolver=resolver,
        db_session=_db_session(),
        now_provider=lambda: datetime(2026, 5, 23, tzinfo=UTC),
        celery_app=fake_app,
        tenant_id_provider=lambda: "tenant_skilllayer",
    )

    result = service.author_request(user=_user(UserRole.ADMIN), request=request)

    assert captured_snapshot
    assert captured_snapshot[0].skill_slug == SUPPORTED_SKILL_SLUG
    assert resolver.calls == [("acme", "C123MARKETING", "1716400000.000100")]
    assert result.source_bundle_hash == captured_snapshot[0].snapshot_hash
    assert result.state == TrustPacketAuthoringState.QUEUED
    assert len(fake_app.calls) == 1


def test_unauthorized_slack_source_bundle_short_circuits_before_resolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = _authoring_request(
        source_bundle_hash=None,
        slack_source_bundle={
            "sources": (
                {
                    "permalink": "https://acme.slack.com/archives/C123MARKETING/p1716400000000100"
                },
            ),
        },
    )
    resolver = FakeSlackSourceResolver({})
    service = TrustPacketAuthoringService(
        slack_source_resolver=resolver,
        db_session=_db_session(),
    )

    create_calls: list[str] = []

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_service.get_or_create_source_snapshot",
        lambda *_args, **_kwargs: create_calls.append("called"),
    )

    with pytest.raises(OnyxError, match="trust-packet authoring permission"):
        service.author_request(user=_user(UserRole.BASIC), request=request)

    assert resolver.calls == []
    assert create_calls == []
