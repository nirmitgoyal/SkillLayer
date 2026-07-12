from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from _pytest.capture import CaptureFixture
from scripts import check_production_readiness

REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPT = REPO_ROOT / "backend/scripts/check_production_readiness.py"

SECRET_VALUES = (
    "secret-encryption-key",
    "gemini-secret-key",
    "database-secret",
    "redis-secret",
    "aws-access-key",
    "aws-secret-key",
    "base64-cert",
    "base64-key",
    "opensearch-secret",
    "slack-secret-token",
    "notion-secret-token",
    "model-server-secret-token",
)


def _synthetic_env() -> dict[str, str]:
    return {
        "SKILLLAYER_FULL_PRODUCTION": "true",
        "WEB_DOMAIN": "https://app.skilllayer.tech",
        "AUTH_TYPE": "basic",
        "ENCRYPTION_KEY_SECRET": "secret-encryption-key",
        "GEMINI_DEFAULT_API_KEY": "gemini-secret-key",
        "AUTO_PROVISION_DEFAULT_LLM_PROVIDERS": "true",
        "MODEL_SERVER_AUTH_TOKEN": "model-server-secret-token",
        "DISABLE_VECTOR_DB": "false",
        "DISABLE_MODEL_SERVER": "false",
        "CACHE_BACKEND": "redis",
        "INTERNAL_URL": "http://api.skilllayer-onyx-prod-20260531.app.localspace:8080",
        "OVERRIDE_API_PRODUCTION": "true",
        "API_SERVER_PROTOCOL": "http",
        "API_SERVER_HOST": "api.skilllayer-onyx-prod-20260531.app.localspace",
        "API_SERVER_URL_OVERRIDE_FOR_HTTP_REQUESTS": "http://api.skilllayer-onyx-prod-20260531.app.localspace:8080",
        "MODEL_SERVER_HOST": "model.skilllayer-onyx-prod-20260531.app.localspace",
        "INDEXING_MODEL_SERVER_HOST": "indexing-model.skilllayer-onyx-prod-20260531.app.localspace",
        "MODEL_SERVER_PORT": "9000",
        "INDEXING_MODEL_SERVER_PORT": "9000",
        "DATABASE_URL": "postgres://user:database-secret@postgres.example.com:5432/appdb?sslmode=require",
        "REDIS_TLS_URL": "rediss://:redis-secret@redis.example.com:6380/0",
        "FILE_STORE_BACKEND": "s3",
        "S3_FILE_STORE_BUCKET_NAME": "skilllayer-onyx-prod-files",
        "S3_FILE_STORE_PREFIX": "onyx-files",
        "S3_AWS_ACCESS_KEY_ID": "aws-access-key",
        "S3_AWS_SECRET_ACCESS_KEY": "aws-secret-key",
        "MANAGED_VESPA": "true",
        "ONYX_DISABLE_VESPA": "false",
        "VESPA_CLOUD_URL": "https://vespa.example.com",
        "VESPA_CLOUD_CERT_B64": "base64-cert",
        "VESPA_CLOUD_KEY_B64": "base64-key",
        "OPENSEARCH_HOST": "opensearch.example.com",
        "OPENSEARCH_REST_API_PORT": "13353",
        "OPENSEARCH_ADMIN_USERNAME": "admin-user",
        "OPENSEARCH_ADMIN_PASSWORD": "opensearch-secret",
        "OPENSEARCH_USE_SSL": "true",
        "ENABLE_OPENSEARCH_INDEXING_FOR_ONYX": "true",
        "SLACK_BOT_TOKEN": "slack-secret-token",
        "NOTION_INTEGRATION_TOKEN": "notion-secret-token",
    }


def _script_env(
    overrides: dict[str, str] | None = None,
    removals: tuple[str, ...] = (),
) -> dict[str, str]:
    pythonpath = str(REPO_ROOT / "backend")
    existing_pythonpath = os.environ.get("PYTHONPATH")
    if existing_pythonpath:
        pythonpath = f"{pythonpath}{os.pathsep}{existing_pythonpath}"

    env = {
        "PATH": os.environ["PATH"],
        "PYTHONPATH": pythonpath,
    }
    env.update(_synthetic_env())
    for name in removals:
        env.pop(name, None)
    if overrides:
        env.update(overrides)
    return env


def _run_script(
    *,
    json_output: bool = False,
    overrides: dict[str, str] | None = None,
    removals: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, str(SCRIPT)]
    if json_output:
        command.append("--json")
    return subprocess.run(
        command,
        capture_output=True,
        check=False,
        env=_script_env(overrides, removals),
        text=True,
    )


def _assert_secret_safe_output(result: subprocess.CompletedProcess[str]) -> None:
    combined = f"{result.stdout}\n{result.stderr}"
    for secret_value in SECRET_VALUES:
        assert secret_value not in combined
    assert "postgres://user:" not in combined
    assert "rediss://:" not in combined


def test_text_output_passes_with_secret_safe_summary() -> None:
    result = _run_script()

    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        "Production readiness: PASS\n"
        "Full production selected: yes\n"
        "No readiness issues found.\n"
    )
    assert result.stderr == ""
    _assert_secret_safe_output(result)


def test_json_output_reports_failures_with_env_names_only() -> None:
    result = _run_script(
        json_output=True,
        overrides={
            "OPENSEARCH_HOST": "localhost",
        },
        removals=("DATABASE_URL",),
    )

    assert result.returncode == 1
    assert result.stderr == ""

    payload = json.loads(result.stdout)
    assert payload["ready"] is False
    assert payload["full_production_selected"] is True
    assert payload["issue_count"] == len(payload["issues"])
    assert payload["issues"]
    collected_env_names = {
        env_name for issue in payload["issues"] for env_name in issue["env_names"]
    }
    assert "DATABASE_URL" in collected_env_names
    assert "OPENSEARCH_HOST" in collected_env_names
    for issue in payload["issues"]:
        assert isinstance(issue["category"], str)
        assert isinstance(issue["env_names"], list)
        assert all(isinstance(name, str) for name in issue["env_names"])
        assert isinstance(issue["message"], str)
        issue_text = json.dumps(issue)
        for secret_value in SECRET_VALUES:
            assert secret_value not in issue_text
        assert "postgres://user:" not in issue_text
        assert "rediss://:" not in issue_text
    _assert_secret_safe_output(result)


def test_json_output_accepts_public_heroku_model_fallback() -> None:
    result = _run_script(
        json_output=True,
        overrides={
            "MODEL_SERVER_HOST": (
                "https://skilllayer-onyx-model-f1f78892aa80.herokuapp.com"
            ),
            "INDEXING_MODEL_SERVER_HOST": (
                "https://skilllayer-onyx-indexing-model-d7120bf38199.herokuapp.com"
            ),
        },
        removals=("MODEL_SERVER_PORT", "INDEXING_MODEL_SERVER_PORT"),
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["ready"] is True
    assert payload["issue_count"] == 0


def test_json_output_rejects_public_heroku_model_port_9000() -> None:
    result = _run_script(
        json_output=True,
        overrides={
            "MODEL_SERVER_HOST": (
                "https://skilllayer-onyx-model-f1f78892aa80.herokuapp.com"
            ),
            "INDEXING_MODEL_SERVER_HOST": (
                "https://skilllayer-onyx-indexing-model-d7120bf38199.herokuapp.com"
            ),
        },
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["ready"] is False
    assert {
        "MODEL_SERVER_PORT",
        "INDEXING_MODEL_SERVER_PORT",
    }.issubset(
        {env_name for issue in payload["issues"] for env_name in issue["env_names"]}
    )


def test_command_requires_full_production_selector() -> None:
    result = _run_script(removals=("SKILLLAYER_FULL_PRODUCTION",))

    assert result.returncode == 1
    assert "Production readiness: FAIL\n" in result.stdout
    assert "Full production selected: no\n" in result.stdout
    assert "SKILLLAYER_FULL_PRODUCTION" in result.stdout
    assert result.stderr == ""
    _assert_secret_safe_output(result)


def test_json_output_has_stable_top_level_shape() -> None:
    result = _run_script(json_output=True)

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)

    assert payload == {
        "ready": True,
        "full_production_selected": True,
        "issue_count": 0,
        "issues": [],
    }
    _assert_secret_safe_output(result)


def test_unexpected_error_output_is_secret_safe(
    monkeypatch: pytest.MonkeyPatch,
    capsys: CaptureFixture[str],
) -> None:
    def raise_secret_bearing_error(*, require_full_production: bool) -> None:
        assert require_full_production is True
        raise RuntimeError("database-secret")

    monkeypatch.setattr(
        check_production_readiness,
        "build_full_production_readiness_report",
        raise_secret_bearing_error,
    )

    result = check_production_readiness.main(())
    captured = capsys.readouterr()

    assert result == 1
    assert captured.out == ""
    assert captured.err == (
        "Production readiness check failed unexpectedly; secret values omitted.\n"
    )
    assert "database-secret" not in captured.err
