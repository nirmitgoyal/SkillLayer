from __future__ import annotations

import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock
from uuid import UUID

import pytest
import requests
from sqlalchemy.orm import Session

from onyx.db.models import TrustPacketGenerationRun
from onyx.db.models import TrustPacketProjectionCache
from onyx.db.models import User
from onyx.db.trust_packet_skill import TrustPacketSkillDeleteResult
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.server.features.trust_packet.api import _build_index_item_from_cache_row
from onyx.server.features.trust_packet.api import _build_index_item_from_generation_run
from onyx.server.features.trust_packet.api import _build_projection_from_cache_row
from onyx.server.features.trust_packet.api import (
    _build_projection_from_generation_run_artifacts,
)
from onyx.server.features.trust_packet.api import _fetch_github_projection_refresh_state
from onyx.server.features.trust_packet.api import delete_trust_packet_skill_route
from onyx.server.features.trust_packet.api import get_trust_packet_skill
from onyx.server.features.trust_packet.api import list_trust_packet_skills
from onyx.server.features.trust_packet.api import PROJECTION_BUILD_ERROR_DETAIL
from onyx.server.features.trust_packet.api import PROJECTION_CACHE_TTL_SECONDS
from onyx.server.features.trust_packet.api import PROJECTION_INDEX_BUILD_ERROR_COPY
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.projection import ProjectionCheckStatus
from onyx.skills.trust_packet.projection import TrustPacketProjection


@pytest.fixture(autouse=True)
def _stub_github_install(monkeypatch: pytest.MonkeyPatch) -> None:
    """Artifact-root / candidate projections now resolve the tenant target from
    the install row. These unit tests pass a bare object() session, so stub the
    lookup to a tenant-targeted install. Tests asserting tenant-specific URLs
    override this."""
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_github_install",
        lambda *_args, **_kwargs: SimpleNamespace(
            target_owner=TARGET_OWNER, target_repo=TARGET_REPO
        ),
    )


SKILL_SLUG = "refund_eligibility"
INVALID_SKILL_SLUG = "refund_eligibility_invalid"
SOURCE_BUNDLE_HASH = (
    "sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe"
)
INVALID_SOURCE_BUNDLE_HASH = (
    "sha256:8888888888888888888888888888888888888888888888888888888888888888"
)
ALTERNATE_SOURCE_BUNDLE_HASH = (
    "sha256:7777777777777777777777777777777777777777777777777777777777777777"
)
ARTIFACT_ROOT = "backend/tests/fixtures/trust_packet/refund_eligibility_valid"
INVALID_ARTIFACT_ROOT = "backend/tests/fixtures/trust_packet"
TARGET_OWNER = "swish"
TARGET_REPO = "agent-skills"
PR_URL = "https://github.com/swish/agent-skills/pull/17"
UNSAFE_PR_URL = "https://github.com/attacker/agent-skills/pull/17"
HEAD_SHA = "abc123"
NOW = datetime(2026, 5, 19, 12, 0, tzinfo=timezone.utc)
FRESH_REFRESHED_AT = NOW


def test_invalid_cached_target_metadata_is_wrapped_as_invalid_input() -> None:
    row = _cache_row(github_target_owner="bad owner")

    with pytest.raises(OnyxError) as exc_info:
        _build_projection_from_cache_row(row, NOW)

    assert exc_info.value.error_code is OnyxErrorCode.INVALID_INPUT
    assert exc_info.value.detail == PROJECTION_BUILD_ERROR_DETAIL


@pytest.mark.parametrize(
    ("skill_slug", "source_bundle_hash"),
    [
        (INVALID_SKILL_SLUG, SOURCE_BUNDLE_HASH),
        (SKILL_SLUG, INVALID_SOURCE_BUNDLE_HASH),
    ],
)
def test_cached_packet_metadata_mismatch_is_wrapped_as_invalid_input(
    skill_slug: str,
    source_bundle_hash: str,
) -> None:
    row = _cache_row(
        skill_slug=skill_slug,
        source_bundle_hash=source_bundle_hash,
    )

    with pytest.raises(OnyxError) as exc_info:
        _build_projection_from_cache_row(row, NOW)

    assert exc_info.value.error_code is OnyxErrorCode.INVALID_INPUT
    assert exc_info.value.detail == PROJECTION_BUILD_ERROR_DETAIL


def test_index_item_for_cached_packet_metadata_mismatch_is_validation_failed() -> None:
    row = _cache_row(source_bundle_hash=INVALID_SOURCE_BUNDLE_HASH)

    index_item = _build_index_item_from_cache_row(row, NOW)

    assert index_item.skill_slug == SKILL_SLUG
    assert index_item.source_bundle_hash == INVALID_SOURCE_BUNDLE_HASH
    assert index_item.readiness == "validation_failed"
    assert index_item.pr_url == PR_URL
    assert index_item.blocker_count == 1
    assert index_item.ui_copy == PROJECTION_INDEX_BUILD_ERROR_COPY


def test_index_items_include_valid_and_invalid_projection_rows() -> None:
    valid_row = _cache_row()
    invalid_row = _cache_row(
        skill_slug=INVALID_SKILL_SLUG,
        source_bundle_hash=INVALID_SOURCE_BUNDLE_HASH,
        artifact_root=INVALID_ARTIFACT_ROOT,
        pr_url=UNSAFE_PR_URL,
    )

    index_items = [
        _build_index_item_from_cache_row(row, NOW).model_dump()
        for row in (valid_row, invalid_row)
    ]

    assert index_items[0]["skill_slug"] == SKILL_SLUG
    assert index_items[0]["readiness"] == "ready"
    assert index_items[0]["pr_url"] == PR_URL
    assert index_items[1] == {
        "skill_slug": INVALID_SKILL_SLUG,
        "source_bundle_hash": INVALID_SOURCE_BUNDLE_HASH,
        "run_id": None,
        "readiness": "validation_failed",
        "pr_url": None,
        "publish_state": None,
        "last_refreshed_at": FRESH_REFRESHED_AT,
        "stale_after": FRESH_REFRESHED_AT
        + timedelta(seconds=PROJECTION_CACHE_TTL_SECONDS),
        "blocker_count": 1,
        "ui_copy": PROJECTION_INDEX_BUILD_ERROR_COPY,
    }


def test_index_item_from_generation_run_links_lifecycle_detail() -> None:
    run_id = UUID("22222222-2222-4222-8222-222222222222")
    row = TrustPacketGenerationRun(
        id=run_id,
        skill_slug="send_discount_offer",
        source_bundle_hash=ALTERNATE_SOURCE_BUNDLE_HASH,
        idempotency_key="sha256:" + "1" * 64,
        status=TrustPacketGenerationStatus.QUEUED.value,
        request_payload={"seed": "unit"},
        artifact_root="/tmp/send_discount_offer",
        created_by="admin@example.com",
        created_at=NOW,
        updated_at=NOW,
    )

    index_item = _build_index_item_from_generation_run(
        row, NOW, target=GitHubRepoTarget(owner=TARGET_OWNER, repo=TARGET_REPO)
    )

    assert index_item.skill_slug == "send_discount_offer"
    assert index_item.source_bundle_hash == ALTERNATE_SOURCE_BUNDLE_HASH
    assert index_item.run_id == run_id
    assert index_item.readiness == "generation_in_progress"
    assert index_item.ui_copy == "Draft generation is queued"


def test_projection_detail_uses_succeeded_generation_artifacts_without_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = UUID("22222222-2222-4222-8222-555555555555")
    run = TrustPacketGenerationRun(
        id=run_id,
        skill_slug=SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
        idempotency_key="sha256:" + "5" * 64,
        status=TrustPacketGenerationStatus.SUCCEEDED.value,
        request_payload={"seed": "unit"},
        artifact_root=ARTIFACT_ROOT,
        created_by="admin@example.com",
        created_at=NOW,
        updated_at=NOW,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_projection_cache_entry_by_run_id",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_generation_run_by_id",
        lambda *_args, **_kwargs: run,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_latest_projection_cache_entry",
        lambda *_args, **_kwargs: None,
    )

    projection = get_trust_packet_skill(
        SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
        run_id=run_id,
        db_session=cast(Session, object()),
        _=cast(User, object()),
    )

    assert projection.projection_kind == "artifact"
    assert projection.skill_slug == SKILL_SLUG
    assert projection.source_bundle_hash == SOURCE_BUNDLE_HASH
    assert projection.run_id == run_id
    assert projection.readiness == "blocked"
    assert projection.ui_copy == "safe GitHub PR URL is missing"
    assert isinstance(projection, TrustPacketProjection)
    assert projection.pr.publish_state == GitHubPublishState.UNSAFE_PR_URL


def test_projection_detail_with_run_id_uses_matching_source_cache_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = UUID("22222222-2222-4222-8222-777777777777")
    run = TrustPacketGenerationRun(
        id=run_id,
        skill_slug=SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
        idempotency_key="sha256:" + "7" * 64,
        status=TrustPacketGenerationStatus.SUCCEEDED.value,
        request_payload={"seed": "unit"},
        artifact_root=ARTIFACT_ROOT,
        created_by="admin@example.com",
        created_at=NOW,
        updated_at=NOW,
    )
    source_cache_row = _cache_row(
        generation_run_id=None,
        publish_state=GitHubPublishState.CREATED.value,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_projection_cache_entry_by_run_id",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_generation_run_by_id",
        lambda *_args, **_kwargs: run,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_latest_projection_cache_entry",
        lambda *_args, **_kwargs: source_cache_row,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_reviewed_import_gate",
        lambda *_args, **_kwargs: None,
    )

    projection = get_trust_packet_skill(
        SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
        run_id=run_id,
        db_session=cast(Session, object()),
        _=cast(User, object()),
    )

    assert isinstance(projection, TrustPacketProjection)
    assert projection.run_id is None
    assert (
        projection.skill_description
        == "Decide whether a Swish customer is eligible, ineligible, or needs "
        "escalation for a refund request."
    )
    assert "SKILL.md" in {entry.path for entry in projection.directory_entries}
    assert "tests/test_refund_eligibility.py" in {
        entry.path for entry in projection.directory_entries
    }
    assert projection.pr.url == PR_URL
    assert projection.pr.is_safe_url is True
    assert (
        projection.pr.skill_directory_url
        == "https://github.com/swish/agent-skills/tree/main/refund_eligibility"
    )
    assert projection.pr.publish_state == GitHubPublishState.CREATED


def test_projection_detail_uses_orphaned_authoring_artifacts_without_cache_or_run(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    run_id = UUID("22222222-2222-4222-8222-999999999999")
    artifact_root = (
        tmp_path / SKILL_SLUG / SOURCE_BUNDLE_HASH.removeprefix("sha256:") / SKILL_SLUG
    )
    shutil.copytree(Path(ARTIFACT_ROOT), artifact_root)

    def fake_authoring_artifact_root(
        *,
        skill_slug: str,
        source_bundle_hash: str,
    ) -> Path:
        assert skill_slug == SKILL_SLUG
        assert source_bundle_hash == SOURCE_BUNDLE_HASH
        return artifact_root

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_projection_cache_entry_by_run_id",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_generation_run_by_id",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: object(),
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.authoring_artifact_root",
        fake_authoring_artifact_root,
    )

    projection = get_trust_packet_skill(
        SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
        run_id=run_id,
        db_session=cast(Session, object()),
        _=cast(User, object()),
    )

    assert projection.projection_kind == "artifact"
    assert projection.skill_slug == SKILL_SLUG
    assert projection.source_bundle_hash == SOURCE_BUNDLE_HASH
    assert projection.run_id == run_id
    assert projection.readiness == "blocked"
    assert projection.ui_copy == "safe GitHub PR URL is missing"


def test_projection_detail_refreshes_stale_cache_row_before_building(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = UUID("22222222-2222-4222-8222-666666666666")
    stale_row = _cache_row(
        pr_head_sha="7" * 40,
        validated_head_sha=None,
        check_status=ProjectionCheckStatus.PENDING.value,
        publish_state=GitHubPublishState.CREATED.value,
        last_refreshed_at=NOW - timedelta(seconds=PROJECTION_CACHE_TTL_SECONDS),
        generation_run_id=run_id,
    )
    refreshed_row = _cache_row(
        pr_head_sha="7" * 40,
        validated_head_sha="7" * 40,
        check_status=ProjectionCheckStatus.PASSED.value,
        publish_state=GitHubPublishState.PR_MERGED.value,
        last_refreshed_at=NOW,
        generation_run_id=run_id,
    )
    refresh = Mock(return_value=refreshed_row)

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_latest_projection_cache_entry",
        lambda *_args, **_kwargs: stale_row,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api._refresh_stale_projection_cache_row",
        refresh,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_reviewed_import_gate",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr("onyx.server.features.trust_packet.api._now", lambda: NOW)

    projection = get_trust_packet_skill(
        SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
        db_session=cast(Session, object()),
        _=cast(User, object()),
    )

    assert projection.run_id == run_id
    assert isinstance(projection, TrustPacketProjection)
    assert projection.pr.publish_state == GitHubPublishState.PR_MERGED
    assert projection.pr.head_sha == "7" * 40
    assert projection.pr.validated_head_sha == "7" * 40
    assert projection.pr.check_status == ProjectionCheckStatus.PASSED
    assert projection.ready_blockers == ()
    refresh.assert_called_once()
    assert refresh.call_args.kwargs["row"] is stale_row


@contextmanager
def _fake_tenant_session() -> Iterator[Session]:
    yield cast(Session, object())


def _configure_github_app_seam(
    monkeypatch: pytest.MonkeyPatch,
    *,
    mint: object | None = None,
) -> None:
    """Wire the per-install token-mint seam for refresh tests.

    The projection-refresh read path resolves the tenant GitHub App install
    and mints a fresh installation token (D-03). Configure the App env, stub
    the install lookup, and default the mint to a static token.
    """
    monkeypatch.setenv("GITHUB_APP_ID", "12345")
    monkeypatch.setenv(
        "GITHUB_APP_PRIVATE_KEY", "-----BEGIN KEY-----\npem\n-----END KEY-----"
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_session_with_current_tenant",
        _fake_tenant_session,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_github_install",
        lambda _db_session: SimpleNamespace(installation_id=99),
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.mint_installation_token",
        mint if mint is not None else (lambda **_kwargs: "unit-token"),
    )


def test_github_projection_refresh_logs_request_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request_error = requests.RequestException("timeout")
    log_exception = Mock()

    monkeypatch.setenv("TRUST_PACKET_GITHUB_TOKEN", "unit-token")
    _configure_github_app_seam(monkeypatch)
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.requests.get",
        Mock(side_effect=request_error),
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.logger.exception",
        log_exception,
    )

    assert _fetch_github_projection_refresh_state(_cache_row()) is None
    log_exception.assert_called_once()
    assert SKILL_SLUG in log_exception.call_args.args
    assert PR_URL in log_exception.call_args.args


def test_github_projection_refresh_reads_successful_check_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    head_sha = "b" * 40
    get = Mock(
        side_effect=[
            SimpleNamespace(
                ok=True,
                json=lambda: {
                    "head": {"sha": head_sha},
                    "state": "open",
                    "merged": False,
                },
            ),
            SimpleNamespace(
                ok=True,
                json=lambda: {
                    "check_runs": [
                        {
                            "id": 10,
                            "name": "other-check",
                            "status": "completed",
                            "conclusion": "success",
                            "completed_at": "2026-05-19T12:00:00Z",
                        },
                        {
                            "id": 11,
                            "name": "validate-trust-packet",
                            "status": "completed",
                            "conclusion": "success",
                            "completed_at": "2026-05-19T12:01:00Z",
                        },
                    ]
                },
            ),
        ]
    )

    monkeypatch.setenv("TRUST_PACKET_GITHUB_TOKEN", "unit-token")
    _configure_github_app_seam(monkeypatch)
    monkeypatch.setattr("onyx.server.features.trust_packet.api.requests.get", get)

    refreshed = _fetch_github_projection_refresh_state(_cache_row())

    assert refreshed is not None
    assert refreshed.pr_head_sha == head_sha
    assert refreshed.validated_head_sha == head_sha
    assert refreshed.check_status is ProjectionCheckStatus.PASSED
    assert refreshed.publish_state is GitHubPublishState.UPDATED
    assert refreshed.github_unavailable is False


@pytest.mark.parametrize(
    ("pull_payload", "expected_state"),
    [
        (
            {"head": {"sha": "c" * 40}, "state": "closed", "merged": False},
            GitHubPublishState.PR_CLOSED,
        ),
        (
            {"head": {"sha": "d" * 40}, "state": "closed", "merged": True},
            GitHubPublishState.PR_MERGED,
        ),
    ],
)
def test_github_projection_refresh_preserves_closed_pull_states(
    monkeypatch: pytest.MonkeyPatch,
    pull_payload: dict[str, object],
    expected_state: GitHubPublishState,
) -> None:
    get = Mock(
        side_effect=[
            SimpleNamespace(ok=True, json=lambda: pull_payload),
            SimpleNamespace(ok=True, json=lambda: {"check_runs": []}),
        ]
    )

    monkeypatch.setenv("TRUST_PACKET_GITHUB_TOKEN", "unit-token")
    _configure_github_app_seam(monkeypatch)
    monkeypatch.setattr("onyx.server.features.trust_packet.api.requests.get", get)

    refreshed = _fetch_github_projection_refresh_state(_cache_row())

    assert refreshed is not None
    assert refreshed.publish_state is expected_state
    assert refreshed.check_status is ProjectionCheckStatus.PENDING
    assert refreshed.validated_head_sha is None


def test_github_projection_refresh_marks_unavailable_check_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    head_sha = "e" * 40
    get = Mock(
        side_effect=[
            SimpleNamespace(
                ok=True,
                json=lambda: {
                    "head": {"sha": head_sha},
                    "state": "open",
                    "merged": False,
                },
            ),
            SimpleNamespace(ok=False, json=lambda: {}),
        ]
    )

    monkeypatch.setenv("TRUST_PACKET_GITHUB_TOKEN", "unit-token")
    _configure_github_app_seam(monkeypatch)
    monkeypatch.setattr("onyx.server.features.trust_packet.api.requests.get", get)

    refreshed = _fetch_github_projection_refresh_state(_cache_row())

    assert refreshed is not None
    assert refreshed.pr_head_sha == head_sha
    assert refreshed.validated_head_sha is None
    assert refreshed.check_status is ProjectionCheckStatus.UNAVAILABLE
    assert refreshed.publish_state is GitHubPublishState.UPDATED
    assert refreshed.github_unavailable is True


def test_github_projection_refresh_degrades_when_mint_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed install-token mint must degrade to None, never a bare 500.

    Revoked App, bad PEM, token-endpoint 5xx, or a network blip surface as
    OnyxError(BAD_GATEWAY) from the mint seam. The projection-detail read
    path must swallow it (refresh unavailable => None) and leave the stale
    cached row in place, mirroring the requests.* error handling.
    """
    mint_error = OnyxError(
        OnyxErrorCode.BAD_GATEWAY,
        "Failed to mint GitHub installation token",
    )

    def _raise(**_kwargs: object) -> str:
        raise mint_error

    get = Mock(side_effect=AssertionError("must not reach GitHub before mint"))
    log_warning = Mock()

    _configure_github_app_seam(monkeypatch, mint=_raise)
    monkeypatch.setattr("onyx.server.features.trust_packet.api.requests.get", get)
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.logger.warning",
        log_warning,
    )

    assert _fetch_github_projection_refresh_state(_cache_row()) is None
    get.assert_not_called()
    log_warning.assert_called_once()
    assert SKILL_SLUG in log_warning.call_args.args


def test_skill_index_skips_generation_runs_without_timestamps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stale_run_id = UUID("22222222-2222-4222-8222-333333333333")
    stale_run = TrustPacketGenerationRun(
        id=stale_run_id,
        skill_slug=SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
        idempotency_key="sha256:" + "2" * 64,
        status=TrustPacketGenerationStatus.QUEUED.value,
        request_payload={"seed": "unit"},
        artifact_root="/tmp/refund_eligibility",
        created_by="admin@example.com",
        created_at=None,
        updated_at=None,
    )
    current_run_id = UUID("22222222-2222-4222-8222-444444444444")
    current_run = TrustPacketGenerationRun(
        id=current_run_id,
        skill_slug="send_discount_offer",
        source_bundle_hash=ALTERNATE_SOURCE_BUNDLE_HASH,
        idempotency_key="sha256:" + "3" * 64,
        status=TrustPacketGenerationStatus.QUEUED.value,
        request_payload={"seed": "unit"},
        artifact_root="/tmp/send_discount_offer",
        created_by="admin@example.com",
        created_at=NOW,
        updated_at=None,
    )

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.list_latest_projection_cache_entries",
        lambda _db_session: [_cache_row()],
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.list_latest_generation_runs",
        lambda _db_session: [stale_run, current_run],
    )

    response = list_trust_packet_skills(
        db_session=cast(Session, object()),
        _=cast(User, object()),
    )

    items_by_slug = {item.skill_slug: item for item in response.skills}
    assert items_by_slug[SKILL_SLUG].run_id is None
    assert items_by_slug["send_discount_offer"].run_id == current_run_id


def test_skill_index_does_not_refresh_stale_cache_rows_inline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    row = _cache_row(
        last_refreshed_at=NOW - timedelta(seconds=PROJECTION_CACHE_TTL_SECONDS),
        generation_run_id=UUID("22222222-2222-4222-8222-666666666666"),
    )
    refresh = Mock(side_effect=AssertionError("index route must not refresh inline"))

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.list_latest_projection_cache_entries",
        lambda _db_session: [row],
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.list_latest_generation_runs",
        lambda _db_session: [],
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api._refresh_stale_projection_cache_row",
        refresh,
    )

    response = list_trust_packet_skills(
        db_session=cast(Session, object()),
        _=cast(User, object()),
    )

    assert tuple(item.skill_slug for item in response.skills) == (SKILL_SLUG,)
    refresh.assert_not_called()


def test_generation_run_artifact_projection_returns_none_for_invalid_artifacts(
    tmp_path: Path,
) -> None:
    (tmp_path / "trust_packet.json").write_text("{", encoding="utf-8")
    run_id = UUID("22222222-2222-4222-8222-777777777777")
    run = TrustPacketGenerationRun(
        id=run_id,
        skill_slug=SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
        idempotency_key="sha256:" + "7" * 64,
        status=TrustPacketGenerationStatus.SUCCEEDED.value,
        request_payload={"seed": "unit"},
        artifact_root=str(tmp_path),
        created_by="admin@example.com",
        created_at=NOW,
        updated_at=NOW,
    )

    assert (
        _build_projection_from_generation_run_artifacts(
            run, NOW, target=GitHubRepoTarget(owner=TARGET_OWNER, repo=TARGET_REPO)
        )
        is None
    )


def test_generation_run_artifact_projection_reraises_unexpected_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = UUID("22222222-2222-4222-8222-888888888888")
    run = TrustPacketGenerationRun(
        id=run_id,
        skill_slug=SKILL_SLUG,
        source_bundle_hash=SOURCE_BUNDLE_HASH,
        idempotency_key="sha256:" + "8" * 64,
        status=TrustPacketGenerationStatus.SUCCEEDED.value,
        request_payload={"seed": "unit"},
        artifact_root=ARTIFACT_ROOT,
        created_by="admin@example.com",
        created_at=NOW,
        updated_at=NOW,
    )

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.build_trust_packet_projection",
        Mock(side_effect=RuntimeError("programming error")),
    )

    with pytest.raises(RuntimeError, match="programming error"):
        _build_projection_from_generation_run_artifacts(
            run, NOW, target=GitHubRepoTarget(owner=TARGET_OWNER, repo=TARGET_REPO)
        )


def test_projection_detail_overlays_reviewed_import_gate_when_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    row = _cache_row()
    gate_id = UUID("33333333-3333-4333-8333-333333333333")

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_reviewed_import_gate",
        lambda *_args, **_kwargs: _gate_row(gate_id=gate_id),
    )

    projection = _build_projection_from_cache_row(
        row,
        NOW,
        db_session=cast(Session, object()),
    )

    assert projection.runtime_locked is False
    assert projection.runtime_import_eligible is True
    assert projection.runtime_gate_id == gate_id
    assert "eligible" in projection.runtime_lock_copy.lower()


def test_projection_detail_does_not_overlay_stale_reviewed_import_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    row = _cache_row(pr_head_sha="b" * 40)
    gate_id = UUID("33333333-3333-4333-8333-333333333333")

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.get_reviewed_import_gate",
        lambda *_args, **_kwargs: _gate_row(gate_id=gate_id, pr_head_sha="a" * 40),
    )

    projection = _build_projection_from_cache_row(
        row,
        NOW,
        db_session=cast(Session, object()),
    )

    assert projection.runtime_locked is True
    assert projection.runtime_import_eligible is False
    assert projection.runtime_gate_id is None


def test_delete_route_commits_when_skill_state_is_removed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_session = SimpleNamespace(commit=Mock())

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_skill_from_github",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_trust_packet_skill",
        lambda *_args, **_kwargs: TrustPacketSkillDeleteResult(
            projection_cache_deleted=1,
            pilot_outcomes_deleted=1,
            generation_runs_deleted=1,
            candidates_reset=0,
        ),
    )

    delete_trust_packet_skill_route(
        SKILL_SLUG,
        db_session=cast(Session, db_session),
        _=cast(User, object()),
    )

    db_session.commit.assert_called_once_with()


def test_delete_route_raises_not_found_when_no_skill_state_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_session = SimpleNamespace(commit=Mock())

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_skill_from_github",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_trust_packet_skill",
        lambda *_args, **_kwargs: TrustPacketSkillDeleteResult(
            projection_cache_deleted=0,
            pilot_outcomes_deleted=0,
            generation_runs_deleted=0,
            candidates_reset=0,
        ),
    )

    with pytest.raises(OnyxError) as exc_info:
        delete_trust_packet_skill_route(
            SKILL_SLUG,
            db_session=cast(Session, db_session),
            _=cast(User, object()),
        )

    assert exc_info.value.error_code is OnyxErrorCode.NOT_FOUND
    assert exc_info.value.detail == "Trust packet skill not found"
    db_session.commit.assert_not_called()


def test_delete_route_calls_github_delete_before_db_delete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_session = SimpleNamespace(commit=Mock())
    calls: list[str] = []

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_skill_from_github",
        lambda *_args, **_kwargs: calls.append("github"),
    )

    def _db_delete(*_args: object, **_kwargs: object) -> TrustPacketSkillDeleteResult:
        calls.append("db")
        return TrustPacketSkillDeleteResult(
            projection_cache_deleted=1,
            pilot_outcomes_deleted=0,
            generation_runs_deleted=0,
            candidates_reset=0,
        )

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_trust_packet_skill",
        _db_delete,
    )

    delete_trust_packet_skill_route(
        SKILL_SLUG,
        db_session=cast(Session, db_session),
        _=cast(User, object()),
    )

    assert calls == ["github", "db"]
    db_session.commit.assert_called_once_with()


def test_delete_route_aborts_db_delete_when_github_delete_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_session = SimpleNamespace(commit=Mock())
    db_delete = Mock()

    def _raise(*_args: object, **_kwargs: object) -> None:
        raise OnyxError(
            OnyxErrorCode.TRUST_PACKET_REPO_DELETE_FAILED,
            "Failed to delete the skill from the Skills repo. Please retry.",
        )

    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_skill_from_github",
        _raise,
    )
    monkeypatch.setattr(
        "onyx.server.features.trust_packet.api.delete_trust_packet_skill",
        db_delete,
    )

    with pytest.raises(OnyxError) as exc_info:
        delete_trust_packet_skill_route(
            SKILL_SLUG,
            db_session=cast(Session, db_session),
            _=cast(User, object()),
        )

    assert exc_info.value.error_code is OnyxErrorCode.TRUST_PACKET_REPO_DELETE_FAILED
    db_delete.assert_not_called()
    db_session.commit.assert_not_called()


def _cache_row(
    *,
    skill_slug: str = SKILL_SLUG,
    source_bundle_hash: str = SOURCE_BUNDLE_HASH,
    artifact_root: str = ARTIFACT_ROOT,
    github_target_owner: str = TARGET_OWNER,
    github_target_repo: str = TARGET_REPO,
    pr_url: str | None = PR_URL,
    pr_head_sha: str = HEAD_SHA,
    validated_head_sha: str | None = HEAD_SHA,
    check_status: str = ProjectionCheckStatus.PASSED.value,
    publish_state: str = GitHubPublishState.UPDATED.value,
    last_refreshed_at: datetime = FRESH_REFRESHED_AT,
    generation_run_id: UUID | None = None,
) -> TrustPacketProjectionCache:
    return TrustPacketProjectionCache(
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
        generation_status=TrustPacketGenerationStatus.SUCCEEDED.value,
        github_unavailable=False,
        last_refreshed_at=last_refreshed_at,
    )


def _gate_row(
    *,
    gate_id: UUID,
    skill_slug: str = SKILL_SLUG,
    source_bundle_hash: str = SOURCE_BUNDLE_HASH,
    pr_url: str = PR_URL,
    pr_head_sha: str = HEAD_SHA,
    validated_head_sha: str = HEAD_SHA,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=gate_id,
        skill_slug=skill_slug,
        source_bundle_hash=source_bundle_hash,
        pilot_outcome=SimpleNamespace(
            pr_url=pr_url,
            pr_head_sha=pr_head_sha,
            validated_head_sha=validated_head_sha,
            check_status=ProjectionCheckStatus.PASSED.value,
        ),
    )


def test_delete_route_uses_tenant_scoped_session_dependency() -> None:
    import inspect

    from onyx.server.features.trust_packet.api import delete_trust_packet_skill_route

    sig = inspect.signature(delete_trust_packet_skill_route)
    depends = sig.parameters["db_session"].default
    # FastAPI Depends stores the callable on `.dependency`. It must be the
    # tenant-scoped *generator* dependency `get_session` (which scopes the
    # schema via get_session_with_current_tenant and additionally rejects
    # unauthenticated access to the shared schema in multi-tenant mode), NOT
    # the `@contextmanager` get_session_with_current_tenant itself — FastAPI
    # cannot drive a _GeneratorContextManager and returns HTTP 500 for it.
    #
    # Assert by identity-independent properties, not `is get_session`: other
    # unit tests reload onyx.db.engine.sql_engine (rebinding get_session to a
    # new object), which would break an identity check depending on suite order.
    # These properties still reject the @contextmanager form, which is not a
    # generator function and has a different name.
    assert depends.dependency.__module__ == "onyx.db.engine.sql_engine"
    assert depends.dependency.__name__ == "get_session"
    assert inspect.isgeneratorfunction(depends.dependency)
