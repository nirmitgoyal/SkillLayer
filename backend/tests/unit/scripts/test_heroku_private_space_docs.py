"""Documentation contract tests for the Heroku Private Space production path."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
HEROKU_README = REPO_ROOT / "deployment/heroku/README.md"
OPERATION_RUNBOOK: Path = REPO_ROOT / "deployment/heroku/operations-runbook.md"
HEROKU_MAIN_DEPLOY_WORKFLOW = REPO_ROOT / ".github/workflows/heroku-main-deploy.yml"
BACKEND_ENTRYPOINT = REPO_ROOT / "backend/scripts/heroku_backend_entrypoint.sh"
BACKEND_DOCKERFILE = REPO_ROOT / "backend/Dockerfile"
MODEL_ENTRYPOINT = REPO_ROOT / "backend/scripts/heroku_model_entrypoint.sh"
READINESS_COMMAND = REPO_ROOT / "backend/scripts/check_production_readiness.py"

PRIVATE_SPACE_HEADING = "## Selected Private Space Production Path"
OPERATIONS_PACKET_HEADING: str = "## Operations Packet"
RETIRED_COMMON_RUNTIME_HEADING = "## Retired Common Runtime Apps"
PROCESS_TOPOLOGY_HEADING = "## Process Topology"
PRIVATE_DNS_HEADING = "## Private Space DNS And Service Discovery"
PREREQUISITES_HEADING = "## Operator Prerequisites"
CREATE_APP_AND_MIGRATE_HEADING = "## Create App And Migrate State"
BUILD_AND_RELEASE_HEADING = "## Build And Release Process Images"
REQUIRED_FULL_PRODUCTION_CONFIG_HEADING = "## Required Full-Production Config"
READINESS_COMMAND_HEADING = "## Secret-Safe Production Readiness Command"
VERIFICATION_ORDER_HEADING = "## Verification Order"
RUNBOOK_SCOPE_HEADING: str = "## Scope And Owners"
RUNBOOK_LEGACY_AUTO_DEPLOY_HEADING: str = "## Temporary Legacy Auto-Deploy"
RUNBOOK_RELEASE_ORDER_HEADING: str = "## Release Order And Smoke Checks"
RUNBOOK_ALERTS_HEADING: str = "## Alert Expectations"
RUNBOOK_PERFORMANCE_HEADING: str = "## Performance Gates"
RUNBOOK_INCIDENT_HEADING: str = "## Incident Triage"
RUNBOOK_DNS_HEADING: str = "## DNS Cutover"
RUNBOOK_LEGACY_RETIREMENT_HEADING: str = "## Legacy App Retirement"
RUNBOOK_ROLLBACK_HEADING: str = "## Rollback And Recovery"

TOPOLOGY_TERMS = [
    "frontend",
    "api",
    "release",
    "Primary worker",
    "Docfetching worker",
    "Docprocessing worker",
    "Beat scheduler",
    "model server",
    "indexing model server",
    "Postgres",
    "Redis",
    "OpenSearch",
    "S3",
]

PRIVATE_DNS_TERMS = [
    "api.skilllayer-onyx-prod-20260531.app.localspace",
    "model.skilllayer-onyx-prod-20260531.app.localspace",
    "indexing-model.skilllayer-onyx-prod-20260531.app.localspace",
    "INTERNAL_URL=http://api.skilllayer-onyx-prod-20260531.app.localspace:8080",
    "API_PORT=8080",
    "MODEL_SERVER_HOST=model.skilllayer-onyx-prod-20260531.app.localspace",
    "INDEXING_MODEL_SERVER_HOST=indexing-model.skilllayer-onyx-prod-20260531.app.localspace",
    "MODEL_SERVER_PORT=9000",
    "INDEXING_MODEL_SERVER_PORT=9000",
]

OPERATOR_PREREQUISITES = [
    "Private Space entitlement",
    "Heroku Postgres",
    "Heroku Redis",
    "managed OpenSearch",
    "S3 bucket",
    "Cloudflare",
    "DNS",
    "SKILLLAYER_FULL_PRODUCTION",
    "ENCRYPTION_KEY_SECRET",
    "GEMINI_DEFAULT_API_KEY",
    "AUTO_PROVISION_DEFAULT_LLM_PROVIDERS",
    "MODEL_SERVER_AUTH_TOKEN",
    "ONYX_DISABLE_VESPA",
    "SLACK_BOT_TOKEN",
    "NOTION_INTEGRATION_TOKEN",
]

SPLIT_WORKER_TERMS = [
    "primary",
    "docfetching",
    "docprocessing",
    "beat",
]

RUNBOOK_OWNER_TERMS = [
    "Incident commander",
    "Release owner",
    "Application owner",
    "Infrastructure and DNS owner",
    "Connector owner",
]

RUNBOOK_ALERT_TERMS = [
    "backend boot",
    "H12",
    "503",
    "API health",
    "frontend proxy",
    "model server health",
    "OpenSearch",
    "S3",
    "file storage",
    "Redis",
    "Postgres",
    "connector",
    "auth",
]

RUNBOOK_PERFORMANCE_GATES = [
    "web, api, model, and indexing-model ready within 180 seconds",
    "primary, docfetching, docprocessing, and beat ready within 300 seconds",
    "GET /api/health p95 <= 750 ms",
    "frontend proxy GET /api/health p95 <= 1500 ms",
    "trust-packet authoring first response <= 30 seconds",
    "trust-packet reviewer-visible state <= 120 seconds",
    "connector credential/source smoke <= 60 seconds",
    "connector indexing readiness smoke <= 120 seconds",
]

RUNBOOK_REAL_REFERENCES = {
    "backend/scripts/check_production_readiness.py": REPO_ROOT
    / "backend/scripts/check_production_readiness.py",
    "backend/onyx/server/manage/get_state.py": REPO_ROOT
    / "backend/onyx/server/manage/get_state.py",
    "backend/model_server/management_endpoints.py": REPO_ROOT
    / "backend/model_server/management_endpoints.py",
    "web/src/app/api/[...path]/route.ts": REPO_ROOT
    / "web/src/app/api/[...path]/route.ts",
    "backend/onyx/server/settings/api.py": REPO_ROOT
    / "backend/onyx/server/settings/api.py",
    "backend/onyx/server/documents/connector.py": REPO_ROOT
    / "backend/onyx/server/documents/connector.py",
    "backend/onyx/server/features/trust_packet/api.py": REPO_ROOT
    / "backend/onyx/server/features/trust_packet/api.py",
}

SECRET_VALUE_PATTERNS = [
    re.compile(r"xox[baprs]-[A-Za-z0-9-]+"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(
        r"-----BEGIN [A-Z ]*"
        r"PRIVATE KEY-----"
    ),
]
SENSITIVE_ASSIGNMENT_RE = re.compile(
    r"\b[A-Z0-9_]*(?:API_KEY|TOKEN|SECRET|PASSWORD|CERT|KEY|CREDENTIALS)"
    r"[A-Z0-9_]*=([^\s\\]+)"
)
SENSITIVE_URL_ASSIGNMENT_RE = re.compile(
    r"\b(?:DATABASE_URL|REDIS_TLS_URL|REDIS_URL)="
    r"(?:postgres|postgresql|redis|rediss)://[^\s\\]*@"
)
PLACEHOLDER_ASSIGNMENT_WITH_SPACES_RE = re.compile(r"=\s*<[^>\n]*\s+[^>\n]*>")
SESSION_COOKIE_ASSIGNMENT_RE = re.compile(r"fastapiusersauth=([^\s'\";]+)")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section(text: str, start_heading: str, end_heading: str | None = None) -> str:
    start = text.index(start_heading)
    if end_heading is None:
        return text[start:]
    end = text.index(end_heading)
    return text[start:end]


def test_selected_private_space_path_is_before_no_vector_fallback() -> None:
    readme = _read(HEROKU_README)

    assert readme.index(PRIVATE_SPACE_HEADING) < readme.index(
        RETIRED_COMMON_RUNTIME_HEADING
    )

    selected_path = _section(
        readme,
        PRIVATE_SPACE_HEADING,
        RETIRED_COMMON_RUNTIME_HEADING,
    )
    common_runtime = _section(readme, RETIRED_COMMON_RUNTIME_HEADING)

    assert "No-vector rollback is not acceptable" in selected_path
    assert "DISABLE_VECTOR_DB=true" not in selected_path
    assert "Do not use or recreate the legacy Common Runtime split-app" in selected_path
    assert "Do not deploy, configure, or recreate this split-app path" in common_runtime
    assert "skilllayer-app" in common_runtime
    assert "skilllayer-onyx-api" in common_runtime
    assert "DISABLE_VECTOR_DB=true" not in common_runtime


def test_private_space_topology_names_all_required_processes_and_dependencies() -> None:
    readme = _read(HEROKU_README)
    topology_section = _section(readme, PROCESS_TOPOLOGY_HEADING, PRIVATE_DNS_HEADING)

    for term in TOPOLOGY_TERMS:
        assert term in topology_section

    for worker_term in SPLIT_WORKER_TERMS:
        assert worker_term in topology_section


def test_private_space_dns_and_port_contract_is_explicit() -> None:
    readme = _read(HEROKU_README)
    dns_section = _section(readme, PRIVATE_DNS_HEADING, PREREQUISITES_HEADING)

    assert "*.app.localspace" in dns_section
    assert "API entrypoint ignores" in dns_section
    assert "Heroku `$PORT`" in dns_section
    assert "uses `API_PORT`, defaulting to `8080`" in dns_section
    assert "uses `MODEL_SERVER_PORT`, defaulting to `9000`" in dns_section
    assert "uses `INDEXING_MODEL_SERVER_PORT`, defaulting to `9000`" in dns_section
    assert "sets `INDEXING_ONLY=True`" in dns_section
    assert "Phase 14 is responsible for hardening fixed-port" not in dns_section
    assert "Today they still honor Heroku `$PORT`" not in dns_section
    for term in PRIVATE_DNS_TERMS:
        assert term in dns_section


def test_required_full_production_config_documents_selector_and_guardrail() -> None:
    readme = _read(HEROKU_README)
    required_config_section = _section(
        readme,
        REQUIRED_FULL_PRODUCTION_CONFIG_HEADING,
        READINESS_COMMAND_HEADING,
    )

    config_block_start = required_config_section.index("```bash")
    config_block_end = required_config_section.index("```", config_block_start + 1)
    config_block = required_config_section[config_block_start:config_block_end]

    guardrail_sentence = "Full-production startup guardrails fail closed"
    fixed_port_sentence = "entrypoints ignore it for Private Space binding"
    api_port_conflict_sentence = (
        "Full-production readiness still fails when `API_PORT`, `INTERNAL_URL`, or"
    )
    postgres_note = "Heroku-managed Postgres and Redis URLs"
    s3_endpoint_note = "For S3-compatible storage, set"
    opensearch_provider_note = "managed provider rejects those APIs"

    assert "SKILLLAYER_FULL_PRODUCTION=true" in config_block
    assert "API_PORT=8080" in config_block
    assert "AUTO_PROVISION_DEFAULT_LLM_PROVIDERS=true" in config_block
    assert "MODEL_SERVER_AUTH_TOKEN=<shared-model-server-token>" in config_block
    assert "ONYX_DISABLE_VESPA=true" in config_block
    assert "MANAGED_VESPA" not in config_block
    assert "VESPA_CLOUD" not in config_block
    assert guardrail_sentence in required_config_section
    assert fixed_port_sentence in required_config_section
    assert api_port_conflict_sentence in required_config_section
    assert postgres_note in required_config_section
    assert config_block_end < required_config_section.index(guardrail_sentence)
    assert required_config_section.index(
        guardrail_sentence
    ) < required_config_section.index(fixed_port_sentence)
    assert required_config_section.index(
        fixed_port_sentence
    ) < required_config_section.index(api_port_conflict_sentence)
    assert required_config_section.index(
        api_port_conflict_sentence
    ) < required_config_section.index(postgres_note)
    assert required_config_section.index(postgres_note) < required_config_section.index(
        s3_endpoint_note
    )
    assert required_config_section.index(
        s3_endpoint_note
    ) < required_config_section.index(opensearch_provider_note)
    assert "OPENSEARCH_CLUSTER_SETTINGS_ENABLED=false" in required_config_section
    assert "OPENSEARCH_SEARCH_PIPELINES_ENABLED=false" in required_config_section
    assert "S3_VERIFY_SSL=true" in required_config_section


def test_operator_prerequisites_are_documented_before_deployment_commands() -> None:
    readme = _read(HEROKU_README)

    prereq_index = readme.index(PREREQUISITES_HEADING)
    migrate_index = readme.index(CREATE_APP_AND_MIGRATE_HEADING)
    build_index = readme.index(BUILD_AND_RELEASE_HEADING)
    assert prereq_index < migrate_index < build_index

    prerequisites = _section(
        readme,
        PREREQUISITES_HEADING,
        CREATE_APP_AND_MIGRATE_HEADING,
    )
    for term in OPERATOR_PREREQUISITES:
        assert term in prerequisites

    assert "heroku teams --json" in prerequisites
    assert "heroku spaces --json" in prerequisites


def test_private_space_state_migration_and_retirement_are_documented() -> None:
    readme = _read(HEROKU_README)

    migration_section = _section(
        readme,
        CREATE_APP_AND_MIGRATE_HEADING,
        BUILD_AND_RELEASE_HEADING,
    )
    for term in [
        "heroku spaces:create --space skilllayer-prod --team <team-name> --region virginia",
        "heroku apps:create skilllayer-onyx-prod-20260531",
        "heroku-postgresql:private-0",
        "heroku-redis:private-3",
        "Do not reuse",
        "heroku-postgresql:essential-0",
        "heroku pg:backups:capture --app skilllayer-onyx-api",
        "heroku pg:backups:restore skilllayer-onyx-api::<backup-id> DATABASE_URL",
        "do not print database",
        "URLs or credentials",
    ]:
        assert term in migration_section

    retired_section = _section(readme, RETIRED_COMMON_RUNTIME_HEADING)
    for term in [
        "heroku domains:remove app.skilllayer.tech --app skilllayer-app",
        "heroku domains:add app.skilllayer.tech --app skilllayer-onyx-prod-20260531 --wait",
        "heroku ps:scale web=0 --app skilllayer-app",
        "heroku ps:scale web=0 primary=0 docfetching=0 docprocessing=0 beat=0 background=0 --app skilllayer-onyx-api",
        "24-hour rollback window",
        "heroku apps:destroy --app skilllayer-app --confirm skilllayer-app",
        "heroku apps:destroy --app skilllayer-onyx-api --confirm skilllayer-onyx-api",
        "Do not touch `cryptic-inlet-49772`",
    ]:
        assert term in retired_section


def test_backend_image_includes_secret_safe_readiness_command() -> None:
    dockerfile = _read(BACKEND_DOCKERFILE)

    assert (
        "COPY --chown=onyx:onyx ./scripts/check_production_readiness.py "
        "/app/scripts/check_production_readiness.py"
    ) in dockerfile
    assert (
        "RUN chmod +x /app/scripts/heroku_backend_entrypoint.sh "
        "/app/scripts/check_production_readiness.py"
    ) in dockerfile


def test_root_heroku_manifest_is_full_backend_deploy_source() -> None:
    readme = _read(HEROKU_README)
    runbook = _read(OPERATION_RUNBOOK)
    manifest = _read(REPO_ROOT / "heroku.yml")

    for process_type in (
        "web",
        "release",
        "beat",
        "primary",
        "docfetching",
        "docprocessing",
        "light",
    ):
        assert f"{process_type}: backend/Dockerfile" in manifest
    assert "web/Dockerfile" not in manifest
    assert (
        "web: HEROKU_PROCESS_TYPE=api /app/scripts/heroku_backend_entrypoint.sh"
        in manifest
    )
    assert "live deploy source" in readme
    assert "Never reduce it to a frontend-only" in readme
    assert "live GitHub-integration deploy source" in runbook


def test_temporary_legacy_auto_deploy_workflow_targets_live_apps() -> None:
    runbook = _read(OPERATION_RUNBOOK)
    workflow = _read(HEROKU_MAIN_DEPLOY_WORKFLOW)

    legacy_section = _section(
        runbook,
        RUNBOOK_LEGACY_AUTO_DEPLOY_HEADING,
        RUNBOOK_RELEASE_ORDER_HEADING,
    )
    assert ".github/workflows/heroku-main-deploy.yml" in legacy_section
    assert "skilllayer-app" in legacy_section
    assert "skilllayer-onyx-api" in legacy_section
    assert "current traffic-serving" in legacy_section
    assert "resources up to date" in legacy_section
    assert "does not" in legacy_section
    assert "change the final target" in legacy_section

    for workflow_term in [
        "push:",
        "branches:",
        "- main",
        "workflow_dispatch:",
        "HEROKU_FRONTEND_APP",
        "skilllayer-app",
        "HEROKU_BACKEND_APP",
        "skilllayer-onyx-api",
        "registry.heroku.com/${{ env.HEROKU_BACKEND_APP }}/release",
        "registry.heroku.com/${{ env.HEROKU_BACKEND_APP }}/web",
        "registry.heroku.com/${{ env.HEROKU_BACKEND_APP }}/primary",
        "registry.heroku.com/${{ env.HEROKU_BACKEND_APP }}/docfetching",
        "registry.heroku.com/${{ env.HEROKU_BACKEND_APP }}/docprocessing",
        "registry.heroku.com/${{ env.HEROKU_BACKEND_APP }}/beat",
        "registry.heroku.com/${{ env.HEROKU_FRONTEND_APP }}/web",
        "HEROKU_PROCESS_TYPE=release",
        "HEROKU_PROCESS_TYPE=api",
        "HEROKU_PROCESS_TYPE=primary",
        "HEROKU_PROCESS_TYPE=docfetching",
        "HEROKU_PROCESS_TYPE=docprocessing",
        "HEROKU_PROCESS_TYPE=beat",
        "heroku container:release web release primary docfetching docprocessing beat light --app",
        (
            'heroku ps:scale web="$HEROKU_BACKEND_WEB_QTY" '
            'primary="$HEROKU_BACKEND_PRIMARY_QTY" '
            'docfetching="$HEROKU_BACKEND_DOCFETCHING_QTY" '
            'docprocessing="$HEROKU_BACKEND_DOCPROCESSING_QTY" '
            'beat="$HEROKU_BACKEND_BEAT_QTY" '
            'light="$HEROKU_BACKEND_LIGHT_QTY" --app'
        ),
        "heroku ps:scale background=0 --app",
        "heroku container:release web --app",
        "$public_url/api/health",
    ]:
        assert workflow_term in workflow


def test_split_worker_names_match_documented_heroku_contract() -> None:
    readme = _read(HEROKU_README)
    backend_entrypoint = _read(BACKEND_ENTRYPOINT)

    for worker_term in SPLIT_WORKER_TERMS:
        assert worker_term in readme

    for documented_process_type in [
        "HEROKU_PROCESS_TYPE=primary",
        "HEROKU_PROCESS_TYPE=docfetching",
        "HEROKU_PROCESS_TYPE=docprocessing",
        "HEROKU_PROCESS_TYPE=beat",
    ]:
        assert documented_process_type in readme

    for entrypoint_contract in [
        "primary)",
        "docfetching)",
        "docprocessing)",
        "beat)",
        "onyx.background.celery.versioned_apps.primary",
        "onyx.background.celery.versioned_apps.docfetching",
        "onyx.background.celery.versioned_apps.docprocessing",
        "onyx.background.celery.versioned_apps.beat",
        "connector_doc_fetching",
    ]:
        assert entrypoint_contract in backend_entrypoint

    assert "prepare_heroku_supervisord_conf" not in backend_entrypoint


def test_deployment_docs_and_entrypoints_do_not_commit_secret_values() -> None:
    checked_paths = [
        HEROKU_README,
        OPERATION_RUNBOOK,
        BACKEND_ENTRYPOINT,
        MODEL_ENTRYPOINT,
        BACKEND_DOCKERFILE,
        READINESS_COMMAND,
    ]

    for path in checked_paths:
        text = _read(path)
        assert PLACEHOLDER_ASSIGNMENT_WITH_SPACES_RE.search(text) is None, path

        for pattern in SECRET_VALUE_PATTERNS:
            assert pattern.search(text) is None, path

        assert SENSITIVE_URL_ASSIGNMENT_RE.search(text) is None, path

        for match in SENSITIVE_ASSIGNMENT_RE.finditer(text):
            assigned_value = match.group(1)
            assert assigned_value.startswith("<") and assigned_value.endswith(">"), (
                path,
                match.group(0),
            )

        for match in SESSION_COOKIE_ASSIGNMENT_RE.finditer(text):
            assert match.group(1) == "<admin-session-cookie>", (path, match.group(0))


def test_secret_safe_readiness_command_is_documented_for_local_and_heroku() -> None:
    readme = _read(HEROKU_README)
    command_section = _section(
        readme,
        READINESS_COMMAND_HEADING,
        VERIFICATION_ORDER_HEADING,
    )

    assert (
        "PYTHONPATH=backend python backend/scripts/check_production_readiness.py"
        in command_section
    )
    assert (
        "PYTHONPATH=backend python backend/scripts/check_production_readiness.py --json"
        in command_section
    )
    assert "heroku run" in command_section
    assert "python /app/scripts/check_production_readiness.py --json" in command_section
    assert "Exit code `0` means ready" in command_section
    assert "Exit code `1` means one or more readiness checks" in command_section
    assert "failed." in command_section
    assert "prints environment variable names only" in command_section
    assert "Do not run with shell tracing enabled" in command_section


def test_operations_packet_is_linked_from_selected_private_space_path() -> None:
    readme = _read(HEROKU_README)

    assert readme.index(OPERATIONS_PACKET_HEADING) < readme.index(
        RETIRED_COMMON_RUNTIME_HEADING
    )

    selected_path = _section(
        readme,
        PRIVATE_SPACE_HEADING,
        RETIRED_COMMON_RUNTIME_HEADING,
    )
    assert "deployment/heroku/operations-runbook.md" in selected_path
    assert "required before DNS cutover" in selected_path
    assert "No-vector rollback is not acceptable" in selected_path
    assert OPERATION_RUNBOOK.exists()


def test_operations_runbook_covers_release_cutover_recovery_and_owners() -> None:
    runbook = _read(OPERATION_RUNBOOK)

    for heading in [
        RUNBOOK_SCOPE_HEADING,
        RUNBOOK_RELEASE_ORDER_HEADING,
        RUNBOOK_ALERTS_HEADING,
        RUNBOOK_PERFORMANCE_HEADING,
        RUNBOOK_INCIDENT_HEADING,
        RUNBOOK_DNS_HEADING,
        RUNBOOK_LEGACY_RETIREMENT_HEADING,
        RUNBOOK_ROLLBACK_HEADING,
    ]:
        assert heading in runbook

    for owner_term in RUNBOOK_OWNER_TERMS:
        assert owner_term in runbook

    release_section = _section(
        runbook,
        RUNBOOK_RELEASE_ORDER_HEADING,
        RUNBOOK_ALERTS_HEADING,
    )
    for command in [
        "APP=skilllayer-onyx-prod-20260531",
        "heroku container:release web release api primary docfetching docprocessing beat model indexing-model --app $APP",
        "heroku ps:scale",
        "heroku run --app $APP --type=api 'python /app/scripts/check_production_readiness.py --json'",
        "https://app.skilllayer.tech/api/health",
        "http://api.skilllayer-onyx-prod-20260531.app.localspace:8080/health",
        "http://model.skilllayer-onyx-prod-20260531.app.localspace:9000/api/health",
        "http://indexing-model.skilllayer-onyx-prod-20260531.app.localspace:9000/api/health",
        "https://app.skilllayer.tech/api/settings",
        "https://app.skilllayer.tech/api/manage/connector-status",
        "https://app.skilllayer.tech/api/trust-packet/skills",
    ]:
        assert command in release_section

    dns_section = _section(
        runbook,
        RUNBOOK_DNS_HEADING,
        RUNBOOK_LEGACY_RETIREMENT_HEADING,
    )
    assert "Cloudflare" in dns_section
    assert "CNAME" in dns_section
    assert "Heroku DNS target" in dns_section

    retirement_section = _section(
        runbook,
        RUNBOOK_LEGACY_RETIREMENT_HEADING,
        RUNBOOK_ROLLBACK_HEADING,
    )
    for command in [
        "heroku domains:remove app.skilllayer.tech --app skilllayer-app",
        "heroku domains:add app.skilllayer.tech --app skilllayer-onyx-prod-20260531 --wait",
        "heroku ps:scale web=0 --app skilllayer-app",
        "heroku ps:scale web=0 primary=0 docfetching=0 docprocessing=0 beat=0 background=0 --app skilllayer-onyx-api",
        "heroku pg:backups:capture --app skilllayer-onyx-prod-20260531",
        "heroku apps:destroy --app skilllayer-app --confirm skilllayer-app",
        "heroku apps:destroy --app skilllayer-onyx-api --confirm skilllayer-onyx-api",
    ]:
        assert command in retirement_section
    assert "24 stable" in retirement_section
    assert "hours as the rollback window" in retirement_section
    assert "Do not touch `cryptic-inlet-49772`" in retirement_section

    rollback_section = _section(runbook, RUNBOOK_ROLLBACK_HEADING)
    assert "heroku releases --app $APP" in rollback_section
    assert "heroku rollback" in rollback_section
    assert "No-vector rollback is not acceptable" in rollback_section
    assert "emergency degraded mode" in rollback_section
    assert "DISABLE_VECTOR_DB=true" not in rollback_section
    assert "ONYX_DISABLE_VESPA=true" in rollback_section


def test_operations_runbook_alert_expectations_cover_required_surfaces() -> None:
    runbook = _read(OPERATION_RUNBOOK)
    alerts_section = _section(
        runbook,
        RUNBOOK_ALERTS_HEADING,
        RUNBOOK_PERFORMANCE_HEADING,
    )

    for alert_term in RUNBOOK_ALERT_TERMS:
        assert alert_term in alerts_section

    for command in [
        "heroku logs --tail --dyno api --app $APP",
        "heroku logs --tail --dyno web --app $APP",
        "heroku logs --tail --dyno primary --app $APP",
        "heroku logs --tail --dyno docfetching --app $APP",
        "heroku logs --tail --dyno docprocessing --app $APP",
        "heroku logs --tail --dyno beat --app $APP",
        "heroku logs --tail --dyno model --app $APP",
        "heroku logs --tail --dyno indexing-model --app $APP",
        "python /app/scripts/check_production_readiness.py --json",
    ]:
        assert command in alerts_section


def test_operations_runbook_performance_gates_are_explicit() -> None:
    runbook = _read(OPERATION_RUNBOOK)
    performance_section = _section(
        runbook,
        RUNBOOK_PERFORMANCE_HEADING,
        RUNBOOK_INCIDENT_HEADING,
    )

    for gate in RUNBOOK_PERFORMANCE_GATES:
        assert gate in performance_section

    assert "Block DNS cutover" in performance_section
    assert "measure at least five consecutive requests" in performance_section


def test_operations_runbook_links_real_commands_and_endpoints_without_secret_values() -> (
    None
):
    runbook = _read(OPERATION_RUNBOOK)

    for reference, path in RUNBOOK_REAL_REFERENCES.items():
        assert reference in runbook
        assert path.exists(), reference

    assert "<admin-session-cookie>" in runbook
    assert "Do not paste credential values" in runbook
    assert "HEROKU_API_KEY=" not in runbook
    assert "DATABASE_URL=" not in runbook
    assert "REDIS_URL=" not in runbook
    assert "REDIS_TLS_URL=" not in runbook
