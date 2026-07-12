import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[4]
BACKEND_ENTRYPOINT = REPO_ROOT / "backend/scripts/heroku_backend_entrypoint.sh"
MODEL_ENTRYPOINT = REPO_ROOT / "backend/scripts/heroku_model_entrypoint.sh"


def _write_executable(path: Path, body: str) -> None:
    path.write_text(body)
    path.chmod(0o755)


@pytest.fixture(autouse=True)
def _configure_db_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """The backend entrypoint refuses to run the ``api``/``release`` branches
    without a database configured — the guard that stops a misrouted DB-less
    deploy from crash-looping. These tests exercise the alembic/uvicorn logic
    past that guard, so give them a dummy ``DATABASE_URL``. Force single-tenant
    so ``release`` runs a bare ``alembic upgrade head`` (the path asserted)."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/test")
    monkeypatch.setenv("MULTI_TENANT", "false")


def test_backend_entrypoint_rejects_unknown_process_type() -> None:
    result = subprocess.run(
        ["/bin/sh", str(BACKEND_ENTRYPOINT)],
        env={**os.environ, "HEROKU_PROCESS_TYPE": "unknown"},
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 64
    assert "Unknown HEROKU_PROCESS_TYPE=unknown" in result.stderr


def test_backend_entrypoint_release_execs_alembic(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "alembic",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\n",
    )

    result = subprocess.run(
        ["/bin/sh", str(BACKEND_ENTRYPOINT)],
        env={
            **os.environ,
            "HEROKU_PROCESS_TYPE": "release",
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
        },
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert calls_file.read_text() == "upgrade\nhead\n"


def test_backend_entrypoint_api_uses_api_port_before_heroku_port(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(bin_dir / "python", "#!/bin/sh\nexit 0\n")
    _write_executable(
        bin_dir / "uvicorn",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\n",
    )
    env = {
        **os.environ,
        "HEROKU_PROCESS_TYPE": "api",
        "HEROKU_PRIVATE_IP": "127.0.0.2",
        "API_PORT": "8080",
        "PORT": "18080",
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
    }
    env.pop("SKILLLAYER_FULL_PRODUCTION", None)

    result = subprocess.run(
        ["/bin/sh", str(BACKEND_ENTRYPOINT)],
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert calls_file.read_text() == (
        "onyx.main:app\n--host\n127.0.0.2\n--port\n8080\n"
    )


def test_backend_entrypoint_api_uses_heroku_port_on_common_runtime(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(bin_dir / "python", "#!/bin/sh\nexit 0\n")
    _write_executable(
        bin_dir / "uvicorn",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\n",
    )
    env = {
        **os.environ,
        "HEROKU_PROCESS_TYPE": "api",
        "API_PORT": "8080",
        "PORT": "18080",
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
    }
    env.pop("HEROKU_PRIVATE_IP", None)
    env.pop("SKILLLAYER_FULL_PRODUCTION", None)

    result = subprocess.run(
        ["/bin/sh", str(BACKEND_ENTRYPOINT)],
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert calls_file.read_text() == ("onyx.main:app\n--host\n0.0.0.0\n--port\n18080\n")


def test_backend_entrypoint_api_defaults_to_private_space_api_port(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(bin_dir / "python", "#!/bin/sh\nexit 0\n")
    _write_executable(
        bin_dir / "uvicorn",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\n",
    )
    env = {
        **os.environ,
        "HEROKU_PROCESS_TYPE": "api",
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
    }
    env.pop("API_PORT", None)
    env.pop("PORT", None)
    env.pop("HEROKU_PRIVATE_IP", None)
    env.pop("SKILLLAYER_FULL_PRODUCTION", None)

    result = subprocess.run(
        ["/bin/sh", str(BACKEND_ENTRYPOINT)],
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert calls_file.read_text() == "onyx.main:app\n--host\n0.0.0.0\n--port\n8080\n"


def test_backend_entrypoint_api_runs_full_production_guardrail_before_uvicorn(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "python",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\nexit 42\n",
    )
    _write_executable(
        bin_dir / "uvicorn",
        f"#!/bin/sh\nprintf 'uvicorn should not run\\n' >> {calls_file}\nexit 0\n",
    )

    result = subprocess.run(
        ["/bin/sh", str(BACKEND_ENTRYPOINT)],
        env={
            **os.environ,
            "HEROKU_PROCESS_TYPE": "api",
            "SKILLLAYER_FULL_PRODUCTION": " true ",
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
        },
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 42
    calls = calls_file.read_text()
    assert "validate_startup_production_readiness" in calls
    assert "uvicorn should not run" not in calls


def test_backend_entrypoint_rejects_retired_background_process_type() -> None:
    result = subprocess.run(
        ["/bin/sh", str(BACKEND_ENTRYPOINT)],
        env={**os.environ, "HEROKU_PROCESS_TYPE": "background"},
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 64
    assert (
        "HEROKU_PROCESS_TYPE=background has been split into primary, "
        "docfetching, docprocessing, and beat."
    ) in result.stderr


@pytest.mark.parametrize(
    (
        "process_type",
        "app",
        "hostname",
        "queue",
        "concurrency_env",
        "default_concurrency",
    ),
    [
        (
            "primary",
            "onyx.background.celery.versioned_apps.primary",
            "primary",
            "celery,monitoring",
            "CELERY_WORKER_PRIMARY_CONCURRENCY",
            "1",
        ),
        (
            "light",
            "onyx.background.celery.versioned_apps.light",
            "light",
            "vespa_metadata_sync,connector_deletion,doc_permissions_upsert,"
            "checkpoint_cleanup,index_attempt_cleanup,opensearch_migration,"
            "connector_pruning,connector_doc_permissions_sync,"
            "connector_external_group_sync,csv_generation,sandbox",
            "CELERY_WORKER_LIGHT_CONCURRENCY",
            "4",
        ),
        (
            "docfetching",
            "onyx.background.celery.versioned_apps.docfetching",
            "docfetching",
            "connector_doc_fetching",
            "CELERY_WORKER_DOCFETCHING_CONCURRENCY",
            "1",
        ),
        (
            "docprocessing",
            "onyx.background.celery.versioned_apps.docprocessing",
            "docprocessing",
            "docprocessing",
            "CELERY_WORKER_DOCPROCESSING_CONCURRENCY",
            "1",
        ),
    ],
)
def test_backend_entrypoint_worker_processes_exec_celery_directly(
    tmp_path: Path,
    process_type: str,
    app: str,
    hostname: str,
    queue: str,
    concurrency_env: str,
    default_concurrency: str,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(bin_dir / "python", "#!/bin/sh\nexit 0\n")
    _write_executable(
        bin_dir / "celery",
        "#!/bin/sh\n"
        f"printf '{concurrency_env}=%s\\n' \"${{{concurrency_env}:-}}\" > {calls_file}\n"
        f"printf '%s\\n' \"$@\" >> {calls_file}\n",
    )
    env = {
        **os.environ,
        "HEROKU_PROCESS_TYPE": process_type,
        "SKILLLAYER_FULL_PRODUCTION": "true",
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
    }
    env.pop(concurrency_env, None)

    result = subprocess.run(
        ["/bin/sh", str(BACKEND_ENTRYPOINT)],
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert calls_file.read_text() == (
        f"{concurrency_env}={default_concurrency}\n"
        f"-A\n{app}\nworker\n--loglevel=INFO\n--hostname={hostname}@%n\n-Q\n{queue}\n"
    )


def test_backend_entrypoint_beat_execs_celery_directly(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(bin_dir / "python", "#!/bin/sh\nexit 0\n")
    _write_executable(
        bin_dir / "celery",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\n",
    )

    result = subprocess.run(
        ["/bin/sh", str(BACKEND_ENTRYPOINT)],
        env={
            **os.environ,
            "HEROKU_PROCESS_TYPE": "beat",
            "SKILLLAYER_FULL_PRODUCTION": "true",
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
        },
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert (
        calls_file.read_text()
        == "-A\nonyx.background.celery.versioned_apps.beat\nbeat\n"
    )


def test_backend_entrypoint_worker_runs_full_production_guardrail_before_celery(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "python",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\nexit 43\n",
    )
    _write_executable(
        bin_dir / "celery",
        f"#!/bin/sh\nprintf 'celery should not run\\n' >> {calls_file}\nexit 0\n",
    )

    result = subprocess.run(
        ["/bin/sh", str(BACKEND_ENTRYPOINT)],
        env={
            **os.environ,
            "HEROKU_PROCESS_TYPE": "docprocessing",
            "SKILLLAYER_FULL_PRODUCTION": "true",
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
        },
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 43
    calls = calls_file.read_text()
    assert "validate_startup_production_readiness" in calls
    assert "celery should not run" not in calls


def test_model_entrypoint_sets_indexing_only_for_indexing_model(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "uvicorn",
        "#!/bin/sh\n"
        f"printf 'INDEXING_ONLY=%s\\n' \"$INDEXING_ONLY\" > {calls_file}\n"
        f"printf '%s\\n' \"$@\" >> {calls_file}\n",
    )

    result = subprocess.run(
        ["/bin/sh", str(MODEL_ENTRYPOINT)],
        env={
            **os.environ,
            "HEROKU_PROCESS_TYPE": "indexing-model",
            "HEROKU_PRIVATE_IP": "127.0.0.3",
            "INDEXING_MODEL_SERVER_PORT": "9000",
            "PORT": "19000",
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
        },
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert calls_file.read_text() == (
        "INDEXING_ONLY=True\nmodel_server.main:app\n--host\n127.0.0.3\n--port\n9000\n"
    )


def test_model_entrypoint_rejects_unknown_process_type(tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "uvicorn",
        f"#!/bin/sh\nprintf 'uvicorn should not run\\n' > {calls_file}\nexit 23\n",
    )

    result = subprocess.run(
        ["/bin/sh", str(MODEL_ENTRYPOINT)],
        env={
            **os.environ,
            "HEROKU_PROCESS_TYPE": "unknown",
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
        },
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 64
    assert "Unknown HEROKU_PROCESS_TYPE=unknown" in result.stderr
    assert not calls_file.exists()


def test_model_entrypoint_public_web_model_uses_heroku_port(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "uvicorn",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\n",
    )

    result = subprocess.run(
        ["/bin/sh", str(MODEL_ENTRYPOINT)],
        env={
            **os.environ,
            "HEROKU_PROCESS_TYPE": "model",
            "MODEL_SERVER_PUBLIC_WEB": "true",
            "MODEL_SERVER_AUTH_TOKEN": "secret-token",
            "HEROKU_PRIVATE_IP": "127.0.0.3",
            "MODEL_SERVER_PORT": "9000",
            "PORT": "19000",
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
        },
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert calls_file.read_text() == (
        "model_server.main:app\n--host\n0.0.0.0\n--port\n19000\n"
    )


def test_model_entrypoint_public_web_indexing_sets_indexing_only(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "uvicorn",
        "#!/bin/sh\n"
        f"printf 'INDEXING_ONLY=%s\\n' \"$INDEXING_ONLY\" > {calls_file}\n"
        f"printf '%s\\n' \"$@\" >> {calls_file}\n",
    )

    result = subprocess.run(
        ["/bin/sh", str(MODEL_ENTRYPOINT)],
        env={
            **os.environ,
            "HEROKU_PROCESS_TYPE": "indexing-model",
            "MODEL_SERVER_PUBLIC_WEB": "true",
            "MODEL_SERVER_AUTH_TOKEN": "secret-token",
            "HEROKU_PRIVATE_IP": "127.0.0.3",
            "INDEXING_MODEL_SERVER_PORT": "9000",
            "PORT": "19000",
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
        },
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert calls_file.read_text() == (
        "INDEXING_ONLY=True\nmodel_server.main:app\n--host\n0.0.0.0\n--port\n19000\n"
    )


def test_model_entrypoint_public_web_requires_auth_token(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "uvicorn",
        f"#!/bin/sh\nprintf 'uvicorn should not run\\n' > {calls_file}\nexit 23\n",
    )

    result = subprocess.run(
        ["/bin/sh", str(MODEL_ENTRYPOINT)],
        env={
            **os.environ,
            "HEROKU_PROCESS_TYPE": "model",
            "MODEL_SERVER_PUBLIC_WEB": "true",
            "PORT": "19000",
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
        },
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 65
    assert "MODEL_SERVER_PUBLIC_WEB=true requires MODEL_SERVER_AUTH_TOKEN." in (
        result.stderr
    )
    assert not calls_file.exists()


def test_model_entrypoint_uses_model_port_before_heroku_port(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "uvicorn",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\n",
    )

    result = subprocess.run(
        ["/bin/sh", str(MODEL_ENTRYPOINT)],
        env={
            **os.environ,
            "HEROKU_PROCESS_TYPE": "model",
            "HEROKU_PRIVATE_IP": "127.0.0.3",
            "MODEL_SERVER_PORT": "9000",
            "PORT": "19000",
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
        },
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert calls_file.read_text() == (
        "model_server.main:app\n--host\n127.0.0.3\n--port\n9000\n"
    )


def test_model_entrypoint_defaults_to_private_space_model_port(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "uvicorn",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\n",
    )
    env = {
        **os.environ,
        "HEROKU_PROCESS_TYPE": "model",
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
    }
    env.pop("HEROKU_PRIVATE_IP", None)
    env.pop("MODEL_SERVER_PORT", None)
    env["PORT"] = "19000"

    result = subprocess.run(
        ["/bin/sh", str(MODEL_ENTRYPOINT)],
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert (
        calls_file.read_text()
        == "model_server.main:app\n--host\n0.0.0.0\n--port\n9000\n"
    )


def test_model_entrypoint_uses_indexing_model_port_for_indexing_model(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "uvicorn",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\n",
    )
    env = {
        **os.environ,
        "HEROKU_PROCESS_TYPE": "indexing-model",
        "HEROKU_PRIVATE_IP": "127.0.0.4",
        "INDEXING_MODEL_SERVER_PORT": "19001",
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
    }
    env.pop("MODEL_SERVER_PORT", None)
    env.pop("PORT", None)

    result = subprocess.run(
        ["/bin/sh", str(MODEL_ENTRYPOINT)],
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert calls_file.read_text() == (
        "model_server.main:app\n--host\n127.0.0.4\n--port\n19001\n"
    )


def test_model_entrypoint_indexing_defaults_to_private_space_port(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "uvicorn",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\n",
    )
    env = {
        **os.environ,
        "HEROKU_PROCESS_TYPE": "indexing-model",
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
    }
    env.pop("HEROKU_PRIVATE_IP", None)
    env.pop("INDEXING_MODEL_SERVER_PORT", None)
    env["PORT"] = "19000"

    result = subprocess.run(
        ["/bin/sh", str(MODEL_ENTRYPOINT)],
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert (
        calls_file.read_text()
        == "model_server.main:app\n--host\n0.0.0.0\n--port\n9000\n"
    )


def test_model_entrypoint_indexing_does_not_fall_back_to_model_port(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls_file = tmp_path / "calls.txt"
    _write_executable(
        bin_dir / "uvicorn",
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {calls_file}\n",
    )
    env = {
        **os.environ,
        "HEROKU_PROCESS_TYPE": "indexing-model",
        "MODEL_SERVER_PORT": "19001",
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
    }
    env.pop("INDEXING_MODEL_SERVER_PORT", None)
    env.pop("PORT", None)

    result = subprocess.run(
        ["/bin/sh", str(MODEL_ENTRYPOINT)],
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0
    assert (
        calls_file.read_text()
        == "model_server.main:app\n--host\n0.0.0.0\n--port\n9000\n"
    )
