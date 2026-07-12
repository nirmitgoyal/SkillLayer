#!/bin/sh
set -eu

is_public_web=false
case "${MODEL_SERVER_PUBLIC_WEB:-}" in
  true|True|TRUE|1|yes|YES|on|ON)
    is_public_web=true
    ;;
esac

case "${HEROKU_PROCESS_TYPE:-model}" in
  model)
    model_server_port="${MODEL_SERVER_PORT:-9000}"
    ;;
  indexing-model)
    export INDEXING_ONLY=True
    model_server_port="${INDEXING_MODEL_SERVER_PORT:-9000}"
    ;;
  *)
    echo "Unknown HEROKU_PROCESS_TYPE=${HEROKU_PROCESS_TYPE}" >&2
    exit 64
    ;;
esac

model_server_host="${HEROKU_PRIVATE_IP:-0.0.0.0}"
if [ "$is_public_web" = "true" ]; then
  if [ -z "${MODEL_SERVER_AUTH_TOKEN:-}" ]; then
    echo "MODEL_SERVER_PUBLIC_WEB=true requires MODEL_SERVER_AUTH_TOKEN." >&2
    exit 65
  fi
  if [ -z "${PORT:-}" ]; then
    echo "MODEL_SERVER_PUBLIC_WEB=true requires Heroku PORT." >&2
    exit 66
  fi

  model_server_host="0.0.0.0"
  model_server_port="$PORT"
fi

# Memory/CPU tuning to keep the model server within small Heroku dyno limits.
# torch + glibc malloc otherwise spawn many per-thread arenas and CPU threads,
# inflating RSS well beyond what a 512 MB-1 GB dyno allows. Capping malloc arenas
# and BLAS/OMP threads trims ~20-30% RSS at negligible throughput cost at our
# scale. Each is only defaulted, so a Heroku config var can still override it.
# These must be set before uvicorn imports torch, hence right before exec.
export MALLOC_ARENA_MAX="${MALLOC_ARENA_MAX:-2}"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-1}"
export MKL_NUM_THREADS="${MKL_NUM_THREADS:-1}"
export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-1}"
export NUMEXPR_NUM_THREADS="${NUMEXPR_NUM_THREADS:-1}"
export MIN_THREADS_ML_MODELS="${MIN_THREADS_ML_MODELS:-1}"

exec uvicorn model_server.main:app \
  --host "$model_server_host" \
  --port "$model_server_port"
