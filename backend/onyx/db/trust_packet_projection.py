from __future__ import annotations

from datetime import datetime
from pathlib import Path
from uuid import UUID
from uuid import uuid4

from pydantic import AwareDatetime
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from sqlalchemy import and_
from sqlalchemy import func
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import aliased
from sqlalchemy.orm import Session

from onyx.db.models import TrustPacketProjectionCache
from onyx.skills.trust_packet.github_publisher import GitHubPublishRequest
from onyx.skills.trust_packet.github_publisher import GitHubPublishResult
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.github_publisher import is_safe_github_pr_url
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.projection import ProjectionCheckStatus
from onyx.skills.trust_packet.projection import TrustPacketProjectionInput


class TrustPacketProjectionCacheWrite(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    generation_run_id: UUID
    skill_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    source_bundle_hash: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    artifact_root: str = Field(min_length=1)
    github_target_owner: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")
    github_target_repo: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")
    pr_url: str | None = None
    pr_head_sha: str | None = None
    validated_head_sha: str | None = None
    check_status: ProjectionCheckStatus
    publish_state: GitHubPublishState
    generation_status: TrustPacketGenerationStatus | None = None
    last_refreshed_at: AwareDatetime
    github_unavailable: bool = False


def projection_cache_write_from_publish_result(
    request: GitHubPublishRequest,
    result: GitHubPublishResult,
    *,
    generation_run_id: UUID,
    now: datetime,
) -> TrustPacketProjectionCacheWrite:
    _require_aware_datetime(now, field_name="now")
    safe_pr_url = (
        result.pr_url if is_safe_github_pr_url(result.pr_url, request.target) else None
    )
    return TrustPacketProjectionCacheWrite(
        generation_run_id=generation_run_id,
        skill_slug=request.skill_slug,
        source_bundle_hash=request.source_bundle_hash,
        artifact_root=request.artifact_root.as_posix(),
        github_target_owner=request.target.owner,
        github_target_repo=request.target.repo,
        pr_url=safe_pr_url,
        pr_head_sha=result.head_sha,
        validated_head_sha=None,
        check_status=_check_status_from_publish_state(result.state),
        publish_state=result.state,
        generation_status=TrustPacketGenerationStatus.SUCCEEDED,
        last_refreshed_at=now,
        github_unavailable=_github_unavailable_from_publish_state(result.state),
    )


def upsert_projection_cache_from_publish_result(
    db_session: Session,
    request: GitHubPublishRequest,
    result: GitHubPublishResult,
    *,
    generation_run_id: UUID,
    now: datetime,
) -> TrustPacketProjectionCache:
    return upsert_projection_cache_entry(
        db_session,
        projection_cache_write_from_publish_result(
            request,
            result,
            generation_run_id=generation_run_id,
            now=now,
        ),
        now=now,
    )


def upsert_projection_cache_entry(
    db_session: Session,
    entry: TrustPacketProjectionCacheWrite,
    *,
    now: datetime,
) -> TrustPacketProjectionCache:
    _require_aware_datetime(now, field_name="now")
    _require_not_future_datetime(
        entry.last_refreshed_at,
        now=now,
        field_name="last_refreshed_at",
    )
    generation_status = (
        entry.generation_status.value if entry.generation_status is not None else None
    )
    values = {
        "id": uuid4(),
        "generation_run_id": entry.generation_run_id,
        "skill_slug": entry.skill_slug,
        "source_bundle_hash": entry.source_bundle_hash,
        "artifact_root": entry.artifact_root,
        "github_target_owner": entry.github_target_owner,
        "github_target_repo": entry.github_target_repo,
        "pr_url": entry.pr_url,
        "pr_head_sha": entry.pr_head_sha,
        "validated_head_sha": entry.validated_head_sha,
        "check_status": entry.check_status.value,
        "publish_state": entry.publish_state.value,
        "generation_status": generation_status,
        "github_unavailable": entry.github_unavailable,
        "last_refreshed_at": entry.last_refreshed_at,
        "updated_at": now,
    }
    insert_stmt = insert(TrustPacketProjectionCache).values(**values)
    stmt = insert_stmt.on_conflict_do_update(
        constraint="uq_trust_packet_projection_cache_skill_source_run",
        set_={
            "generation_run_id": values["generation_run_id"],
            "artifact_root": values["artifact_root"],
            "github_target_owner": values["github_target_owner"],
            "github_target_repo": values["github_target_repo"],
            "pr_url": values["pr_url"],
            "pr_head_sha": values["pr_head_sha"],
            "validated_head_sha": values["validated_head_sha"],
            "check_status": values["check_status"],
            "publish_state": values["publish_state"],
            "generation_status": values["generation_status"],
            "github_unavailable": values["github_unavailable"],
            "last_refreshed_at": values["last_refreshed_at"],
            "updated_at": values["updated_at"],
        },
        where=or_(
            TrustPacketProjectionCache.last_refreshed_at > values["updated_at"],
            TrustPacketProjectionCache.last_refreshed_at
            < insert_stmt.excluded.last_refreshed_at,
            and_(
                TrustPacketProjectionCache.last_refreshed_at
                == insert_stmt.excluded.last_refreshed_at,
                TrustPacketProjectionCache.updated_at < insert_stmt.excluded.updated_at,
            ),
        ),
    ).returning(TrustPacketProjectionCache.id)
    row_id = db_session.scalar(stmt)
    db_session.commit()
    if row_id is None:
        refreshed = _get_projection_cache_entry_by_skill_source(
            db_session,
            entry.skill_slug,
            entry.source_bundle_hash,
        )
    else:
        refreshed = _get_projection_cache_entry_by_id(db_session, row_id)
    if refreshed is None:
        raise ValueError("Projection cache row was not found after upsert")
    return refreshed


def get_latest_projection_cache_entry(
    db_session: Session,
    skill_slug: str,
    *,
    source_bundle_hash: str | None = None,
) -> TrustPacketProjectionCache | None:
    stmt = select(TrustPacketProjectionCache).where(
        TrustPacketProjectionCache.skill_slug == skill_slug
    )
    if source_bundle_hash is not None:
        stmt = stmt.where(
            TrustPacketProjectionCache.source_bundle_hash == source_bundle_hash
        )
    stmt = stmt.order_by(
        TrustPacketProjectionCache.last_refreshed_at.desc(),
        TrustPacketProjectionCache.updated_at.desc(),
        TrustPacketProjectionCache.id.desc(),
    ).limit(1)
    return db_session.scalar(stmt)


def get_projection_cache_entry_by_skill_source(
    db_session: Session,
    *,
    skill_slug: str,
    source_bundle_hash: str,
) -> TrustPacketProjectionCache | None:
    return _get_projection_cache_entry_by_skill_source(
        db_session,
        skill_slug,
        source_bundle_hash,
    )


def get_projection_cache_entry_by_run_id(
    db_session: Session,
    run_id: UUID,
) -> TrustPacketProjectionCache | None:
    stmt = select(TrustPacketProjectionCache).where(
        TrustPacketProjectionCache.generation_run_id == run_id
    )
    return db_session.scalar(stmt)


def list_latest_projection_cache_entries(
    db_session: Session,
) -> list[TrustPacketProjectionCache]:
    row_number = (
        func.row_number()
        .over(
            partition_by=TrustPacketProjectionCache.skill_slug,
            order_by=(
                TrustPacketProjectionCache.last_refreshed_at.desc(),
                TrustPacketProjectionCache.updated_at.desc(),
                TrustPacketProjectionCache.id.desc(),
            ),
        )
        .label("row_number")
    )
    ranked = select(TrustPacketProjectionCache, row_number).subquery()
    ranked_cache = aliased(TrustPacketProjectionCache, ranked)
    stmt = (
        select(ranked_cache)
        .where(ranked.c.row_number == 1)
        .order_by(ranked_cache.skill_slug.asc())
    )
    return list(db_session.scalars(stmt).all())


def list_projection_cache_entries_for_skill(
    db_session: Session,
    skill_slug: str,
) -> list[TrustPacketProjectionCache]:
    """Every projection-cache row for a skill slug, newest-first.

    Used by the repo-delete path to discover all PRs / branches / merged
    folders the slug ever published, across source bundles and runs.
    """
    stmt = (
        select(TrustPacketProjectionCache)
        .where(TrustPacketProjectionCache.skill_slug == skill_slug)
        .order_by(
            TrustPacketProjectionCache.last_refreshed_at.desc(),
            TrustPacketProjectionCache.updated_at.desc(),
            TrustPacketProjectionCache.id.desc(),
        )
    )
    return list(db_session.scalars(stmt).all())


def projection_input_from_cache(
    row: TrustPacketProjectionCache,
    *,
    target: GitHubRepoTarget,
    now: datetime,
    cache_ttl_seconds: int,
) -> TrustPacketProjectionInput:
    _require_aware_datetime(now, field_name="now")
    row_target = GitHubRepoTarget(
        owner=row.github_target_owner,
        repo=row.github_target_repo,
    )
    if target != row_target:
        raise ValueError("Projection target does not match persisted cache target")
    return TrustPacketProjectionInput(
        artifact_root=Path(row.artifact_root),
        target=row_target,
        pr_url=row.pr_url,
        pr_head_sha=row.pr_head_sha,
        validated_head_sha=row.validated_head_sha,
        check_status=ProjectionCheckStatus(row.check_status),
        publish_state=GitHubPublishState(row.publish_state),
        generation_status=(
            TrustPacketGenerationStatus(row.generation_status)
            if row.generation_status is not None
            else None
        ),
        generation_run_id=row.generation_run_id,
        last_refreshed_at=row.last_refreshed_at,
        now=now,
        cache_ttl_seconds=cache_ttl_seconds,
        github_unavailable=row.github_unavailable,
    )


def _get_projection_cache_entry_by_id(
    db_session: Session,
    row_id: UUID,
) -> TrustPacketProjectionCache | None:
    stmt = (
        select(TrustPacketProjectionCache)
        .where(TrustPacketProjectionCache.id == row_id)
        .execution_options(populate_existing=True)
    )
    return db_session.scalar(stmt)


def _get_projection_cache_entry_by_skill_source(
    db_session: Session,
    skill_slug: str,
    source_bundle_hash: str,
) -> TrustPacketProjectionCache | None:
    stmt = (
        select(TrustPacketProjectionCache)
        .where(
            TrustPacketProjectionCache.skill_slug == skill_slug,
            TrustPacketProjectionCache.source_bundle_hash == source_bundle_hash,
        )
        .order_by(
            TrustPacketProjectionCache.last_refreshed_at.desc(),
            TrustPacketProjectionCache.updated_at.desc(),
            TrustPacketProjectionCache.id.desc(),
        )
        .limit(1)
        .execution_options(populate_existing=True)
    )
    return db_session.scalar(stmt)


def _check_status_from_publish_state(
    publish_state: GitHubPublishState,
) -> ProjectionCheckStatus:
    if publish_state in {GitHubPublishState.CREATED, GitHubPublishState.UPDATED}:
        return ProjectionCheckStatus.PENDING
    if publish_state in {GitHubPublishState.STALE_HEAD, GitHubPublishState.CHECK_STALE}:
        return ProjectionCheckStatus.STALE
    return ProjectionCheckStatus.UNAVAILABLE


def _github_unavailable_from_publish_state(publish_state: GitHubPublishState) -> bool:
    return publish_state in {
        GitHubPublishState.APP_UNINSTALLED,
        GitHubPublishState.ACTIONS_DISABLED,
        GitHubPublishState.RATE_LIMITED,
        GitHubPublishState.BRANCH_DELETED,
        GitHubPublishState.REPO_MOVED,
        GitHubPublishState.PR_INACCESSIBLE,
        GitHubPublishState.PUBLISH_NOT_CONFIGURED,
    }


def _require_aware_datetime(value: datetime, *, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")


def _require_not_future_datetime(
    value: datetime,
    *,
    now: datetime,
    field_name: str,
) -> None:
    if value > now:
        raise ValueError(f"{field_name} cannot be in the future")
