from datetime import datetime
from datetime import UTC
from pathlib import Path
from types import SimpleNamespace
from types import TracebackType
from typing import Any
from typing import cast
from unittest.mock import Mock
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from onyx.background.celery.tasks.trust_packet_generation import (
    tasks as generation_tasks,
)
from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    enqueue_trust_packet_generation,
)
from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    process_trust_packet_generation_run,
)
from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    republish_trust_packet_authoring_run,
)
from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    run_trust_packet_generation,
)
from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    TRUST_PACKET_GENERATION_EXPIRES_SECONDS,
)
from onyx.configs.constants import OnyxCeleryPriority
from onyx.configs.constants import OnyxCeleryQueues
from onyx.configs.constants import OnyxCeleryTask
from onyx.db.models import TrustPacketGenerationRun
from onyx.skills.trust_packet.artifact_specs import DraftSkillArtifactSpec
from onyx.skills.trust_packet.authoring_lifecycle import (
    build_authoring_generation_payload,
)
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_RUNTIME_PROFILE
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_SKILL_SLUG
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_STRUCTURE_REFERENCE_SLUG
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringRequest
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.github_publisher import GitHubPublishClientError
from onyx.skills.trust_packet.github_publisher import GitHubPublishRequest
from onyx.skills.trust_packet.github_publisher import GitHubPublishResult
from onyx.skills.trust_packet.github_publisher import GitHubPublishState
from onyx.skills.trust_packet.github_publisher import GitHubRepoTarget
from onyx.skills.trust_packet.github_publisher import PublishLock
from onyx.skills.trust_packet.github_publisher import TrustPacketGitHubClient
from onyx.skills.trust_packet.jobs import TrustPacketGenerationCheckpointName
from onyx.skills.trust_packet.jobs import TrustPacketGenerationStatus
from onyx.skills.trust_packet.schema import SourceType
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshotEntry


class _FakeApp:
    def __init__(self) -> None:
        self.calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    def send_task(self, *args: object, **kwargs: object) -> None:
        self.calls.append((args, kwargs))


class _FakeSession:
    def commit(self) -> None:
        return None

    def expire_all(self) -> None:
        return None


class _SessionContext:
    def __init__(self, session: Session) -> None:
        self._session = session

    def __enter__(self) -> Session:
        return self._session

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> bool:
        _ = exc_type
        _ = exc
        _ = tb
        return False


class _FakeGitHubRepo:
    default_branch = "main"

    def __init__(self, *, branch_head_sha: str) -> None:
        self._branch_ref = SimpleNamespace(object=SimpleNamespace(sha=branch_head_sha))
        self.ref_reads: list[str] = []
        self.content_reads: list[str] = []
        self.updates: list[dict[str, object]] = []
        self.creates: list[dict[str, object]] = []

    def get_git_ref(self, ref: str) -> SimpleNamespace:
        self.ref_reads.append(ref)
        return self._branch_ref

    def get_contents(self, path: str, *, ref: str) -> object:
        self.content_reads.append(f"{ref}:{path}")
        raise AssertionError("stale branch check should run before file reads")

    def update_file(self, **kwargs: object) -> None:
        self.updates.append(kwargs)

    def create_file(self, **kwargs: object) -> None:
        self.creates.append(kwargs)


@pytest.fixture(autouse=True)
def _stub_artifact_file_store(monkeypatch: pytest.MonkeyPatch) -> None:
    """#280 added FileStore folder mirroring to the generation success path
    (``persist_artifact_folder``) and the republish path (``hydrate_artifact_folder``).
    Both call ``get_default_file_store()``, which needs a live SQL engine. Unit tests
    never init the engine, so no-op the mirror helpers here — the file-store round-trip
    is covered by the artifact_store tests."""
    monkeypatch.setattr(
        generation_tasks, "persist_artifact_folder", lambda *_a, **_k: None
    )
    monkeypatch.setattr(
        generation_tasks, "hydrate_artifact_folder", lambda *_a, **_k: None
    )
    # ``build_authoring_generation_payload`` (used by the _authoring_payload test
    # helper) opens its own tenant session to resolve the GitHub install target;
    # unit tests have no engine, so stub both to a vendor-targeted install.
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_lifecycle.get_session_with_current_tenant",
        lambda: _SessionContext(cast(Session, _FakeSession())),
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_lifecycle.get_github_install",
        lambda *_a, **_k: SimpleNamespace(target_owner="acme", target_repo="skills"),
    )


def test_enqueue_uses_expiration_and_tenant_header() -> None:
    app = _FakeApp()
    run_id = UUID("00000000-0000-0000-0000-000000000123")

    enqueue_trust_packet_generation(
        app=app,
        run_id=run_id,
        tenant_id="tenant_swish",
    )

    assert len(app.calls) == 1
    args, kwargs = app.calls[0]
    assert args == (OnyxCeleryTask.TRUST_PACKET_GENERATION_TASK,)
    assert kwargs["kwargs"] == {"run_id": str(run_id), "tenant_id": "tenant_swish"}
    assert kwargs["queue"] == OnyxCeleryQueues.PRIMARY
    assert kwargs["priority"] == OnyxCeleryPriority.MEDIUM
    assert kwargs["expires"] == TRUST_PACKET_GENERATION_EXPIRES_SECONDS


def test_configured_publish_dependencies_return_none_without_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GITHUB_APP_ID", raising=False)
    monkeypatch.delenv("GITHUB_APP_PRIVATE_KEY", raising=False)

    github_client, publish_lock = (
        generation_tasks._configured_github_publish_dependencies(
            tenant_id="tenant_swish"
        )
    )

    assert github_client is None
    assert publish_lock is None


def test_configured_publish_dependencies_missing_env_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Env present, but no install row => unconfigured (None, None).
    monkeypatch.setenv("GITHUB_APP_ID", "12345")
    monkeypatch.setenv("GITHUB_APP_PRIVATE_KEY", "-----BEGIN-----\nx\n-----END-----")
    monkeypatch.setattr(
        generation_tasks,
        "get_session_with_current_tenant",
        lambda: _SessionContext(cast(Session, _FakeSession())),
    )
    monkeypatch.setattr(generation_tasks, "get_github_install", lambda _db: None)

    github_client, publish_lock = (
        generation_tasks._configured_github_publish_dependencies(
            tenant_id="tenant_swish"
        )
    )

    assert github_client is None
    assert publish_lock is None


def test_configured_publish_dependencies_bad_app_id_defers_to_lazy_mint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    # Env present + install row exists, but App ID is non-int. This resolver
    # runs OUTSIDE process_trust_packet_generation_run's OnyxError envelope, so
    # it must NOT raise eagerly (that would escape the handler and crash-loop
    # the Celery task). Instead it returns a configured client; the credential
    # failure surfaces lazily inside token_fn -> mint_installation_token under
    # the run's try, routing to reconnect (D-06).
    monkeypatch.setenv("GITHUB_APP_ID", "not-an-int")
    monkeypatch.setenv("GITHUB_APP_PRIVATE_KEY", "-----BEGIN-----\nx\n-----END-----")
    monkeypatch.setattr(
        generation_tasks,
        "get_session_with_current_tenant",
        lambda: _SessionContext(cast(Session, _FakeSession())),
    )
    monkeypatch.setattr(
        generation_tasks,
        "get_github_install",
        lambda _db: SimpleNamespace(
            installation_id=42, target_owner="tenant-a-org", target_repo="skills"
        ),
    )

    github_client, publish_lock = (
        generation_tasks._configured_github_publish_dependencies(
            tenant_id="tenant_swish"
        )
    )

    assert github_client is not None
    assert publish_lock is not None


def test_configured_publish_dependencies_db_error_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Env present, but the install-row lookup hits a transient DB error. That is
    # infrastructure, not a credential problem — treat as unconfigured rather
    # than crash-looping outside the run's OnyxError envelope (D-06).
    monkeypatch.setenv("GITHUB_APP_ID", "12345")
    monkeypatch.setenv("GITHUB_APP_PRIVATE_KEY", "-----BEGIN-----\nx\n-----END-----")
    monkeypatch.setattr(
        generation_tasks,
        "get_session_with_current_tenant",
        lambda: _SessionContext(cast(Session, _FakeSession())),
    )

    def _boom(_db: object) -> object:
        raise RuntimeError("db down")

    monkeypatch.setattr(generation_tasks, "get_github_install", _boom)

    github_client, publish_lock = (
        generation_tasks._configured_github_publish_dependencies(
            tenant_id="tenant_swish"
        )
    )

    assert github_client is None
    assert publish_lock is None


def test_run_task_passes_configured_publish_dependencies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000000124")
    fake_client = cast(TrustPacketGitHubClient, object())
    fake_lock = cast(PublishLock, object())
    seen: dict[str, object] = {}

    def fake_configured_publish_dependencies(
        *,
        tenant_id: str,
    ) -> tuple[TrustPacketGitHubClient, PublishLock]:
        assert tenant_id == "tenant_swish"
        return fake_client, fake_lock

    monkeypatch.setattr(
        generation_tasks,
        "_configured_github_publish_dependencies",
        fake_configured_publish_dependencies,
    )
    monkeypatch.setattr(
        generation_tasks,
        "get_session_with_current_tenant",
        lambda: _SessionContext(cast(Session, _FakeSession())),
    )

    def fake_process(**kwargs) -> None:
        seen.update(kwargs)

    monkeypatch.setattr(
        generation_tasks,
        "process_trust_packet_generation_run",
        fake_process,
    )

    run_trust_packet_generation.run(
        run_id=str(run_id),
        tenant_id="tenant_swish",
    )

    assert seen["run_id"] == run_id
    assert seen["github_client"] is fake_client
    assert seen["publish_lock"] is fake_lock


def test_run_task_continues_when_publish_dependencies_are_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000000125")
    seen: dict[str, object] = {}

    def unavailable_dependencies(*, tenant_id: str) -> tuple[None, None]:
        assert tenant_id == "tenant_swish"
        return None, None

    monkeypatch.setattr(
        generation_tasks,
        "_configured_github_publish_dependencies",
        unavailable_dependencies,
    )
    monkeypatch.setattr(
        generation_tasks,
        "get_session_with_current_tenant",
        lambda: _SessionContext(cast(Session, _FakeSession())),
    )

    def fake_process(**kwargs) -> None:
        seen.update(kwargs)

    monkeypatch.setattr(
        generation_tasks,
        "process_trust_packet_generation_run",
        fake_process,
    )

    run_trust_packet_generation.run(
        run_id=str(run_id),
        tenant_id="tenant_swish",
    )

    assert seen["run_id"] == run_id
    assert seen["github_client"] is None
    assert seen["publish_lock"] is None


def test_py_github_client_propagates_onyx_error_from_token_fn() -> None:
    from onyx.error_handling.error_codes import OnyxErrorCode
    from onyx.error_handling.exceptions import OnyxError

    def failing_token_fn() -> str:
        raise OnyxError(
            OnyxErrorCode.BAD_GATEWAY,
            "Failed to mint GitHub installation token",
        )

    client = generation_tasks._PyGitHubTrustPacketClient(
        token_fn=failing_token_fn,
        target=GitHubRepoTarget(owner="parthgupta812", repo="Skills"),
    )

    with pytest.raises(OnyxError) as excinfo:
        client.get_open_pull_request("skilllayer/send_discount_offer/source-bundle")
    assert excinfo.value.error_code == OnyxErrorCode.BAD_GATEWAY


def test_py_github_client_refuses_stale_branch_head_before_file_mutation() -> None:
    repo = _FakeGitHubRepo(branch_head_sha="current-head-sha")
    client = generation_tasks._PyGitHubTrustPacketClient(
        token_fn=lambda: "github-token",
        target=GitHubRepoTarget(owner="parthgupta812", repo="Skills"),
    )
    setattr(client, "_repo", cast(Any, repo))

    with pytest.raises(GitHubPublishClientError) as exc_info:
        client.upsert_branch_files(
            branch_key="skilllayer/send_discount_offer/source-bundle",
            expected_head_sha="expected-head-sha",
            files={"send_discount_offer/SKILL.md": "content"},
        )

    assert exc_info.value.error_name == "check_stale"
    assert exc_info.value.head_sha == "current-head-sha"
    assert repo.ref_reads == ["heads/skilllayer/send_discount_offer/source-bundle"]
    assert repo.content_reads == []
    assert repo.updates == []
    assert repo.creates == []


def test_py_github_client_reads_closed_pull_requests_for_branch() -> None:
    pulls = SimpleNamespace(
        get_page=Mock(
            return_value=[
                SimpleNamespace(
                    number=17,
                    html_url="https://github.com/parthgupta812/Skills/pull/17",
                    head=SimpleNamespace(sha="closed-head-sha"),
                    state="closed",
                    merged=True,
                )
            ]
        )
    )
    repo = SimpleNamespace(get_pulls=Mock(return_value=pulls))
    client = generation_tasks._PyGitHubTrustPacketClient(
        token_fn=lambda: "github-token",
        target=GitHubRepoTarget(owner="parthgupta812", repo="Skills"),
    )
    setattr(client, "_repo", cast(Any, repo))

    pull_request = client.get_open_pull_request(
        "skilllayer/send_discount_offer/source-bundle"
    )

    repo.get_pulls.assert_called_once_with(
        state="all",
        head=("parthgupta812:skilllayer/send_discount_offer/source-bundle"),
    )
    assert pull_request is not None
    assert pull_request.state.value == "closed"
    assert pull_request.merged is True
    assert pull_request.head_sha == "closed-head-sha"


def test_github_publish_error_fallback_is_unknown_and_logs_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    warning = Mock()
    monkeypatch.setattr(generation_tasks.task_logger, "warning", warning)

    error = generation_tasks._github_publish_error(
        "create_draft_pull_request",
        RuntimeError("github transport failed"),
    )

    assert error.error_name == "unknown_error"
    warning.assert_called_once()
    assert warning.call_args.args[1] == "create_draft_pull_request"
    assert warning.call_args.args[2] == "RuntimeError"


def test_process_claims_row_writes_artifacts_and_marks_success(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000000456")
    payload, source_bundle_hash = _generation_payload()
    claimed = _run_row(
        run_id=run_id,
        source_bundle_hash=source_bundle_hash,
        request_payload=payload,
        artifact_root=str(tmp_path / "refund_eligibility"),
    )
    checkpoints: list[TrustPacketGenerationCheckpointName] = []
    succeeded_roots: list[str] = []

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.claim_generation_run",
        lambda **_: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_generation_run_by_id",
        lambda *_args, **_kwargs: claimed,
    )

    def record_checkpoint(**kwargs) -> None:
        checkpoints.append(kwargs["name"])

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.record_generation_checkpoint",
        record_checkpoint,
    )

    def write_artifacts(**kwargs) -> Path:
        assert kwargs["output_root"] == tmp_path
        return tmp_path / "refund_eligibility"

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.write_draft_trust_packet_artifacts",
        write_artifacts,
    )

    def mark_succeeded(**kwargs):
        succeeded_roots.append(kwargs["artifact_root"])
        return claimed

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.mark_generation_succeeded",
        mark_succeeded,
    )

    process_trust_packet_generation_run(
        db_session=cast(Session, _FakeSession()),
        run_id=run_id,
        owner_token="worker-1",
        now_fn=lambda: datetime(2026, 5, 19, 10, 0, tzinfo=UTC),
    )

    assert checkpoints == [
        TrustPacketGenerationCheckpointName.SNAPSHOT_LOADED,
        TrustPacketGenerationCheckpointName.RETRIEVAL_VERIFIED,
        TrustPacketGenerationCheckpointName.CLAIMS_EXTRACTED,
        TrustPacketGenerationCheckpointName.ARTIFACTS_WRITTEN,
        TrustPacketGenerationCheckpointName.VALIDATED,
    ]
    assert succeeded_roots == [str(tmp_path / "refund_eligibility")]


def test_process_authoring_payload_builds_skill_artifacts_and_marks_success(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000000654")
    snapshot = _authoring_snapshot()
    payload = _authoring_payload(snapshot)
    claimed = _run_row(
        run_id=run_id,
        source_bundle_hash=snapshot.snapshot_hash or "",
        request_payload=payload,
        artifact_root=str(tmp_path / "send_discount_offer"),
        skill_slug=SUPPORTED_SKILL_SLUG,
    )
    succeeded_roots: list[str] = []
    written_specs: list[DraftSkillArtifactSpec] = []

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.claim_generation_run",
        lambda **_: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_generation_run_by_id",
        lambda *_args, **_kwargs: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.record_generation_checkpoint",
        lambda **_: None,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )

    def write_skill_artifacts(**kwargs) -> Path:
        written_specs.append(kwargs["spec"])
        assert kwargs["output_root"] == tmp_path
        return tmp_path / "send_discount_offer"

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.write_draft_skill_artifacts",
        write_skill_artifacts,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.write_draft_trust_packet_artifacts",
        lambda **_: (_ for _ in ()).throw(
            AssertionError("legacy writer should not run")
        ),
    )

    def mark_succeeded(**kwargs):
        succeeded_roots.append(kwargs["artifact_root"])
        return claimed

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.mark_generation_succeeded",
        mark_succeeded,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.upsert_projection_cache_from_publish_result",
        lambda *_args, **_kwargs: SimpleNamespace(),
    )

    process_trust_packet_generation_run(
        db_session=cast(Session, _FakeSession()),
        run_id=run_id,
        owner_token="worker-1",
        now_fn=lambda: datetime(2026, 5, 23, 10, 0, tzinfo=UTC),
    )

    assert len(written_specs) == 1
    spec = written_specs[0]
    assert spec.skill_slug == SUPPORTED_SKILL_SLUG
    assert spec.runtime_profiles[0].runtime == SUPPORTED_RUNTIME_PROFILE
    assert succeeded_roots == [str(tmp_path / "send_discount_offer")]


def test_process_authoring_payload_publishes_and_upserts_projection_when_configured(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000000655")
    snapshot = _authoring_snapshot()
    payload = _authoring_payload(snapshot)
    claimed = _run_row(
        run_id=run_id,
        source_bundle_hash=snapshot.snapshot_hash or "",
        request_payload=payload,
        artifact_root=str(tmp_path / "send_discount_offer"),
        skill_slug=SUPPORTED_SKILL_SLUG,
    )
    publish_requests: list[GitHubPublishRequest] = []
    upserts: list[dict[str, Any]] = []

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.claim_generation_run",
        lambda **_: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_generation_run_by_id",
        lambda *_args, **_kwargs: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.record_generation_checkpoint",
        lambda **_: None,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.write_draft_skill_artifacts",
        lambda **_: tmp_path / "send_discount_offer",
    )

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.mark_generation_succeeded",
        lambda **_: claimed,
    )

    def fake_publish(**kwargs):
        publish_requests.append(kwargs["request"])
        return GitHubPublishResult(
            state=GitHubPublishState.CREATED,
            branch_key="skilllayer/send_discount_offer/" + "1" * 64,
            pr_url="https://github.com/parthgupta812/Skills/pull/12",
            head_sha="abc123",
        )

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.publish_trust_packet",
        fake_publish,
    )

    def fake_upsert(_db_session, request, result, *, generation_run_id, now):
        upserts.append(
            {
                "request": request,
                "result": result,
                "generation_run_id": generation_run_id,
                "now": now,
            }
        )
        return SimpleNamespace()

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.upsert_projection_cache_from_publish_result",
        fake_upsert,
    )

    process_trust_packet_generation_run(
        db_session=cast(Session, _FakeSession()),
        run_id=run_id,
        owner_token="worker-1",
        now_fn=lambda: datetime(2026, 5, 23, 10, 0, tzinfo=UTC),
        github_client=cast(TrustPacketGitHubClient, object()),
        publish_lock=cast(PublishLock, object()),
    )

    assert len(publish_requests) == 1
    published_request = publish_requests[0]
    assert published_request.skill_slug == SUPPORTED_SKILL_SLUG
    assert published_request.run_id == str(run_id)
    assert len(upserts) == 1
    assert upserts[0]["generation_run_id"] == run_id
    assert upserts[0]["request"] == published_request


def test_process_authoring_payload_records_publish_not_configured_when_no_token(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000000656")
    snapshot = _authoring_snapshot()
    payload = _authoring_payload(snapshot)
    claimed = _run_row(
        run_id=run_id,
        source_bundle_hash=snapshot.snapshot_hash or "",
        request_payload=payload,
        artifact_root=str(tmp_path / "send_discount_offer"),
        skill_slug=SUPPORTED_SKILL_SLUG,
    )
    upserts: list[dict[str, Any]] = []

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.claim_generation_run",
        lambda **_: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_generation_run_by_id",
        lambda *_args, **_kwargs: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.record_generation_checkpoint",
        lambda **_: None,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.write_draft_skill_artifacts",
        lambda **_: tmp_path / "send_discount_offer",
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.mark_generation_succeeded",
        lambda **_: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.publish_trust_packet",
        lambda **_: (_ for _ in ()).throw(
            AssertionError("publish must not run without a configured client")
        ),
    )

    def fake_upsert(_db_session, request, result, *, generation_run_id, now):
        upserts.append(
            {
                "request": request,
                "result": result,
                "generation_run_id": generation_run_id,
                "now": now,
            }
        )
        return SimpleNamespace()

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.upsert_projection_cache_from_publish_result",
        fake_upsert,
    )

    process_trust_packet_generation_run(
        db_session=cast(Session, _FakeSession()),
        run_id=run_id,
        owner_token="worker-1",
        now_fn=lambda: datetime(2026, 5, 23, 10, 0, tzinfo=UTC),
        github_client=None,
        publish_lock=None,
    )

    assert len(upserts) == 1
    upsert = upserts[0]
    assert upsert["generation_run_id"] == run_id
    assert upsert["result"].state == GitHubPublishState.PUBLISH_NOT_CONFIGURED
    assert upsert["result"].pr_url is None
    assert upsert["result"].head_sha is None
    assert upsert["request"].skill_slug == SUPPORTED_SKILL_SLUG
    assert upsert["request"].run_id == str(run_id)


def test_republish_authoring_run_skips_when_run_not_succeeded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000000657")
    snapshot = _authoring_snapshot()
    payload = _authoring_payload(snapshot)
    queued_run = _run_row(
        run_id=run_id,
        source_bundle_hash=snapshot.snapshot_hash or "",
        request_payload=payload,
        status=TrustPacketGenerationStatus.QUEUED.value,
        skill_slug=SUPPORTED_SKILL_SLUG,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_generation_run_by_id",
        lambda *_args, **_kwargs: queued_run,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.publish_trust_packet",
        lambda **_: (_ for _ in ()).throw(
            AssertionError("publish must not run when run is not SUCCEEDED")
        ),
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.upsert_projection_cache_from_publish_result",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("upsert must not run when run is not SUCCEEDED")
        ),
    )

    republish_trust_packet_authoring_run(
        db_session=cast(Session, _FakeSession()),
        run_id=run_id,
        github_client=cast(TrustPacketGitHubClient, object()),
        publish_lock=cast(PublishLock, object()),
        now_fn=lambda: datetime(2026, 5, 24, 10, 0, tzinfo=UTC),
    )


def test_republish_authoring_run_publishes_when_succeeded(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000000658")
    snapshot = _authoring_snapshot()
    payload = _authoring_payload(snapshot)
    succeeded_run = _run_row(
        run_id=run_id,
        source_bundle_hash=snapshot.snapshot_hash or "",
        request_payload=payload,
        status=TrustPacketGenerationStatus.SUCCEEDED.value,
        artifact_root=str(tmp_path / "send_discount_offer"),
        skill_slug=SUPPORTED_SKILL_SLUG,
    )
    publish_requests: list[GitHubPublishRequest] = []
    upserts: list[dict[str, Any]] = []

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_generation_run_by_id",
        lambda *_args, **_kwargs: succeeded_run,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )

    def fake_publish(**kwargs):
        publish_requests.append(kwargs["request"])
        return GitHubPublishResult(
            state=GitHubPublishState.CREATED,
            branch_key="skilllayer/send_discount_offer/" + "1" * 64,
            pr_url="https://github.com/parthgupta812/Skills/pull/77",
            head_sha="def456",
        )

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.publish_trust_packet",
        fake_publish,
    )

    def fake_upsert(_db_session, request, result, *, generation_run_id, now):
        upserts.append(
            {
                "request": request,
                "result": result,
                "generation_run_id": generation_run_id,
                "now": now,
            }
        )
        return SimpleNamespace()

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.upsert_projection_cache_from_publish_result",
        fake_upsert,
    )

    republish_trust_packet_authoring_run(
        db_session=cast(Session, _FakeSession()),
        run_id=run_id,
        github_client=cast(TrustPacketGitHubClient, object()),
        publish_lock=cast(PublishLock, object()),
        now_fn=lambda: datetime(2026, 5, 24, 11, 0, tzinfo=UTC),
    )

    assert len(publish_requests) == 1
    assert len(upserts) == 1
    assert upserts[0]["result"].state == GitHubPublishState.CREATED
    assert upserts[0]["generation_run_id"] == run_id


def test_republish_authoring_run_records_not_configured_when_no_token(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000000659")
    snapshot = _authoring_snapshot()
    payload = _authoring_payload(snapshot)
    succeeded_run = _run_row(
        run_id=run_id,
        source_bundle_hash=snapshot.snapshot_hash or "",
        request_payload=payload,
        status=TrustPacketGenerationStatus.SUCCEEDED.value,
        artifact_root=str(tmp_path / "send_discount_offer"),
        skill_slug=SUPPORTED_SKILL_SLUG,
    )
    upserts: list[dict[str, Any]] = []

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_generation_run_by_id",
        lambda *_args, **_kwargs: succeeded_run,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_approved_source_snapshot_by_hash",
        lambda *_args, **_kwargs: snapshot,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.publish_trust_packet",
        lambda **_: (_ for _ in ()).throw(
            AssertionError("publish must not run without a configured client")
        ),
    )

    def fake_upsert(_db_session, _request, result, *, generation_run_id, now):  # noqa: ARG001
        upserts.append({"result": result, "generation_run_id": generation_run_id})
        return SimpleNamespace()

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.upsert_projection_cache_from_publish_result",
        fake_upsert,
    )

    republish_trust_packet_authoring_run(
        db_session=cast(Session, _FakeSession()),
        run_id=run_id,
        github_client=None,
        publish_lock=None,
        now_fn=lambda: datetime(2026, 5, 24, 12, 0, tzinfo=UTC),
    )

    assert len(upserts) == 1
    assert upserts[0]["result"].state == GitHubPublishState.PUBLISH_NOT_CONFIGURED


def test_process_marks_cancel_requested_run_cancelled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000000789")
    payload, source_bundle_hash = _generation_payload()
    claimed = _run_row(
        run_id=run_id,
        source_bundle_hash=source_bundle_hash,
        request_payload=payload,
        status=TrustPacketGenerationStatus.CANCEL_REQUESTED.value,
    )
    cancelled: list[UUID] = []

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.claim_generation_run",
        lambda **_: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_generation_run_by_id",
        lambda *_args, **_kwargs: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.write_draft_trust_packet_artifacts",
        lambda **_: (_ for _ in ()).throw(AssertionError("should not write")),
    )

    def mark_cancelled(**kwargs) -> None:
        cancelled.append(kwargs["run_id"])

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.mark_generation_cancelled",
        mark_cancelled,
    )

    process_trust_packet_generation_run(
        db_session=cast(Session, _FakeSession()),
        run_id=run_id,
        owner_token="worker-1",
        now_fn=lambda: datetime(2026, 5, 19, 10, 0, tzinfo=UTC),
    )

    assert cancelled == [run_id]


def test_process_marks_deadline_exceeded_when_final_success_crosses_deadline(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000000999")
    deadline = datetime(2026, 5, 19, 10, 0, 5, tzinfo=UTC)
    payload, source_bundle_hash = _generation_payload()
    claimed = _run_row(
        run_id=run_id,
        source_bundle_hash=source_bundle_hash,
        request_payload=payload,
        artifact_root=str(tmp_path / "refund_eligibility"),
        internal_deadline_at=deadline,
    )
    deadline_runs: list[UUID] = []

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.claim_generation_run",
        lambda **_: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_generation_run_by_id",
        lambda *_args, **_kwargs: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.record_generation_checkpoint",
        lambda **_: None,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.write_draft_trust_packet_artifacts",
        lambda **_: tmp_path / "refund_eligibility",
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.mark_generation_succeeded",
        lambda **_: (_ for _ in ()).throw(AssertionError("should not succeed")),
    )

    def mark_deadline(**kwargs) -> None:
        deadline_runs.append(kwargs["run_id"])

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.mark_generation_deadline_exceeded",
        mark_deadline,
    )
    times = iter(
        [
            datetime(2026, 5, 19, 10, 0, tzinfo=UTC),
            datetime(2026, 5, 19, 10, 0, tzinfo=UTC),
            datetime(2026, 5, 19, 10, 0, tzinfo=UTC),
            datetime(2026, 5, 19, 10, 0, tzinfo=UTC),
            datetime(2026, 5, 19, 10, 0, 6, tzinfo=UTC),
            datetime(2026, 5, 19, 10, 0, 6, tzinfo=UTC),
        ]
    )

    process_trust_packet_generation_run(
        db_session=cast(Session, _FakeSession()),
        run_id=run_id,
        owner_token="worker-1",
        now_fn=lambda: next(times),
    )

    assert deadline_runs == [run_id]


def test_process_marks_cancelled_when_generation_error_races_with_cancel(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000000abc")
    payload, source_bundle_hash = _generation_payload()
    claimed = _run_row(
        run_id=run_id,
        source_bundle_hash=source_bundle_hash,
        request_payload=payload,
        artifact_root=str(tmp_path / "refund_eligibility"),
    )
    cancelled: list[UUID] = []

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.claim_generation_run",
        lambda **_: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.get_generation_run_by_id",
        lambda *_args, **_kwargs: claimed,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.record_generation_checkpoint",
        lambda **_: None,
    )

    def write_artifacts(**_kwargs) -> Path:
        claimed.status = TrustPacketGenerationStatus.CANCEL_REQUESTED.value
        claimed.cancel_requested_at = datetime(2026, 5, 19, 10, 0, tzinfo=UTC)
        raise onyx_error_for("TP_GENERATION_ARTIFACT_INVALID")

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.write_draft_trust_packet_artifacts",
        write_artifacts,
    )
    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.mark_generation_failed",
        lambda **_: None,
    )

    def mark_cancelled(**kwargs) -> None:
        cancelled.append(kwargs["run_id"])

    monkeypatch.setattr(
        "onyx.background.celery.tasks.trust_packet_generation.tasks.mark_generation_cancelled",
        mark_cancelled,
    )

    process_trust_packet_generation_run(
        db_session=cast(Session, _FakeSession()),
        run_id=run_id,
        owner_token="worker-1",
        now_fn=lambda: datetime(2026, 5, 19, 10, 0, tzinfo=UTC),
    )

    assert cancelled == [run_id]


def _generation_payload() -> tuple[dict[str, object], str]:
    snapshot = ApprovedSourceSnapshot(
        skill_slug="refund_eligibility",
        approved_by="lead@swish.example",
        approved_at="2026-05-18T00:00:00Z",
        entries=(
            ApprovedSourceSnapshotEntry(
                source_id="src_notion_refund_policy",
                source_type=SourceType.NOTION,
                tenant_id="tenant_swish",
                connector_id=11,
                credential_id=22,
                document_id="notion://refund-policy",
                chunk_id=3,
                chunk_version="2026-05-18T00:00:00Z",
                content_hash="sha256:"
                "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                acl_snapshot=("group:swish-support",),
                allowed_data_points=("refund window", "duplicate payment"),
                approved_excerpt="Refunds are available within 24 hours.",
                approved_excerpt_hash="sha256:"
                "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
                approved_by="lead@swish.example",
                approved_at="2026-05-18T00:00:00Z",
            ),
        ),
    )
    claims = []
    evidence = []
    pilot_cases = []
    for index in range(5):
        claim_id = f"claim_{index}"
        evidence_id = f"evidence_{index}"
        claims.append(
            {
                "id": claim_id,
                "text": f"Refund policy claim {index}.",
                "evidence_ids": [evidence_id],
                "blocker_ids": [],
            }
        )
        evidence.append(
            {
                "id": evidence_id,
                "source_id": "src_notion_refund_policy",
                "claim_ids": [claim_id],
                "retrieval_snippet": f"Approved refund evidence {index}.",
                "synced_at": "2026-05-18T00:00:00Z",
                "content_hash": "sha256:"
                f"{index}{index}{index}{index}{index}{index}{index}{index}"
                f"{index}{index}{index}{index}{index}{index}{index}{index}"
                f"{index}{index}{index}{index}{index}{index}{index}{index}"
                f"{index}{index}{index}{index}{index}{index}{index}{index}"
                f"{index}{index}{index}{index}{index}{index}{index}{index}"
                f"{index}{index}{index}{index}{index}{index}{index}{index}"
                f"{index}{index}{index}{index}{index}{index}{index}{index}"
                f"{index}{index}{index}{index}{index}{index}{index}{index}",
            }
        )
        pilot_cases.append(
            {
                "id": f"test_{index}",
                "name": f"pilot case {index}",
                "expected_behavior": "eligible",
                "claim_ids": [claim_id],
                "evidence_ids": [evidence_id],
            }
        )

    return (
        {
            "snapshot": snapshot.model_dump(mode="json"),
            "generated_at": "2026-05-18T12:00:00Z",
            "claims": claims,
            "evidence": evidence,
            "pilot_cases": pilot_cases,
        },
        snapshot.snapshot_hash or "",
    )


def _authoring_snapshot() -> ApprovedSourceSnapshot:
    return ApprovedSourceSnapshot(
        skill_slug=SUPPORTED_SKILL_SLUG,
        approved_by="marketing-approver@example.com",
        approved_at="2026-05-22T00:00:00Z",
        entries=(
            ApprovedSourceSnapshotEntry(
                source_id="src_slack_campaign_rules",
                source_type=SourceType.SLACK,
                tenant_id="tenant_skilllayer",
                connector_id=10,
                credential_id=20,
                document_id="slack://T123/C123/1716400000.000100",
                chunk_id=1,
                chunk_version="2026-05-22T00:00:00Z",
                content_hash="sha256:1111111111111111111111111111111111111111111111111111111111111111",
                acl_snapshot=("channel:C123",),
                allowed_data_points=("campaign segment", "campaign timing"),
                approved_excerpt=(
                    "Campaign targets loyalty members in India during the "
                    "May checkout window."
                ),
                approved_excerpt_hash="sha256:2222222222222222222222222222222222222222222222222222222222222222",
                approved_by="marketing-approver@example.com",
                approved_at="2026-05-22T00:00:00Z",
            ),
        ),
    )


def _authoring_payload(snapshot: ApprovedSourceSnapshot) -> dict[str, object]:
    request = TrustPacketAuthoringRequest.model_validate(
        {
            "skill_slug": SUPPORTED_SKILL_SLUG,
            "source_bundle_hash": snapshot.snapshot_hash,
            "structure_reference_slug": SUPPORTED_STRUCTURE_REFERENCE_SLUG,
            "runtime_profile": SUPPORTED_RUNTIME_PROFILE,
            "role_metadata": {
                "source_approver": "source@example.com",
                "business_approver": "business@example.com",
                "technical_reviewer": "tech@example.com",
                "runtime_owner": "runtime-owner@example.com",
            },
            "required_customer_fields": (
                "customer/account ID",
                "market or region",
                "WhatsApp consent or outreach eligibility",
            ),
            "deterministic_tests": (
                {
                    "id": "eligible-case",
                    "name": "eligible target customer",
                    "expected_behavior": "eligible",
                    "summary": "the customer matches the approved campaign segment",
                },
                {
                    "id": "ineligible-case",
                    "name": "duplicate offer",
                    "expected_behavior": "ineligible",
                    "summary": "the customer already has an active duplicate offer",
                },
                {
                    "id": "needs-escalation-case",
                    "name": "missing consent",
                    "expected_behavior": "needs_escalation",
                    "summary": "required outreach consent is missing",
                },
                {
                    "id": "eligible-repeat",
                    "name": "eligible repeat",
                    "expected_behavior": "eligible",
                    "summary": "the approved campaign timing still applies",
                },
                {
                    "id": "ineligible-repeat",
                    "name": "expired campaign",
                    "expected_behavior": "ineligible",
                    "summary": "the campaign expired before evaluation",
                },
            ),
            "publish_intent": "draft_pr_review",
        }
    )
    return build_authoring_generation_payload(
        request=request,
        source_bundle_hash=snapshot.snapshot_hash or "",
        artifact_root=Path("/tmp/trust-packet/send_discount_offer"),
        expected_head_sha=None,
    ).model_dump(mode="json")


def _run_row(
    *,
    run_id: UUID,
    source_bundle_hash: str,
    request_payload: dict[str, object],
    status: str = TrustPacketGenerationStatus.RUNNING.value,
    artifact_root: str = "/tmp/trust-packet/refund_eligibility",
    internal_deadline_at: datetime | None = None,
    skill_slug: str = "refund_eligibility",
) -> TrustPacketGenerationRun:
    return cast(
        TrustPacketGenerationRun,
        SimpleNamespace(
            id=run_id,
            idempotency_key="sha256:"
            "6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe",
            skill_slug=skill_slug,
            source_bundle_hash=source_bundle_hash,
            request_payload=request_payload,
            status=status,
            lock_expires_at=None,
            internal_deadline_at=internal_deadline_at,
            cancel_requested_at=None,
            artifact_root=artifact_root,
        ),
    )
