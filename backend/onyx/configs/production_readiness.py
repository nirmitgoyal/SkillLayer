from __future__ import annotations

import ipaddress
import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from urllib.parse import urlparse

from onyx.configs.connection_urls import parse_postgres_connection_url
from onyx.configs.connection_urls import parse_redis_connection_url

FULL_PRODUCTION_ENV = "SKILLLAYER_FULL_PRODUCTION"
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
FALSE_VALUES = frozenset({"0", "false", "no", "off"})
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "0.0.0.0", "::1"})
PRIVATE_SPACE_HOST_SUFFIX = ".app.localspace"
EXPECTED_API_SERVER_HOST = "api.skilllayer-onyx-prod-20260531.app.localspace"
EXPECTED_MODEL_SERVER_HOST = "model.skilllayer-onyx-prod-20260531.app.localspace"
EXPECTED_INDEXING_MODEL_SERVER_HOST = (
    "indexing-model.skilllayer-onyx-prod-20260531.app.localspace"
)
EXPECTED_PUBLIC_MODEL_SERVER_HOST = (
    "https://skilllayer-onyx-model-f1f78892aa80.herokuapp.com"
)
EXPECTED_PUBLIC_INDEXING_MODEL_SERVER_HOST = (
    "https://skilllayer-onyx-indexing-model-d7120bf38199.herokuapp.com"
)
EXPECTED_PRIVATE_SPACE_HOSTS = {
    "API_SERVER_HOST": EXPECTED_API_SERVER_HOST,
    "MODEL_SERVER_HOST": EXPECTED_MODEL_SERVER_HOST,
    "INDEXING_MODEL_SERVER_HOST": EXPECTED_INDEXING_MODEL_SERVER_HOST,
}
EXPECTED_PUBLIC_MODEL_HOSTS = {
    "MODEL_SERVER_HOST": EXPECTED_PUBLIC_MODEL_SERVER_HOST,
    "INDEXING_MODEL_SERVER_HOST": EXPECTED_PUBLIC_INDEXING_MODEL_SERVER_HOST,
}
UNSAFE_OPENSEARCH_ADMIN_USERNAME = "admin"
UNSAFE_OPENSEARCH_ADMIN_PASSWORD = "StrongPassword123!"
UNSAFE_S3_FILE_STORE_BUCKET_NAME = "onyx-file-store-bucket"


class ProductionReadinessCategory(str, Enum):
    MODE = "mode"
    SECURITY = "security"
    POSTGRES = "postgres"
    REDIS = "redis"
    SEARCH = "search"
    FILE_STORAGE = "file_storage"
    MODEL = "model"
    CONNECTORS = "connectors"
    DOMAIN = "domain"
    PRIVATE_SPACE = "private_space"


@dataclass(frozen=True)
class ProductionReadinessIssue:
    category: ProductionReadinessCategory
    env_names: tuple[str, ...]
    message: str

    def render(self) -> str:
        env_list = ", ".join(self.env_names)
        return f"[{self.category.value}] {self.message} Required env: {env_list}"


@dataclass(frozen=True)
class ProductionReadinessReport:
    full_production_selected: bool
    issues: tuple[ProductionReadinessIssue, ...]

    @property
    def is_ready(self) -> bool:
        return not self.issues

    def format_failure(self) -> str:
        if self.is_ready:
            return "Full-production startup guardrail passed."

        rendered_issues = "\n".join(f"- {issue.render()}" for issue in self.issues)
        return (
            "Full-production startup guardrail failed. "
            "Set the required Heroku Private Space config before starting this process. "
            "Only env var names are shown; secret values are intentionally omitted.\n"
            f"{rendered_issues}"
        )


class ProductionReadinessError(RuntimeError):
    def __init__(self, report: ProductionReadinessReport) -> None:
        self.report = report
        super().__init__(report.format_failure())


def _raw(env: Mapping[str, str], name: str) -> str:
    return env.get(name, "").strip()


def _configured(env: Mapping[str, str], name: str) -> bool:
    return bool(_raw(env, name))


def _contains_placeholder_token(value: str | None) -> bool:
    return bool(value) and ("<" in value or ">" in value)


def _present(env: Mapping[str, str], name: str) -> bool:
    value = _raw(env, name)
    return bool(value) and not _contains_placeholder_token(value)


def _lower(env: Mapping[str, str], name: str) -> str:
    return _raw(env, name).lower()


def _is_true(env: Mapping[str, str], name: str) -> bool:
    return _lower(env, name) in TRUE_VALUES


def _is_false(env: Mapping[str, str], name: str) -> bool:
    return _lower(env, name) in FALSE_VALUES


def _url_host(value: str) -> str:
    parsed = urlparse(value)
    return parsed.hostname or ""


def _normalize_host(host: str) -> str:
    return host.strip().lower().strip("[]").rstrip(".")


def _is_valid_host_value(value: str) -> bool:
    stripped_value = value.strip()
    if not stripped_value or "://" in stripped_value or "/" in stripped_value:
        return False
    if ":" in stripped_value and not (
        stripped_value.startswith("[") and stripped_value.endswith("]")
    ):
        return False
    return True


def _host_from_env(env: Mapping[str, str], name: str) -> str:
    value = _raw(env, name)
    if "://" in value:
        return _url_host(value)
    if value.startswith("[") and "]" in value:
        return value[1:].split("]", 1)[0]
    return value.split(":", 1)[0]


def _is_local_host(host: str) -> bool:
    normalized_host = _normalize_host(host)
    if not normalized_host:
        return False
    if "<" in normalized_host or ">" in normalized_host:
        return False
    if normalized_host == "localhost":
        return True
    try:
        ip_address = ipaddress.ip_address(normalized_host)
    except ValueError:
        return normalized_host in LOCAL_HOSTS
    return (
        ip_address.is_loopback or ip_address.is_unspecified or ip_address.is_link_local
    )


def _is_non_local_host_value(host: str) -> bool:
    normalized_host = _normalize_host(host)
    if "<" in normalized_host or ">" in normalized_host:
        return False
    return bool(normalized_host) and not _is_local_host(normalized_host)


def _is_non_local_host(env: Mapping[str, str], name: str) -> bool:
    return _is_valid_host_value(_raw(env, name)) and _is_non_local_host_value(
        _host_from_env(env, name)
    )


def _is_private_space_host(env: Mapping[str, str], name: str) -> bool:
    if not _is_valid_host_value(_raw(env, name)):
        return False
    normalized_host = _normalize_host(_host_from_env(env, name))
    return bool(normalized_host) and normalized_host.endswith(PRIVATE_SPACE_HOST_SUFFIX)


def _is_expected_private_space_host(env: Mapping[str, str], name: str) -> bool:
    if not _is_private_space_host(env, name):
        return False
    return (
        _normalize_host(_host_from_env(env, name)) == EXPECTED_PRIVATE_SPACE_HOSTS[name]
    )


def _is_expected_public_model_host(env: Mapping[str, str], name: str) -> bool:
    expected = EXPECTED_PUBLIC_MODEL_HOSTS.get(name)
    if expected is None:
        return False
    return _raw(env, name).rstrip("/") == expected


def _is_expected_model_host(env: Mapping[str, str], name: str) -> bool:
    return _is_expected_private_space_host(env, name) or _is_expected_public_model_host(
        env, name
    )


def _is_valid_non_local_url(value: str, allowed_schemes: frozenset[str]) -> bool:
    if not value:
        return False
    try:
        parsed = urlparse(value)
        parsed_port = parsed.port
    except ValueError:
        return False
    if parsed.scheme.lower() not in allowed_schemes:
        return False
    if parsed_port is not None and not _port_number_is_valid(parsed_port):
        return False
    return _is_non_local_host_value(parsed.hostname or "")


def _url_matches_private_space_contract(
    value: str, *, scheme: str, port: int, expected_host: str | None = None
) -> bool:
    if not value:
        return False
    try:
        parsed = urlparse(value)
        parsed_port = parsed.port
    except ValueError:
        return False
    normalized_host = _normalize_host(parsed.hostname or "")
    return (
        parsed.scheme.lower() == scheme
        and parsed_port == port
        and parsed.username is None
        and parsed.password is None
        and parsed.path in {"", "/"}
        and not parsed.params
        and not parsed.query
        and not parsed.fragment
        and bool(normalized_host)
        and (
            normalized_host == expected_host
            if expected_host is not None
            else normalized_host.endswith(PRIVATE_SPACE_HOST_SUFFIX)
        )
    )


def _is_valid_port(env: Mapping[str, str], name: str) -> bool:
    return _port_number_is_valid(_raw(env, name))


def _port_number_is_valid(port: str | int | None) -> bool:
    try:
        parsed_port = int(str(port))
    except ValueError:
        return False
    return 1 <= parsed_port <= 65535


def _is_valid_component(value: str | None) -> bool:
    return bool(value) and not _contains_placeholder_token(value)


def _is_valid_postgres_url(env: Mapping[str, str], name: str) -> bool:
    value = _raw(env, name)
    if not value:
        return False
    try:
        parsed = parse_postgres_connection_url(value)
    except ValueError:
        return False
    if not parsed or not _is_non_local_host_value(parsed.host or ""):
        return False
    return (
        _port_number_is_valid(parsed.port)
        and _is_valid_component(parsed.user)
        and _is_valid_component(parsed.password)
        and _is_valid_component(parsed.database)
    )


def _is_valid_redis_url(env: Mapping[str, str], name: str) -> bool:
    value = _raw(env, name)
    if not value:
        return False
    try:
        parsed = parse_redis_connection_url(value)
    except ValueError:
        return False
    if not parsed or not _is_non_local_host_value(parsed.host or ""):
        return False
    return _port_number_is_valid(parsed.port) and _is_valid_component(parsed.password)


def _explicit_placeholder_names(
    env: Mapping[str, str], env_names: tuple[str, ...]
) -> tuple[str, ...]:
    return tuple(
        name
        for name in env_names
        if _configured(env, name) and _contains_placeholder_token(_raw(env, name))
    )


def _add_issue(
    issues: list[ProductionReadinessIssue],
    category: ProductionReadinessCategory,
    env_names: tuple[str, ...],
    message: str,
) -> None:
    issues.append(
        ProductionReadinessIssue(
            category=category,
            env_names=env_names,
            message=message,
        )
    )


def _check_mode(env: Mapping[str, str], issues: list[ProductionReadinessIssue]) -> None:
    if not _is_false(env, "DISABLE_VECTOR_DB"):
        _add_issue(
            issues,
            ProductionReadinessCategory.MODE,
            ("DISABLE_VECTOR_DB",),
            "Full production must explicitly enable vector/search dependencies with DISABLE_VECTOR_DB=false.",
        )

    if not _is_false(env, "DISABLE_MODEL_SERVER"):
        _add_issue(
            issues,
            ProductionReadinessCategory.MODE,
            ("DISABLE_MODEL_SERVER",),
            "Full production must run model-server processes with DISABLE_MODEL_SERVER=false.",
        )

    if _lower(env, "CACHE_BACKEND") != "redis":
        _add_issue(
            issues,
            ProductionReadinessCategory.MODE,
            ("CACHE_BACKEND",),
            "Full production must use Redis for cache, locks, and Celery-backed runtime coordination.",
        )


def _check_security(
    env: Mapping[str, str], issues: list[ProductionReadinessIssue]
) -> None:
    if _lower(env, "AUTH_TYPE") != "basic":
        _add_issue(
            issues,
            ProductionReadinessCategory.SECURITY,
            ("AUTH_TYPE",),
            "Full production must use the documented AUTH_TYPE=basic configuration.",
        )
    if _is_true(env, "ALLOW_SELF_SERVE_TENANT_CREATION"):
        _add_issue(
            issues,
            ProductionReadinessCategory.SECURITY,
            ("ALLOW_SELF_SERVE_TENANT_CREATION",),
            "Full production must keep signup invite-only: "
            "ALLOW_SELF_SERVE_TENANT_CREATION must be unset or false.",
        )
    if not _present(env, "ENCRYPTION_KEY_SECRET"):
        _add_issue(
            issues,
            ProductionReadinessCategory.SECURITY,
            ("ENCRYPTION_KEY_SECRET",),
            "Full production requires ENCRYPTION_KEY_SECRET in Heroku config.",
        )
    if _is_true(env, "EMAIL_OTP_TEST_SEAM_ENABLED"):
        _add_issue(
            issues,
            ProductionReadinessCategory.SECURITY,
            ("EMAIL_OTP_TEST_SEAM_ENABLED",),
            "Full production must never expose the OTP test seam: "
            "EMAIL_OTP_TEST_SEAM_ENABLED must be unset or false.",
        )


def _check_postgres(
    env: Mapping[str, str], issues: list[ProductionReadinessIssue]
) -> None:
    explicit_postgres_env_names = (
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_DB",
    )
    explicit_postgres_requested = any(
        _configured(env, name) for name in explicit_postgres_env_names
    )
    explicit_postgres_complete = all(
        _configured(env, name) for name in explicit_postgres_env_names
    )
    explicit_postgres_placeholders = _explicit_placeholder_names(
        env, explicit_postgres_env_names
    )
    explicit_postgres_valid = (
        explicit_postgres_complete
        and _is_valid_port(env, "POSTGRES_PORT")
        and not explicit_postgres_placeholders
    )
    database_url_present = _present(env, "DATABASE_URL")
    database_url_valid = _is_valid_postgres_url(env, "DATABASE_URL")
    if explicit_postgres_requested and not explicit_postgres_complete:
        _add_issue(
            issues,
            ProductionReadinessCategory.POSTGRES,
            explicit_postgres_env_names,
            "Full production explicit Postgres overrides must set POSTGRES_HOST, POSTGRES_PORT, POSTGRES_USER, POSTGRES_PASSWORD, and POSTGRES_DB together.",
        )
    if explicit_postgres_placeholders:
        _add_issue(
            issues,
            ProductionReadinessCategory.POSTGRES,
            explicit_postgres_placeholders,
            "Full production explicit Postgres overrides must not use placeholder values.",
        )
    if _present(env, "POSTGRES_PORT") and not _is_valid_port(env, "POSTGRES_PORT"):
        _add_issue(
            issues,
            ProductionReadinessCategory.POSTGRES,
            ("POSTGRES_PORT",),
            "Full production POSTGRES_PORT must be a valid TCP port.",
        )
    if database_url_present and not database_url_valid:
        _add_issue(
            issues,
            ProductionReadinessCategory.POSTGRES,
            ("DATABASE_URL",),
            "Full production DATABASE_URL must be a valid non-local Postgres URL.",
        )
    if not database_url_valid and not explicit_postgres_valid:
        _add_issue(
            issues,
            ProductionReadinessCategory.POSTGRES,
            ("DATABASE_URL",) + explicit_postgres_env_names,
            "Full production requires a valid non-local DATABASE_URL or a complete explicit Postgres connection.",
        )
    if _present(env, "POSTGRES_HOST") and not _is_non_local_host(env, "POSTGRES_HOST"):
        _add_issue(
            issues,
            ProductionReadinessCategory.POSTGRES,
            ("POSTGRES_HOST",),
            "Full production Postgres must not point at a local host.",
        )


def _check_redis(
    env: Mapping[str, str], issues: list[ProductionReadinessIssue]
) -> None:
    explicit_redis_env_names = ("REDIS_HOST", "REDIS_PORT", "REDIS_PASSWORD")
    explicit_redis_requested = any(
        _configured(env, name) for name in explicit_redis_env_names
    )
    explicit_redis_complete = all(
        _configured(env, name) for name in explicit_redis_env_names
    )
    explicit_redis_placeholders = _explicit_placeholder_names(
        env, explicit_redis_env_names
    )
    explicit_redis_valid = (
        explicit_redis_complete
        and _is_valid_port(env, "REDIS_PORT")
        and not explicit_redis_placeholders
    )
    if explicit_redis_requested and not explicit_redis_complete:
        _add_issue(
            issues,
            ProductionReadinessCategory.REDIS,
            explicit_redis_env_names,
            "Full production explicit Redis overrides must set REDIS_HOST, REDIS_PORT, and REDIS_PASSWORD together.",
        )
    if explicit_redis_placeholders:
        _add_issue(
            issues,
            ProductionReadinessCategory.REDIS,
            explicit_redis_placeholders,
            "Full production explicit Redis overrides must not use placeholder values.",
        )
    if _present(env, "REDIS_PORT") and not _is_valid_port(env, "REDIS_PORT"):
        _add_issue(
            issues,
            ProductionReadinessCategory.REDIS,
            ("REDIS_PORT",),
            "Full production REDIS_PORT must be a valid TCP port.",
        )
    redis_urls_valid = False
    for name in ("REDIS_TLS_URL", "REDIS_URL"):
        if not _present(env, name):
            continue
        if _is_valid_redis_url(env, name):
            redis_urls_valid = True
            continue
        _add_issue(
            issues,
            ProductionReadinessCategory.REDIS,
            (name,),
            f"Full production {name} must be a valid non-local Redis URL.",
        )
    if not redis_urls_valid and not explicit_redis_valid:
        _add_issue(
            issues,
            ProductionReadinessCategory.REDIS,
            (
                "REDIS_TLS_URL",
                "REDIS_URL",
                "REDIS_HOST",
                "REDIS_PORT",
                "REDIS_PASSWORD",
            ),
            "Full production requires a valid non-local REDIS_TLS_URL/REDIS_URL or a complete explicit Redis connection.",
        )
    if _present(env, "REDIS_HOST") and not _is_non_local_host(env, "REDIS_HOST"):
        _add_issue(
            issues,
            ProductionReadinessCategory.REDIS,
            ("REDIS_HOST",),
            "Full production Redis must not point at a local host.",
        )


def _check_search(
    env: Mapping[str, str], issues: list[ProductionReadinessIssue]
) -> None:
    if not _present(env, "OPENSEARCH_HOST") or not _is_non_local_host(
        env, "OPENSEARCH_HOST"
    ):
        _add_issue(
            issues,
            ProductionReadinessCategory.SEARCH,
            ("OPENSEARCH_HOST",),
            "Full production requires a managed OpenSearch host, not the local default.",
        )
    if not _present(env, "OPENSEARCH_REST_API_PORT") or not _is_valid_port(
        env, "OPENSEARCH_REST_API_PORT"
    ):
        _add_issue(
            issues,
            ProductionReadinessCategory.SEARCH,
            ("OPENSEARCH_REST_API_PORT",),
            "Full production OpenSearch must set a valid REST API TCP port.",
        )
    if not _present(env, "OPENSEARCH_ADMIN_USERNAME"):
        _add_issue(
            issues,
            ProductionReadinessCategory.SEARCH,
            ("OPENSEARCH_ADMIN_USERNAME",),
            "Full production requires an OpenSearch username.",
        )
    elif _lower(env, "OPENSEARCH_ADMIN_USERNAME") == UNSAFE_OPENSEARCH_ADMIN_USERNAME:
        _add_issue(
            issues,
            ProductionReadinessCategory.SEARCH,
            ("OPENSEARCH_ADMIN_USERNAME",),
            "Full production must not use the default OpenSearch admin username.",
        )
    if not _present(env, "OPENSEARCH_ADMIN_PASSWORD"):
        _add_issue(
            issues,
            ProductionReadinessCategory.SEARCH,
            ("OPENSEARCH_ADMIN_PASSWORD",),
            "Full production requires an OpenSearch password.",
        )
    elif _raw(env, "OPENSEARCH_ADMIN_PASSWORD") == UNSAFE_OPENSEARCH_ADMIN_PASSWORD:
        _add_issue(
            issues,
            ProductionReadinessCategory.SEARCH,
            ("OPENSEARCH_ADMIN_PASSWORD",),
            "Full production must not use the default OpenSearch admin password.",
        )
    if not _is_true(env, "OPENSEARCH_USE_SSL"):
        _add_issue(
            issues,
            ProductionReadinessCategory.SEARCH,
            ("OPENSEARCH_USE_SSL",),
            "Full production OpenSearch must use SSL.",
        )
    if not _is_true(env, "ENABLE_OPENSEARCH_INDEXING_FOR_ONYX"):
        _add_issue(
            issues,
            ProductionReadinessCategory.SEARCH,
            ("ENABLE_OPENSEARCH_INDEXING_FOR_ONYX",),
            "Full production must enable OpenSearch indexing.",
        )
    if _is_true(env, "ONYX_DISABLE_VESPA"):
        return
    if not _is_false(env, "ONYX_DISABLE_VESPA"):
        _add_issue(
            issues,
            ProductionReadinessCategory.SEARCH,
            ("ONYX_DISABLE_VESPA",),
            "Full production must explicitly choose OpenSearch-only or Vespa-backed search with ONYX_DISABLE_VESPA=true or ONYX_DISABLE_VESPA=false.",
        )
        return

    vespa_cloud_ready = (
        _is_true(env, "MANAGED_VESPA")
        and _is_valid_non_local_url(_raw(env, "VESPA_CLOUD_URL"), frozenset({"https"}))
        and (
            _present(env, "VESPA_CLOUD_CERT_B64")
            or _present(env, "VESPA_CLOUD_CERT_PATH")
        )
        and (
            _present(env, "VESPA_CLOUD_KEY_B64")
            or _present(env, "VESPA_CLOUD_KEY_PATH")
        )
    )
    managed_vespa_host_ready = (
        not _is_true(env, "MANAGED_VESPA")
        and _present(env, "VESPA_HOST")
        and _is_non_local_host(env, "VESPA_HOST")
        and _present(env, "VESPA_PORT")
        and _is_valid_port(env, "VESPA_PORT")
    )
    if _present(env, "VESPA_PORT") and not _is_valid_port(env, "VESPA_PORT"):
        _add_issue(
            issues,
            ProductionReadinessCategory.SEARCH,
            ("VESPA_PORT",),
            "Full production VESPA_PORT must be a valid TCP port.",
        )
    if _present(env, "VESPA_CLOUD_URL") and not _is_valid_non_local_url(
        _raw(env, "VESPA_CLOUD_URL"), frozenset({"https"})
    ):
        _add_issue(
            issues,
            ProductionReadinessCategory.SEARCH,
            ("VESPA_CLOUD_URL",),
            "Full production VESPA_CLOUD_URL must be a valid non-local HTTPS URL.",
        )
    if not vespa_cloud_ready and not managed_vespa_host_ready:
        _add_issue(
            issues,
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
            "Full production requires Vespa Cloud credentials or a non-local managed Vespa host.",
        )


def _check_file_storage(
    env: Mapping[str, str], issues: list[ProductionReadinessIssue]
) -> None:
    if _lower(env, "FILE_STORE_BACKEND") != "s3":
        _add_issue(
            issues,
            ProductionReadinessCategory.FILE_STORAGE,
            ("FILE_STORE_BACKEND",),
            "Full production must use S3 file storage.",
        )
    if not _present(env, "S3_FILE_STORE_BUCKET_NAME"):
        _add_issue(
            issues,
            ProductionReadinessCategory.FILE_STORAGE,
            ("S3_FILE_STORE_BUCKET_NAME",),
            "Full production requires an S3 file-store bucket name.",
        )
    elif _raw(env, "S3_FILE_STORE_BUCKET_NAME") == UNSAFE_S3_FILE_STORE_BUCKET_NAME:
        _add_issue(
            issues,
            ProductionReadinessCategory.FILE_STORAGE,
            ("S3_FILE_STORE_BUCKET_NAME",),
            "Full production must not use the default S3 file-store bucket name.",
        )
    if not _present(env, "S3_FILE_STORE_PREFIX"):
        _add_issue(
            issues,
            ProductionReadinessCategory.FILE_STORAGE,
            ("S3_FILE_STORE_PREFIX",),
            "Full production requires an S3 file-store prefix.",
        )
    if not _present(env, "S3_AWS_ACCESS_KEY_ID") or not _present(
        env, "S3_AWS_SECRET_ACCESS_KEY"
    ):
        _add_issue(
            issues,
            ProductionReadinessCategory.FILE_STORAGE,
            ("S3_AWS_ACCESS_KEY_ID", "S3_AWS_SECRET_ACCESS_KEY"),
            "Full production requires S3 access credentials in Heroku config.",
        )
    if _configured(env, "S3_ENDPOINT_URL") and not (
        _present(env, "S3_ENDPOINT_URL")
        and _is_valid_non_local_url(_raw(env, "S3_ENDPOINT_URL"), frozenset({"https"}))
    ):
        _add_issue(
            issues,
            ProductionReadinessCategory.FILE_STORAGE,
            ("S3_ENDPOINT_URL",),
            "Full production S3_ENDPOINT_URL must be a valid non-local HTTPS endpoint when set.",
        )
    if _configured(env, "S3_ENDPOINT_URL") and not _is_true(env, "S3_VERIFY_SSL"):
        _add_issue(
            issues,
            ProductionReadinessCategory.FILE_STORAGE,
            ("S3_ENDPOINT_URL", "S3_VERIFY_SSL"),
            "Full production S3-compatible endpoints must verify SSL.",
        )


def _check_model(
    env: Mapping[str, str], issues: list[ProductionReadinessIssue]
) -> None:
    if _is_true(env, "DISABLE_MODEL_SERVER"):
        _add_issue(
            issues,
            ProductionReadinessCategory.MODEL,
            ("DISABLE_MODEL_SERVER",),
            "Full production must enable the model server.",
        )
    if not _present(env, "GEMINI_DEFAULT_API_KEY"):
        _add_issue(
            issues,
            ProductionReadinessCategory.MODEL,
            ("GEMINI_DEFAULT_API_KEY",),
            "Full production requires the selected Gemini default model credential.",
        )
    if not _is_true(env, "AUTO_PROVISION_DEFAULT_LLM_PROVIDERS"):
        _add_issue(
            issues,
            ProductionReadinessCategory.MODEL,
            ("AUTO_PROVISION_DEFAULT_LLM_PROVIDERS",),
            "Full production must auto-provision the selected default LLM provider.",
        )
    if not _present(env, "MODEL_SERVER_AUTH_TOKEN"):
        _add_issue(
            issues,
            ProductionReadinessCategory.MODEL,
            ("MODEL_SERVER_AUTH_TOKEN",),
            "Full production requires model-server bearer authentication.",
        )
    for name in ("MODEL_SERVER_HOST", "INDEXING_MODEL_SERVER_HOST"):
        if not _present(env, name) or not _is_expected_model_host(env, name):
            _add_issue(
                issues,
                ProductionReadinessCategory.MODEL,
                (name,),
                "Full production model server hosts must match the selected Private Space DNS names or approved public Heroku fallback apps.",
            )

    port_by_host = (
        ("MODEL_SERVER_PORT", "MODEL_SERVER_HOST"),
        ("INDEXING_MODEL_SERVER_PORT", "INDEXING_MODEL_SERVER_HOST"),
    )
    for port_name, host_name in port_by_host:
        if _is_expected_public_model_host(env, host_name):
            if _configured(env, port_name) and _raw(env, port_name) != "443":
                _add_issue(
                    issues,
                    ProductionReadinessCategory.MODEL,
                    (port_name, host_name),
                    "Public Heroku model server URLs must omit the port or use HTTPS port 443.",
                )
        elif _raw(env, port_name) != "9000":
            _add_issue(
                issues,
                ProductionReadinessCategory.MODEL,
                (port_name,),
                "Full production model server ports must match the documented Private Space port.",
            )


def _check_connectors(
    env: Mapping[str, str], issues: list[ProductionReadinessIssue]
) -> None:
    if not _present(env, "SLACK_BOT_TOKEN"):
        _add_issue(
            issues,
            ProductionReadinessCategory.CONNECTORS,
            ("SLACK_BOT_TOKEN",),
            "Full production requires scoped Slack credentials before hosted Slack/trust-packet smoke.",
        )
    if not _present(env, "NOTION_INTEGRATION_TOKEN"):
        _add_issue(
            issues,
            ProductionReadinessCategory.CONNECTORS,
            ("NOTION_INTEGRATION_TOKEN",),
            "Full production requires scoped Notion credentials before hosted Notion smoke.",
        )


def _check_domain_and_private_space(
    env: Mapping[str, str], issues: list[ProductionReadinessIssue]
) -> None:
    if _raw(env, "WEB_DOMAIN") != "https://app.skilllayer.tech":
        _add_issue(
            issues,
            ProductionReadinessCategory.DOMAIN,
            ("WEB_DOMAIN",),
            "Full production WEB_DOMAIN must be the selected hosted SkillLayer domain.",
        )
    if not _is_true(env, "OVERRIDE_API_PRODUCTION"):
        _add_issue(
            issues,
            ProductionReadinessCategory.DOMAIN,
            ("OVERRIDE_API_PRODUCTION",),
            "Full production frontend proxying must use OVERRIDE_API_PRODUCTION=true.",
        )
    if _raw(env, "API_SERVER_PROTOCOL") != "http":
        _add_issue(
            issues,
            ProductionReadinessCategory.PRIVATE_SPACE,
            ("API_SERVER_PROTOCOL",),
            "Full production Private Space API calls should use http inside app.localspace.",
        )
    if not _present(env, "API_SERVER_HOST") or not _is_expected_private_space_host(
        env, "API_SERVER_HOST"
    ):
        _add_issue(
            issues,
            ProductionReadinessCategory.PRIVATE_SPACE,
            ("API_SERVER_HOST",),
            "Full production API_SERVER_HOST must match the selected Private Space DNS name.",
        )
    for name in ("INTERNAL_URL", "API_SERVER_URL_OVERRIDE_FOR_HTTP_REQUESTS"):
        if not _present(env, name) or not _url_matches_private_space_contract(
            _raw(env, name),
            scheme="http",
            port=8080,
            expected_host=EXPECTED_API_SERVER_HOST,
        ):
            _add_issue(
                issues,
                ProductionReadinessCategory.PRIVATE_SPACE,
                (name,),
                "Full production internal API URLs must use http://*.app.localspace:8080.",
            )
    if _configured(env, "API_PORT") and _raw(env, "API_PORT") != "8080":
        _add_issue(
            issues,
            ProductionReadinessCategory.PRIVATE_SPACE,
            ("API_PORT", "INTERNAL_URL", "API_SERVER_URL_OVERRIDE_FOR_HTTP_REQUESTS"),
            "Full production API_PORT must match the selected Private Space internal API port 8080.",
        )


def is_full_production_selected(env: Mapping[str, str] | None = None) -> bool:
    raw_env = os.environ if env is None else env
    return _is_true(raw_env, FULL_PRODUCTION_ENV)


def _selector_is_invalid(env: Mapping[str, str]) -> bool:
    if not _configured(env, FULL_PRODUCTION_ENV):
        return False
    value = _lower(env, FULL_PRODUCTION_ENV)
    return value not in TRUE_VALUES and value not in FALSE_VALUES


def build_full_production_readiness_report(
    env: Mapping[str, str] | None = None,
    *,
    require_full_production: bool = False,
) -> ProductionReadinessReport:
    raw_env = os.environ if env is None else env
    if _selector_is_invalid(raw_env):
        return ProductionReadinessReport(
            full_production_selected=False,
            issues=(
                ProductionReadinessIssue(
                    category=ProductionReadinessCategory.MODE,
                    env_names=(FULL_PRODUCTION_ENV,),
                    message="Full production selector must be a boolean-like true or false value.",
                ),
            ),
        )

    full_production_selected = is_full_production_selected(raw_env)
    if not full_production_selected:
        if require_full_production:
            return ProductionReadinessReport(
                full_production_selected=False,
                issues=(
                    ProductionReadinessIssue(
                        category=ProductionReadinessCategory.MODE,
                        env_names=(FULL_PRODUCTION_ENV,),
                        message=(
                            f"Production readiness command requires "
                            f"{FULL_PRODUCTION_ENV}=true."
                        ),
                    ),
                ),
            )
        return ProductionReadinessReport(
            full_production_selected=False,
            issues=(),
        )

    issues: list[ProductionReadinessIssue] = []
    _check_mode(raw_env, issues)
    _check_security(raw_env, issues)
    _check_postgres(raw_env, issues)
    _check_redis(raw_env, issues)
    _check_search(raw_env, issues)
    _check_file_storage(raw_env, issues)
    _check_model(raw_env, issues)
    _check_connectors(raw_env, issues)
    _check_domain_and_private_space(raw_env, issues)
    return ProductionReadinessReport(
        full_production_selected=True,
        issues=tuple(issues),
    )


def validate_startup_production_readiness(
    env: Mapping[str, str] | None = None,
) -> ProductionReadinessReport:
    report = build_full_production_readiness_report(env)
    if not report.is_ready:
        raise ProductionReadinessError(report)
    return report
