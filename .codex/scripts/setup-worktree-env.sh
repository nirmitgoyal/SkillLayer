#!/usr/bin/env bash
set -euo pipefail

repo_root="$(git rev-parse --show-toplevel)"
canonical_root="${ONYX_CANONICAL_ROOT:-$repo_root}"
target_python_version="${TARGET_PYTHON_VERSION:-3.11}"

if ! git -C "$canonical_root" rev-parse --show-toplevel >/dev/null 2>&1; then
  canonical_root="$repo_root"
fi

copy_or_template() {
  local canonical_file="$1"
  local target_file="$2"
  local template_file="$3"

  if [[ -f "$target_file" ]]; then
    return
  fi

  mkdir -p "$(dirname "$target_file")"

  if [[ -f "$canonical_file" ]]; then
    cp "$canonical_file" "$target_file"
  elif [[ -f "$template_file" ]]; then
    cp "$template_file" "$target_file"
  else
    echo "missing setup env source: canonical_file=$canonical_file template_file=$template_file target_file=$target_file" >&2
    return 1
  fi
}

copy_or_template \
  "$canonical_root/.vscode/.env" \
  "$repo_root/.vscode/.env" \
  "$repo_root/.vscode/env_template.txt"

copy_or_template \
  "$canonical_root/.vscode/.env.web" \
  "$repo_root/.vscode/.env.web" \
  "$repo_root/.vscode/env.web_template.txt"

copy_or_template \
  "$canonical_root/deployment/docker_compose/.env" \
  "$repo_root/deployment/docker_compose/.env" \
  "$repo_root/deployment/docker_compose/env.template"

if [[ ! -f "$repo_root/.env" && -f "$canonical_root/.env" ]]; then
  cp "$canonical_root/.env" "$repo_root/.env"
fi

if [[ -f "$repo_root/.vscode/.env" ]]; then
  rewrite_python=""
  for python_candidate in "${PYTHON:-}" python3.11 python3 python; do
    if [[ -n "$python_candidate" ]] && command -v "$python_candidate" >/dev/null 2>&1 && "$python_candidate" -c 'import sys; raise SystemExit(0 if sys.version_info.major == 3 else 1)' >/dev/null 2>&1; then
      rewrite_python="$python_candidate"
      break
    fi
  done

  if [[ -z "$rewrite_python" ]]; then
    echo "no usable Python 3 executable found in PATH; cannot rewrite $repo_root/.vscode/.env" >&2
    exit 1
  fi

  REPO_ROOT="$repo_root" "$rewrite_python" - "$repo_root/.vscode/.env" <<'PY'
import os
import pathlib
import re
import sys

env_path = pathlib.Path(sys.argv[1])
repo_root = os.environ["REPO_ROOT"]
text = env_path.read_text()
text = text.replace("/<ABSOLUTE PATH TO ONYX>/onyx", repo_root)
text = re.sub(
    r"^SAML_CONF_DIR=.*",
    f"SAML_CONF_DIR={repo_root}/backend/ee/onyx/configs/saml_config",
    text,
    flags=re.MULTILINE,
)
env_path.write_text(text)
PY
fi

mkdir -p "$repo_root/backend/log"

if [[ "$repo_root" != "$canonical_root" ]]; then
  if [[ -L "$repo_root/.venv" ]]; then
    rm "$repo_root/.venv"
  fi

  if [[ ! -e "$repo_root/web/node_modules" && -d "$canonical_root/web/node_modules" ]]; then
    ln -s "$canonical_root/web/node_modules" "$repo_root/web/node_modules"
  fi
fi

if [[ -x "$repo_root/.venv/bin/python" ]]; then
  venv_python_version="$("$repo_root/.venv/bin/python" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
  if [[ "$venv_python_version" != "$target_python_version" ]]; then
    echo "existing .venv Python version is $venv_python_version; target is $target_python_version" >&2
    if [[ "${AUTO_FIX_VENV:-false}" == "true" ]]; then
      rm -rf "$repo_root/.venv"
    else
      echo "set AUTO_FIX_VENV=true to remove and recreate $repo_root/.venv" >&2
      exit 1
    fi
  fi
fi

if [[ ! -e "$repo_root/.venv" ]]; then
  if ! command -v uv >/dev/null 2>&1; then
    echo "uv is not installed or not in PATH; please install uv or add it to PATH" >&2
    exit 1
  fi
  # UV_LINK_MODE=copy avoids symlink issues at the cost of disk/sync speed; --frozen fails on stale locks, so run uv lock during local development.
  (cd "$repo_root" && UV_LINK_MODE=copy uv sync --frozen --python "$target_python_version")
fi

if [[ ! -e "$repo_root/web/node_modules" ]]; then
  if ! command -v npm >/dev/null 2>&1; then
    echo "npm is not installed or not in PATH; please install npm or add it to PATH" >&2
    exit 1
  fi
  (cd "$repo_root/web" && npm install --no-save)
fi

echo "Worktree local environment is ready at $repo_root"
