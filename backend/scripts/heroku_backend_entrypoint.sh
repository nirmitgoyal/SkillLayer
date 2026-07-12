#!/bin/sh
set -eu

write_vespa_cloud_secret() {
  value_var="$1"
  path_var="$2"
  default_path="$3"

  eval "encoded=\${$value_var:-}"
  if [ -z "$encoded" ]; then
    return
  fi

  target=""
  eval "target=\${$path_var:-$default_path}"
  mkdir -p "$(dirname "$target")"
  printf '%s' "$encoded" | base64 -d > "$target"
  chmod 600 "$target"
  export "$path_var=$target"
}

write_vespa_cloud_secret VESPA_CLOUD_CERT_B64 VESPA_CLOUD_CERT_PATH /tmp/vespa-cloud-cert.pem
write_vespa_cloud_secret VESPA_CLOUD_KEY_B64 VESPA_CLOUD_KEY_PATH /tmp/vespa-cloud-key.pem

run_full_production_guardrail() {
  python -c 'from onyx.configs.production_readiness import validate_startup_production_readiness; validate_startup_production_readiness()'
}

run_celery_worker() {
  app="$1"
  hostname="$2"
  queue="$3"

  exec celery -A "$app" worker \
    --loglevel=INFO \
    --hostname="$hostname@%n" \
    -Q "$queue"
}

pgbouncer_is_listening() {
  python -c 'import socket,sys; s=socket.socket(); s.settimeout(1); sys.exit(0 if s.connect_ex(("127.0.0.1",6432))==0 else 1)'
}

start_pgbouncer_if_enabled() {
  enabled="$(printf '%s' "${PGBOUNCER_ENABLED:-}" | tr '[:upper:]' '[:lower:]')"
  if [ "$enabled" != "true" ]; then
    echo "pgbouncer: disabled (PGBOUNCER_ENABLED not true)"
    return
  fi

  # Idempotent: if a bouncer is already bound to :6432 (e.g. a stale pid after
  # an in-place restart), skip render+launch so `pgbouncer -d` can't fail-fast
  # under `set -eu` and abort an otherwise-healthy boot.
  if pgbouncer_is_listening; then
    echo "pgbouncer: already running on 127.0.0.1:6432"
    return
  fi

  python /app/deployment/pgbouncer/render_pgbouncer_config.py
  echo "pgbouncer: starting on 127.0.0.1:6432 (foreground, supervised)"
  # Foreground (no -d) so its stderr flows to the dyno log; supervised by a
  # restart loop so a crash respawns in ~1s. `|| true` keeps the loop alive
  # under the script's `set -e`. Backgrounded with `&`; the subshell survives
  # the later `exec uvicorn/celery` (separate PID, not replaced by exec).
  (
    while true; do
      pgbouncer /tmp/pgbouncer.ini || true
      echo "pgbouncer: exited, respawning in 1s" >&2
      sleep 1
    done
  ) &

  # Wait until the local bouncer accepts TCP connections before the app boots.
  i=0
  while [ "$i" -lt 30 ]; do
    if pgbouncer_is_listening; then
      echo "pgbouncer: ready on 127.0.0.1:6432"
      return
    fi
    i=$((i + 1))
    sleep 0.5
  done
  echo "pgbouncer: failed to become ready after 15s" >&2
  exit 1
}

# Memory/CPU tuning so the API server and Celery workers fit smaller Heroku
# dynos. The backend image preloads jemalloc (see Dockerfile LD_PRELOAD), so
# glibc's MALLOC_ARENA_MAX is a no-op here; jemalloc is tuned via MALLOC_CONF
# instead. Fewer arenas plus faster dirty/muzzy decay return idle memory to the
# OS, cutting RSS in these long-running processes. BLAS/OMP thread caps avoid
# per-thread arena bloat in any numpy paths. Each is only defaulted, so a Heroku
# config var can still override it.
export MALLOC_CONF="${MALLOC_CONF:-narenas:2,background_thread:true,dirty_decay_ms:5000,muzzy_decay_ms:5000}"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-1}"
export MKL_NUM_THREADS="${MKL_NUM_THREADS:-1}"
export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-1}"
export NUMEXPR_NUM_THREADS="${NUMEXPR_NUM_THREADS:-1}"

case "${HEROKU_PROCESS_TYPE:-api}" in
  release)
    # Model-server apps share this heroku.yml but have no database attached
    # (no DATABASE_URL / POSTGRES_HOST). Their release phase must be a no-op —
    # otherwise alembic's async engine falls back to 127.0.0.1:5432 and the
    # release dies with ConnectionRefusedError, blocking the deploy. The backend
    # app sets DATABASE_URL (RDS), so it still migrates.
    if [ -z "${DATABASE_URL:-}${POSTGRES_HOST:-}" ]; then
      echo "release: no database configured (model-server app) — skipping migrations"
      exit 0
    fi
    multi_tenant_lower="$(printf '%s' "${MULTI_TENANT:-}" | tr '[:upper:]' '[:lower:]')"
    if [ "$multi_tenant_lower" = "true" ]; then
      # Multi-tenant: shared/public tables (UserTenantMapping, AvailableTenant,
      # company) live in the schema_private tree; per-tenant schemas use the
      # default tree. A bare `alembic upgrade head` is rejected by alembic/env.py
      # in MT mode, so both trees must be run explicitly.
      alembic -n schema_private upgrade head
      exec alembic -x upgrade_all_tenants=true upgrade head
    else
      exec alembic upgrade head
    fi
    ;;
  api)
    # The api process boots the FastAPI backend, which needs Postgres. A
    # database-less app deployed from this (backend) heroku.yml — e.g. the
    # Next.js frontend or a model-server app pointed at git/GitHub deploys
    # instead of its own container image — would otherwise start uvicorn, fall
    # back to 127.0.0.1:5432, and crash-loop behind an opaque SQLAlchemy
    # traceback. Refuse to boot with a clear, actionable message instead, so a
    # misrouted deploy is diagnosable at a glance rather than swapping a working
    # image for a silent crash loop. (The release branch above already no-ops
    # when DB-less.)
    if [ -z "${DATABASE_URL:-}${POSTGRES_HOST:-}" ]; then
      echo "FATAL: api process requires a database, but neither DATABASE_URL nor POSTGRES_HOST is configured." >&2
      echo "This app is not configured as an Onyx backend. Deploy the frontend and model-server apps from their own container images, not this backend heroku.yml." >&2
      exit 1
    fi
    run_full_production_guardrail
    start_pgbouncer_if_enabled
    if [ -n "${HEROKU_PRIVATE_IP:-}" ]; then
      port="${API_PORT:-8080}"
    else
      port="${PORT:-${API_PORT:-8080}}"
    fi
    exec uvicorn onyx.main:app \
      --host "${HEROKU_PRIVATE_IP:-0.0.0.0}" \
      --port "$port"
    ;;
  primary)
    run_full_production_guardrail
    start_pgbouncer_if_enabled
    export CELERY_WORKER_PRIMARY_CONCURRENCY="${CELERY_WORKER_PRIMARY_CONCURRENCY:-1}"
    # `monitoring` is consumed here because the prod fleet runs no dedicated
    # monitoring worker; unconsumed beat messages otherwise accumulate in Redis
    # (~188k observed 2026-07-12). The primary app registers the monitoring
    # task module (see apps/primary.py).
    run_celery_worker onyx.background.celery.versioned_apps.primary primary "celery,monitoring"
    ;;
  light)
    run_full_production_guardrail
    start_pgbouncer_if_enabled
    export CELERY_WORKER_LIGHT_CONCURRENCY="${CELERY_WORKER_LIGHT_CONCURRENCY:-4}"
    # The heavy-worker queues (pruning, perm/group sync, csv export, sandbox
    # cleanup) ride on light because the prod fleet runs no heavy dyno --
    # without a consumer their beat messages accumulate in Redis forever
    # (sandbox=2,744 / csv_generation=405 / connector_pruning=25 observed
    # 2026-07-12). Fleet-wide heavy load is a few short runs per day; light's
    # thread pool (concurrency 4) absorbs it. Revisit with a dedicated heavy
    # dyno if pruning/perm-sync volume grows.
    run_celery_worker onyx.background.celery.versioned_apps.light light \
      "vespa_metadata_sync,connector_deletion,doc_permissions_upsert,checkpoint_cleanup,index_attempt_cleanup,opensearch_migration,connector_pruning,connector_doc_permissions_sync,connector_external_group_sync,csv_generation,sandbox"
    ;;
  docfetching)
    run_full_production_guardrail
    start_pgbouncer_if_enabled
    export CELERY_WORKER_DOCFETCHING_CONCURRENCY="${CELERY_WORKER_DOCFETCHING_CONCURRENCY:-1}"
    run_celery_worker onyx.background.celery.versioned_apps.docfetching docfetching connector_doc_fetching
    ;;
  docprocessing)
    run_full_production_guardrail
    start_pgbouncer_if_enabled
    export CELERY_WORKER_DOCPROCESSING_CONCURRENCY="${CELERY_WORKER_DOCPROCESSING_CONCURRENCY:-1}"
    run_celery_worker onyx.background.celery.versioned_apps.docprocessing docprocessing docprocessing
    ;;
  beat)
    run_full_production_guardrail
    start_pgbouncer_if_enabled
    exec celery -A onyx.background.celery.versioned_apps.beat beat
    ;;
  background)
    echo "HEROKU_PROCESS_TYPE=background has been split into primary, docfetching, docprocessing, and beat." >&2
    exit 64
    ;;
  *)
    echo "Unknown HEROKU_PROCESS_TYPE=${HEROKU_PROCESS_TYPE:-}" >&2
    exit 64
    ;;
esac
