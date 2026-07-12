import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from datetime import UTC
from pathlib import Path
from typing import Any
from uuid import UUID
from uuid import uuid4

from celery import shared_task
from celery import Task
from github import Github
from github import RateLimitExceededException
from github import UnknownObjectException
from github.GithubException import GithubException
from github.GitRef import GitRef
from github.Repository import Repository
from pydantic import BaseModel
from pydantic import ConfigDict
from redis.lock import Lock as RedisLock
from sqlalchemy.orm import Session

from onyx.background.celery.apps.app_base import task_logger
from onyx.configs.constants import OnyxCeleryPriority
from onyx.configs.constants import OnyxCeleryQueues
from onyx.configs.constants import OnyxCeleryTask
from onyx.db.engine.sql_engine import get_session_with_current_tenant
from onyx.db.github_install import get_github_install
from onyx.db.models import TrustPacketGenerationRun
from onyx.db.trust_packet_generation import claim_generation_run
from onyx.db.trust_packet_generation import get_generation_run_by_id
from onyx.db.trust_packet_generation import mark_generation_cancelled
from onyx.db.trust_packet_generation import mark_generation_deadline_exceeded
from onyx.db.trust_packet_generation import mark_generation_failed
from onyx.db.trust_packet_generation import mark_generation_succeeded
from onyx.db.trust_packet_generation import record_generation_checkpoint
from onyx.db.trust_packet_projection import upsert_projection_cache_from_publish_result
from onyx.db.trust_packet_source_snapshot import get_approved_source_snapshot_by_hash
from onyx.error_handling.exceptions import OnyxError
from onyx.file_store.file_store import get_default_file_store
from onyx.redis.redis_pool import get_redis_client
from onyx.redis.tenant_redis_client import TenantRedisClient
from onyx.skills.trust_packet.artifact_store import hydrate_artifact_folder
from onyx.skills.trust_packet.artifact_store import persist_artifact_folder
from onyx.skills.trust_packet.artifacts import DraftEvidenceInput
from onyx.skills.trust_packet.artifacts import DraftPilotCaseInput
from onyx.skills.trust_packet.artifacts import DraftPolicyClaimInput
from onyx.skills.trust_packet.artifacts import write_draft_skill_artifacts
from onyx.skills.trust_packet.artifacts import write_draft_trust_packet_artifacts
from onyx.skills.trust_packet.authoring_lifecycle import AUTHORING_ARTIFACT_VERSION
from onyx.skills.trust_packet.authoring_lifecycle import build_authoring_artifact_spec
from onyx.skills.trust_packet.authoring_lifecycle import (
    TrustPacketAuthoringGenerationPayload,
)
from onyx.skills.trust_packet.errors import get_error_spec
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.github_auth import GITHUB_APP_ID_ENV
from onyx.skills.trust_packet.github_auth import GITHUB_APP_PRIVATE_KEY_ENV
from onyx.skills.trust_packet.github_auth import mint_installation_token
from onyx.skills.trust_packet.github_publisher import derive_publish_branch_key
from onyx.skills.trust_packet.github_publisher import GitHubPublishClientError
from onyx.skills.trust_packet.github_publisher import GitHubPublishRequest
from onyx.skills.trust_packet.github_publisher import GitHubPublishResult
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubPullRequest
from onyx.skills.trust_packet.github_publisher import GitHubPullRequestState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.github_publisher import publish_trust_packet
from onyx.skills.trust_packet.github_publisher import PublishLock
from onyx.skills.trust_packet.github_publisher import TrustPacketGitHubClient
from onyx.skills.trust_packet.jobs import ensure_generation_can_continue
from onyx.skills.trust_packet.jobs import TrustPacketGenerationCheckpointName
from onyx.skills.trust_packet.jobs import TrustPacketGenerationState
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.jobs import TrustPacketRetryClassification
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot

TRUST_PACKET_GENERATION_EXPIRES_SECONDS = 15 * 60
# Manual "Suggest Skills" triggers reuse the hourly detection task; expire the
# message after one beat interval so a stale manual request never piles up
# behind the scheduled cycle.
TRUST_PACKET_DETECTION_EXPIRES_SECONDS = 15 * 60
TRUST_PACKET_GENERATION_LOCK_SECONDS = 35 * 60
TRUST_PACKET_GENERATION_INTERNAL_DEADLINE_SECONDS = 30 * 60
TRUST_PACKET_GITHUB_PUBLISH_LOCK_SECONDS = 5 * 60
TRUST_PACKET_GITHUB_PUBLISH_LOCK_PREFIX = "trust_packet:github_publish"


class DraftTrustPacketGenerationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    snapshot: ApprovedSourceSnapshot
    generated_at: str
    claims: tuple[DraftPolicyClaimInput, ...]
    evidence: tuple[DraftEvidenceInput, ...]
    pilot_cases: tuple[DraftPilotCaseInput, ...]


@dataclass(frozen=True, slots=True)
class _AuthoringGenerationPayloadContext:
    payload: TrustPacketAuthoringGenerationPayload
    snapshot: ApprovedSourceSnapshot


class _PyGitHubTrustPacketClient:
    def __init__(
        self,
        *,
        token_fn: Callable[[], str],
        target: GitHubRepoTarget,
    ) -> None:
        self._token_fn = token_fn
        self._target = target
        self._repo: Repository | None = None

    def get_open_pull_request(self, branch_key: str) -> GitHubPullRequest | None:
        try:
            pulls = self._repository().get_pulls(
                state="all",
                head=f"{self._target.owner}:{branch_key}",
            )
            matches = pulls.get_page(0)
        except Exception as exc:
            raise _github_publish_error("get_open_pull_request", exc) from exc
        if not matches:
            return None
        return self._pull_request_from_github(matches[0])

    def repository_actions_enabled(self) -> bool:
        try:
            self._repository().get_workflows().get_page(0)
        except Exception as exc:
            raise _github_publish_error("repository_actions_enabled", exc) from exc
        return True

    def upsert_branch_files(
        self,
        *,
        branch_key: str,
        expected_head_sha: str | None,
        files: dict[str, str],
    ) -> str:
        repo = self._repository()
        self._get_or_create_branch_ref(
            repo=repo,
            branch_key=branch_key,
            expected_head_sha=expected_head_sha,
        )
        for path, content in sorted(files.items()):
            try:
                existing = repo.get_contents(path, ref=branch_key)
                if isinstance(existing, list):
                    raise GitHubPublishClientError("path_is_directory")
                if existing.decoded_content.decode("utf-8") == content:
                    continue
                repo.update_file(
                    path=path,
                    message=f"Update {path}",
                    content=content,
                    sha=existing.sha,
                    branch=branch_key,
                )
            except UnknownObjectException:
                try:
                    repo.create_file(
                        path=path,
                        message=f"Create {path}",
                        content=content,
                        branch=branch_key,
                    )
                except Exception as exc:
                    raise _github_publish_error("upsert_branch_files", exc) from exc
            except GitHubPublishClientError:
                raise
            except Exception as exc:
                raise _github_publish_error("upsert_branch_files", exc) from exc

        try:
            branch_ref = repo.get_git_ref(f"heads/{branch_key}")
        except Exception as exc:
            raise _github_publish_error("upsert_branch_files", exc) from exc
        return str(branch_ref.object.sha)

    def create_draft_pull_request(
        self,
        *,
        branch_key: str,
        title: str,
        body: str,
    ) -> GitHubPullRequest:
        repo = self._repository()
        try:
            pr = repo.create_pull(
                base=str(repo.default_branch),
                head=branch_key,
                title=title,
                body=body,
                draft=True,
            )
        except Exception as exc:
            raise _github_publish_error("create_draft_pull_request", exc) from exc
        return self._pull_request_from_github(pr)

    def update_pull_request_body(
        self,
        *,
        number: int,
        body: str,
    ) -> None:
        try:
            self._repository().get_pull(number).edit(body=body)
        except Exception as exc:
            raise _github_publish_error("update_pull_request_body", exc) from exc

    def _repository(self) -> Repository:
        if self._repo is None:
            try:
                client = Github(self._token_fn(), per_page=100)
                self._repo = client.get_repo(
                    f"{self._target.owner}/{self._target.repo}"
                )
            except Exception as exc:
                raise _github_publish_error("repository", exc) from exc
        return self._repo

    def _get_or_create_branch_ref(
        self,
        *,
        repo: Repository,
        branch_key: str,
        expected_head_sha: str | None,
    ) -> GitRef:
        try:
            branch_ref = repo.get_git_ref(f"heads/{branch_key}")
            current_head_sha = str(branch_ref.object.sha)
            if expected_head_sha is not None and current_head_sha != expected_head_sha:
                raise GitHubPublishClientError(
                    "check_stale",
                    head_sha=current_head_sha,
                )
            return branch_ref
        except UnknownObjectException as exc:
            if expected_head_sha is not None:
                raise GitHubPublishClientError("branch_deleted") from exc
            try:
                default_ref = repo.get_git_ref(f"heads/{repo.default_branch}")
                repo.create_git_ref(
                    ref=f"refs/heads/{branch_key}",
                    sha=str(default_ref.object.sha),
                )
                return repo.get_git_ref(f"heads/{branch_key}")
            except Exception as create_exc:
                raise _github_publish_error(
                    "upsert_branch_files",
                    create_exc,
                ) from create_exc
        except Exception as exc:
            raise _github_publish_error("upsert_branch_files", exc) from exc

    @staticmethod
    def _pull_request_from_github(pull_request: Any) -> GitHubPullRequest:
        return GitHubPullRequest(
            number=int(pull_request.number),
            url=str(pull_request.html_url),
            head_sha=str(pull_request.head.sha),
            state=GitHubPullRequestState(str(pull_request.state)),
            merged=bool(getattr(pull_request, "merged", False)),
        )


class _RedisPublishLock:
    def __init__(
        self,
        *,
        redis_client: TenantRedisClient,
        timeout_seconds: int = TRUST_PACKET_GITHUB_PUBLISH_LOCK_SECONDS,
    ) -> None:
        self._redis_client = redis_client
        self._timeout_seconds = timeout_seconds
        self._held_locks: dict[str, RedisLock] = {}

    def acquire(self, branch_key: str) -> bool:
        lock = self._redis_client.lock(
            f"{TRUST_PACKET_GITHUB_PUBLISH_LOCK_PREFIX}:{branch_key}",
            timeout=self._timeout_seconds,
            thread_local=False,
        )
        acquired = bool(lock.acquire(blocking=False))
        if acquired:
            self._held_locks[branch_key] = lock
        return acquired

    def release(self, branch_key: str) -> None:
        lock = self._held_locks.pop(branch_key, None)
        if lock is None:
            return
        try:
            lock.release()
        except Exception:
            task_logger.warning(
                "Failed to release trust packet GitHub publish lock branch_key=%s",
                branch_key,
                exc_info=True,
            )


def _github_publish_error(
    operation: str,
    exc: Exception,
) -> GitHubPublishClientError:
    # Typed OnyxError (e.g. from mint_installation_token in token_fn) is a
    # reconnect signal (D-06); never downconvert it to "unknown_error".
    if isinstance(exc, OnyxError):
        raise exc
    if isinstance(exc, GitHubPublishClientError):
        return exc
    if isinstance(exc, RateLimitExceededException):
        return GitHubPublishClientError("rate_limited")
    if isinstance(exc, UnknownObjectException):
        return GitHubPublishClientError(_unknown_object_error_name(operation))
    if isinstance(exc, GithubException):
        message = _github_exception_message(exc)
        lowered_message = message.lower()
        if operation == "repository_actions_enabled" and (
            "actions are disabled" in lowered_message
            or "github actions are disabled" in lowered_message
        ):
            return GitHubPublishClientError("actions_disabled")
        if exc.status in (401, 403):
            return GitHubPublishClientError("permission_denied")
        if exc.status == 404:
            return GitHubPublishClientError(_unknown_object_error_name(operation))
        if exc.status == 409 and operation == "repository_actions_enabled":
            return GitHubPublishClientError("actions_disabled")
        if (
            exc.status == 422
            and operation == "upsert_branch_files"
            and "reference does not exist" in lowered_message
        ):
            return GitHubPublishClientError("branch_deleted")
        _log_unknown_github_publish_error(
            operation=operation,
            exc=exc,
            github_status=exc.status,
            github_message=message,
        )
        return GitHubPublishClientError("unknown_error")
    _log_unknown_github_publish_error(operation=operation, exc=exc)
    return GitHubPublishClientError("unknown_error")


def _unknown_object_error_name(operation: str) -> str:
    if operation == "repository_actions_enabled":
        return "actions_disabled"
    if operation == "upsert_branch_files":
        return "branch_deleted"
    if operation == "update_pull_request_body":
        return "pr_inaccessible"
    return "unknown_error"


def _log_unknown_github_publish_error(
    *,
    operation: str,
    exc: Exception,
    github_status: int | None = None,
    github_message: str | None = None,
) -> None:
    task_logger.warning(
        "Unclassified trust packet GitHub publish error operation=%s "
        "exception_type=%s github_status=%s github_message=%s",
        operation,
        type(exc).__name__,
        github_status,
        github_message,
    )


def _github_exception_message(exc: GithubException) -> str:
    if exc.message:
        return str(exc.message)
    if isinstance(exc.data, dict):
        raw_message = exc.data.get("message")
        if isinstance(raw_message, str):
            return raw_message
    return ""


def _configured_github_publish_dependencies(
    *,
    tenant_id: str,
) -> tuple[TrustPacketGitHubClient | None, PublishLock | None]:
    # (1) Genuine missing-env => unconfigured (None, None), NOT an error.
    app_id_str = os.environ.get(GITHUB_APP_ID_ENV)
    pem = os.environ.get(GITHUB_APP_PRIVATE_KEY_ENV)
    if not app_id_str or not pem:
        return None, None

    # (2) No install row for this tenant => unconfigured (None, None). A DB
    # error here is transient infrastructure, not a credential problem: this
    # resolver runs OUTSIDE process_trust_packet_generation_run's OnyxError
    # envelope (call sites in run_trust_packet_generation / _republish), so a
    # propagating exception would crash-loop the Celery task rather than mark
    # the run. Log and treat as unconfigured instead (D-06).
    try:
        with get_session_with_current_tenant() as db_session:
            install = get_github_install(db_session)
    except Exception:
        task_logger.exception(
            "Failed to load GitHub install row tenant_id=%s", tenant_id
        )
        return None, None
    if install is None:
        return None, None

    # (3) Env present + install row exists. A bad App ID or private key is a
    # genuine credential misconfiguration, but we deliberately do NOT validate
    # it eagerly here — an eager OnyxError would escape the run's envelope (see
    # above) and crash-loop instead of routing to reconnect. The failure
    # surfaces lazily inside token_fn -> mint_installation_token (a non-int App
    # ID degrades to app_id=0, so the mint fails), which raises a typed
    # OnyxError UNDER process_'s try -> reconnect state (D-06).
    target = GitHubRepoTarget(owner=install.target_owner, repo=install.target_repo)
    installation_id = install.installation_id

    def token_fn() -> str:
        return mint_installation_token(app_pem=pem, installation_id=installation_id)

    return (
        _PyGitHubTrustPacketClient(token_fn=token_fn, target=target),
        _RedisPublishLock(redis_client=get_redis_client(tenant_id=tenant_id)),
    )


def enqueue_trust_packet_generation(app: Any, run_id: UUID, tenant_id: str) -> None:
    app.send_task(
        OnyxCeleryTask.TRUST_PACKET_GENERATION_TASK,
        kwargs={"run_id": str(run_id), "tenant_id": tenant_id},
        queue=OnyxCeleryQueues.PRIMARY,
        priority=OnyxCeleryPriority.MEDIUM,
        expires=TRUST_PACKET_GENERATION_EXPIRES_SECONDS,
        headers={"enqueued_at": time.time()},
    )


def enqueue_trust_packet_detection(
    app: Any,
    tenant_id: str,
    mode: str = "incremental",
    reasoning_effort: str | None = None,
    business_types: list[str] | None = None,
) -> None:
    """Manually enqueue the same per-tenant detection + auto-PR cycle the hourly
    beat runs. ``mode`` is "full" (button-driven corpus sweep) or "incremental"
    (cheap recent-only pass; the beat default). ``reasoning_effort`` optionally
    overrides the detection LLM reasoning effort; when omitted the task falls
    back to MEDIUM. ``business_types`` (catalog vertical values) switches the
    run into catalog-fill mode; omitted/empty keeps the legacy open-ended sweep."""
    kwargs: dict[str, Any] = {"tenant_id": tenant_id, "mode": mode}
    if reasoning_effort is not None:
        kwargs["reasoning_effort"] = reasoning_effort
    if business_types:
        kwargs["business_types"] = business_types
    app.send_task(
        OnyxCeleryTask.CHECK_FOR_TRUST_PACKET_DETECTION,
        kwargs=kwargs,
        queue=OnyxCeleryQueues.PRIMARY,
        priority=OnyxCeleryPriority.LOW,
        expires=TRUST_PACKET_DETECTION_EXPIRES_SECONDS,
        headers={"enqueued_at": time.time()},
    )


def enqueue_trust_packet_republish(app: Any, run_id: UUID, tenant_id: str) -> None:
    app.send_task(
        OnyxCeleryTask.TRUST_PACKET_REPUBLISH_TASK,
        kwargs={"run_id": str(run_id), "tenant_id": tenant_id},
        queue=OnyxCeleryQueues.PRIMARY,
        priority=OnyxCeleryPriority.MEDIUM,
        expires=TRUST_PACKET_GENERATION_EXPIRES_SECONDS,
        headers={"enqueued_at": time.time()},
    )


def process_trust_packet_generation_run(
    *,
    db_session: Session,
    run_id: UUID,
    owner_token: str,
    now_fn: Callable[[], datetime] = lambda: datetime.now(UTC),
    lock_seconds: int = TRUST_PACKET_GENERATION_LOCK_SECONDS,
    internal_deadline_seconds: int = (
        TRUST_PACKET_GENERATION_INTERNAL_DEADLINE_SECONDS
    ),
    github_client: TrustPacketGitHubClient | None = None,
    publish_lock: PublishLock | None = None,
) -> None:
    claimed = claim_generation_run(
        db_session=db_session,
        run_id=run_id,
        owner_token=owner_token,
        now=now_fn(),
        lock_seconds=lock_seconds,
        internal_deadline_seconds=internal_deadline_seconds,
    )
    if claimed is None:
        _cancel_if_requested_without_active_claim(
            db_session=db_session,
            run_id=run_id,
            now=now_fn(),
        )
        return

    try:
        _ensure_current_run_can_continue(
            db_session=db_session,
            run_id=run_id,
            now=now_fn(),
        )
        _record_checkpoint(
            db_session=db_session,
            run_id=run_id,
            name=TrustPacketGenerationCheckpointName.SNAPSHOT_LOADED,
            message="Loaded approved source snapshot.",
            percent=20,
        )
        _ensure_current_run_can_continue(
            db_session=db_session,
            run_id=run_id,
            now=now_fn(),
        )
        _record_checkpoint(
            db_session=db_session,
            run_id=run_id,
            name=TrustPacketGenerationCheckpointName.RETRIEVAL_VERIFIED,
            message="Verified generated evidence stays inside the approved snapshot.",
            percent=40,
        )
        _record_checkpoint(
            db_session=db_session,
            run_id=run_id,
            name=TrustPacketGenerationCheckpointName.CLAIMS_EXTRACTED,
            message="Prepared draft claims and pilot cases.",
            percent=65,
        )
        payload = _generation_payload_from_run(db_session=db_session, run=claimed)
        artifact_root = _write_artifacts_for_run(
            run=claimed,
            payload=payload,
            generated_at=_format_utc_timestamp(now_fn()),
        )
        # Mirror the folder into shared storage so any dyno (the web tier that
        # later builds the projection) can rehydrate it — the local write above
        # only lands on this worker's ephemeral disk. Persist BEFORE marking the
        # run SUCCEEDED so a run that cannot be made durable never claims success.
        persist_artifact_folder(artifact_root, file_store=get_default_file_store())
        _record_checkpoint(
            db_session=db_session,
            run_id=run_id,
            name=TrustPacketGenerationCheckpointName.ARTIFACTS_WRITTEN,
            message="Wrote draft trust-packet artifacts.",
            percent=90,
        )
        _ensure_current_run_can_continue(
            db_session=db_session,
            run_id=run_id,
            now=now_fn(),
        )
        _record_checkpoint(
            db_session=db_session,
            run_id=run_id,
            name=TrustPacketGenerationCheckpointName.VALIDATED,
            message="Validated draft trust-packet artifacts.",
            percent=100,
        )
        success_time = now_fn()
        _ensure_current_run_can_continue(
            db_session=db_session,
            run_id=run_id,
            now=success_time,
        )
        succeeded = mark_generation_succeeded(
            db_session=db_session,
            run_id=run_id,
            artifact_root=str(artifact_root),
            now=success_time,
            owner_token=owner_token,
        )
        if succeeded is None:
            _cancel_if_requested_without_active_claim(
                db_session=db_session,
                run_id=run_id,
                now=now_fn(),
                owner_token=owner_token,
            )
        else:
            _publish_and_project_authoring_run(
                db_session=db_session,
                run=succeeded,
                payload=payload,
                artifact_root=artifact_root,
                github_client=github_client,
                publish_lock=publish_lock,
                now=success_time,
            )
    except OnyxError as e:
        _mark_generation_error(
            db_session=db_session,
            run_id=run_id,
            owner_token=owner_token,
            error=e,
            now=now_fn(),
        )
    except Exception as e:
        task_logger.exception("Trust packet generation failed run_id=%s", run_id)
        failed = mark_generation_failed(
            db_session=db_session,
            run_id=run_id,
            retry_classification=TrustPacketRetryClassification.TERMINAL,
            terminal_error_code="TP_GENERATION_ARTIFACT_INVALID",
            terminal_error_message=str(e),
            now=now_fn(),
            owner_token=owner_token,
        )
        if failed is None:
            _cancel_if_requested_without_active_claim(
                db_session=db_session,
                run_id=run_id,
                now=now_fn(),
                owner_token=owner_token,
            )


def _generation_payload_from_run(
    *,
    db_session: Session,
    run: TrustPacketGenerationRun,
) -> DraftTrustPacketGenerationPayload | _AuthoringGenerationPayloadContext:
    raw_payload = run.request_payload
    if raw_payload.get("artifact_version") == AUTHORING_ARTIFACT_VERSION:
        payload = TrustPacketAuthoringGenerationPayload.model_validate(raw_payload)
        if payload.skill_slug != run.skill_slug:
            raise onyx_error_for("TP_GENERATION_ARTIFACT_INVALID")
        if payload.source_bundle_hash != run.source_bundle_hash:
            raise onyx_error_for("TP_SOURCE_DRIFT")

        snapshot = get_approved_source_snapshot_by_hash(
            db_session,
            skill_slug=run.skill_slug,
            source_bundle_hash=run.source_bundle_hash,
        )
        if snapshot is None:
            raise onyx_error_for("TP_SOURCE_MISSING_IDENTITY")
        if any(entry.revoked for entry in snapshot.entries):
            raise onyx_error_for("TP_SOURCE_REVOKED")
        return _AuthoringGenerationPayloadContext(payload=payload, snapshot=snapshot)

    payload = DraftTrustPacketGenerationPayload.model_validate(raw_payload)
    if payload.snapshot.skill_slug != run.skill_slug:
        raise onyx_error_for("TP_GENERATION_ARTIFACT_INVALID")
    if payload.snapshot.snapshot_hash != run.source_bundle_hash:
        raise onyx_error_for("TP_SOURCE_DRIFT")
    return payload


def _write_artifacts_for_run(
    *,
    run: TrustPacketGenerationRun,
    payload: DraftTrustPacketGenerationPayload | _AuthoringGenerationPayloadContext,
    generated_at: str,
) -> Path:
    if isinstance(payload, DraftTrustPacketGenerationPayload):
        return write_draft_trust_packet_artifacts(
            output_root=_artifact_output_root(
                run.artifact_root,
                payload.snapshot.skill_slug,
            ),
            snapshot=payload.snapshot,
            generated_at=payload.generated_at,
            claims=payload.claims,
            evidence=payload.evidence,
            pilot_cases=payload.pilot_cases,
        )

    spec = build_authoring_artifact_spec(
        payload=payload.payload,
        snapshot=payload.snapshot,
        generated_at=generated_at,
    )
    return write_draft_skill_artifacts(
        output_root=_artifact_output_root(
            run.artifact_root, payload.payload.skill_slug
        ),
        spec=spec,
    )


def _publish_and_project_authoring_run(
    *,
    db_session: Session,
    run: TrustPacketGenerationRun,
    payload: DraftTrustPacketGenerationPayload | _AuthoringGenerationPayloadContext,
    artifact_root: Path,
    github_client: TrustPacketGitHubClient | None,
    publish_lock: PublishLock | None,
    now: datetime,
) -> None:
    if not isinstance(payload, _AuthoringGenerationPayloadContext):
        return

    publish_request = GitHubPublishRequest(
        target=payload.payload.publish_target,
        artifact_root=artifact_root,
        skill_slug=payload.payload.skill_slug,
        source_bundle_hash=payload.payload.source_bundle_hash,
        run_id=str(run.id),
        expected_head_sha=payload.payload.expected_head_sha,
    )

    if github_client is None or publish_lock is None:
        task_logger.warning(
            "Trust packet GitHub publishing is not configured run_id=%s",
            run.id,
        )
        not_configured_result = GitHubPublishResult(
            state=GitHubPublishState.PUBLISH_NOT_CONFIGURED,
            branch_key=derive_publish_branch_key(
                skill_slug=publish_request.skill_slug,
                source_bundle_hash=publish_request.source_bundle_hash,
            ),
            pr_url=None,
            head_sha=None,
        )
        upsert_projection_cache_from_publish_result(
            db_session,
            publish_request,
            not_configured_result,
            generation_run_id=run.id,
            now=now,
        )
        return

    publish_result = publish_trust_packet(
        request=publish_request,
        client=github_client,
        publish_lock=publish_lock,
    )
    upsert_projection_cache_from_publish_result(
        db_session,
        publish_request,
        publish_result,
        generation_run_id=run.id,
        now=now,
    )


def _artifact_output_root(artifact_root: str, skill_slug: str) -> Path:
    root = Path(artifact_root)
    if root.name == skill_slug:
        return root.parent
    return root


def _format_utc_timestamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _record_checkpoint(
    *,
    db_session: Session,
    run_id: UUID,
    name: TrustPacketGenerationCheckpointName,
    message: str,
    percent: int,
) -> None:
    record_generation_checkpoint(
        db_session=db_session,
        run_id=run_id,
        name=name,
        message=message,
        percent=percent,
    )
    db_session.commit()


def _ensure_current_run_can_continue(
    *,
    db_session: Session,
    run_id: UUID,
    now: datetime,
) -> None:
    db_session.expire_all()
    run = get_generation_run_by_id(db_session, run_id)
    if run is None:
        raise ValueError(f"Generation run {run_id} was not found")
    ensure_generation_can_continue(
        TrustPacketGenerationState(
            idempotency_key=run.idempotency_key,
            status=TrustPacketGenerationStatus(run.status),
            lock_expires_at=run.lock_expires_at,
            internal_deadline_at=run.internal_deadline_at,
            cancel_requested_at=run.cancel_requested_at,
        ),
        now=now,
    )


def _cancel_if_requested_without_active_claim(
    *,
    db_session: Session,
    run_id: UUID,
    now: datetime,
    owner_token: str | None = None,
) -> None:
    db_session.expire_all()
    run = get_generation_run_by_id(db_session, run_id)
    if run is None:
        task_logger.warning("Trust packet generation run not found: %s", run_id)
        return
    if run.status == TrustPacketGenerationStatus.CANCEL_REQUESTED.value:
        mark_generation_cancelled(
            db_session=db_session,
            run_id=run_id,
            now=now,
            owner_token=owner_token,
        )


def _mark_generation_error(
    *,
    db_session: Session,
    run_id: UUID,
    owner_token: str,
    error: OnyxError,
    now: datetime,
) -> None:
    error_code = _trust_packet_error_code(error)
    if error_code == "TP_GENERATION_CANCELLED":
        mark_generation_cancelled(
            db_session=db_session,
            run_id=run_id,
            now=now,
            owner_token=owner_token,
        )
        return
    if error_code == "TP_GENERATION_DEADLINE_EXCEEDED":
        marked_deadline = mark_generation_deadline_exceeded(
            db_session=db_session,
            run_id=run_id,
            now=now,
            owner_token=owner_token,
        )
        if marked_deadline is None:
            _cancel_if_requested_without_active_claim(
                db_session=db_session,
                run_id=run_id,
                now=now,
                owner_token=owner_token,
            )
        return

    spec = get_error_spec(error_code)
    failed = mark_generation_failed(
        db_session=db_session,
        run_id=run_id,
        retry_classification=(
            TrustPacketRetryClassification.RETRYABLE
            if spec.retryable
            else TrustPacketRetryClassification.TERMINAL
        ),
        terminal_error_code=error_code,
        terminal_error_message=error.detail,
        now=now,
        owner_token=owner_token,
    )
    if failed is None:
        _cancel_if_requested_without_active_claim(
            db_session=db_session,
            run_id=run_id,
            now=now,
            owner_token=owner_token,
        )


def _trust_packet_error_code(error: OnyxError) -> str:
    code = error.detail.split(":", 1)[0]
    try:
        get_error_spec(code)
    except KeyError:
        return "TP_GENERATION_ARTIFACT_INVALID"
    return code


@shared_task(
    name=OnyxCeleryTask.TRUST_PACKET_GENERATION_TASK,
    ignore_result=True,
    bind=True,
    acks_late=False,
    track_started=True,
)
def run_trust_packet_generation(self: Task, *, run_id: str, tenant_id: str) -> None:
    try:
        parsed_run_id = UUID(run_id)
    except ValueError:
        task_logger.exception("Invalid trust packet generation run id: %s", run_id)
        return

    owner_token = getattr(self.request, "id", None) or f"celery-{uuid4()}"
    task_logger.info("Accepted trust packet generation run: %s", parsed_run_id)
    github_client, publish_lock = _configured_github_publish_dependencies(
        tenant_id=tenant_id
    )
    with get_session_with_current_tenant() as db_session:
        process_trust_packet_generation_run(
            db_session=db_session,
            run_id=parsed_run_id,
            owner_token=owner_token,
            github_client=github_client,
            publish_lock=publish_lock,
        )


def republish_trust_packet_authoring_run(
    *,
    db_session: Session,
    run_id: UUID,
    github_client: TrustPacketGitHubClient | None,
    publish_lock: PublishLock | None,
    now_fn: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> None:
    run = get_generation_run_by_id(db_session, run_id)
    if run is None:
        task_logger.warning("Trust packet republish run not found: %s", run_id)
        return
    if TrustPacketGenerationStatus(run.status) != TrustPacketGenerationStatus.SUCCEEDED:
        task_logger.info(
            "Trust packet republish skipped because run is not SUCCEEDED "
            "run_id=%s status=%s",
            run_id,
            run.status,
        )
        return

    payload = _generation_payload_from_run(db_session=db_session, run=run)
    artifact_root = Path(run.artifact_root)
    # Republish can run on a dyno that never held the generated folder locally;
    # rehydrate it from shared storage before the publisher reads the tree.
    hydrate_artifact_folder(artifact_root, file_store=get_default_file_store())
    _publish_and_project_authoring_run(
        db_session=db_session,
        run=run,
        payload=payload,
        artifact_root=artifact_root,
        github_client=github_client,
        publish_lock=publish_lock,
        now=now_fn(),
    )


@shared_task(
    name=OnyxCeleryTask.TRUST_PACKET_REPUBLISH_TASK,
    ignore_result=True,
    bind=True,
    acks_late=False,
    track_started=True,
)
def run_trust_packet_republish(
    self: Task,  # noqa: ARG001
    *,
    run_id: str,
    tenant_id: str,
) -> None:
    try:
        parsed_run_id = UUID(run_id)
    except ValueError:
        task_logger.exception("Invalid trust packet republish run id: %s", run_id)
        return

    task_logger.info("Accepted trust packet republish run: %s", parsed_run_id)
    github_client, publish_lock = _configured_github_publish_dependencies(
        tenant_id=tenant_id
    )
    with get_session_with_current_tenant() as db_session:
        republish_trust_packet_authoring_run(
            db_session=db_session,
            run_id=parsed_run_id,
            github_client=github_client,
            publish_lock=publish_lock,
        )
