import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[4]
VALIDATOR = REPO_ROOT / ".github/scripts/validate-pr-title.sh"


@pytest.mark.parametrize(
    "title",
    [
        "feat: add user authentication",
        "fix(login): handle null password error",
        "docs(readme): update installation instructions",
        "chore(deps-dev): bump pathspec from 1.0.4 to 1.1.1 in /backend",
        "v0.7.3.2 fix: automate Heroku release migrations",
        "v1.2.3 feat(api): add search endpoint",
    ],
)
def test_validate_pr_title_accepts_supported_formats(title: str) -> None:
    result = subprocess.run(
        ["/bin/bash", str(VALIDATOR), title],
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "title",
    [
        "v0.7.3.2 automate Heroku release migrations",
        "0.7.3.2 fix: automate Heroku release migrations",
        "feature: add user authentication",
        "fix login null password error",
    ],
)
def test_validate_pr_title_rejects_unsupported_formats(title: str) -> None:
    result = subprocess.run(
        ["/bin/bash", str(VALIDATOR), title],
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 1
    assert "does not follow the repository title format" in result.stderr


def test_validate_pr_title_reads_title_from_environment() -> None:
    result = subprocess.run(
        ["/bin/bash", str(VALIDATOR)],
        capture_output=True,
        check=False,
        env={**os.environ, "PR_TITLE": "v0.7.3.2 fix: automate migrations"},
        text=True,
    )

    assert result.returncode == 0, result.stderr
