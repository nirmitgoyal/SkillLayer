from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from pathlib import Path
from typing import cast
from typing import Literal
from urllib.parse import urlparse
from uuid import UUID

import requests
from fastapi import APIRouter
from fastapi import Depends
from fastapi import Query
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import ValidationError
from sqlalchemy.orm import Session

from onyx.auth.permissions import Permission
from onyx.auth.permissions import require_permission
from onyx.auth.users import current_curator_or_admin_user
from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    enqueue_trust_packet_detection,
)
from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    enqueue_trust_packet_generation,
)
from onyx.background.celery.versioned_apps.client import app as celery_app
from onyx.configs.app_configs import TRUST_PACKET_DEMO_FORCE_REFUND
from onyx.configs.constants import DocumentSource
from onyx.db.connector import fetch_connectors
from onyx.db.engine.sql_engine import get_session
from onyx.db.engine.sql_engine import get_session_with_current_tenant
from onyx.db.github_install import get_github_install
from onyx.db.models import CandidateSkill
from onyx.db.models import TrustPacketGenerationRun
from onyx.db.models import TrustPacketProjectionCache
from onyx.db.models import TrustPacketReviewedImportGate
from onyx.db.models import User
from onyx.db.trust_packet_candidate import apply_candidate_dismissal
from onyx.db.trust_packet_candidate import get_candidate_skill_by_id
from onyx.db.trust_packet_candidate import list_all_candidate_skills
from onyx.db.trust_packet_candidate import reset_candidate_to_detected
from onyx.db.trust_packet_candidate import update_candidate_status
from onyx.db.trust_packet_generation import get_generation_run_by_id
from onyx.db.trust_packet_generation import list_latest_generation_runs
from onyx.db.trust_packet_generation import requeue_terminal_generation_run
from onyx.db.trust_packet_pilot_outcome import get_reviewed_import_gate
from onyx.db.trust_packet_projection import get_latest_projection_cache_entry
from onyx.db.trust_packet_projection import get_projection_cache_entry_by_run_id
from onyx.db.trust_packet_projection import list_latest_projection_cache_entries
from onyx.db.trust_packet_projection import projection_input_from_cache
from onyx.db.trust_packet_projection import TrustPacketProjectionCacheWrite
from onyx.db.trust_packet_projection import upsert_projection_cache_entry
from onyx.db.trust_packet_skill import delete_trust_packet_skill
from onyx.db.trust_packet_source_snapshot import get_approved_source_snapshot_by_hash
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.file_store.file_store import get_default_file_store
from onyx.llm.factory import get_default_llm
from onyx.skills.trust_packet.artifact_store import hydrate_artifact_folder
from onyx.skills.trust_packet.authoring_lifecycle import authoring_artifact_root
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_STRUCTURE_REFERENCE_SLUG
from onyx.skills.trust_packet.auto_pr import bridge_candidate_to_generation
from onyx.skills.trust_packet.business_type_store import get_business_types
from onyx.skills.trust_packet.business_type_store import set_business_types
from onyx.skills.trust_packet.candidate_projection import (
    build_candidate_review_projection,
)
from onyx.skills.trust_packet.candidate_projection import CandidateReviewProjection
from onyx.skills.trust_packet.candidate_state import CandidateDismissReason
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus
from onyx.skills.trust_packet.catalog import BusinessType
from onyx.skills.trust_packet.catalog import catalog_entry_for_slug
from onyx.skills.trust_packet.catalog import catalog_for
from onyx.skills.trust_packet.catalog import CATALOG_VERSION
from onyx.skills.trust_packet.catalog import is_generatable
from onyx.skills.trust_packet.compose import compose_suggestion_floor
from onyx.skills.trust_packet.compose import SuggestionFloor
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.floor_suppression import get_hidden_slugs
from onyx.skills.trust_packet.floor_suppression import hide_slug
from onyx.skills.trust_packet.floor_suppression import unhide_slug
from onyx.skills.trust_packet.github_auth import GITHUB_APP_ID_ENV
from onyx.skills.trust_packet.github_auth import GITHUB_APP_PRIVATE_KEY_ENV
from onyx.skills.trust_packet.github_auth import mint_installation_token
from onyx.skills.trust_packet.github_delete import delete_skill_from_github
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.github_publisher import is_safe_github_pr_url
from onyx.skills.trust_packet.github_publisher import (
    V2_AUTHORING_GITHUB_TARGET as AUTHORING_GITHUB_TARGET,
)
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.playground import PlaygroundRunRequest
from onyx.skills.trust_packet.playground import PlaygroundRunResult
from onyx.skills.trust_packet.playground import run_candidate_playground
from onyx.skills.trust_packet.projection import build_lifecycle_projection
from onyx.skills.trust_packet.projection import build_trust_packet_projection
from onyx.skills.trust_packet.projection import projection_to_index_item
from onyx.skills.trust_packet.projection import projection_with_reviewed_import_gate
from onyx.skills.trust_packet.projection import ProjectionCheckStatus
from onyx.skills.trust_packet.projection import TrustPacketLifecycleProjection
from onyx.skills.trust_packet.projection import TrustPacketLifecycleProjectionInput
from onyx.skills.trust_packet.projection import TrustPacketProjection
from onyx.skills.trust_packet.projection import TrustPacketProjectionInput
from onyx.skills.trust_packet.projection import TrustPacketSkillIndexItem
from onyx.skills.trust_packet.projection import TrustPacketSkillIndexResponse
from onyx.skills.trust_packet.slack_skill_discovery import (
    IndexedSlackSkillDiscoveryService,
)
from onyx.skills.trust_packet.source_preview import resolve_source_preview
from onyx.skills.trust_packet.source_preview import SourcePreview
from onyx.skills.trust_packet.source_preview_token import mint_source_preview_token
from onyx.skills.trust_packet.source_preview_token import MintedSourcePreviewToken
from onyx.skills.trust_packet.source_preview_token import verify_source_preview_token
from onyx.skills.trust_packet.status import ReadinessStatus
from onyx.utils.logger import setup_logger
from shared_configs.contextvars import get_current_tenant_id

router = APIRouter(prefix="/trust-packet")
logger = setup_logger()

PROJECTION_CACHE_TTL_SECONDS = 60
PROJECTION_BUILD_ERROR_DETAIL = "Trust packet projection could not be built"
PROJECTION_INDEX_BUILD_ERROR_COPY = "Trust packet projection could not be built."
GIT_SHA_PATTERN = r"^[a-f0-9]{40}$"
SOURCE_BUNDLE_HASH_PATTERN = re.compile(r"^sha256:[a-f0-9]{64}$")
TRUST_PACKET_SKILL_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
GITHUB_API_TIMEOUT_SECONDS = 10
TRUST_PACKET_CHECK_RUN_NAME = "validate-trust-packet"


@dataclass(frozen=True, slots=True)
class _GitHubProjectionRefreshState:
    pr_head_sha: str | None
    validated_head_sha: str | None
    check_status: ProjectionCheckStatus
    publish_state: GitHubPublishState
    github_unavailable: bool = False


class SourcePreviewTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_ref: str = Field(min_length=1)


class CandidateDismissRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: CandidateDismissReason
    # Reviewer-only audit text. Stored server-side; NEVER echoed back to the
    # client (the response model has no notes field) and never sent to an LLM.
    notes: str | None = Field(default=None, max_length=2000)


class CandidateDismissResponse(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    dismissed_reason: str
    dismissed_at: datetime


@router.get("/skills")
def list_trust_packet_skills(
    db_session: Session = Depends(get_session),
    _: User = Depends(require_permission(Permission.BASIC_ACCESS)),
) -> TrustPacketSkillIndexResponse:
    now = _now()
    tenant_target = _resolve_tenant_github_target(db_session)
    items_by_skill: dict[str, TrustPacketSkillIndexItem] = {}
    item_refreshed_at: dict[str, datetime] = {}

    for row in list_latest_projection_cache_entries(db_session):
        item = _build_index_item_from_cache_row(row, now)
        items_by_skill[item.skill_slug] = item
        item_refreshed_at[item.skill_slug] = item.last_refreshed_at

    for run in list_latest_generation_runs(db_session):
        run_refreshed_at = run.updated_at or run.created_at
        if run_refreshed_at is None:
            continue
        existing_refreshed_at = item_refreshed_at.get(run.skill_slug)
        if (
            existing_refreshed_at is not None
            and existing_refreshed_at >= run_refreshed_at
        ):
            continue
        item = _build_index_item_from_generation_run(run, now, target=tenant_target)
        items_by_skill[item.skill_slug] = item
        item_refreshed_at[item.skill_slug] = item.last_refreshed_at

    return TrustPacketSkillIndexResponse(
        skills=tuple(items_by_skill[skill] for skill in sorted(items_by_skill))
    )


@router.get("/skills/{skill_slug}")
def get_trust_packet_skill(
    skill_slug: str,
    source_bundle_hash: str | None = None,
    run_id: UUID | None = None,
    db_session: Session = Depends(get_session),
    _: User = Depends(require_permission(Permission.BASIC_ACCESS)),
) -> TrustPacketProjection | TrustPacketLifecycleProjection:
    row: TrustPacketProjectionCache | None
    if run_id is not None:
        row = get_projection_cache_entry_by_run_id(db_session, run_id)
        if row is not None and (
            row.skill_slug != skill_slug
            or (
                source_bundle_hash is not None
                and row.source_bundle_hash != source_bundle_hash
            )
        ):
            row = None
        if row is None:
            run = get_generation_run_by_id(db_session, run_id)
            if run is None:
                projection = _build_projection_from_orphaned_authoring_artifacts(
                    db_session=db_session,
                    skill_slug=skill_slug,
                    source_bundle_hash=source_bundle_hash,
                    generation_run_id=run_id,
                    now=_now(),
                )
                if projection is not None:
                    return projection
                raise OnyxError(
                    OnyxErrorCode.NOT_FOUND,
                    "Trust packet projection not found",
                )
            if run.skill_slug != skill_slug:
                raise OnyxError(
                    OnyxErrorCode.NOT_FOUND,
                    "Trust packet projection not found",
                )
            if (
                source_bundle_hash is not None
                and run.source_bundle_hash != source_bundle_hash
            ):
                raise OnyxError(
                    OnyxErrorCode.NOT_FOUND,
                    "Trust packet projection not found",
                )
            row = get_latest_projection_cache_entry(
                db_session,
                skill_slug,
                source_bundle_hash=run.source_bundle_hash,
            )
            if row is not None:
                return _build_detail_projection_from_cache_row(
                    db_session=db_session,
                    row=row,
                    now=_now(),
                )
            projection = _build_projection_from_generation_run_artifacts(
                run,
                _now(),
                target=_resolve_tenant_github_target(db_session),
            )
            if projection is not None:
                return projection
            return build_lifecycle_projection(
                TrustPacketLifecycleProjectionInput(
                    skill_slug=run.skill_slug,
                    source_bundle_hash=run.source_bundle_hash,
                    generation_run_id=run.id,
                    generation_status=TrustPacketGenerationStatus(run.status),
                    terminal_error_code=run.terminal_error_code,
                    terminal_error_message=run.terminal_error_message,
                    last_refreshed_at=run.updated_at,
                    now=_now(),
                    cache_ttl_seconds=PROJECTION_CACHE_TTL_SECONDS,
                )
            )
    else:
        row = get_latest_projection_cache_entry(
            db_session,
            skill_slug,
            source_bundle_hash=source_bundle_hash,
        )
    if row is None:
        projection = _build_projection_from_orphaned_authoring_artifacts(
            db_session=db_session,
            skill_slug=skill_slug,
            source_bundle_hash=source_bundle_hash,
            generation_run_id=None,
            now=_now(),
        )
        if projection is not None:
            return projection
        raise OnyxError(
            OnyxErrorCode.NOT_FOUND,
            "Trust packet projection not found",
        )
    return _build_detail_projection_from_cache_row(
        db_session=db_session,
        row=row,
        now=_now(),
    )


@router.get("/candidates/{candidate_id}")
def get_trust_packet_candidate(
    candidate_id: UUID,
    db_session: Session = Depends(get_session),
    _: User = Depends(current_curator_or_admin_user),
) -> CandidateReviewProjection:
    row = get_candidate_skill_by_id(db_session, candidate_id)
    if row is None:
        raise OnyxError(OnyxErrorCode.NOT_FOUND, "Candidate not found")
    projection = build_candidate_review_projection(
        row,
        now=_now(),
        expected_target=_resolve_install_github_target(db_session),
    )
    return _with_minted_source_tokens(projection, candidate_id=candidate_id)


class TrustPacketCandidateIndexItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    title: str
    skill_slug: str
    skill_summary: str
    confidence: float
    status: CandidateSkillStatus
    readiness: ReadinessStatus
    evidence_count: int
    channel_name: str | None
    detected_at: datetime
    pr_url: str | None
    dismissed: bool


class TrustPacketCandidateIndexResponse(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    candidates: tuple[TrustPacketCandidateIndexItem, ...]


def _candidate_index_item(
    row: CandidateSkill,
    *,
    now: datetime,
    expected_target: GitHubRepoTarget | None,
) -> TrustPacketCandidateIndexItem:
    # Reuse the Phase-14 readiness mapping (stale/blocked/lifecycle) and its
    # safe-PR-URL handling rather than re-deriving them here.
    projection = build_candidate_review_projection(
        row, now=now, expected_target=expected_target
    )
    return TrustPacketCandidateIndexItem(
        id=str(row.id),
        title=row.title,
        skill_slug=row.skill_slug,
        skill_summary=row.skill_summary,
        confidence=row.confidence,
        status=CandidateSkillStatus(row.status),
        readiness=projection.status,
        evidence_count=len(row.evidence_refs or []),
        channel_name=row.channel_name,
        detected_at=row.detected_at,
        pr_url=projection.pr_url,
        dismissed=row.dismissed_at is not None,
    )


@router.get("/candidates")
def list_trust_packet_candidates(
    include_dismissed: bool = False,
    db_session: Session = Depends(get_session),
    _: User = Depends(current_curator_or_admin_user),
) -> TrustPacketCandidateIndexResponse:
    """Every mined candidate for the reviewer surface — all lifecycle states,
    including below-threshold DETECTED and terminal FAILED rows that the
    skills index never surfaces. Dismissed rows are excluded unless
    ``include_dismissed=true``. Ordered newest-first. Read-only."""
    now = _now()
    expected_target = _resolve_install_github_target(db_session)
    rows = list_all_candidate_skills(db_session, include_dismissed=include_dismissed)
    return TrustPacketCandidateIndexResponse(
        candidates=tuple(
            _candidate_index_item(row, now=now, expected_target=expected_target)
            for row in rows
        )
    )


def _generated_skill_slugs(db_session: Session) -> frozenset[str]:
    """Slugs that already produced a generated skill — the reconcile set for the
    read-time compose (T10). A slug is "already generated" when it has a
    projection-cache entry (a generated + projected skill) or a SUCCEEDED
    generation run. Composed from the same two db reads the ``/skills`` index
    uses, so the two surfaces agree on what counts as generated."""
    slugs: set[str] = {
        row.skill_slug for row in list_latest_projection_cache_entries(db_session)
    }
    slugs.update(
        run.skill_slug
        for run in list_latest_generation_runs(db_session)
        if TrustPacketGenerationStatus(run.status)
        is TrustPacketGenerationStatus.SUCCEEDED
    )
    return frozenset(slugs)


class BusinessTypeSelectionResponse(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    business_types: list[BusinessType]


class BusinessTypeSelectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    business_types: list[BusinessType]


@router.get("/business-types")
def get_trust_packet_business_types(
    _: User = Depends(current_curator_or_admin_user),
) -> BusinessTypeSelectionResponse:
    """The current tenant's selected "Suggest Skills" vertical(s) (T6). Readable
    by any curator/admin reviewer; the picker GETs this to render the current
    selection. Empty list means no vertical chosen yet (the floor is blocked)."""
    return BusinessTypeSelectionResponse(business_types=list(get_business_types()))


@router.put("/business-types", response_model=None)
def set_trust_packet_business_types(
    body: BusinessTypeSelectionRequest,
    _: User = Depends(require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)),
) -> BusinessTypeSelectionResponse:
    """Persist the tenant's vertical selection (T6). Full-admin only — choosing a
    vertical changes what the hourly beat path mines (T12), so it is gated above
    the read tier (T20: non-admins see "ask an admin"). The stored selection is
    the deduped union; an empty list clears it and re-blocks the beat path."""
    stored = set_business_types(body.business_types)
    return BusinessTypeSelectionResponse(business_types=list(stored))


@router.get("/suggestions")
def list_trust_packet_suggestions(
    business_types: list[BusinessType] = Query(default_factory=list),
    db_session: Session = Depends(get_session),
    _: User = Depends(current_curator_or_admin_user),
) -> SuggestionFloor:
    """Read-time compose (T3/T10/T15): the deterministic catalog floor for the
    requested vertical(s) reduced against the mined candidate rows and the
    already-generated skill state — one ``SuggestionRow`` per slug. Read-only.

    ``business_types`` come from the "Suggest Skills" vertical picker (mirrors
    the ``/detection/run`` body). When omitted, the floor falls back to the
    tenant's persisted selection (T6) so it agrees with the beat path. An empty
    selection (none passed, none stored) yields an empty floor; the client
    blocks the action until a vertical is chosen. Dismissed candidate rows are
    excluded at the db read; a downstream slug-level catalog-dismissal filter
    (T14) composes around the per-slug reduce without forking it."""
    selected = tuple(business_types) or get_business_types()
    catalog_entries = catalog_for(selected)
    if TRUST_PACKET_DEMO_FORCE_REFUND and all(
        entry.slug != SUPPORTED_STRUCTURE_REFERENCE_SLUG for entry in catalog_entries
    ):
        # DEMO ONLY: the forced refund candidate is written as refund_eligibility,
        # which only the ecommerce catalog owns. Prepend that entry so the grounded
        # refund row renders on the floor for every vertical (e.g. eng_support).
        refund_entry = catalog_entry_for_slug(SUPPORTED_STRUCTURE_REFERENCE_SLUG)
        if refund_entry is not None:
            catalog_entries = (refund_entry, *catalog_entries)
    candidate_rows = list_all_candidate_skills(db_session, include_dismissed=False)
    floor = compose_suggestion_floor(
        catalog_entries=catalog_entries,
        candidate_rows=candidate_rows,
        generated_slugs=_generated_skill_slugs(db_session),
        catalog_version=CATALOG_VERSION,
        suppressed_slugs=get_hidden_slugs(),
    )
    # Discovery mines indexed Slack evidence only: with no Slack connector a
    # sweep is guaranteed empty, so the floor gates "Suggest Skills" on this.
    slack_connected = bool(fetch_connectors(db_session, sources=[DocumentSource.SLACK]))
    return floor.model_copy(update={"slack_connected": slack_connected})


class HiddenSlugsResponse(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    hidden_slugs: list[str]


def _validated_slug(slug: str) -> str:
    candidate = slug.strip()
    if not TRUST_PACKET_SKILL_SLUG_PATTERN.match(candidate):
        raise OnyxError(OnyxErrorCode.INVALID_INPUT, "Invalid skill slug")
    return candidate


@router.post("/suggestions/{slug}/hide", response_model=None)
def hide_trust_packet_suggestion(
    slug: str,
    _: User = Depends(current_curator_or_admin_user),
) -> HiddenSlugsResponse:
    """Hide a catalog slug from the reviewer floor (T14). Per-tenant and
    reversible (see ``/unhide``). Idempotent — hiding an already-hidden slug is a
    no-op. Reviewer-tier action; this only affects floor presentation, never
    approval, generation, or runtime state."""
    hidden = hide_slug(_validated_slug(slug))
    return HiddenSlugsResponse(hidden_slugs=sorted(hidden))


@router.post("/suggestions/{slug}/unhide", response_model=None)
def unhide_trust_packet_suggestion(
    slug: str,
    _: User = Depends(current_curator_or_admin_user),
) -> HiddenSlugsResponse:
    """Un-hide a previously hidden catalog slug (T14 / "Show all"). Idempotent."""
    hidden = unhide_slug(_validated_slug(slug))
    return HiddenSlugsResponse(hidden_slugs=sorted(hidden))


def _candidate_or_404(
    db_session: Session,
    candidate_id: UUID,
) -> CandidateSkill:
    row = get_candidate_skill_by_id(db_session, candidate_id)
    if row is None:
        raise OnyxError(OnyxErrorCode.NOT_FOUND, "Candidate not found")
    return row


def _load_indexed_evidence(
    *,
    db_session: Session,
    user: User,
    document_ids: tuple[str, ...],
) -> tuple[object, ...]:
    """Production loader: indexed Slack evidence via the discovery service's
    ACL-filtered retrieval. Patched in unit tests to stay Vespa-free."""
    return IndexedSlackSkillDiscoveryService().retrieve_indexed_evidence(
        db_session=db_session,
        user=user,
        document_ids=document_ids,
    )


@router.get("/candidates/{candidate_id}/source-preview")
def get_trust_packet_source_preview(
    candidate_id: UUID,
    evidence_ref: str,
    token: str,
    db_session: Session = Depends(get_session),
    _: User = Depends(current_curator_or_admin_user),
) -> SourcePreview:
    verify_source_preview_token(
        token,
        tenant_id=get_current_tenant_id(),
        candidate_id=str(candidate_id),
        evidence_ref=evidence_ref,
        now=_now(),
    )
    candidate = _candidate_or_404(db_session, candidate_id)
    return resolve_source_preview(
        db_session=db_session,
        user=_,
        candidate=candidate,
        evidence_ref=evidence_ref,
        loader=_load_indexed_evidence,
    )


@router.post("/candidates/{candidate_id}/source-preview-token", response_model=None)
def remint_trust_packet_source_preview_token(
    candidate_id: UUID,
    body: SourcePreviewTokenRequest,
    db_session: Session = Depends(get_session),
    _: User = Depends(current_curator_or_admin_user),
) -> MintedSourcePreviewToken:
    candidate = _candidate_or_404(db_session, candidate_id)
    refs = {
        str((ref or {}).get("document_id") or "").strip()
        for ref in (candidate.evidence_refs or [])
    }
    if body.evidence_ref.strip() not in refs:
        raise OnyxError(
            OnyxErrorCode.UNAUTHORIZED,
            "Evidence reference is not cited by this candidate",
        )
    return mint_source_preview_token(
        tenant_id=get_current_tenant_id(),
        candidate_id=str(candidate_id),
        evidence_ref=body.evidence_ref.strip(),
        now=_now(),
    )


def _evidence_texts_for_run(evidence: tuple[object, ...]) -> tuple[str, ...]:
    """Flatten loaded approved Slack evidence into plain text for the grounded
    run. ``_SlackEvidenceDocument`` from the discovery service exposes the
    rendered text on ``.content`` (verified against the retrieval return type
    in ``slack_skill_discovery.py``)."""
    texts: list[str] = []
    for item in evidence:
        text = getattr(item, "content", None)
        if text is None:
            text = getattr(item, "text", None)
        if text is not None and text:
            texts.append(str(text))
    return tuple(texts)


@router.post("/candidates/{candidate_id}/play", response_model=None)
def run_trust_packet_candidate_playground(
    candidate_id: UUID,
    body: PlaygroundRunRequest,
    db_session: Session = Depends(get_session),
    user: User = Depends(current_curator_or_admin_user),
) -> PlaygroundRunResult:
    """Read-only grounded run. Scoped to tenant_id (schema search-path) +
    candidate_id. Cannot mutate state, open a PR, or dispatch a credential:
    it never commits and never constructs a publisher/credential provider."""
    candidate = _candidate_or_404(db_session, candidate_id)
    document_ids = tuple(
        str(ref["document_id"])
        for ref in (candidate.evidence_refs or [])
        if isinstance(ref, dict) and ref.get("document_id")
    )
    evidence = _load_indexed_evidence(
        db_session=db_session, user=user, document_ids=document_ids
    )
    return run_candidate_playground(
        candidate=candidate,
        request=body,
        evidence_texts=_evidence_texts_for_run(evidence),
        llm=get_default_llm(),
    )


@router.post("/candidates/{candidate_id}/dismiss", response_model=None)
def dismiss_trust_packet_candidate(
    candidate_id: UUID,
    body: CandidateDismissRequest,
    db_session: Session = Depends(get_session),
    user: User = Depends(current_curator_or_admin_user),
) -> CandidateDismissResponse:
    candidate = _candidate_or_404(db_session, candidate_id)
    now = _now()
    apply_candidate_dismissal(
        db_session,
        candidate=candidate,
        reason=body.reason,
        notes=body.notes,
        dismissed_by=user.email or str(user.id),
        now=now,
    )
    db_session.commit()
    return CandidateDismissResponse(
        id=str(candidate_id),
        dismissed_reason=body.reason.value,
        dismissed_at=now,
    )


class TrustPacketCandidateGenerateResponse(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str
    status: CandidateSkillStatus
    generation_run_id: str


# States a candidate can be promoted from: the two rank-0 entry states. FAILED
# is handled separately (RESET then bridge in the same request).
_GENERATABLE_ENTRY_STATES = (
    CandidateSkillStatus.DETECTED,
    CandidateSkillStatus.DRIFT_DETECTED,
)


@router.post("/candidates/{candidate_id}/generate", response_model=None)
def generate_trust_packet_candidate(
    candidate_id: UUID,
    db_session: Session = Depends(get_session),
    user: User = Depends(current_curator_or_admin_user),
) -> TrustPacketCandidateGenerateResponse:
    """Manually promote a candidate into generation, bypassing the auto-PR
    confidence gate. DETECTED/DRIFT_DETECTED bridge directly; FAILED is RESET to
    DETECTED (task-19 transition) and bridged in the same request (retry).
    In-flight, opened, or dismissed candidates are rejected. Evidence is
    re-resolved server-side by ``bridge_candidate_to_generation`` — client
    candidate metadata is never trusted as approval evidence."""
    candidate = _candidate_or_404(db_session, candidate_id)

    # T11: server-side spec-only guardrail. A slug that maps to an action skill
    # (or an unsupported structure) is reviewable-only and must never be bridged
    # to generation, regardless of its lifecycle state. Slugs not in any catalog
    # (legacy/free-form) fall through to the existing state checks unchanged.
    entry = catalog_entry_for_slug(candidate.skill_slug)
    if entry is not None and not is_generatable(entry):
        raise onyx_error_for("TP_CANDIDATE_SPEC_ONLY")

    if candidate.dismissed_at is not None:
        raise onyx_error_for("TP_CANDIDATE_NOT_GENERATABLE")

    now = _now()
    status = CandidateSkillStatus(candidate.status)
    is_failed_retry = status == CandidateSkillStatus.FAILED
    if is_failed_retry:
        reset_candidate_to_detected(db_session, candidate=candidate, now=now)
        status = CandidateSkillStatus(candidate.status)
    if status not in _GENERATABLE_ENTRY_STATES:
        raise onyx_error_for("TP_CANDIDATE_NOT_GENERATABLE")

    tenant_id = get_current_tenant_id()

    def _enqueue_generation(run_id: UUID) -> None:
        enqueue_trust_packet_generation(celery_app, run_id, tenant_id)

    try:
        run_id = bridge_candidate_to_generation(
            db_session,
            candidate=candidate,
            user=user,
            discovery_service=IndexedSlackSkillDiscoveryService(),
            actor=user.email or str(user.id),
            now=now,
            enqueue_generation=_enqueue_generation,
        )
    except OnyxError:
        # Already-canonical trust-packet errors (e.g. TP_SOURCE_* from
        # re-resolution) carry their own code/detail — surface as-is.
        raise
    except (ValueError, ValidationError):
        # bridge raises bare ValueError (no channel) / ValidationError (malformed
        # stored payload) and propagates re-resolution failures. Convert to the
        # canonical {error_code, detail} shape instead of a raw 500.
        db_session.rollback()
        raise onyx_error_for("TP_CANDIDATE_EVIDENCE_UNRESOLVED")

    # FAILED retry re-resolves unchanged evidence → identical idempotency key →
    # create_generation_run returns the prior *terminal* run untouched, which the
    # Celery task can never re-claim (silent no-op). Reset it back to QUEUED and
    # re-enqueue so the retry actually regenerates. Idempotent for fresh runs
    # (a brand-new QUEUED run is left untouched).
    if is_failed_retry:
        requeue_terminal_generation_run(db_session=db_session, run_id=run_id, now=now)
        _enqueue_generation(run_id)

    update_candidate_status(
        db_session,
        candidate=candidate,
        requested_status=CandidateSkillStatus.PENDING_GENERATION,
        now=now,
        generation_run_id=run_id,
    )
    db_session.commit()
    return TrustPacketCandidateGenerateResponse(
        candidate_id=str(candidate_id),
        status=CandidateSkillStatus.PENDING_GENERATION,
        generation_run_id=str(run_id),
    )


def _with_minted_source_tokens(
    projection: CandidateReviewProjection,
    *,
    candidate_id: UUID,
) -> CandidateReviewProjection:
    tenant_id = get_current_tenant_id()
    now = _now()
    sources = tuple(
        source.model_copy(
            update=_minted_token_fields(
                tenant_id=tenant_id,
                candidate_id=candidate_id,
                evidence_ref=source.evidence_ref,
                now=now,
            )
        )
        for source in projection.sources
    )
    return projection.model_copy(update={"sources": sources})


def _minted_token_fields(
    *,
    tenant_id: str,
    candidate_id: UUID,
    evidence_ref: str,
    now: datetime,
) -> dict[str, object]:
    minted = mint_source_preview_token(
        tenant_id=tenant_id,
        candidate_id=str(candidate_id),
        evidence_ref=evidence_ref,
        now=now,
    )
    return {
        "preview_token": minted.token,
        "preview_token_expires_at": minted.expires_at,
    }


@router.delete("/skills/{skill_slug}")
def delete_trust_packet_skill_route(
    skill_slug: str,
    db_session: Session = Depends(get_session),
    _: User = Depends(current_curator_or_admin_user),
) -> None:
    # Remove the GitHub side FIRST (close PRs, delete the merged folder, clean
    # up branches). On failure this raises and the DB rows are left intact so
    # the reviewer can retry. Deliberate, user-requested exception to the
    # reviewer-only-surface guardrail, scoped to deletion. See github_delete.
    delete_skill_from_github(db_session, skill_slug=skill_slug)
    deleted = delete_trust_packet_skill(db_session, skill_slug=skill_slug)
    if not deleted.deleted_any:
        raise OnyxError(OnyxErrorCode.NOT_FOUND, "Trust packet skill not found")
    db_session.commit()


class TrustPacketDetectionRunRequest(BaseModel):
    mode: Literal["full", "incremental"] = "full"
    reasoning_effort: Literal["low", "medium", "high"] | None = None
    # Catalog vertical(s) selected in the "Suggest Skills" UI. When non-empty the
    # run is catalog-fill mode (the miner is constrained to the catalog for these
    # verticals); omitted/empty keeps the legacy open-ended sweep. The client
    # mirrors BusinessType in suggestionFloor.interfaces.ts and blocks the button
    # until a vertical is chosen, so the empty case is the legacy/drift path.
    business_types: list[BusinessType] | None = None


class TrustPacketDetectionRunResponse(BaseModel):
    enqueued: bool
    tenant_id: str
    mode: Literal["full", "incremental"]


@router.post("/detection/run", response_model=None)
def run_trust_packet_detection_route(
    body: TrustPacketDetectionRunRequest | None = None,
    _: User = Depends(current_curator_or_admin_user),
) -> TrustPacketDetectionRunResponse:
    """Manually fire the per-tenant detection + auto-PR cycle that normally runs
    hourly. The "Suggest Skills" button requests a full corpus sweep by default;
    pass {"mode": "incremental"} for a cheap recent-only pass. The cycle reads
    only server-approved indexed evidence — no client metadata enters here."""
    resolved_body = body or TrustPacketDetectionRunRequest()
    tenant_id = get_current_tenant_id()
    # Pass the catalog vertical(s) as their string values across the Celery
    # boundary; the task re-parses them into BusinessType. Empty/None -> legacy.
    business_type_values = (
        [business_type.value for business_type in resolved_body.business_types]
        if resolved_body.business_types
        else None
    )
    enqueue_trust_packet_detection(
        app=celery_app,
        tenant_id=tenant_id,
        mode=resolved_body.mode,
        reasoning_effort=resolved_body.reasoning_effort,
        business_types=business_type_values,
    )
    return TrustPacketDetectionRunResponse(
        enqueued=True, tenant_id=tenant_id, mode=resolved_body.mode
    )


def _build_projection_from_cache_row(
    row: TrustPacketProjectionCache,
    now: datetime,
    *,
    db_session: Session | None = None,
) -> TrustPacketProjection:
    try:
        target = GitHubRepoTarget(
            owner=row.github_target_owner,
            repo=row.github_target_repo,
        )
        projection_input = projection_input_from_cache(
            row,
            target=target,
            now=now,
            cache_ttl_seconds=PROJECTION_CACHE_TTL_SECONDS,
        )
        # Generation writes the artifact folder to the worker dyno's ephemeral
        # disk; this web dyno has its own. Rehydrate from shared storage before
        # reading the packet so succeeded runs don't 500 with FileNotFoundError.
        if projection_input.generation_status is TrustPacketGenerationStatus.SUCCEEDED:
            hydrate_artifact_folder(
                projection_input.artifact_root,
                file_store=get_default_file_store(),
            )
        projection = build_trust_packet_projection(projection_input)
        if (
            row.skill_slug != projection.skill_slug
            or row.source_bundle_hash != projection.source_bundle_hash
        ):
            raise ValueError("Projection cache metadata does not match artifact packet")
        if db_session is not None:
            gate = get_reviewed_import_gate(
                db_session,
                skill_slug=row.skill_slug,
                source_bundle_hash=row.source_bundle_hash,
            )
            if gate is not None and _gate_matches_projection_row(row, gate):
                projection = projection_with_reviewed_import_gate(
                    projection,
                    runtime_gate_id=gate.id,
                )
        return projection
    except OnyxError:
        raise
    except Exception as exc:
        logger.exception(
            "Failed to build trust-packet projection for skill_slug=%s row_id=%s",
            row.skill_slug,
            row.id,
        )
        raise OnyxError(
            OnyxErrorCode.INVALID_INPUT,
            PROJECTION_BUILD_ERROR_DETAIL,
        ) from exc


def _build_detail_projection_from_cache_row(
    *,
    db_session: Session,
    row: TrustPacketProjectionCache,
    now: datetime,
) -> TrustPacketProjection:
    refreshed_row = _refresh_stale_projection_cache_row(
        db_session=db_session,
        row=row,
        now=now,
    )
    return _build_projection_from_cache_row(
        refreshed_row,
        now,
        db_session=db_session,
    )


def _refresh_stale_projection_cache_row(
    *,
    db_session: Session,
    row: TrustPacketProjectionCache,
    now: datetime,
) -> TrustPacketProjectionCache:
    if row.generation_run_id is None or not _projection_cache_is_stale(row, now):
        return row

    refreshed_state = _fetch_github_projection_refresh_state(row)
    if refreshed_state is None:
        return row

    return upsert_projection_cache_entry(
        db_session,
        TrustPacketProjectionCacheWrite(
            generation_run_id=row.generation_run_id,
            skill_slug=row.skill_slug,
            source_bundle_hash=row.source_bundle_hash,
            artifact_root=row.artifact_root,
            github_target_owner=row.github_target_owner,
            github_target_repo=row.github_target_repo,
            pr_url=row.pr_url,
            pr_head_sha=refreshed_state.pr_head_sha,
            validated_head_sha=refreshed_state.validated_head_sha,
            check_status=refreshed_state.check_status,
            publish_state=refreshed_state.publish_state,
            generation_status=(
                TrustPacketGenerationStatus(row.generation_status)
                if row.generation_status is not None
                else None
            ),
            last_refreshed_at=now,
            github_unavailable=refreshed_state.github_unavailable,
        ),
        now=now,
    )


def _projection_cache_is_stale(
    row: TrustPacketProjectionCache,
    now: datetime,
) -> bool:
    return (
        row.last_refreshed_at + timedelta(seconds=PROJECTION_CACHE_TTL_SECONDS) <= now
    )


def _fetch_github_projection_refresh_state(
    row: TrustPacketProjectionCache,
) -> _GitHubProjectionRefreshState | None:
    # Resolve the tenant install row and mint a fresh installation token via
    # the same seam as the publisher (D-03). Unconfigured => refresh
    # unavailable (None), never a bare 500.
    app_id = os.environ.get(GITHUB_APP_ID_ENV)
    pem = os.environ.get(GITHUB_APP_PRIVATE_KEY_ENV)
    if not app_id or not pem:
        return None

    with get_session_with_current_tenant() as db_session:
        install = get_github_install(db_session)
    if install is None:
        return None

    try:
        token = mint_installation_token(
            app_pem=pem, installation_id=install.installation_id
        )
    except OnyxError:
        # Mint failure (revoked install, bad PEM, token-endpoint 5xx, network
        # blip) must degrade gracefully on this read path — never a bare 500.
        # Mirror the requests.* handling below: refresh unavailable => None.
        logger.warning(
            "Failed to mint GitHub installation token while refreshing "
            "projection state for skill_slug=%s row_id=%s",
            row.skill_slug,
            row.id,
        )
        return None

    target = GitHubRepoTarget(
        owner=row.github_target_owner,
        repo=row.github_target_repo,
    )
    pr_number = _safe_pr_number_from_url(row.pr_url, target)
    if pr_number is None:
        return _GitHubProjectionRefreshState(
            pr_head_sha=row.pr_head_sha,
            validated_head_sha=row.validated_head_sha,
            check_status=ProjectionCheckStatus(row.check_status),
            publish_state=GitHubPublishState.UNSAFE_PR_URL,
        )

    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
    }
    repo_api_root = f"https://api.github.com/repos/{target.owner}/{target.repo}"
    try:
        pr_response = requests.get(
            f"{repo_api_root}/pulls/{pr_number}",
            headers=headers,
            timeout=GITHUB_API_TIMEOUT_SECONDS,
        )
        if not pr_response.ok:
            return _GitHubProjectionRefreshState(
                pr_head_sha=row.pr_head_sha,
                validated_head_sha=row.validated_head_sha,
                check_status=ProjectionCheckStatus.UNAVAILABLE,
                publish_state=GitHubPublishState.PR_INACCESSIBLE,
                github_unavailable=True,
            )
        pr_payload = pr_response.json()
        head_sha = _string_at_path(pr_payload, ("head", "sha"))
        if not head_sha:
            return None

        check_runs_response = requests.get(
            f"{repo_api_root}/commits/{head_sha}/check-runs",
            headers=headers,
            timeout=GITHUB_API_TIMEOUT_SECONDS,
        )
    except requests.Timeout:
        logger.exception(
            "Timed out refreshing GitHub projection state for skill_slug=%s row_id=%s pr_url=%s",
            row.skill_slug,
            row.id,
            row.pr_url,
        )
        return None
    except requests.ConnectionError:
        logger.exception(
            "Connection error refreshing GitHub projection state for skill_slug=%s row_id=%s pr_url=%s",
            row.skill_slug,
            row.id,
            row.pr_url,
        )
        return None
    except requests.RequestException:
        logger.exception(
            "Failed to refresh GitHub projection state for skill_slug=%s row_id=%s pr_url=%s",
            row.skill_slug,
            row.id,
            row.pr_url,
        )
        return None

    publish_state = _publish_state_from_github_pull(pr_payload)
    if not check_runs_response.ok:
        return _GitHubProjectionRefreshState(
            pr_head_sha=head_sha,
            validated_head_sha=None,
            check_status=ProjectionCheckStatus.UNAVAILABLE,
            publish_state=publish_state,
            github_unavailable=True,
        )

    check_status, validated_head_sha = _check_status_from_github_check_runs(
        check_runs_response.json(),
        head_sha=head_sha,
    )
    return _GitHubProjectionRefreshState(
        pr_head_sha=head_sha,
        validated_head_sha=validated_head_sha,
        check_status=check_status,
        publish_state=publish_state,
    )


def _safe_pr_number_from_url(
    pr_url: str | None,
    target: GitHubRepoTarget,
) -> int | None:
    if not is_safe_github_pr_url(pr_url, target):
        return None
    if pr_url is None:
        return None
    path_tail = urlparse(pr_url).path.rsplit("/", maxsplit=1)[-1]
    try:
        return int(path_tail)
    except ValueError:
        return None


def _publish_state_from_github_pull(payload: dict[str, object]) -> GitHubPublishState:
    merged = payload.get("merged")
    state = payload.get("state")
    if merged is True:
        return GitHubPublishState.PR_MERGED
    if state == "closed":
        return GitHubPublishState.PR_CLOSED
    return GitHubPublishState.UPDATED


def _check_status_from_github_check_runs(
    payload: dict[str, object],
    *,
    head_sha: str,
) -> tuple[ProjectionCheckStatus, str | None]:
    check_runs = payload.get("check_runs")
    if not isinstance(check_runs, list):
        return ProjectionCheckStatus.UNAVAILABLE, None

    matching_runs: list[dict[str, object]] = []
    for run in check_runs:
        if not isinstance(run, dict):
            continue
        run_payload = cast(dict[str, object], run)
        if run_payload.get("name") == TRUST_PACKET_CHECK_RUN_NAME:
            matching_runs.append(run_payload)
    if not matching_runs:
        return ProjectionCheckStatus.PENDING, None

    latest_run = max(
        matching_runs,
        key=lambda run: (
            str(run.get("completed_at") or ""),
            str(run.get("started_at") or ""),
            int(run.get("id") or 0),
        ),
    )
    status = latest_run.get("status")
    conclusion = latest_run.get("conclusion")
    if status != "completed":
        return ProjectionCheckStatus.PENDING, None
    if conclusion == "success":
        return ProjectionCheckStatus.PASSED, head_sha
    return ProjectionCheckStatus.FAILED, head_sha


def _string_at_path(
    payload: dict[str, object],
    path: tuple[str, ...],
) -> str | None:
    value: object = payload
    for key in path:
        if not isinstance(value, dict):
            return None
        value = cast(dict[str, object], value).get(key)
    return value if isinstance(value, str) and value.strip() else None


def _resolve_install_github_target(db_session: Session) -> GitHubRepoTarget | None:
    """Resolve the active tenant's GitHub target from the install row, or None
    when the App isn't installed yet. Used by the candidate projection where a
    missing install must gate the PR URL (no vendor fallback) — mirrors the
    reviewed-import / auto-PR trust-authority paths."""
    install = get_github_install(db_session)
    if install is None:
        return None
    return GitHubRepoTarget(owner=install.target_owner, repo=install.target_repo)


def _resolve_tenant_github_target(db_session: Session) -> GitHubRepoTarget:
    """Resolve the active tenant's GitHub target from the install row, falling
    back to the vendor constant when the App isn't installed yet. Used to keep
    artifact-root projections (skill-directory link, PR-URL safety) pointed at
    the tenant's repo rather than the vendor constant."""
    return _resolve_install_github_target(db_session) or AUTHORING_GITHUB_TARGET


def _build_projection_from_generation_run_artifacts(
    run: TrustPacketGenerationRun,
    now: datetime,
    *,
    target: GitHubRepoTarget,
) -> TrustPacketProjection | None:
    if TrustPacketGenerationStatus(run.status) != TrustPacketGenerationStatus.SUCCEEDED:
        return None
    last_refreshed_at = run.updated_at or run.created_at or now
    return _build_projection_from_artifact_root(
        artifact_root=Path(run.artifact_root),
        target=target,
        expected_skill_slug=run.skill_slug,
        expected_source_bundle_hash=run.source_bundle_hash,
        generation_run_id=run.id,
        last_refreshed_at=last_refreshed_at,
        now=now,
        log_context=f"generation run skill_slug={run.skill_slug} run_id={run.id}",
    )


def _build_projection_from_orphaned_authoring_artifacts(
    *,
    db_session: Session,
    skill_slug: str,
    source_bundle_hash: str | None,
    generation_run_id: UUID | None,
    now: datetime,
) -> TrustPacketProjection | None:
    if source_bundle_hash is None or not _can_lookup_authoring_artifact(
        skill_slug=skill_slug,
        source_bundle_hash=source_bundle_hash,
    ):
        return None

    source_snapshot = get_approved_source_snapshot_by_hash(
        db_session,
        skill_slug=skill_slug,
        source_bundle_hash=source_bundle_hash,
    )
    if source_snapshot is None:
        return None

    artifact_root = authoring_artifact_root(
        skill_slug=skill_slug,
        source_bundle_hash=source_bundle_hash,
    )
    return _build_projection_from_artifact_root(
        artifact_root=artifact_root,
        target=_resolve_tenant_github_target(db_session),
        expected_skill_slug=skill_slug,
        expected_source_bundle_hash=source_bundle_hash,
        generation_run_id=generation_run_id,
        last_refreshed_at=now,
        now=now,
        log_context=(
            "orphaned authoring artifact "
            f"skill_slug={skill_slug} source_bundle_hash={source_bundle_hash}"
        ),
    )


def _can_lookup_authoring_artifact(
    *,
    skill_slug: str,
    source_bundle_hash: str,
) -> bool:
    return (
        TRUST_PACKET_SKILL_SLUG_PATTERN.fullmatch(skill_slug) is not None
        and SOURCE_BUNDLE_HASH_PATTERN.fullmatch(source_bundle_hash) is not None
    )


def _build_projection_from_artifact_root(
    *,
    artifact_root: Path,
    target: GitHubRepoTarget,
    expected_skill_slug: str,
    expected_source_bundle_hash: str,
    generation_run_id: UUID | None,
    last_refreshed_at: datetime,
    now: datetime,
    log_context: str,
) -> TrustPacketProjection | None:
    # These paths only run for SUCCEEDED artifacts; rehydrate from shared storage
    # so a web dyno that never held the generated folder locally can still read it
    # instead of silently treating the skill as not-yet-generated.
    hydrate_artifact_folder(artifact_root, file_store=get_default_file_store())
    if not (artifact_root / "trust_packet.json").is_file():
        return None
    try:
        projection = build_trust_packet_projection(
            TrustPacketProjectionInput(
                artifact_root=artifact_root,
                target=target,
                pr_url=None,
                pr_head_sha=None,
                validated_head_sha=None,
                check_status=ProjectionCheckStatus.UNAVAILABLE,
                publish_state=GitHubPublishState.UNSAFE_PR_URL,
                generation_status=TrustPacketGenerationStatus.SUCCEEDED,
                generation_run_id=generation_run_id,
                last_refreshed_at=last_refreshed_at,
                now=now,
                cache_ttl_seconds=PROJECTION_CACHE_TTL_SECONDS,
                github_unavailable=True,
            )
        )
        if (
            expected_skill_slug != projection.skill_slug
            or expected_source_bundle_hash != projection.source_bundle_hash
        ):
            return None
        return projection
    except (OSError, ValueError, ValidationError):
        logger.exception(
            "Failed to build trust-packet projection from %s",
            log_context,
        )
        return None
    except Exception:
        logger.exception(
            "Unexpected error building trust-packet projection from %s",
            log_context,
        )
        raise


def _gate_matches_projection_row(
    row: TrustPacketProjectionCache,
    gate: TrustPacketReviewedImportGate,
) -> bool:
    outcome = gate.pilot_outcome
    return (
        gate.skill_slug == row.skill_slug
        and gate.source_bundle_hash == row.source_bundle_hash
        and row.pr_url is not None
        and outcome.pr_url == row.pr_url
        and outcome.pr_head_sha == row.pr_head_sha
        and outcome.validated_head_sha == row.validated_head_sha
        and outcome.check_status == row.check_status
    )


def _build_index_item_from_cache_row(
    row: TrustPacketProjectionCache,
    now: datetime,
) -> TrustPacketSkillIndexItem:
    try:
        return projection_to_index_item(
            _build_projection_from_cache_row(row, now, db_session=None)
        )
    except Exception:
        logger.exception(
            "Failed to build trust-packet projection index item for skill_slug=%s row_id=%s",
            row.skill_slug,
            row.id,
        )
        return TrustPacketSkillIndexItem(
            skill_slug=row.skill_slug,
            source_bundle_hash=row.source_bundle_hash,
            run_id=row.generation_run_id,
            readiness=ReadinessStatus.VALIDATION_FAILED,
            pr_url=_safe_pr_url_from_cache_row(row),
            last_refreshed_at=row.last_refreshed_at,
            stale_after=row.last_refreshed_at
            + timedelta(seconds=PROJECTION_CACHE_TTL_SECONDS),
            blocker_count=1,
            ui_copy=PROJECTION_INDEX_BUILD_ERROR_COPY,
        )


def _build_index_item_from_generation_run(
    row: TrustPacketGenerationRun,
    now: datetime,
    *,
    target: GitHubRepoTarget,
) -> TrustPacketSkillIndexItem:
    projection = _build_projection_from_generation_run_artifacts(
        row, now, target=target
    )
    if projection is not None:
        return projection_to_index_item(projection)

    refreshed_at = row.updated_at or row.created_at
    lifecycle_projection = build_lifecycle_projection(
        TrustPacketLifecycleProjectionInput(
            skill_slug=row.skill_slug,
            source_bundle_hash=row.source_bundle_hash,
            generation_run_id=row.id,
            generation_status=TrustPacketGenerationStatus(row.status),
            terminal_error_code=row.terminal_error_code,
            terminal_error_message=row.terminal_error_message,
            last_refreshed_at=refreshed_at,
            now=now,
            cache_ttl_seconds=PROJECTION_CACHE_TTL_SECONDS,
        )
    )
    return TrustPacketSkillIndexItem(
        skill_slug=lifecycle_projection.skill_slug,
        source_bundle_hash=lifecycle_projection.source_bundle_hash,
        run_id=lifecycle_projection.run_id,
        readiness=lifecycle_projection.readiness,
        pr_url=lifecycle_projection.pr_url,
        last_refreshed_at=lifecycle_projection.last_refreshed_at,
        stale_after=lifecycle_projection.stale_after,
        blocker_count=len(lifecycle_projection.ready_blockers),
        ui_copy=lifecycle_projection.ui_copy,
    )


def _safe_pr_url_from_cache_row(row: TrustPacketProjectionCache) -> str | None:
    try:
        target = GitHubRepoTarget(
            owner=row.github_target_owner,
            repo=row.github_target_repo,
        )
    except Exception:
        return None
    if is_safe_github_pr_url(row.pr_url, target):
        return row.pr_url
    return None


def _now() -> datetime:
    return datetime.now(timezone.utc)
