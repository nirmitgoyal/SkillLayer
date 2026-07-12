from __future__ import annotations

from collections.abc import Generator
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from pathlib import Path
from typing import cast
from uuid import UUID

import pytest
from pydantic import ValidationError
from sqlalchemy import CheckConstraint
from sqlalchemy import delete
from sqlalchemy import Table
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from onyx.db.models import TrustPacketGenerationRun
from onyx.db.models import TrustPacketProjectionCache
from onyx.db.trust_packet_projection import get_latest_projection_cache_entry
from onyx.db.trust_packet_projection import get_projection_cache_entry_by_run_id
from onyx.db.trust_packet_projection import list_latest_projection_cache_entries
from onyx.db.trust_packet_projection import projection_input_from_cache
from onyx.db.trust_packet_projection import TrustPacketProjectionCacheWrite
from onyx.db.trust_packet_projection import upsert_projection_cache_entry
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.projection import build_trust_packet_projection
from onyx.skills.trust_packet.projection import ProjectionCheckStatus
from onyx.skills.trust_packet.projection import ProjectionFreshnessStatus

SKILL_SLUG = "refund_eligibility"
OTHER_SKILL_SLUG = f"{SKILL_SLUG}_other"
SOURCE_BUNDLE_HASH = (
    "sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe"
)
ARTIFACT_ROOT = "backend/tests/fixtures/trust_packet/refund_eligibility_valid"
NOW = datetime(2026, 5, 19, 12, 0, tzinfo=timezone.utc)
TARGET = GitHubRepoTarget(owner="swish", repo="agent-skills")
RUN_ID = UUID("22222222-2222-4222-8222-222222222222")
SECOND_RUN_ID = UUID("33333333-3333-4333-8333-333333333333")


def _check_constraint_sql(table: Table, name: str) -> str:
    matching_constraints = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint) and constraint.name == name
    ]
    assert len(matching_constraints) == 1
    return str(matching_constraints[0].sqltext)


@pytest.fixture(autouse=True)
def cleanup_projection_cache_rows(
    request: pytest.FixtureRequest,
) -> Generator[None, None, None]:
    if "db_session" not in request.fixturenames:
        yield
        return

    db_session = request.getfixturevalue("db_session")
    yield
    db_session.execute(
        delete(TrustPacketProjectionCache).where(
            TrustPacketProjectionCache.skill_slug.in_({SKILL_SLUG, OTHER_SKILL_SLUG})
        )
    )
    db_session.commit()


@pytest.fixture(autouse=True)
def ensure_generation_runs(
    request: pytest.FixtureRequest,
) -> Generator[None, None, None]:
    if "db_session" not in request.fixturenames:
        yield
        return

    db_session = request.getfixturevalue("db_session")
    for run_id, suffix in ((RUN_ID, "primary"), (SECOND_RUN_ID, "secondary")):
        existing = db_session.get(TrustPacketGenerationRun, run_id)
        if existing is not None:
            continue
        db_session.add(
            TrustPacketGenerationRun(
                id=run_id,
                skill_slug=SKILL_SLUG,
                source_bundle_hash=SOURCE_BUNDLE_HASH,
                idempotency_key=f"projection-test-{suffix}-{run_id}",
                status=TrustPacketGenerationStatus.SUCCEEDED.value,
                request_payload={"seed": "trust_packet_projection_test"},
                artifact_root=ARTIFACT_ROOT,
                created_by="projection-test",
                updated_at=NOW,
            )
        )
    db_session.commit()
    yield


def _cache_write(
    *,
    skill_slug: str = SKILL_SLUG,
    source_bundle_hash: str = SOURCE_BUNDLE_HASH,
    artifact_root: str = ARTIFACT_ROOT,
    github_target_owner: str = TARGET.owner,
    github_target_repo: str = TARGET.repo,
    pr_url: str | None = "https://github.com/swish/agent-skills/pull/7",
    pr_head_sha: str | None = "abc123",
    validated_head_sha: str | None = "abc123",
    check_status: ProjectionCheckStatus = ProjectionCheckStatus.PASSED,
    publish_state: GitHubPublishState = GitHubPublishState.UPDATED,
    generation_status: TrustPacketGenerationStatus | None = (
        TrustPacketGenerationStatus.SUCCEEDED
    ),
    generation_run_id: UUID = RUN_ID,
    last_refreshed_at: datetime = NOW,
    github_unavailable: bool = False,
) -> TrustPacketProjectionCacheWrite:
    return TrustPacketProjectionCacheWrite(
        generation_run_id=generation_run_id,
        skill_slug=skill_slug,
        source_bundle_hash=source_bundle_hash,
        artifact_root=artifact_root,
        github_target_owner=github_target_owner,
        github_target_repo=github_target_repo,
        pr_url=pr_url,
        pr_head_sha=pr_head_sha,
        validated_head_sha=validated_head_sha,
        check_status=check_status,
        publish_state=publish_state,
        generation_status=generation_status,
        last_refreshed_at=last_refreshed_at,
        github_unavailable=github_unavailable,
    )


def _cache_row(
    *,
    github_target_owner: str = TARGET.owner,
    github_target_repo: str = TARGET.repo,
    check_status: str = ProjectionCheckStatus.PASSED.value,
    publish_state: str = GitHubPublishState.UPDATED.value,
    generation_status: str | None = TrustPacketGenerationStatus.SUCCEEDED.value,
    last_refreshed_at: datetime = NOW,
) -> TrustPacketProjectionCache:
    return TrustPacketProjectionCache(
        skill_slug=SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
        artifact_root=ARTIFACT_ROOT,
        github_target_owner=github_target_owner,
        github_target_repo=github_target_repo,
        pr_url="https://github.com/swish/agent-skills/pull/7",
        pr_head_sha="abc123",
        validated_head_sha="abc123",
        check_status=check_status,
        publish_state=publish_state,
        generation_status=generation_status,
        github_unavailable=False,
        last_refreshed_at=last_refreshed_at,
    )


def test_projection_cache_constraints_track_projection_enum_values(
    db_session: Session,
) -> None:
    table = cast(Table, TrustPacketProjectionCache.__table__)
    check_status_sql = _check_constraint_sql(
        table,
        "ck_trust_packet_projection_cache_check_status",
    )
    publish_state_sql = _check_constraint_sql(
        table,
        "ck_trust_packet_projection_cache_publish_state",
    )
    generation_status_sql = _check_constraint_sql(
        table,
        "ck_trust_packet_projection_cache_generation_status",
    )

    for check_status in ProjectionCheckStatus:
        assert repr(check_status.value) in check_status_sql
    for publish_state in GitHubPublishState:
        assert repr(publish_state.value) in publish_state_sql
    for generation_status in TrustPacketGenerationStatus:
        assert repr(generation_status.value) in generation_status_sql
    assert "generation_status IS NULL" in generation_status_sql

    db_session.add(_cache_row(check_status="not_a_check_status"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    db_session.add(_cache_row(publish_state="not_a_publish_state"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    db_session.add(_cache_row(generation_status="not_a_generation_status"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_projection_cache_write_rejects_naive_last_refreshed_at() -> None:
    with pytest.raises(ValidationError):
        _cache_write(last_refreshed_at=datetime(2026, 5, 19, 12, 0))


def test_projection_cache_write_validates_github_target_pattern() -> None:
    with pytest.raises(ValidationError):
        _cache_write(github_target_owner="bad owner")

    with pytest.raises(ValidationError):
        _cache_write(github_target_repo="bad/repo")


def test_projection_cache_write_requires_generation_run_id() -> None:
    write = _cache_write(generation_run_id=RUN_ID)

    assert write.generation_run_id == RUN_ID


def test_upsert_projection_cache_entry_rejects_naive_now_before_db_use() -> None:
    with pytest.raises(ValueError, match="now must be timezone-aware"):
        upsert_projection_cache_entry(
            cast(Session, object()),
            _cache_write(),
            now=datetime(2026, 5, 19, 12, 0),
        )


def test_upsert_projection_cache_entry_rejects_future_refresh_before_db_use() -> None:
    with pytest.raises(ValueError, match="last_refreshed_at cannot be in the future"):
        upsert_projection_cache_entry(
            cast(Session, object()),
            _cache_write(last_refreshed_at=NOW + timedelta(seconds=1)),
            now=NOW,
        )


def test_upsert_projection_cache_entry_replaces_same_skill_and_source(
    db_session: Session,
) -> None:
    first = upsert_projection_cache_entry(
        db_session,
        _cache_write(pr_url="https://github.com/swish/agent-skills/pull/7"),
        now=NOW,
    )
    second = upsert_projection_cache_entry(
        db_session,
        _cache_write(
            pr_url="https://github.com/swish/agent-skills/pull/8",
            check_status=ProjectionCheckStatus.PENDING,
            publish_state=GitHubPublishState.CHECK_STALE,
            last_refreshed_at=NOW + timedelta(minutes=5),
        ),
        now=NOW + timedelta(minutes=6),
    )
    rows = db_session.query(TrustPacketProjectionCache).filter_by(
        skill_slug=SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
    )

    assert rows.count() == 1
    assert second.id == first.id
    assert second.pr_url == "https://github.com/swish/agent-skills/pull/8"
    assert second.check_status == ProjectionCheckStatus.PENDING.value
    assert second.publish_state == GitHubPublishState.CHECK_STALE.value
    assert second.last_refreshed_at == NOW + timedelta(minutes=5)
    assert second.updated_at == NOW + timedelta(minutes=6)


def test_upsert_projection_cache_entry_keeps_newer_refresh_over_stale_write(
    db_session: Session,
) -> None:
    first = upsert_projection_cache_entry(
        db_session,
        _cache_write(
            pr_url="https://github.com/swish/agent-skills/pull/8",
            last_refreshed_at=NOW + timedelta(minutes=5),
        ),
        now=NOW + timedelta(minutes=6),
    )
    stale = upsert_projection_cache_entry(
        db_session,
        _cache_write(
            pr_url="https://github.com/swish/agent-skills/pull/7",
            check_status=ProjectionCheckStatus.FAILED,
            publish_state=GitHubPublishState.CHECK_STALE,
            last_refreshed_at=NOW,
        ),
        now=NOW + timedelta(minutes=7),
    )

    assert stale.id == first.id
    assert stale.pr_url == "https://github.com/swish/agent-skills/pull/8"
    assert stale.check_status == ProjectionCheckStatus.PASSED.value
    assert stale.publish_state == GitHubPublishState.UPDATED.value
    assert stale.last_refreshed_at == NOW + timedelta(minutes=5)
    assert stale.updated_at == NOW + timedelta(minutes=6)


def test_upsert_projection_cache_entry_replaces_future_poisoned_row(
    db_session: Session,
) -> None:
    poisoned_refreshed_at = NOW + timedelta(days=1)
    poisoned = upsert_projection_cache_entry(
        db_session,
        _cache_write(
            pr_url="https://github.com/swish/agent-skills/pull/8",
            last_refreshed_at=poisoned_refreshed_at,
        ),
        now=poisoned_refreshed_at,
    )
    repaired = upsert_projection_cache_entry(
        db_session,
        _cache_write(pr_url="https://github.com/swish/agent-skills/pull/7"),
        now=NOW,
    )

    assert repaired.id == poisoned.id
    assert repaired.pr_url == "https://github.com/swish/agent-skills/pull/7"
    assert repaired.last_refreshed_at == NOW
    assert repaired.updated_at == NOW


def test_upsert_projection_cache_entry_uses_updated_at_tie_breaker(
    db_session: Session,
) -> None:
    first = upsert_projection_cache_entry(
        db_session,
        _cache_write(pr_url="https://github.com/swish/agent-skills/pull/7"),
        now=NOW,
    )
    second = upsert_projection_cache_entry(
        db_session,
        _cache_write(
            pr_url="https://github.com/swish/agent-skills/pull/8",
            check_status=ProjectionCheckStatus.PENDING,
            publish_state=GitHubPublishState.CHECK_STALE,
        ),
        now=NOW + timedelta(minutes=1),
    )

    assert second.id == first.id
    assert second.pr_url == "https://github.com/swish/agent-skills/pull/8"
    assert second.check_status == ProjectionCheckStatus.PENDING.value
    assert second.publish_state == GitHubPublishState.CHECK_STALE.value
    assert second.last_refreshed_at == NOW
    assert second.updated_at == NOW + timedelta(minutes=1)


def test_latest_lookup_and_list_latest_use_newest_refresh_per_skill(
    db_session: Session,
) -> None:
    older_hash = "sha256:" + ("8" * 64)
    newest_hash = "sha256:" + ("7" * 64)
    for entry in (
        _cache_write(
            source_bundle_hash=older_hash,
            last_refreshed_at=NOW - timedelta(hours=1),
        ),
        _cache_write(
            source_bundle_hash=newest_hash,
            last_refreshed_at=NOW + timedelta(hours=1),
            pr_url="https://github.com/swish/agent-skills/pull/9",
        ),
        _cache_write(
            skill_slug=OTHER_SKILL_SLUG,
            source_bundle_hash="sha256:" + ("6" * 64),
            last_refreshed_at=NOW + timedelta(minutes=30),
        ),
    ):
        upsert_projection_cache_entry(db_session, entry, now=entry.last_refreshed_at)

    latest = get_latest_projection_cache_entry(db_session, SKILL_SLUG)
    latest_by_skill = list_latest_projection_cache_entries(db_session)
    matching_rows = [
        row
        for row in latest_by_skill
        if row.skill_slug in {SKILL_SLUG, OTHER_SKILL_SLUG}
    ]

    assert latest is not None
    assert latest.source_bundle_hash == newest_hash
    assert latest.pr_url == "https://github.com/swish/agent-skills/pull/9"
    assert [(row.skill_slug, row.source_bundle_hash) for row in matching_rows] == [
        (SKILL_SLUG, newest_hash),
        (OTHER_SKILL_SLUG, "sha256:" + ("6" * 64)),
    ]


def test_projection_cache_stores_multiple_runs_for_same_skill_source(
    db_session: Session,
) -> None:
    first = upsert_projection_cache_entry(
        db_session,
        _cache_write(
            generation_run_id=RUN_ID,
            pr_url="https://github.com/swish/agent-skills/pull/7",
        ),
        now=NOW,
    )
    second = upsert_projection_cache_entry(
        db_session,
        _cache_write(
            generation_run_id=SECOND_RUN_ID,
            pr_url="https://github.com/swish/agent-skills/pull/8",
            last_refreshed_at=NOW + timedelta(minutes=5),
        ),
        now=NOW + timedelta(minutes=5),
    )

    assert second.id != first.id
    first_by_run = get_projection_cache_entry_by_run_id(db_session, RUN_ID)
    second_by_run = get_projection_cache_entry_by_run_id(db_session, SECOND_RUN_ID)
    assert first_by_run is not None
    assert second_by_run is not None
    assert first_by_run.pr_url == "https://github.com/swish/agent-skills/pull/7"
    assert second_by_run.pr_url == "https://github.com/swish/agent-skills/pull/8"
    latest = get_latest_projection_cache_entry(
        db_session,
        SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
    )
    assert latest is not None
    assert latest.generation_run_id == SECOND_RUN_ID


def test_projection_input_from_cache_rejects_mismatched_target() -> None:
    with pytest.raises(ValueError, match="does not match persisted cache target"):
        projection_input_from_cache(
            _cache_row(),
            target=GitHubRepoTarget(owner="other", repo=TARGET.repo),
            now=NOW,
            cache_ttl_seconds=300,
        )


def test_projection_input_from_cache_rejects_naive_now() -> None:
    with pytest.raises(ValueError, match="now must be timezone-aware"):
        projection_input_from_cache(
            _cache_row(),
            target=TARGET,
            now=datetime(2026, 5, 19, 12, 0),
            cache_ttl_seconds=300,
        )


def test_projection_input_from_cache_builds_stale_projection(
    db_session: Session,
) -> None:
    row = upsert_projection_cache_entry(
        db_session,
        _cache_write(last_refreshed_at=NOW - timedelta(minutes=10)),
        now=NOW - timedelta(minutes=10),
    )

    projection_input = projection_input_from_cache(
        row,
        target=TARGET,
        now=NOW,
        cache_ttl_seconds=300,
    )
    projection = build_trust_packet_projection(projection_input)

    assert projection_input.artifact_root == Path(ARTIFACT_ROOT)
    assert projection_input.target == TARGET
    assert projection_input.check_status == ProjectionCheckStatus.PASSED
    assert projection_input.publish_state == GitHubPublishState.UPDATED
    assert projection_input.generation_status == TrustPacketGenerationStatus.SUCCEEDED
    assert projection_input.generation_run_id == RUN_ID
    assert projection_input.last_refreshed_at == NOW - timedelta(minutes=10)
    assert projection_input.now == NOW
    assert projection_input.cache_ttl_seconds == 300
    assert projection.freshness.status == ProjectionFreshnessStatus.STALE
