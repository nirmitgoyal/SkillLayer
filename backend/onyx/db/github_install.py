from __future__ import annotations

from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from onyx.db.models import GitHubInstall


def get_github_install(db_session: Session) -> GitHubInstall | None:
    """Return the current-tenant GitHubInstall row, or None.

    Tenant isolation comes from the caller's session — use
    ``get_session_with_current_tenant()`` so the Postgres schema search-path
    scopes the read to the current tenant.

    The schema's only uniqueness is ``unique(account_login)``, so a tenant
    that installs the App on more than one GitHub org has multiple rows. A
    bare ``scalar(select(...))`` would return a nondeterministic (heap-order)
    row, which downstream token-mint / publish-target resolution could read as
    the wrong install. Pin to the most recently installed row so the result is
    deterministic until a true singleton constraint exists.
    """
    return db_session.scalar(
        select(GitHubInstall).order_by(GitHubInstall.installed_at.desc()).limit(1)
    )


def upsert_github_install(
    db_session: Session,
    *,
    installation_id: int,
    account_login: str,
    account_type: str,
    target_owner: str,
    target_repo: str,
) -> GitHubInstall:
    """Insert a new install row, or overwrite installation_id / target on
    re-install. Keys on ``unique(account_login)`` so revoke-then-reinstall
    self-heals by overwriting the stale ``installation_id``. Does NOT commit.
    """
    stmt = (
        pg_insert(GitHubInstall)
        .values(
            installation_id=installation_id,
            account_login=account_login,
            account_type=account_type,
            target_owner=target_owner,
            target_repo=target_repo,
        )
        .on_conflict_do_update(
            constraint="uq_github_installs_account_login",
            set_={
                "installation_id": installation_id,
                "target_owner": target_owner,
                "target_repo": target_repo,
                # Postgres ON CONFLICT DO UPDATE does NOT fire the column's
                # onupdate=func.now() default — set it explicitly so re-install
                # (the table's self-heal path) refreshes updated_at.
                "updated_at": func.now(),
            },
        )
        .returning(GitHubInstall)
    )
    result = db_session.scalar(stmt)
    assert result is not None  # RETURNING from an INSERT always yields a row
    return result
