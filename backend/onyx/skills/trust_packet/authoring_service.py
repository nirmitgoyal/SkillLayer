"""Phase 4 trust-packet authoring service and permission boundary."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from datetime import UTC
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from onyx.auth.schemas import UserRole
from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    enqueue_trust_packet_generation,
)
from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    enqueue_trust_packet_republish,
)
from onyx.background.celery.versioned_apps.client import app as client_app
from onyx.db.engine.sql_engine import get_session_with_current_tenant_if_none
from onyx.db.github_install import get_github_install
from onyx.db.models import TrustPacketGenerationRun
from onyx.db.models import TrustPacketProjectionCache
from onyx.db.models import User
from onyx.db.trust_packet_generation import create_generation_run
from onyx.db.trust_packet_generation import get_generation_run_by_idempotency_key
from onyx.db.trust_packet_projection import get_projection_cache_entry_by_skill_source
from onyx.db.trust_packet_source_snapshot import get_approved_source_snapshot_by_hash
from onyx.db.trust_packet_source_snapshot import get_or_create_source_snapshot
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.authoring_lifecycle import AUTHORING_ARTIFACT_VERSION
from onyx.skills.trust_packet.authoring_lifecycle import (
    build_authoring_generation_payload,
)
from onyx.skills.trust_packet.authoring_lifecycle import (
    projection_url_for_authoring_run,
)
from onyx.skills.trust_packet.authoring_schema import default_deterministic_tests
from onyx.skills.trust_packet.authoring_schema import default_required_customer_fields
from onyx.skills.trust_packet.authoring_schema import default_structure_reference_slug
from onyx.skills.trust_packet.authoring_schema import humanize_skill_slug
from onyx.skills.trust_packet.authoring_schema import SlackSkillCandidate
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryRequest
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryResult
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryStatus
from onyx.skills.trust_packet.authoring_schema import slugify_authoring_identifier
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_RUNTIME_PROFILE
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_SKILL_SLUG
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_STRUCTURE_REFERENCE_SLUG
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringIntentRequest
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringRequest
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringResult
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringRoleMetadata
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringSourceMode
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringState
from onyx.skills.trust_packet.authoring_schema import (
    TrustPacketDeterministicExpectedBehavior,
)
from onyx.skills.trust_packet.authoring_schema import (
    TrustPacketDeterministicTestExample,
)
from onyx.skills.trust_packet.authoring_schema import TrustPacketPublishIntent
from onyx.skills.trust_packet.authoring_schema import (
    TrustPacketSlackCandidateSelectionInput,
)
from onyx.skills.trust_packet.authoring_schema import TrustPacketSlackSourceBundleInput
from onyx.skills.trust_packet.errors import get_error_spec
from onyx.skills.trust_packet.errors import TrustPacketErrorOwner
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.github_publisher import is_safe_github_pr_url
from onyx.skills.trust_packet.github_publisher import (
    V2_AUTHORING_GITHUB_TARGET as AUTHORING_GITHUB_TARGET,
)
from onyx.skills.trust_packet.jobs import derive_generation_idempotency_key
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.slack_skill_discovery import (
    IndexedSlackSkillDiscoveryService,
)
from onyx.skills.trust_packet.slack_source_intake import ApprovedSlackSourceRequest
from onyx.skills.trust_packet.slack_source_intake import (
    create_approved_slack_source_snapshot,
)
from onyx.skills.trust_packet.slack_source_intake import SlackSourceResolver
from onyx.skills.trust_packet.slack_source_resolver import IndexedSlackSourceResolver
from shared_configs.contextvars import get_current_tenant_id

DEFAULT_SOURCE_ALLOWED_DATA_POINTS = ("approved_excerpt",)
ALLOWED_AUTHORING_ROLES = {
    UserRole.ADMIN,
    UserRole.CURATOR,
    UserRole.GLOBAL_CURATOR,
}
PUBLISH_BLOCKING_STATES = frozenset(
    {
        GitHubPublishState.LOCKED,
        GitHubPublishState.UNSAFE_PR_URL,
        GitHubPublishState.PERMISSION_DENIED,
        GitHubPublishState.APP_UNINSTALLED,
        GitHubPublishState.ACTIONS_DISABLED,
        GitHubPublishState.RATE_LIMITED,
        GitHubPublishState.PR_CLOSED,
        GitHubPublishState.PR_MERGED,
        GitHubPublishState.BRANCH_DELETED,
        GitHubPublishState.REPO_MOVED,
        GitHubPublishState.PR_INACCESSIBLE,
        GitHubPublishState.PUBLISH_NOT_CONFIGURED,
    }
)
SUCCESSFUL_PUBLISH_STATES = frozenset(
    {
        GitHubPublishState.CREATED,
        GitHubPublishState.UPDATED,
    }
)
STALE_PUBLISH_STATES = frozenset(
    {
        GitHubPublishState.STALE_HEAD,
        GitHubPublishState.CHECK_STALE,
    }
)
PUBLISH_STATE_TO_ISSUE_CODE = {
    GitHubPublishState.LOCKED: "TP_GITHUB_PUBLISH_LOCKED",
    GitHubPublishState.UNSAFE_PR_URL: "TP_GITHUB_UNSAFE_PR_URL",
    GitHubPublishState.PERMISSION_DENIED: "TP_GITHUB_PERMISSION_DENIED",
    GitHubPublishState.APP_UNINSTALLED: "TP_GITHUB_APP_UNINSTALLED",
    GitHubPublishState.ACTIONS_DISABLED: "TP_GITHUB_ACTIONS_DISABLED",
    GitHubPublishState.RATE_LIMITED: "TP_GITHUB_RATE_LIMITED",
    GitHubPublishState.PR_CLOSED: "TP_GITHUB_PR_CLOSED",
    GitHubPublishState.PR_MERGED: "TP_GITHUB_PR_MERGED",
    GitHubPublishState.BRANCH_DELETED: "TP_GITHUB_BRANCH_DELETED",
    GitHubPublishState.REPO_MOVED: "TP_GITHUB_REPO_MOVED",
    GitHubPublishState.PR_INACCESSIBLE: "TP_GITHUB_PR_INACCESSIBLE",
    GitHubPublishState.STALE_HEAD: "TP_GITHUB_STALE_HEAD",
    GitHubPublishState.CHECK_STALE: "TP_GITHUB_CHECK_STALE",
    GitHubPublishState.PUBLISH_NOT_CONFIGURED: "TP_GITHUB_PUBLISH_NOT_CONFIGURED",
}
CUSTOM_ISSUE_METADATA: dict[str, tuple[TrustPacketErrorOwner, bool]] = {
    "TP_AUTHORING_PERMISSION_DENIED": (TrustPacketErrorOwner.OPERATOR, False),
    "TP_AUTHORING_SOURCE_BUNDLE_NOT_FOUND": (TrustPacketErrorOwner.OPERATOR, False),
    "TP_AUTHORING_SLACK_RESOLVER_UNAVAILABLE": (
        TrustPacketErrorOwner.DEVELOPER,
        False,
    ),
    "TP_AUTHORING_STATUS_UNAVAILABLE": (TrustPacketErrorOwner.OPERATOR, False),
    "TP_AUTHORING_PUBLISH_DISABLED": (TrustPacketErrorOwner.OPERATOR, False),
    "TP_AUTHORING_PUBLISH_NOT_CONFIGURED": (TrustPacketErrorOwner.OPERATOR, True),
    "TP_AUTHORING_QUEUED": (TrustPacketErrorOwner.OPERATOR, True),
    "TP_AUTHORING_GENERATING": (TrustPacketErrorOwner.OPERATOR, True),
    "TP_AUTHORING_RUNTIME_LOCKED": (TrustPacketErrorOwner.REVIEWER, False),
    "TP_AUTHORING_PROJECTION_FAILED": (TrustPacketErrorOwner.DEVELOPER, True),
    "TP_AUTHORING_DISCOVERY_NO_CANDIDATES": (TrustPacketErrorOwner.OPERATOR, False),
    "TP_AUTHORING_DISCOVERY_CHANNEL_NOT_FOUND": (
        TrustPacketErrorOwner.OPERATOR,
        False,
    ),
    "TP_AUTHORING_DISCOVERY_AMBIGUOUS_CHANNEL": (
        TrustPacketErrorOwner.OPERATOR,
        False,
    ),
    "TP_AUTHORING_DISCOVERY_ACCESS_DENIED": (
        TrustPacketErrorOwner.OPERATOR,
        False,
    ),
    "TP_AUTHORING_DISCOVERY_SELECTION_REQUIRED": (
        TrustPacketErrorOwner.OPERATOR,
        False,
    ),
    "TP_AUTHORING_DISCOVERY_UNAVAILABLE": (TrustPacketErrorOwner.DEVELOPER, False),
}


def user_can_author_trust_packet(user: User) -> bool:
    return user.role in ALLOWED_AUTHORING_ROLES


def enforce_trust_packet_authoring_permission(user: User) -> None:
    if user_can_author_trust_packet(user):
        return
    raise OnyxError(
        OnyxErrorCode.INSUFFICIENT_PERMISSIONS,
        "User does not have trust-packet authoring permission.",
    )


class TrustPacketAuthoringService:
    def __init__(
        self,
        *,
        slack_source_resolver: SlackSourceResolver | None = None,
        slack_skill_discovery_service: IndexedSlackSkillDiscoveryService | None = None,
        db_session: Session | None = None,
        now_provider: Callable[[], datetime] | None = None,
        celery_app: Any | None = None,
        tenant_id_provider: Callable[[], str] | None = None,
    ) -> None:
        self._slack_source_resolver = slack_source_resolver
        self._db_session = db_session
        self._now_provider = now_provider or _utc_now
        self._slack_skill_discovery_service = (
            slack_skill_discovery_service
            or IndexedSlackSkillDiscoveryService(now_provider=self._now_provider)
        )
        self._celery_app = celery_app or client_app
        self._tenant_id_provider = tenant_id_provider or get_current_tenant_id

    def author_intent(
        self,
        *,
        user: User,
        intent: TrustPacketAuthoringIntentRequest,
    ) -> TrustPacketAuthoringResult:
        enforce_trust_packet_authoring_permission(user)

        with get_session_with_current_tenant_if_none(self._db_session) as db_session:
            if intent.slack_channel_discovery is not None:
                discovery = self._slack_skill_discovery_service.discover(
                    db_session=db_session,
                    user=user,
                    request=intent.slack_channel_discovery,
                )
                if (
                    discovery.state == SlackSkillDiscoveryStatus.CANDIDATES_READY
                    and discovery.candidates
                ):
                    if _has_explicit_skill_target(intent):
                        skill_name, skill_slug = _resolve_intent_skill_target(intent)
                        selected_candidate = _select_candidate_for_explicit_skill(
                            discovery.candidates,
                            skill_name=skill_name,
                            skill_slug=skill_slug,
                        )
                        if selected_candidate is None:
                            return _result_from_discovery(discovery)
                        return self._author_slack_discovered_candidate_in_session(
                            db_session=db_session,
                            user=user,
                            discovery_request=intent.slack_channel_discovery,
                            candidate=selected_candidate,
                            skill_name=skill_name,
                            skill_slug=skill_slug,
                            structure_reference_slug=intent.structure_reference_slug,
                            runtime_profile=intent.runtime_profile,
                        )
                    if len(discovery.candidates) != 1:
                        return _result_from_discovery(discovery)
                    return self._author_slack_discovered_candidate_in_session(
                        db_session=db_session,
                        user=user,
                        discovery_request=intent.slack_channel_discovery,
                        candidate=discovery.candidates[0],
                    )
                return _result_from_discovery(discovery)

            if intent.slack_candidate_selection is not None:
                return self._author_slack_candidate_selection_in_session(
                    db_session=db_session,
                    user=user,
                    selection=intent.slack_candidate_selection,
                )

            return self._author_request_in_session(
                db_session=db_session,
                user=user,
                request=_request_from_intent(user=user, intent=intent),
            )

    def _author_slack_candidate_selection_in_session(
        self,
        *,
        db_session: Session,
        user: User,
        selection: TrustPacketSlackCandidateSelectionInput,
    ) -> TrustPacketAuthoringResult:
        actor = user.email or str(user.id)
        prepared = self._slack_skill_discovery_service.prepare_authoring_request(
            db_session=db_session,
            user=user,
            selection=selection,
            actor=actor,
        )
        get_or_create_source_snapshot(
            db_session=db_session,
            snapshot=prepared.snapshot,
        )
        return self._author_request_in_session(
            db_session=db_session,
            user=user,
            request=prepared.request,
        )

    def _author_slack_discovered_candidate_in_session(
        self,
        *,
        db_session: Session,
        user: User,
        discovery_request: SlackSkillDiscoveryRequest,
        candidate: SlackSkillCandidate,
        skill_name: str | None = None,
        skill_slug: str | None = None,
        structure_reference_slug: str | None = None,
        runtime_profile: str | None = None,
    ) -> TrustPacketAuthoringResult:
        actor = user.email or str(user.id)
        prepared = (
            self._slack_skill_discovery_service.prepare_discovered_authoring_request(
                db_session=db_session,
                user=user,
                request=discovery_request,
                candidate=candidate,
                actor=actor,
                skill_name=skill_name,
                skill_slug=skill_slug,
                structure_reference_slug=structure_reference_slug,
                runtime_profile=runtime_profile,
            )
        )
        get_or_create_source_snapshot(
            db_session=db_session,
            snapshot=prepared.snapshot,
        )
        return self._author_request_in_session(
            db_session=db_session,
            user=user,
            request=prepared.request,
        )

    def author_request(
        self,
        *,
        user: User,
        request: TrustPacketAuthoringRequest,
    ) -> TrustPacketAuthoringResult:
        enforce_trust_packet_authoring_permission(user)

        with get_session_with_current_tenant_if_none(self._db_session) as db_session:
            return self._author_request_in_session(
                db_session=db_session,
                user=user,
                request=request,
            )

    def _author_request_in_session(
        self,
        *,
        db_session: Session,
        user: User,
        request: TrustPacketAuthoringRequest,
    ) -> TrustPacketAuthoringResult:
        snapshot_hash = self._resolve_source_bundle_hash(
            db_session=db_session,
            user=user,
            request=request,
        )
        if isinstance(snapshot_hash, TrustPacketAuthoringResult):
            return snapshot_hash

        projection_entry = get_projection_cache_entry_by_skill_source(
            db_session,
            skill_slug=request.skill_slug,
            source_bundle_hash=snapshot_hash,
        )
        if projection_entry is not None:
            if (
                projection_entry.publish_state
                == GitHubPublishState.PUBLISH_NOT_CONFIGURED.value
                and projection_entry.generation_run_id is not None
            ):
                self._enqueue_republish(run_id=projection_entry.generation_run_id)
            # Resolve the tenant's GitHub target from the install row so PR-URL
            # safety is checked against the tenant's repo, not the vendor
            # constant. None means the App isn't installed yet -> PR URL stays
            # gated (treated as unsafe) until an install row exists.
            install = get_github_install(db_session)
            expected_target = (
                GitHubRepoTarget(owner=install.target_owner, repo=install.target_repo)
                if install is not None
                else None
            )
            return _result_from_projection(
                projection_entry=projection_entry,
                source_bundle_hash=snapshot_hash,
                expected_target=expected_target,
            )

        generation_run = _get_generation_run(
            request=request,
            source_bundle_hash=snapshot_hash,
            db_session=db_session,
        )
        if generation_run is not None:
            if generation_run.status == TrustPacketGenerationStatus.SUCCEEDED.value:
                self._enqueue_republish(run_id=generation_run.id)
            return _result_from_generation_run(
                generation_run=generation_run,
                source_bundle_hash=snapshot_hash,
            )

        generation_run = self._enqueue_generation_run(
            db_session=db_session,
            user=user,
            request=request,
            source_bundle_hash=snapshot_hash,
        )
        return _result_from_generation_run(
            generation_run=generation_run,
            source_bundle_hash=snapshot_hash,
        )

    def _resolve_source_bundle_hash(
        self,
        *,
        db_session: Session,
        user: User,
        request: TrustPacketAuthoringRequest,
    ) -> str | TrustPacketAuthoringResult:
        if request.source_bundle_hash is not None:
            snapshot = get_approved_source_snapshot_by_hash(
                db_session,
                skill_slug=request.skill_slug,
                source_bundle_hash=request.source_bundle_hash,
            )
            if snapshot is None:
                return _build_result(
                    state=TrustPacketAuthoringState.SOURCE_REJECTED,
                    human_message=(
                        "The requested source bundle could not be found for "
                        f"{request.skill_slug}."
                    ),
                    next_action=(
                        "Use an approved source bundle hash or explicit approved "
                        "Slack message references."
                    ),
                    issue_code="TP_AUTHORING_SOURCE_BUNDLE_NOT_FOUND",
                    source_bundle_hash=request.source_bundle_hash,
                )
            if any(entry.revoked for entry in snapshot.entries):
                return _build_result_from_catalog(
                    state=TrustPacketAuthoringState.SOURCE_REJECTED,
                    human_message="Approved source access was revoked.",
                    next_action=(
                        "Restore approved source access or re-approve the source bundle."
                    ),
                    issue_code="TP_SOURCE_REVOKED",
                    source_bundle_hash=request.source_bundle_hash,
                )
            snapshot_hash = snapshot.snapshot_hash
            if snapshot_hash is None:
                raise ValueError(
                    "Approved source snapshot must include a snapshot_hash"
                )
            return snapshot_hash

        slack_source_bundle = request.slack_source_bundle
        if slack_source_bundle is None:
            raise OnyxError(
                OnyxErrorCode.INVALID_INPUT,
                "TP_AUTHORING_SLACK_SOURCE_BUNDLE_REQUIRED: slack_source_bundle "
                "must be present when source_bundle_hash is absent.",
            )

        approved_channel_id = _approved_channel_id(slack_source_bundle)
        slack_source_resolver = self._get_slack_source_resolver(
            db_session=db_session,
            user=user,
        )
        source_snapshot = create_approved_slack_source_snapshot(
            ApprovedSlackSourceRequest(
                skill_slug=request.skill_slug,
                approved_channel_id=approved_channel_id,
                approved_channel_name=slack_source_bundle.approved_channel_name,
                approved_by=request.role_metadata.source_approver,
                approved_at=self._now_provider().isoformat(),
                allowed_data_points=DEFAULT_SOURCE_ALLOWED_DATA_POINTS,
                sources=slack_source_bundle.sources,
                include_author_metadata=slack_source_bundle.include_author_metadata,
                expires_at=slack_source_bundle.expires_at,
            ),
            resolver=slack_source_resolver,
            now=self._now_provider(),
        )
        row, _created = get_or_create_source_snapshot(
            db_session=db_session,
            snapshot=source_snapshot,
        )
        return row.source_bundle_hash

    def _get_slack_source_resolver(
        self,
        *,
        db_session: Session,
        user: User,
    ) -> SlackSourceResolver:
        if self._slack_source_resolver is not None:
            return self._slack_source_resolver

        return IndexedSlackSourceResolver(
            db_session=db_session,
            user=user,
        )

    def _enqueue_republish(self, *, run_id: UUID) -> None:
        enqueue_trust_packet_republish(
            app=self._celery_app,
            run_id=run_id,
            tenant_id=self._tenant_id_provider(),
        )

    def _enqueue_generation_run(
        self,
        *,
        db_session: Session,
        user: User,
        request: TrustPacketAuthoringRequest,
        source_bundle_hash: str,
    ) -> TrustPacketGenerationRun:
        generation_payload = build_authoring_generation_payload(
            request=request,
            source_bundle_hash=source_bundle_hash,
            expected_head_sha=None,
        )
        now = self._now_provider()
        generation_run = create_generation_run(
            db_session=db_session,
            skill_slug=request.skill_slug,
            source_bundle_hash=source_bundle_hash,
            eval_case_ids=generation_payload.eval_case_ids,
            artifact_version=AUTHORING_ARTIFACT_VERSION,
            request_payload=generation_payload.model_dump(mode="json"),
            artifact_root=str(generation_payload.artifact_root_path),
            created_by=user.email,
            now=now,
        )
        if generation_run.status == TrustPacketGenerationStatus.QUEUED.value:
            enqueue_trust_packet_generation(
                app=self._celery_app,
                run_id=generation_run.id,
                tenant_id=self._tenant_id_provider(),
            )
        return generation_run


def _get_generation_run(
    *,
    request: TrustPacketAuthoringRequest,
    source_bundle_hash: str,
    db_session: Session,
) -> TrustPacketGenerationRun | None:
    idempotency_key = derive_generation_idempotency_key(
        skill_slug=request.skill_slug,
        source_bundle_hash=source_bundle_hash,
        eval_case_ids=request.deterministic_test_ids,
        artifact_version=AUTHORING_ARTIFACT_VERSION,
    )
    return get_generation_run_by_idempotency_key(db_session, idempotency_key)


def _request_from_intent(
    *,
    user: User,
    intent: TrustPacketAuthoringIntentRequest,
) -> TrustPacketAuthoringRequest:
    actor = user.email or str(user.id)
    resolved_skill_slug = intent.skill_slug or slugify_authoring_identifier(
        intent.skill_name or SUPPORTED_SKILL_SLUG,
        fallback=SUPPORTED_SKILL_SLUG,
    )
    resolved_skill_name = intent.skill_name or humanize_skill_slug(resolved_skill_slug)
    legacy_defaults = resolved_skill_slug == SUPPORTED_SKILL_SLUG
    return TrustPacketAuthoringRequest(
        skill_name=resolved_skill_name,
        skill_slug=resolved_skill_slug,
        source_bundle_hash=intent.source_bundle_hash,
        slack_source_bundle=intent.slack_source_bundle,
        source_mode=(
            TrustPacketAuthoringSourceMode.APPROVED_SOURCE_BUNDLE_HASH
            if intent.source_bundle_hash is not None
            else TrustPacketAuthoringSourceMode.EXPLICIT_SLACK_MESSAGE_BUNDLE
        ),
        structure_reference_slug=(
            intent.structure_reference_slug
            or (
                SUPPORTED_STRUCTURE_REFERENCE_SLUG
                if legacy_defaults
                else default_structure_reference_slug(resolved_skill_slug)
            )
        ),
        runtime_profile=(
            intent.runtime_profile
            or (SUPPORTED_RUNTIME_PROFILE if legacy_defaults else "general")
        ),
        role_metadata=TrustPacketAuthoringRoleMetadata(
            source_approver=actor,
            business_approver=actor,
            technical_reviewer=actor,
            runtime_owner=actor,
        ),
        required_customer_fields=(
            default_required_customer_fields()
            if legacy_defaults
            else _generic_default_required_fields()
        ),
        deterministic_tests=(
            default_deterministic_tests()
            if legacy_defaults
            else _generic_default_deterministic_tests()
        ),
        publish_intent=TrustPacketPublishIntent.DRAFT_PR_REVIEW,
    )


def _has_explicit_skill_target(intent: TrustPacketAuthoringIntentRequest) -> bool:
    return intent.skill_name is not None or intent.skill_slug is not None


def _resolve_intent_skill_target(
    intent: TrustPacketAuthoringIntentRequest,
) -> tuple[str, str]:
    resolved_skill_slug = intent.skill_slug or slugify_authoring_identifier(
        intent.skill_name or SUPPORTED_SKILL_SLUG,
        fallback=SUPPORTED_SKILL_SLUG,
    )
    resolved_skill_name = intent.skill_name or humanize_skill_slug(resolved_skill_slug)
    return resolved_skill_name, resolved_skill_slug


def _select_candidate_for_explicit_skill(
    candidates: tuple[SlackSkillCandidate, ...],
    *,
    skill_name: str,
    skill_slug: str,
) -> SlackSkillCandidate | None:
    requested_terms = _skill_match_terms(skill_name, skill_slug)

    def score(candidate: SlackSkillCandidate) -> tuple[float, bool, str]:
        candidate_slug = slugify_authoring_identifier(
            candidate.skill_slug or candidate.title,
            fallback=candidate.candidate_id,
        )
        candidate_terms = _skill_match_terms(candidate.title, candidate_slug)
        overlap = len(requested_terms & candidate_terms)
        exact_slug = candidate_slug == skill_slug
        title_slug = slugify_authoring_identifier(
            candidate.title,
            fallback=candidate_slug,
        )
        exact_title = title_slug == skill_slug
        contains = skill_slug in candidate_slug or candidate_slug in skill_slug
        match_score = candidate.confidence
        if exact_slug:
            match_score += 100.0
        if exact_title:
            match_score += 90.0
        if contains:
            match_score += 10.0
        match_score += overlap
        has_skill_match = exact_slug or exact_title or contains or overlap > 0
        return (match_score, has_skill_match, candidate.title)

    selected_candidate = max(candidates, key=score)
    if not score(selected_candidate)[1]:
        return None
    return selected_candidate


def _skill_match_terms(skill_name: str, skill_slug: str) -> set[str]:
    raw = f"{skill_name} {skill_slug}".replace("-", "_")
    return {
        term
        for term in slugify_authoring_identifier(raw, fallback="skill").split("_")
        if term
    }


def _generic_default_required_fields() -> tuple[str, ...]:
    return ("subject_id", "facts", "decision_context")


def _generic_default_deterministic_tests() -> tuple[
    TrustPacketDeterministicTestExample, ...
]:
    return (
        TrustPacketDeterministicTestExample(
            id="eligible-documented-positive-case",
            name="Documented positive case",
            expected_behavior=TrustPacketDeterministicExpectedBehavior.ELIGIBLE,
            summary="all required facts are present and the documented approval rules are satisfied",
        ),
        TrustPacketDeterministicTestExample(
            id="ineligible-documented-exclusion",
            name="Documented exclusion",
            expected_behavior=TrustPacketDeterministicExpectedBehavior.INELIGIBLE,
            summary="a documented exclusion or disqualifying rule applies",
        ),
        TrustPacketDeterministicTestExample(
            id="needs-escalation-missing-inputs",
            name="Missing inputs",
            expected_behavior=TrustPacketDeterministicExpectedBehavior.NEEDS_ESCALATION,
            summary="required decision inputs or source details are missing",
        ),
        TrustPacketDeterministicTestExample(
            id="eligible-borderline-approved-example",
            name="Borderline approved example",
            expected_behavior=TrustPacketDeterministicExpectedBehavior.ELIGIBLE,
            summary="the documented rules allow the borderline approved example",
        ),
        TrustPacketDeterministicTestExample(
            id="ineligible-explicit-negative-example",
            name="Explicit negative example",
            expected_behavior=TrustPacketDeterministicExpectedBehavior.INELIGIBLE,
            summary="the documented rules reject the explicit negative example",
        ),
    )


def _result_from_discovery(
    discovery: SlackSkillDiscoveryResult,
) -> TrustPacketAuthoringResult:
    if discovery.state == SlackSkillDiscoveryStatus.CANDIDATES_READY:
        return _build_result(
            state=TrustPacketAuthoringState.CANDIDATE_SELECTION_REQUIRED,
            human_message=(
                "Slack channel discovery found candidate skills that need your selection."
            ),
            next_action=(
                "Select one candidate from the discovery result and rerun authoring with that candidate."
            ),
            issue_code="TP_AUTHORING_DISCOVERY_SELECTION_REQUIRED",
            discovery=discovery,
        )
    if discovery.state == SlackSkillDiscoveryStatus.NO_CANDIDATES:
        return _build_result(
            state=TrustPacketAuthoringState.SOURCE_REJECTED,
            human_message="No sufficiently supported skill candidates were found in the selected Slack channel.",
            next_action=(
                "Try a different Slack channel, narrow the time window, or provide explicit approved sources."
            ),
            issue_code="TP_AUTHORING_DISCOVERY_NO_CANDIDATES",
            discovery=discovery,
        )
    if discovery.state == SlackSkillDiscoveryStatus.CHANNEL_NOT_FOUND:
        return _build_result(
            state=TrustPacketAuthoringState.MISSING_INFO,
            human_message="The requested Slack channel could not be resolved from indexed knowledge.",
            next_action="Provide the exact channel ID or a channel name that is indexed and accessible.",
            issue_code="TP_AUTHORING_DISCOVERY_CHANNEL_NOT_FOUND",
            discovery=discovery,
        )
    if discovery.state == SlackSkillDiscoveryStatus.AMBIGUOUS_CHANNEL:
        return _build_result(
            state=TrustPacketAuthoringState.MISSING_INFO,
            human_message="Multiple indexed Slack channels matched the requested name.",
            next_action="Provide the exact channel ID or workspace-qualified channel reference before retrying.",
            issue_code="TP_AUTHORING_DISCOVERY_AMBIGUOUS_CHANNEL",
            discovery=discovery,
        )
    return _build_result(
        state=TrustPacketAuthoringState.PERMISSION_DENIED,
        human_message="Indexed Slack channel discovery could not access the requested channel.",
        next_action="Use a channel you can access or provide explicit approved sources.",
        issue_code="TP_AUTHORING_DISCOVERY_ACCESS_DENIED",
        discovery=discovery,
    )


def _result_from_generation_run(
    *,
    generation_run: TrustPacketGenerationRun,
    source_bundle_hash: str,
) -> TrustPacketAuthoringResult:
    status = TrustPacketGenerationStatus(generation_run.status)
    run_id = str(generation_run.id)

    if status == TrustPacketGenerationStatus.QUEUED:
        return _build_result(
            state=TrustPacketAuthoringState.QUEUED,
            human_message="Draft trust-packet generation is queued.",
            next_action="Wait for the background generation run to begin.",
            issue_code="TP_AUTHORING_QUEUED",
            source_bundle_hash=source_bundle_hash,
            run_id=run_id,
            projection_url=projection_url_for_authoring_run(
                skill_slug=generation_run.skill_slug,
                source_bundle_hash=source_bundle_hash,
                run_id=run_id,
            ),
        )
    if status in {
        TrustPacketGenerationStatus.RUNNING,
        TrustPacketGenerationStatus.CANCEL_REQUESTED,
    }:
        return _build_result(
            state=TrustPacketAuthoringState.GENERATING,
            human_message="Draft trust-packet generation is in progress.",
            next_action="Wait for the generation run to finish validation.",
            issue_code="TP_AUTHORING_GENERATING",
            source_bundle_hash=source_bundle_hash,
            run_id=run_id,
            projection_url=projection_url_for_authoring_run(
                skill_slug=generation_run.skill_slug,
                source_bundle_hash=source_bundle_hash,
                run_id=run_id,
            ),
        )
    if status == TrustPacketGenerationStatus.SUCCEEDED:
        return _build_result(
            state=TrustPacketAuthoringState.PUBLISH_BLOCKED,
            human_message=(
                "Draft trust-packet generation succeeded, but the worker has "
                "not recorded a GitHub publish attempt yet. The most likely "
                "cause is that TRUST_PACKET_GITHUB_TOKEN is unset on the "
                "trust-packet worker."
            ),
            next_action=(
                "Set TRUST_PACKET_GITHUB_TOKEN on the trust-packet worker, "
                "restart it, and retry this authoring request to publish the "
                "draft PR."
            ),
            issue_code="TP_AUTHORING_PUBLISH_NOT_CONFIGURED",
            source_bundle_hash=source_bundle_hash,
            run_id=run_id,
            projection_url=projection_url_for_authoring_run(
                skill_slug=generation_run.skill_slug,
                source_bundle_hash=source_bundle_hash,
                run_id=run_id,
            ),
        )

    issue_code = generation_run.terminal_error_code or "TP_AUTHORING_STATUS_UNAVAILABLE"
    human_message = generation_run.terminal_error_message or (
        "Draft trust-packet generation did not produce a publishable result."
    )
    if issue_code in CUSTOM_ISSUE_METADATA:
        return _build_result(
            state=TrustPacketAuthoringState.VALIDATION_FAILED,
            human_message=human_message,
            next_action=(
                "Inspect the generation run error and fix the request or lifecycle "
                "before retrying."
            ),
            issue_code=issue_code,
            source_bundle_hash=source_bundle_hash,
            run_id=run_id,
            projection_url=projection_url_for_authoring_run(
                skill_slug=generation_run.skill_slug,
                source_bundle_hash=source_bundle_hash,
                run_id=run_id,
            ),
        )
    return _build_result_from_catalog(
        state=TrustPacketAuthoringState.VALIDATION_FAILED,
        human_message=human_message,
        next_action=(
            "Inspect the generation run error and fix the request or lifecycle "
            "before retrying."
        ),
        issue_code=issue_code,
        source_bundle_hash=source_bundle_hash,
        run_id=run_id,
        projection_url=projection_url_for_authoring_run(
            skill_slug=generation_run.skill_slug,
            source_bundle_hash=source_bundle_hash,
            run_id=run_id,
        ),
    )


def _result_from_projection(
    *,
    projection_entry: TrustPacketProjectionCache,
    source_bundle_hash: str,
    expected_target: GitHubRepoTarget | None,
) -> TrustPacketAuthoringResult:
    try:
        publish_state = GitHubPublishState(projection_entry.publish_state)
    except ValueError:
        return _build_result(
            state=TrustPacketAuthoringState.PROJECTION_FAILED,
            human_message=(
                "A projection status row exists, but it could not be classified safely."
            ),
            next_action="Inspect the stored publish/projection state before retrying.",
            issue_code="TP_AUTHORING_PROJECTION_FAILED",
            source_bundle_hash=source_bundle_hash,
            pr_url=None,
        )
    safe_pr_url = (
        projection_entry.pr_url
        if expected_target is not None
        and is_safe_github_pr_url(projection_entry.pr_url, expected_target)
        else None
    )

    if publish_state in SUCCESSFUL_PUBLISH_STATES:
        return _build_result(
            state=TrustPacketAuthoringState.RUNTIME_LOCKED,
            human_message=(
                "A draft PR is ready for review, but runtime import remains locked."
            ),
            next_action="Ask a reviewer to inspect the draft PR in GitHub.",
            issue_code="TP_AUTHORING_RUNTIME_LOCKED",
            source_bundle_hash=source_bundle_hash,
            pr_url=safe_pr_url,
        )

    if publish_state in STALE_PUBLISH_STATES:
        issue_code = PUBLISH_STATE_TO_ISSUE_CODE[publish_state]
        return _build_result_from_catalog(
            state=TrustPacketAuthoringState.STALE_HEAD,
            human_message=(
                "The existing draft PR is stale and needs an exact-head refresh "
                "before safe updates."
            ),
            next_action="Refresh the draft from the latest safe PR head.",
            issue_code=issue_code,
            source_bundle_hash=source_bundle_hash,
            pr_url=safe_pr_url,
        )

    if publish_state in PUBLISH_BLOCKING_STATES:
        issue_code = PUBLISH_STATE_TO_ISSUE_CODE[publish_state]
        if publish_state == GitHubPublishState.PUBLISH_NOT_CONFIGURED:
            human_message = (
                "Draft trust-packet generation succeeded, but the worker has "
                "not been able to publish the PR because "
                "TRUST_PACKET_GITHUB_TOKEN is unset on the trust-packet "
                "worker."
            )
            next_action = (
                "Set TRUST_PACKET_GITHUB_TOKEN on the trust-packet worker, "
                "restart it, and retry this authoring request to publish the "
                "draft PR."
            )
        else:
            human_message = "Draft PR publication is blocked."
            next_action = (
                "Resolve the GitHub publication blocker before retrying publish."
            )
        return _build_result_from_catalog(
            state=TrustPacketAuthoringState.PUBLISH_BLOCKED,
            human_message=human_message,
            next_action=next_action,
            issue_code=issue_code,
            source_bundle_hash=source_bundle_hash,
            pr_url=safe_pr_url,
        )

    return _build_result(
        state=TrustPacketAuthoringState.PROJECTION_FAILED,
        human_message=(
            "A projection status row exists, but it could not be classified safely."
        ),
        next_action="Inspect the stored publish/projection state before retrying.",
        issue_code="TP_AUTHORING_PROJECTION_FAILED",
        source_bundle_hash=source_bundle_hash,
        pr_url=safe_pr_url,
    )


def _build_result(
    *,
    state: TrustPacketAuthoringState,
    human_message: str,
    next_action: str,
    issue_code: str,
    source_bundle_hash: str | None = None,
    run_id: str | None = None,
    selected_candidate_id: str | None = None,
    pr_url: str | None = None,
    projection_url: str | None = None,
    discovery: SlackSkillDiscoveryResult | None = None,
) -> TrustPacketAuthoringResult:
    owner, retryable = _metadata_for_issue(issue_code)
    return TrustPacketAuthoringResult(
        state=state,
        human_message=human_message,
        next_action=next_action,
        issue_code=issue_code,
        retryable=retryable,
        owner=owner,
        run_id=run_id,
        selected_candidate_id=selected_candidate_id,
        source_bundle_hash=source_bundle_hash,
        pr_url=pr_url,
        projection_url=projection_url,
        discovery=discovery,
    )


def _build_result_from_catalog(
    *,
    state: TrustPacketAuthoringState,
    human_message: str,
    next_action: str,
    issue_code: str,
    source_bundle_hash: str | None = None,
    run_id: str | None = None,
    selected_candidate_id: str | None = None,
    pr_url: str | None = None,
    projection_url: str | None = None,
    discovery: SlackSkillDiscoveryResult | None = None,
) -> TrustPacketAuthoringResult:
    spec = get_error_spec(issue_code)
    return TrustPacketAuthoringResult(
        state=state,
        human_message=human_message,
        next_action=next_action,
        issue_code=issue_code,
        retryable=spec.retryable,
        owner=TrustPacketErrorOwner(spec.owner),
        run_id=run_id,
        selected_candidate_id=selected_candidate_id,
        source_bundle_hash=source_bundle_hash,
        pr_url=pr_url,
        projection_url=projection_url,
        discovery=discovery,
    )


def _approved_channel_id(bundle: TrustPacketSlackSourceBundleInput) -> str:
    if bundle.approved_channel_id is not None:
        return bundle.approved_channel_id

    if not bundle.sources:
        raise OnyxError(
            OnyxErrorCode.INVALID_INPUT,
            "TP_AUTHORING_SLACK_SOURCE_BUNDLE_INVALID: slack_source_bundle must "
            "include approved_channel_id or at least one source.",
        )

    return bundle.sources[0].to_identity().channel_id


def _metadata_for_issue(issue_code: str) -> tuple[TrustPacketErrorOwner, bool]:
    if issue_code in CUSTOM_ISSUE_METADATA:
        return CUSTOM_ISSUE_METADATA[issue_code]
    spec = get_error_spec(issue_code)
    return TrustPacketErrorOwner(spec.owner), spec.retryable


def _utc_now() -> datetime:
    return datetime.now(tz=UTC)


__all__ = [
    "AUTHORING_GITHUB_TARGET",
    "DEFAULT_SOURCE_ALLOWED_DATA_POINTS",
    "enforce_trust_packet_authoring_permission",
    "TrustPacketAuthoringService",
    "user_can_author_trust_packet",
]
