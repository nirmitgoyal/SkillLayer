from __future__ import annotations

from typing import Any
from typing import cast

from sqlalchemy import Table
from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Session

from onyx.db.github_install import get_github_install
from onyx.db.github_install import upsert_github_install
from onyx.db.models import GitHubInstall


def _github_installs_table() -> Table:
    table = GitHubInstall.__table__
    assert isinstance(table, Table)
    return table


# -- Model shape -----------------------------------------------------------


def test_model_has_expected_columns_and_no_tenant_id() -> None:
    columns = {c.name for c in _github_installs_table().columns}
    expected = {
        "id",
        "installation_id",
        "account_login",
        "account_type",
        "target_owner",
        "target_repo",
        "installed_at",
        "updated_at",
    }
    assert expected <= columns, f"missing columns: {expected - columns}"
    # Schema-per-tenant: isolation comes from the Postgres search-path,
    # NOT from a tenant_id column.
    assert "tenant_id" not in columns


def test_unique_constraint_on_account_login_is_named() -> None:
    constraints = _github_installs_table().constraints
    matches = [
        c
        for c in constraints
        if isinstance(c, UniqueConstraint)
        and getattr(c, "name", "") == "uq_github_installs_account_login"
    ]
    assert len(matches) == 1, (
        "expected exactly one UniqueConstraint named 'uq_github_installs_account_login'"
    )
    constraint = matches[0]
    column_names = [col.name for col in constraint.columns]
    assert column_names == ["account_login"]


# -- upsert_github_install ------------------------------------------------


class _FakeSession:
    """Records the statement passed to .scalar() and returns a sentinel."""

    def __init__(self, return_value: object) -> None:
        self.statements: list[object] = []
        self._return_value = return_value

    def scalar(self, stmt: object) -> object:
        self.statements.append(stmt)
        return self._return_value


def test_upsert_emits_single_on_conflict_do_update_statement() -> None:
    sentinel = GitHubInstall(
        installation_id=42,
        account_login="acme-co",
        account_type="Organization",
        target_owner="acme-co",
        target_repo="skills",
    )
    fake = _FakeSession(return_value=sentinel)

    result = upsert_github_install(
        cast(Session, fake),
        installation_id=42,
        account_login="acme-co",
        account_type="Organization",
        target_owner="acme-co",
        target_repo="skills",
    )

    assert result is sentinel
    assert len(fake.statements) == 1, (
        "upsert must produce exactly ONE statement (single INSERT ... "
        "ON CONFLICT DO UPDATE), not a separate insert + update"
    )
    compiled = str(fake.statements[0])
    assert (
        "ON CONFLICT ON CONSTRAINT uq_github_installs_account_login DO UPDATE"
        in compiled
    ), f"expected ON CONFLICT DO UPDATE on named constraint, got: {compiled}"


def test_upsert_returns_the_row_returned_by_scalar() -> None:
    """Re-install path: scalar returns the updated row; upsert returns it."""
    updated_row = GitHubInstall(
        installation_id=999,
        account_login="acme-co",
        account_type="Organization",
        target_owner="acme-co",
        target_repo="skills",
    )
    fake = _FakeSession(return_value=updated_row)

    result = upsert_github_install(
        cast(Session, fake),
        installation_id=999,
        account_login="acme-co",
        account_type="Organization",
        target_owner="acme-co",
        target_repo="skills",
    )

    assert result is updated_row


# -- get_github_install ---------------------------------------------------


def test_get_github_install_returns_none_when_scalar_returns_none() -> None:
    fake = _FakeSession(return_value=None)

    result = get_github_install(cast(Session, fake))

    assert result is None
    assert len(fake.statements) == 1
    rendered = str(fake.statements[0]).lower()
    assert "from github_installs" in rendered, (
        f"expected SELECT FROM github_installs, got: {rendered}"
    )


def test_get_github_install_returns_row_when_present() -> None:
    row = GitHubInstall(
        installation_id=7,
        account_login="acme-co",
        account_type="Organization",
        target_owner="acme-co",
        target_repo="skills",
    )
    fake = _FakeSession(return_value=row)

    result: Any = get_github_install(cast(Session, fake))

    assert result is row
