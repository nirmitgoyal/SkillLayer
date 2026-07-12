from __future__ import annotations

import pytest

from onyx.configs.production_readiness import build_full_production_readiness_report
from onyx.configs.production_readiness import FULL_PRODUCTION_ENV
from onyx.configs.production_readiness import ProductionReadinessCategory
from onyx.configs.production_readiness import ProductionReadinessError
from onyx.configs.production_readiness import ProductionReadinessReport
from onyx.configs.production_readiness import validate_startup_production_readiness


def _assert_issue(
    report: ProductionReadinessReport,
    category: ProductionReadinessCategory,
    env_names: tuple[str, ...],
) -> None:
    assert any(
        issue.category == category and issue.env_names == env_names
        for issue in report.issues
    )


def _valid_full_production_env() -> dict[str, str]:
    return {
        FULL_PRODUCTION_ENV: "true",
        "WEB_DOMAIN": "https://app.skilllayer.tech",
        "AUTH_TYPE": "basic",
        "ENCRYPTION_KEY_SECRET": "secret-encryption-key",
        "MODEL_SERVER_AUTH_TOKEN": "model-server-secret-token",
        "GEMINI_DEFAULT_API_KEY": "gemini-secret-key",
        "AUTO_PROVISION_DEFAULT_LLM_PROVIDERS": "true",
        "DISABLE_VECTOR_DB": "false",
        "DISABLE_MODEL_SERVER": "false",
        "CACHE_BACKEND": "redis",
        "INTERNAL_URL": "http://api.skilllayer-onyx-prod-20260531.app.localspace:8080",
        "API_PORT": "8080",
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
        "OPENSEARCH_REST_API_PORT": "9200",
        "OPENSEARCH_ADMIN_USERNAME": "admin-user",
        "OPENSEARCH_ADMIN_PASSWORD": "opensearch-secret",
        "OPENSEARCH_USE_SSL": "true",
        "ENABLE_OPENSEARCH_INDEXING_FOR_ONYX": "true",
        "SLACK_BOT_TOKEN": "slack-secret-token",
        "NOTION_INTEGRATION_TOKEN": "notion-secret-token",
    }


def _valid_opensearch_only_full_production_env() -> dict[str, str]:
    env = _valid_full_production_env()
    env["ONYX_DISABLE_VESPA"] = "true"
    env["OPENSEARCH_REST_API_PORT"] = "13353"
    for name in (
        "MANAGED_VESPA",
        "VESPA_CLOUD_URL",
        "VESPA_CLOUD_CERT_B64",
        "VESPA_CLOUD_KEY_B64",
    ):
        env.pop(name, None)
    return env


def test_valid_full_production_env_is_ready() -> None:
    report = build_full_production_readiness_report(_valid_full_production_env())

    assert report.full_production_selected is True
    assert report.is_ready is True
    assert report.issues == ()


def test_valid_opensearch_only_full_production_env_is_ready() -> None:
    report = build_full_production_readiness_report(
        _valid_opensearch_only_full_production_env()
    )

    assert report.full_production_selected is True
    assert report.is_ready is True
    assert report.issues == ()


def test_missing_critical_dependency_config_fails_closed() -> None:
    env = _valid_full_production_env()
    env.pop("DATABASE_URL")
    env.pop("REDIS_TLS_URL")
    env["OPENSEARCH_HOST"] = "localhost"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    rendered = report.format_failure()
    assert "DATABASE_URL" in rendered
    assert "POSTGRES_HOST" in rendered
    assert "REDIS_TLS_URL" in rendered
    assert "REDIS_HOST" in rendered
    assert "OPENSEARCH_HOST" in rendered


@pytest.mark.parametrize("env_name", ["OPENSEARCH_HOST", "OPENSEARCH_ADMIN_PASSWORD"])
def test_opensearch_only_full_production_requires_opensearch_endpoint_and_password(
    env_name: str,
) -> None:
    env = _valid_opensearch_only_full_production_env()
    env.pop(env_name)

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert env_name in report.format_failure()


def test_opensearch_only_full_production_requires_redis_url() -> None:
    env = _valid_opensearch_only_full_production_env()
    env.pop("REDIS_TLS_URL")
    env.pop("REDIS_URL", None)

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    rendered = report.format_failure()
    assert "REDIS_TLS_URL" in rendered
    assert "REDIS_URL" in rendered


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DATABASE_URL", "not-a-url"),
        ("DATABASE_URL", "postgres://user:database-secret@localhost:5432/appdb"),
        ("DATABASE_URL", "postgres://user:database-secret@169.254.169.254:5432/appdb"),
        ("REDIS_TLS_URL", "not-a-url"),
        ("REDIS_TLS_URL", "rediss://:redis-secret@localhost:6380/0"),
        ("REDIS_TLS_URL", "rediss://:redis-secret@[fe80::1]:6380/0"),
        ("REDIS_URL", "not-a-url"),
        ("REDIS_URL", "redis://:redis-secret@localhost:6379/0"),
    ],
)
def test_full_production_rejects_local_or_invalid_connection_urls(
    name: str, value: str
) -> None:
    env = _valid_full_production_env()
    if name == "REDIS_URL":
        env.pop("REDIS_TLS_URL")
    env[name] = value

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert name in report.format_failure()


def test_full_production_requires_auth_security_contract() -> None:
    env = _valid_full_production_env()
    env["AUTH_TYPE"] = "google"
    env.pop("ENCRYPTION_KEY_SECRET")

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    rendered = report.format_failure()
    assert "AUTH_TYPE" in rendered
    assert "ENCRYPTION_KEY_SECRET" in rendered


def test_full_production_rejects_self_serve_tenant_creation() -> None:
    env = _valid_full_production_env()
    env["ALLOW_SELF_SERVE_TENANT_CREATION"] = "true"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    _assert_issue(
        report,
        ProductionReadinessCategory.SECURITY,
        ("ALLOW_SELF_SERVE_TENANT_CREATION",),
    )
    assert "ALLOW_SELF_SERVE_TENANT_CREATION" in report.format_failure()


@pytest.mark.parametrize("value", ["false", "0", "no", "off"])
def test_full_production_allows_invite_only_signup(value: str) -> None:
    env = _valid_full_production_env()
    env["ALLOW_SELF_SERVE_TENANT_CREATION"] = value

    report = build_full_production_readiness_report(env)

    assert report.is_ready is True
    assert report.issues == ()


@pytest.mark.parametrize(
    "value",
    [
        "postgresql+psycopg2://user:database-secret@postgres.example.com:5432/appdb",
        "postgres://user:database-secret@postgres.example.com/appdb",
        "postgres://:database-secret@postgres.example.com:5432/appdb",
        "postgres://user@postgres.example.com:5432/appdb",
        "postgres://user:database-secret@postgres.example.com:5432",
    ],
)
def test_full_production_requires_complete_postgres_url_components(value: str) -> None:
    env = _valid_full_production_env()
    env["DATABASE_URL"] = value

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert "DATABASE_URL" in report.format_failure()


def test_full_production_requires_complete_explicit_postgres_override_contract() -> (
    None
):
    env = _valid_full_production_env()
    env["POSTGRES_HOST"] = "postgres-override.example.com"
    env["POSTGRES_USER"] = "override-user"
    env["POSTGRES_PASSWORD"] = "override-secret"
    env["POSTGRES_DB"] = "override-db"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert "POSTGRES_PORT" in report.format_failure()


def test_full_production_rejects_invalid_explicit_postgres_port() -> None:
    env = _valid_full_production_env()
    env["POSTGRES_HOST"] = "postgres-override.example.com"
    env["POSTGRES_PORT"] = "not-a-port"
    env["POSTGRES_USER"] = "override-user"
    env["POSTGRES_PASSWORD"] = "override-secret"
    env["POSTGRES_DB"] = "override-db"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert "POSTGRES_PORT" in report.format_failure()


def test_full_production_rejects_placeholder_explicit_override_values() -> None:
    env = _valid_full_production_env()
    env["POSTGRES_PASSWORD"] = "<postgres-password>"
    env["REDIS_PASSWORD"] = "<redis-password>"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    rendered = report.format_failure()
    assert "POSTGRES_PASSWORD" in rendered
    assert "REDIS_PASSWORD" in rendered


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ENCRYPTION_KEY_SECRET", "secret<encryption-key>"),
        ("GEMINI_DEFAULT_API_KEY", "secret<gemini-key>"),
        ("S3_AWS_ACCESS_KEY_ID", "access<aws-key>"),
        ("S3_AWS_SECRET_ACCESS_KEY", "secret<aws-key>"),
        ("VESPA_CLOUD_CERT_B64", "cert<base64-pem>"),
        ("VESPA_CLOUD_KEY_B64", "key<base64-pem>"),
        ("SLACK_BOT_TOKEN", "xoxb-<slack-bot-token>"),
        ("NOTION_INTEGRATION_TOKEN", "secret<notion-token>"),
    ],
)
def test_full_production_rejects_embedded_placeholder_tokens(
    name: str, value: str
) -> None:
    env = _valid_full_production_env()
    env[name] = value

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert name in report.format_failure()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("POSTGRES_HOST", "postgres.example.com:5432"),
        ("REDIS_HOST", "redis.example.com:6380"),
        ("OPENSEARCH_HOST", "https://opensearch.example.com"),
        ("API_SERVER_HOST", "api.skilllayer-onyx-prod-20260531.app.localspace:8080"),
        (
            "MODEL_SERVER_HOST",
            "model.skilllayer-onyx-prod-20260531.app.localspace:9000",
        ),
        (
            "INDEXING_MODEL_SERVER_HOST",
            "https://indexing-model.skilllayer-onyx-prod-20260531.app.localspace",
        ),
    ],
)
def test_full_production_rejects_host_only_env_values_with_scheme_or_port(
    name: str, value: str
) -> None:
    env = _valid_full_production_env()
    env[name] = value

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert name in report.format_failure()


@pytest.mark.parametrize(
    "value",
    [
        "redis+tls://:redis-secret@redis.example.com:6380/0",
        "rediss://redis.example.com:6380/0",
        "rediss://:redis-secret@redis.example.com/0",
    ],
)
def test_full_production_requires_complete_redis_url_components(value: str) -> None:
    env = _valid_full_production_env()
    env["REDIS_TLS_URL"] = value

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert "REDIS_TLS_URL" in report.format_failure()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DATABASE_URL", "postgres://user:<password>@postgres.example.com:5432/appdb"),
        (
            "DATABASE_URL",
            "postgres://user:secret<password>@postgres.example.com:5432/appdb",
        ),
        (
            "DATABASE_URL",
            "postgres://user:database-secret@postgres.example.com:0/appdb",
        ),
        (
            "DATABASE_URL",
            "postgres://user:database-secret@<postgres-host>:5432/appdb",
        ),
        ("REDIS_TLS_URL", "rediss://:<redis-password>@redis.example.com:6380/0"),
        (
            "REDIS_TLS_URL",
            "rediss://:secret<redis-password>@redis.example.com:6380/0",
        ),
        ("REDIS_TLS_URL", "rediss://:redis-secret@redis.example.com:0/0"),
        ("REDIS_TLS_URL", "rediss://:redis-secret@<redis-host>:6380/0"),
    ],
)
def test_full_production_rejects_placeholder_or_zero_port_dependency_urls(
    name: str, value: str
) -> None:
    env = _valid_full_production_env()
    env[name] = value

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert name in report.format_failure()


def test_full_production_rejects_invalid_explicit_redis_port() -> None:
    env = _valid_full_production_env()
    env["REDIS_HOST"] = "redis-override.example.com"
    env["REDIS_PORT"] = "not-a-port"
    env["REDIS_PASSWORD"] = "override-secret"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert "REDIS_PORT" in report.format_failure()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("POSTGRES_HOST", "localhost."),
        ("POSTGRES_HOST", "169.254.169.254"),
        ("REDIS_HOST", "[::1]"),
        ("REDIS_HOST", "[fe80::1]"),
    ],
)
def test_full_production_rejects_normalized_local_explicit_hosts(
    name: str, value: str
) -> None:
    env = _valid_full_production_env()
    if name == "POSTGRES_HOST":
        env["POSTGRES_HOST"] = value
        env["POSTGRES_PORT"] = "5432"
        env["POSTGRES_USER"] = "override-user"
        env["POSTGRES_PASSWORD"] = "override-secret"
        env["POSTGRES_DB"] = "override-db"
    else:
        env["REDIS_HOST"] = value
        env["REDIS_PORT"] = "6380"
        env["REDIS_PASSWORD"] = "override-secret"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert name in report.format_failure()


@pytest.mark.parametrize(
    ("env_name", "value", "category"),
    [
        ("GEMINI_DEFAULT_API_KEY", None, ProductionReadinessCategory.MODEL),
        (
            "AUTO_PROVISION_DEFAULT_LLM_PROVIDERS",
            "false",
            ProductionReadinessCategory.MODEL,
        ),
        ("MODEL_SERVER_PORT", "9001", ProductionReadinessCategory.MODEL),
        ("INDEXING_MODEL_SERVER_PORT", "9001", ProductionReadinessCategory.MODEL),
        ("SLACK_BOT_TOKEN", None, ProductionReadinessCategory.CONNECTORS),
        ("NOTION_INTEGRATION_TOKEN", None, ProductionReadinessCategory.CONNECTORS),
        ("WEB_DOMAIN", "https://wrong.example.com", ProductionReadinessCategory.DOMAIN),
        ("OVERRIDE_API_PRODUCTION", "false", ProductionReadinessCategory.DOMAIN),
        (
            "API_SERVER_PROTOCOL",
            "https",
            ProductionReadinessCategory.PRIVATE_SPACE,
        ),
    ],
)
def test_full_production_rejects_required_model_connector_and_domain_settings(
    env_name: str,
    value: str | None,
    category: ProductionReadinessCategory,
) -> None:
    env = _valid_full_production_env()
    if value is None:
        env.pop(env_name)
    else:
        env[env_name] = value

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    _assert_issue(report, category, (env_name,))


@pytest.mark.parametrize(
    ("env_name", "value", "category"),
    [
        (
            "API_SERVER_HOST",
            "api.other-app.app.localspace",
            ProductionReadinessCategory.PRIVATE_SPACE,
        ),
        (
            "MODEL_SERVER_HOST",
            "model.other-app.app.localspace",
            ProductionReadinessCategory.MODEL,
        ),
        (
            "INDEXING_MODEL_SERVER_HOST",
            "indexing-model.other-app.app.localspace",
            ProductionReadinessCategory.MODEL,
        ),
        (
            "INTERNAL_URL",
            "http://api.other-app.app.localspace:8080",
            ProductionReadinessCategory.PRIVATE_SPACE,
        ),
        (
            "API_SERVER_URL_OVERRIDE_FOR_HTTP_REQUESTS",
            "http://api.other-app.app.localspace:8080",
            ProductionReadinessCategory.PRIVATE_SPACE,
        ),
    ],
)
def test_full_production_requires_selected_private_space_process_hosts(
    env_name: str,
    value: str,
    category: ProductionReadinessCategory,
) -> None:
    env = _valid_full_production_env()
    env[env_name] = value

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    _assert_issue(report, category, (env_name,))


def test_full_production_rejects_invalid_opensearch_rest_api_port() -> None:
    env = _valid_full_production_env()
    env["OPENSEARCH_REST_API_PORT"] = "not-a-port"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert "OPENSEARCH_REST_API_PORT" in report.format_failure()


def test_full_production_rejects_unsafe_default_dependency_values() -> None:
    env = _valid_full_production_env()
    env["OPENSEARCH_ADMIN_USERNAME"] = "admin"
    env["OPENSEARCH_ADMIN_PASSWORD"] = "StrongPassword123!"
    env["S3_FILE_STORE_BUCKET_NAME"] = "onyx-file-store-bucket"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    rendered = report.format_failure()
    assert "OPENSEARCH_ADMIN_USERNAME" in rendered
    assert "OPENSEARCH_ADMIN_PASSWORD" in rendered
    assert "S3_FILE_STORE_BUCKET_NAME" in rendered


def test_full_production_accepts_https_s3_compatible_endpoint() -> None:
    env = _valid_full_production_env()
    env["S3_ENDPOINT_URL"] = "https://s3-compatible.example.com"
    env["S3_VERIFY_SSL"] = "true"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is True


@pytest.mark.parametrize(
    "value",
    [
        "http://localhost:9000",
        "http://s3-compatible.example.com",
        "https://<s3-endpoint>",
    ],
)
def test_full_production_rejects_local_or_insecure_s3_endpoint(
    value: str,
) -> None:
    env = _valid_full_production_env()
    env["S3_ENDPOINT_URL"] = value
    env["S3_VERIFY_SSL"] = "true"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert "S3_ENDPOINT_URL" in report.format_failure()


@pytest.mark.parametrize("value", ["", "false", "0"])
def test_full_production_requires_ssl_verification_for_s3_endpoint(
    value: str,
) -> None:
    env = _valid_full_production_env()
    env["S3_ENDPOINT_URL"] = "https://s3-compatible.example.com"
    if value:
        env["S3_VERIFY_SSL"] = value

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    _assert_issue(
        report,
        ProductionReadinessCategory.FILE_STORAGE,
        ("S3_ENDPOINT_URL", "S3_VERIFY_SSL"),
    )


def test_full_production_rejects_invalid_vespa_cloud_url() -> None:
    env = _valid_full_production_env()
    env["VESPA_CLOUD_URL"] = "http://localhost:8081"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert "VESPA_CLOUD_URL" in report.format_failure()


def test_opensearch_only_full_production_skips_vespa_requirements() -> None:
    env = _valid_opensearch_only_full_production_env()
    env["MANAGED_VESPA"] = "false"
    env["VESPA_HOST"] = "localhost"
    env["VESPA_PORT"] = "not-a-port"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is True


def test_full_production_rejects_zero_port_vespa_cloud_url() -> None:
    env = _valid_full_production_env()
    env["VESPA_CLOUD_URL"] = "https://vespa.example.com:0"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert "VESPA_CLOUD_URL" in report.format_failure()


@pytest.mark.parametrize(
    "value",
    [
        "https://<vespa-host>:8080",
        "http://vespa.example.com:8080",
    ],
)
def test_full_production_requires_https_non_placeholder_vespa_cloud_url(
    value: str,
) -> None:
    env = _valid_full_production_env()
    env["VESPA_CLOUD_URL"] = value

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert "VESPA_CLOUD_URL" in report.format_failure()


def test_full_production_rejects_invalid_managed_vespa_port() -> None:
    env = _valid_full_production_env()
    env["MANAGED_VESPA"] = "false"
    env.pop("VESPA_CLOUD_URL")
    env.pop("VESPA_CLOUD_CERT_B64")
    env.pop("VESPA_CLOUD_KEY_B64")
    env["VESPA_HOST"] = "vespa.example.com"
    env["VESPA_PORT"] = "not-a-port"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert "VESPA_PORT" in report.format_failure()


def test_full_production_accepts_explicit_non_cloud_managed_vespa_host() -> None:
    env = _valid_full_production_env()
    env["MANAGED_VESPA"] = "false"
    env.pop("VESPA_CLOUD_URL")
    env.pop("VESPA_CLOUD_CERT_B64")
    env.pop("VESPA_CLOUD_KEY_B64")
    env["VESPA_HOST"] = "vespa.example.com"
    env["VESPA_PORT"] = "8080"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is True


def test_full_production_rejects_explicit_vespa_host_when_cloud_mode_selected() -> None:
    env = _valid_full_production_env()
    env.pop("VESPA_CLOUD_URL")
    env.pop("VESPA_CLOUD_CERT_B64")
    env.pop("VESPA_CLOUD_KEY_B64")
    env["VESPA_HOST"] = "vespa.example.com"
    env["VESPA_PORT"] = "8080"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    _assert_issue(
        report,
        ProductionReadinessCategory.SEARCH,
        (
            "MANAGED_VESPA",
            "VESPA_CLOUD_URL",
            "VESPA_CLOUD_CERT_B64",
            "VESPA_CLOUD_CERT_PATH",
            "VESPA_CLOUD_KEY_B64",
            "VESPA_CLOUD_KEY_PATH",
            "VESPA_HOST",
            "VESPA_PORT",
        ),
    )


def test_validate_startup_raises_secret_safe_error() -> None:
    env = _valid_full_production_env()
    env.pop("S3_AWS_SECRET_ACCESS_KEY")

    with pytest.raises(ProductionReadinessError) as exc_info:
        validate_startup_production_readiness(env)

    rendered = str(exc_info.value)
    assert "S3_AWS_SECRET_ACCESS_KEY" in rendered
    assert "gemini-secret-key" not in rendered
    assert "redis-secret" not in rendered
    assert "database-secret" not in rendered
    assert "opensearch-secret" not in rendered
    assert "slack-secret-token" not in rendered
    assert "notion-secret-token" not in rendered


def test_no_vector_common_runtime_is_allowed_when_full_production_not_selected() -> (
    None
):
    report = build_full_production_readiness_report(
        {
            "DISABLE_VECTOR_DB": "true",
            "CACHE_BACKEND": "postgres",
            "DISABLE_MODEL_SERVER": "true",
        }
    )

    assert report.full_production_selected is False
    assert report.is_ready is True
    assert report.issues == ()


def test_operator_readiness_requires_full_production_selector() -> None:
    report = build_full_production_readiness_report(
        {
            "DISABLE_VECTOR_DB": "true",
            "CACHE_BACKEND": "postgres",
            "DISABLE_MODEL_SERVER": "true",
        },
        require_full_production=True,
    )

    assert report.full_production_selected is False
    assert report.is_ready is False
    _assert_issue(report, ProductionReadinessCategory.MODE, (FULL_PRODUCTION_ENV,))
    rendered = report.format_failure()
    assert FULL_PRODUCTION_ENV in rendered
    assert "DISABLE_VECTOR_DB=true" not in rendered


def test_operator_readiness_rejects_false_full_production_selector() -> None:
    report = build_full_production_readiness_report(
        {
            FULL_PRODUCTION_ENV: "false",
            "DISABLE_VECTOR_DB": "true",
            "CACHE_BACKEND": "postgres",
            "DISABLE_MODEL_SERVER": "true",
        },
        require_full_production=True,
    )

    assert report.full_production_selected is False
    assert report.is_ready is False
    _assert_issue(report, ProductionReadinessCategory.MODE, (FULL_PRODUCTION_ENV,))


@pytest.mark.parametrize("value", ["false", "0", "no", "off"])
def test_false_full_production_selector_allows_common_runtime(value: str) -> None:
    report = build_full_production_readiness_report(
        {
            FULL_PRODUCTION_ENV: value,
            "DISABLE_VECTOR_DB": "true",
            "CACHE_BACKEND": "postgres",
            "DISABLE_MODEL_SERVER": "true",
        }
    )

    assert report.full_production_selected is False
    assert report.is_ready is True
    assert report.issues == ()


def test_malformed_full_production_selector_fails_closed() -> None:
    report = build_full_production_readiness_report(
        {
            FULL_PRODUCTION_ENV: "enabled",
            "DISABLE_VECTOR_DB": "true",
            "CACHE_BACKEND": "postgres",
            "DISABLE_MODEL_SERVER": "true",
        }
    )

    assert report.full_production_selected is False
    assert report.is_ready is False
    _assert_issue(report, ProductionReadinessCategory.MODE, (FULL_PRODUCTION_ENV,))


def test_full_production_rejects_no_vector_and_postgres_cache_mode() -> None:
    env = _valid_full_production_env()
    env["DISABLE_VECTOR_DB"] = "true"
    env["CACHE_BACKEND"] = "postgres"

    report = build_full_production_readiness_report(env)

    rendered = report.format_failure()
    assert "DISABLE_VECTOR_DB" in rendered
    assert "CACHE_BACKEND" in rendered


def test_full_production_requires_explicit_onyx_disable_vespa_mode_selection() -> None:
    env = _valid_full_production_env()
    env.pop("ONYX_DISABLE_VESPA")

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert "ONYX_DISABLE_VESPA" in report.format_failure()


def test_full_production_requires_private_space_internal_urls() -> None:
    env = _valid_full_production_env()
    env["INTERNAL_URL"] = "https://skilllayer-onyx-api.herokuapp.com"
    env["API_SERVER_HOST"] = "127.0.0.1"
    env["MODEL_SERVER_HOST"] = "localhost"

    report = build_full_production_readiness_report(env)

    rendered = report.format_failure()
    assert "INTERNAL_URL" in rendered
    assert "API_SERVER_HOST" in rendered
    assert "MODEL_SERVER_HOST" in rendered


def test_full_production_requires_private_space_internal_url_scheme_and_port() -> None:
    env = _valid_full_production_env()
    env["INTERNAL_URL"] = (
        "https://api.skilllayer-onyx-prod-20260531.app.localspace:8080"
    )
    env["API_SERVER_URL_OVERRIDE_FOR_HTTP_REQUESTS"] = (
        "http://api.skilllayer-onyx-prod-20260531.app.localspace:9000"
    )

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    rendered = report.format_failure()
    assert "INTERNAL_URL" in rendered
    assert "API_SERVER_URL_OVERRIDE_FOR_HTTP_REQUESTS" in rendered


def test_full_production_allows_heroku_port_when_api_port_matches_contract() -> None:
    env = _valid_full_production_env()
    env["PORT"] = "18080"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is True
    assert report.issues == ()


def test_full_production_rejects_conflicting_api_port() -> None:
    env = _valid_full_production_env()
    env["API_PORT"] = "18080"
    env["PORT"] = "18080"

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    _assert_issue(
        report,
        ProductionReadinessCategory.PRIVATE_SPACE,
        ("API_PORT", "INTERNAL_URL", "API_SERVER_URL_OVERRIDE_FOR_HTTP_REQUESTS"),
    )
    rendered = report.format_failure()
    assert "API_PORT" in rendered
    assert "8080" in rendered
    assert "18080" not in rendered


@pytest.mark.parametrize(
    ("name", "value"),
    [
        (
            "INTERNAL_URL",
            "http://api.skilllayer-onyx-prod-20260531.app.localspace:8080/api",
        ),
        (
            "INTERNAL_URL",
            "http://user:pass@api.skilllayer-onyx-prod-20260531.app.localspace:8080",
        ),
        (
            "INTERNAL_URL",
            "http://api.skilllayer-onyx-prod-20260531.app.localspace:8080?x=<placeholder>",
        ),
        (
            "API_SERVER_URL_OVERRIDE_FOR_HTTP_REQUESTS",
            "http://api.skilllayer-onyx-prod-20260531.app.localspace:8080#fragment",
        ),
    ],
)
def test_full_production_requires_exact_private_space_internal_base_urls(
    name: str, value: str
) -> None:
    env = _valid_full_production_env()
    env[name] = value

    report = build_full_production_readiness_report(env)

    assert report.is_ready is False
    assert name in report.format_failure()


def test_seam_flag_flagged_in_full_production() -> None:
    env = _valid_full_production_env()
    env["EMAIL_OTP_TEST_SEAM_ENABLED"] = "true"
    report = build_full_production_readiness_report(env)
    _assert_issue(
        report,
        ProductionReadinessCategory.SECURITY,
        ("EMAIL_OTP_TEST_SEAM_ENABLED",),
    )
