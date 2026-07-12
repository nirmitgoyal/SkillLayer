from __future__ import annotations

from collections.abc import Generator
from collections.abc import Mapping
from datetime import datetime
from datetime import timezone
from pathlib import Path
from uuid import UUID

import pytest
import requests
from sqlalchemy import delete
from sqlalchemy import select

from onyx.db.engine.sql_engine import get_session_with_current_tenant
from onyx.db.models import TrustPacketGenerationRun
from onyx.db.models import TrustPacketPilotOutcome
from onyx.db.models import TrustPacketProjectionCache
from onyx.db.models import TrustPacketReviewedImportGate
from onyx.db.trust_packet_pilot_outcome import create_verified_reviewed_import_gate
from onyx.db.trust_packet_projection import TrustPacketProjectionCacheWrite
from onyx.db.trust_packet_projection import upsert_projection_cache_entry
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.pilot_outcome import PilotOutcomeEvidence
from onyx.skills.trust_packet.projection import ProjectionCheckStatus
from tests.integration.common_utils.constants import API_SERVER_URL
from tests.integration.common_utils.test_models import DATestUser

SKILL_SLUG = "refund_eligibility"
INVALID_SKILL_SLUG = "refund_eligibility_invalid"
SECOND_SKILL_SLUG = "refund_eligibility_secondary"
SOURCE_BUNDLE_HASH = (
    "sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe"
)
SECOND_SOURCE_BUNDLE_HASH = (
    "sha256:7777777777777777777777777777777777777777777777777777777777777777"
)
# The live API server reads artifact roots from its own mounted filesystem under /app.
FIXTURE_ROOT = Path("/app/backend/tests/fixtures/trust_packet")
ARTIFACT_ROOT = str(FIXTURE_ROOT / "refund_eligibility_valid")
SECOND_ARTIFACT_ROOT = str(FIXTURE_ROOT / "refund_eligibility_secondary_valid")
INVALID_ARTIFACT_ROOT = str(FIXTURE_ROOT)
TARGET_OWNER = "swish"
TARGET_REPO = "agent-skills"
PR_URL = "https://github.com/swish/agent-skills/pull/17"
SECOND_PR_URL = "https://github.com/swish/agent-skills/pull/18"
HEAD_SHA = "abc123"
STALE_REFRESHED_AT = datetime(2020, 1, 1, 12, 0, tzinfo=timezone.utc)
RUN_ID = "22222222-2222-4222-8222-222222222222"


@pytest.fixture(autouse=True)
def cleanup_projection_cache_rows(
    request: pytest.FixtureRequest,
) -> Generator[None, None, None]:
    if "admin_user" not in request.fixturenames:
        yield
        return

    _delete_projection_cache_rows()
    yield
    _delete_projection_cache_rows()


def test_detail_route_returns_ready_state_for_seeded_cache(
    admin_user: DATestUser,
) -> None:
    _seed_projection_cache()

    response = requests.get(
        f"{API_SERVER_URL}/trust-packet/skills/{SKILL_SLUG}",
        headers=admin_user.headers,
    )

    assert response.status_code == 200
    projection = response.json()
    assert projection["skill_slug"] == SKILL_SLUG
    assert projection["readiness"] == "ready"
    assert projection["is_ready"] is True
    assert projection["pr"]["url"] == PR_URL
    assert projection["pr"]["head_sha"] == HEAD_SHA
    assert projection["pr"]["validated_head_sha"] == HEAD_SHA
    assert projection["freshness"]["status"] == "fresh"
    assert projection["claim_count"] > 0
    assert len(projection["claim_evidence_test_rows"]) == projection["claim_count"]


def test_detail_route_accepts_source_and_run_identity(
    admin_user: DATestUser,
) -> None:
    _seed_projection_cache(generation_run_id=RUN_ID)

    response = requests.get(
        (
            f"{API_SERVER_URL}/trust-packet/skills/{SKILL_SLUG}"
            f"?source_bundle_hash={SOURCE_BUNDLE_HASH}&run_id={RUN_ID}"
        ),
        headers=admin_user.headers,
    )

    assert response.status_code == 200
    projection = response.json()
    assert projection["projection_kind"] == "artifact"
    assert projection["skill_slug"] == SKILL_SLUG
    assert projection["source_bundle_hash"] == SOURCE_BUNDLE_HASH
    assert projection["run_id"] == RUN_ID
    assert projection["runtime_locked"] is True


def test_detail_route_surfaces_reviewed_import_gate_state(
    admin_user: DATestUser,
) -> None:
    _seed_projection_cache(generation_run_id=RUN_ID)
    _seed_reviewed_import_gate()

    response = requests.get(
        (
            f"{API_SERVER_URL}/trust-packet/skills/{SKILL_SLUG}"
            f"?source_bundle_hash={SOURCE_BUNDLE_HASH}&run_id={RUN_ID}"
        ),
        headers=admin_user.headers,
    )

    assert response.status_code == 200
    projection = response.json()
    assert projection["runtime_locked"] is False
    assert projection["runtime_import_eligible"] is True
    assert projection["runtime_gate_id"] is not None
    assert "eligible" in projection["runtime_lock_copy"].lower()


def test_detail_route_rejects_run_source_mismatch(
    admin_user: DATestUser,
) -> None:
    _seed_projection_cache(generation_run_id=RUN_ID)
    wrong_hash = "sha256:" + "9" * 64

    response = requests.get(
        (
            f"{API_SERVER_URL}/trust-packet/skills/{SKILL_SLUG}"
            f"?source_bundle_hash={wrong_hash}&run_id={RUN_ID}"
        ),
        headers=admin_user.headers,
    )

    assert response.status_code == 404
    assert response.json() == {
        "error_code": "NOT_FOUND",
        "detail": "Trust packet projection not found",
    }


@pytest.mark.parametrize(
    "path",
    ["/trust-packet/skills", f"/trust-packet/skills/{SKILL_SLUG}"],
)
def test_get_routes_reject_unauthenticated_requests(
    admin_user: DATestUser,  # noqa: ARG001
    path: str,
) -> None:
    response = requests.get(f"{API_SERVER_URL}{path}")

    assert response.status_code in {401, 403}


def test_index_route_returns_all_seeded_cached_skills(
    admin_user: DATestUser,
) -> None:
    _seed_projection_cache()
    _seed_projection_cache(
        skill_slug=SECOND_SKILL_SLUG,
        source_bundle_hash=SECOND_SOURCE_BUNDLE_HASH,
        artifact_root=SECOND_ARTIFACT_ROOT,
        pr_url=SECOND_PR_URL,
    )

    response = requests.get(
        f"{API_SERVER_URL}/trust-packet/skills",
        headers=admin_user.headers,
    )

    assert response.status_code == 200
    seeded_skills = {
        skill["skill_slug"]: skill
        for skill in response.json()["skills"]
        if skill["skill_slug"] in {SKILL_SLUG, SECOND_SKILL_SLUG}
    }
    assert set(seeded_skills) == {SKILL_SLUG, SECOND_SKILL_SLUG}
    assert seeded_skills[SKILL_SLUG]["readiness"] == "ready"
    assert seeded_skills[SKILL_SLUG]["pr_url"] == PR_URL
    assert seeded_skills[SECOND_SKILL_SLUG]["readiness"] == "ready"
    assert seeded_skills[SECOND_SKILL_SLUG]["pr_url"] == SECOND_PR_URL


def test_detail_returns_stale_when_cache_old(admin_user: DATestUser) -> None:
    _seed_projection_cache(last_refreshed_at=STALE_REFRESHED_AT)

    response = requests.get(
        f"{API_SERVER_URL}/trust-packet/skills/{SKILL_SLUG}",
        headers=admin_user.headers,
    )

    assert response.status_code == 200
    projection = response.json()
    assert projection["readiness"] == "stale"
    assert projection["is_ready"] is False
    assert projection["freshness"]["status"] == "stale"


def test_permission_denied_precedes_stale(admin_user: DATestUser) -> None:
    _seed_projection_cache(
        publish_state=GitHubPublishState.PERMISSION_DENIED,
        last_refreshed_at=STALE_REFRESHED_AT,
    )

    response = requests.get(
        f"{API_SERVER_URL}/trust-packet/skills/{SKILL_SLUG}",
        headers=admin_user.headers,
    )

    assert response.status_code == 200
    projection = response.json()
    assert projection["readiness"] == "permission_denied"
    assert projection["is_ready"] is False
    assert projection["freshness"]["status"] == "stale"


def test_missing_cache_returns_standard_not_found_json(
    admin_user: DATestUser,
) -> None:
    response = requests.get(
        f"{API_SERVER_URL}/trust-packet/skills/{SKILL_SLUG}",
        headers=admin_user.headers,
    )

    assert response.status_code == 404
    assert response.json() == {
        "error_code": "NOT_FOUND",
        "detail": "Trust packet projection not found",
    }


def test_invalid_artifact_returns_standard_invalid_input_json(
    admin_user: DATestUser,
) -> None:
    _seed_projection_cache(artifact_root=INVALID_ARTIFACT_ROOT)

    response = requests.get(
        f"{API_SERVER_URL}/trust-packet/skills/{SKILL_SLUG}",
        headers=admin_user.headers,
    )

    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "INVALID_INPUT"
    assert body["detail"] == "Trust packet projection could not be built"


def test_delete_route_removes_all_trust_packet_state_for_skill(
    admin_user: DATestUser,
) -> None:
    _seed_projection_cache()
    _seed_projection_cache(
        skill_slug=SECOND_SKILL_SLUG,
        source_bundle_hash=SECOND_SOURCE_BUNDLE_HASH,
        artifact_root=SECOND_ARTIFACT_ROOT,
        pr_url=SECOND_PR_URL,
        generation_run_id="33333333-3333-4333-8333-333333333333",
    )
    _seed_reviewed_import_gate()

    response = requests.delete(
        f"{API_SERVER_URL}/trust-packet/skills/{SKILL_SLUG}",
        headers=admin_user.headers,
    )

    assert response.status_code == 200

    index_response = requests.get(
        f"{API_SERVER_URL}/trust-packet/skills",
        headers=admin_user.headers,
    )
    assert index_response.status_code == 200
    remaining_skill_slugs = {
        skill["skill_slug"] for skill in index_response.json()["skills"]
    }
    assert SKILL_SLUG not in remaining_skill_slugs
    assert SECOND_SKILL_SLUG in remaining_skill_slugs

    with get_session_with_current_tenant() as db_session:
        assert (
            db_session.scalar(
                select(TrustPacketProjectionCache).where(
                    TrustPacketProjectionCache.skill_slug == SKILL_SLUG
                )
            )
            is None
        )
        assert (
            db_session.scalar(
                select(TrustPacketPilotOutcome).where(
                    TrustPacketPilotOutcome.skill_slug == SKILL_SLUG
                )
            )
            is None
        )
        assert (
            db_session.scalar(
                select(TrustPacketReviewedImportGate).where(
                    TrustPacketReviewedImportGate.skill_slug == SKILL_SLUG
                )
            )
            is None
        )
        assert (
            db_session.scalar(
                select(TrustPacketGenerationRun).where(
                    TrustPacketGenerationRun.skill_slug == SKILL_SLUG
                )
            )
            is None
        )
        assert (
            db_session.scalar(
                select(TrustPacketProjectionCache).where(
                    TrustPacketProjectionCache.skill_slug == SECOND_SKILL_SLUG
                )
            )
            is not None
        )


def test_delete_route_returns_not_found_for_missing_skill(
    admin_user: DATestUser,
) -> None:
    response = requests.delete(
        f"{API_SERVER_URL}/trust-packet/skills/{SKILL_SLUG}",
        headers=admin_user.headers,
    )

    assert response.status_code == 404
    assert response.json() == {
        "error_code": "NOT_FOUND",
        "detail": "Trust packet skill not found",
    }


def _delete_projection_cache_rows() -> None:
    with get_session_with_current_tenant() as db_session:
        db_session.execute(
            delete(TrustPacketReviewedImportGate).where(
                TrustPacketReviewedImportGate.skill_slug.in_(
                    {SKILL_SLUG, INVALID_SKILL_SLUG, SECOND_SKILL_SLUG}
                )
            )
        )
        db_session.execute(
            delete(TrustPacketPilotOutcome).where(
                TrustPacketPilotOutcome.skill_slug.in_(
                    {SKILL_SLUG, INVALID_SKILL_SLUG, SECOND_SKILL_SLUG}
                )
            )
        )
        db_session.execute(
            delete(TrustPacketProjectionCache).where(
                TrustPacketProjectionCache.skill_slug.in_(
                    {SKILL_SLUG, INVALID_SKILL_SLUG, SECOND_SKILL_SLUG}
                )
            )
        )
        db_session.execute(
            delete(TrustPacketGenerationRun).where(
                TrustPacketGenerationRun.skill_slug.in_(
                    {SKILL_SLUG, INVALID_SKILL_SLUG, SECOND_SKILL_SLUG}
                )
            )
        )
        db_session.commit()


def _seed_projection_cache(
    *,
    skill_slug: str = SKILL_SLUG,
    source_bundle_hash: str = SOURCE_BUNDLE_HASH,
    artifact_root: str = ARTIFACT_ROOT,
    publish_state: GitHubPublishState = GitHubPublishState.UPDATED,
    last_refreshed_at: datetime | None = None,
    pr_url: str | None = PR_URL,
    generation_run_id: str = RUN_ID,
) -> None:
    refreshed_at = last_refreshed_at or datetime.now(timezone.utc)
    run_uuid = UUID(generation_run_id)
    entry = TrustPacketProjectionCacheWrite(
        generation_run_id=run_uuid,
        skill_slug=skill_slug,
        source_bundle_hash=source_bundle_hash,
        artifact_root=artifact_root,
        github_target_owner=TARGET_OWNER,
        github_target_repo=TARGET_REPO,
        pr_url=pr_url,
        pr_head_sha=HEAD_SHA,
        validated_head_sha=HEAD_SHA,
        check_status=ProjectionCheckStatus.PASSED,
        publish_state=publish_state,
        generation_status=TrustPacketGenerationStatus.SUCCEEDED,
        last_refreshed_at=refreshed_at,
    )
    with get_session_with_current_tenant() as db_session:
        existing_run = db_session.get(TrustPacketGenerationRun, run_uuid)
        if existing_run is None:
            db_session.add(
                TrustPacketGenerationRun(
                    id=run_uuid,
                    skill_slug=skill_slug,
                    source_bundle_hash=source_bundle_hash,
                    idempotency_key=f"integration-projection-{generation_run_id}",
                    status=TrustPacketGenerationStatus.SUCCEEDED.value,
                    request_payload={"seed": "projection_api_test"},
                    artifact_root=artifact_root,
                    created_by="integration-test",
                    updated_at=refreshed_at,
                )
            )
            db_session.flush()
        upsert_projection_cache_entry(db_session, entry, now=refreshed_at)


def _seed_reviewed_import_gate(
    *,
    timestamp: datetime | None = None,
    recorded_by: str = "integration-test@example.com",
    imported_by: str = "integration-test@example.com",
    outcome_overrides: Mapping[str, object] | None = None,
) -> None:
    gate_timestamp = timestamp or datetime(2026, 5, 24, 12, 0, tzinfo=timezone.utc)
    outcome_payload: dict[str, object] = {
        "skill_slug": SKILL_SLUG,
        "source_bundle_hash": SOURCE_BUNDLE_HASH,
        "pr_url": PR_URL,
        "pr_head_sha": HEAD_SHA,
        "validated_head_sha": HEAD_SHA,
        "check_status": "passed",
        "reviewer_email": "techlead@swish.example",
        "reviewer_decision": "merged",
        "github_merge_state": "merged",
        "blocker_state": "none",
        "runtime_profile": "elevenlabs",
        "runtime_test_status": "passed",
        "runtime_test_owner": "swish",
        "runtime_test_notes": "Server verified reviewed/import evidence.",
    }
    if outcome_overrides is not None:
        outcome_payload.update(outcome_overrides)

    with get_session_with_current_tenant() as db_session:
        create_verified_reviewed_import_gate(
            db_session=db_session,
            outcome=PilotOutcomeEvidence.model_validate(outcome_payload),
            recorded_by=recorded_by,
            recorded_at=gate_timestamp,
            imported_by=imported_by,
            imported_at=gate_timestamp,
        )
