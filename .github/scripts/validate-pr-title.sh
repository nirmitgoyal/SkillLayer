#!/usr/bin/env bash
set -euo pipefail

pr_title="${1:-${PR_TITLE:-}}"

if [[ -z "$pr_title" ]]; then
  echo "::error::PR title is empty." >&2
  exit 1
fi

conventional_commit_pattern='(feat|fix|docs|test|ci|refactor|perf|chore|revert|build)(\(.+\))?: .+'
version_prefix_pattern='v[0-9]+(\.[0-9]+){2,3}[[:space:]]+'
allowed_title_pattern="^(${version_prefix_pattern})?${conventional_commit_pattern}$"

if [[ "$pr_title" =~ $allowed_title_pattern ]]; then
  echo "PR title is valid: $pr_title"
  exit 0
fi

cat >&2 <<'EOF'
::error::Your PR title does not follow the repository title format.
The title must use Conventional Commits, optionally prefixed with the release version used by gstack ship.

Valid examples:
- feat: add user authentication
- fix(login): handle null password error
- docs(readme): update installation instructions
- v0.7.3.2 fix: automate Heroku release migrations
EOF
exit 1
