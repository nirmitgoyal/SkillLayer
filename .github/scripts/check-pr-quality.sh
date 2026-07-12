#!/usr/bin/env bash
set -euo pipefail

base_ref="${1:-origin/main}"
head_ref="${2:-HEAD}"

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "check-pr-quality: must be run inside a git worktree" >&2
  exit 1
fi

if ! git rev-parse --verify --quiet "${base_ref}^{commit}" >/dev/null; then
  echo "check-pr-quality: fetching origin/main because ${base_ref} is missing" >&2
  git fetch origin main:refs/remotes/origin/main
fi

from_ref="$(git merge-base "${base_ref}" "${head_ref}")"

if [ -n "$(git status --porcelain)" ]; then
  echo "check-pr-quality: warning: uncommitted changes are not part of ${from_ref}..${head_ref}" >&2
fi

if command -v prek >/dev/null 2>&1; then
  runner=(prek)
elif command -v pre-commit >/dev/null 2>&1; then
  runner=(pre-commit)
elif [ -x ".venv/bin/pre-commit" ]; then
  runner=(.venv/bin/pre-commit)
else
  echo "check-pr-quality: install prek or activate the repo venv with pre-commit available" >&2
  exit 1
fi

export SKIP="${SKIP:-ty}"

echo "check-pr-quality: running ${runner[*]} from ${from_ref} to ${head_ref} with SKIP=${SKIP}" >&2
"${runner[@]}" run --show-diff-on-failure --from-ref "${from_ref}" --to-ref "${head_ref}"
