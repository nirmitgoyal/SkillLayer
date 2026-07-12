---
status: done
title: Phase 19-02 — GitHubInstall ORM (no tenant_id) + default-tree Alembic migration
phase: 19-enterprise-github-app-for-per-repo-skill-authoring
---

## Objective

Land per-tenant GitHub App install storage so every downstream task (token
mint, publisher target, trust assertions, callback upsert) can resolve the
tenant's repo + installation_id from a server-side row: add the
`GitHubInstall` ORM model + `backend/onyx/db/github_install.py` helpers
(`get_github_install` / `upsert_github_install`) and a DEFAULT-tree Alembic
migration that creates the `github_installs` table. The model is
schema-per-tenant — NO `tenant_id` column (isolation is the Postgres
search-path, mirroring `CandidateSkill` at `backend/onyx/db/models.py:908`).
Upsert keys on `unique(account_login)` so revoke-then-reinstall self-heals
by overwriting the stale `installation_id`.

## Inputs

- Plan: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-02-PLAN.md`
  (two `<task>` blocks; both `type="auto"`; follow each `<read_first>` /
  `<action>` / `<acceptance_criteria>` verbatim).
- Phase context: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-CONTEXT.md`
  (D-01: schema-per-tenant, no `tenant_id`, default-tree migration; D-04
  background on why the install row is the trust target).
- Patterns: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-PATTERNS.md`
  (full column list, upsert signature, migration body).
- Model precedent: `backend/onyx/db/models.py` — navigate by symbol to
  `class CandidateSkill` (~line 908) and mirror its shape (schema-per-tenant
  docstring, `__table_args__`). Do NOT `Read` the whole 6.3k-line file
  (see `backend/onyx/db/CLAUDE.md` — the `onyx-search` MCP `find_model`
  tool is built for this; or `grep -n "^class CandidateSkill"`).
- Helper precedent: `backend/onyx/db/trust_packet_candidate.py` (import
  block, Session-parameter functions, `pg_insert(...).on_conflict_do_update`
  upsert pattern).
- Migration precedent: `backend/alembic/versions/2ce0e32285f9_add_candidate_skills.py`
  (default-tree `create_table` for a schema-per-tenant table).
- Migration skill: `.claude/skills/db-migration/SKILL.md` — invoke to
  generate the skeleton + resolve a real `down_revision` from
  `alembic heads`; do NOT hardcode a fake hex.
- Two-tree trap memo: `backend/onyx/db/CLAUDE.md` + the "Alembic two-tree
  deploy trap" memory — the migration MUST land in
  `backend/alembic/versions/`, NOT `alembic_tenants/` (single-tenant prod
  runs only the default tree; incident #197).
- Tenant session helper: `get_session_with_current_tenant()` from
  `backend/onyx/db/engine/sql_engine.py`.
- DB rule: `backend/onyx/db/CLAUDE.md` — never inline `session.query` from
  `server/`, `background/`, or `connectors/`; helpers take a `Session`
  and never open one.

## Done

- `backend/onyx/db/models.py` declares `class GitHubInstall(Base)` with
  columns `id` (PGUUID pk, default uuid4), `installation_id` (Integer,
  not null), `account_login`, `account_type`, `target_owner`,
  `target_repo` (String, not null), `installed_at`, `updated_at`
  (DateTime(timezone=True), `server_default=func.now()`; `updated_at`
  with `onupdate=func.now()`), and NO `tenant_id` column. A class
  docstring states the schema-per-tenant intent (isolation via
  `get_session_with_current_tenant()` search-path). `__table_args__`
  declares
  `UniqueConstraint("account_login", name="uq_github_installs_account_login")`.
- `python -c "from onyx.db.models import GitHubInstall; assert 'tenant_id' not in {c.name for c in GitHubInstall.__table__.columns}; assert any(getattr(t,'name','')=='uq_github_installs_account_login' for t in GitHubInstall.__table__.constraints)"`
  exits 0.
- `backend/onyx/db/github_install.py` exports
  `get_github_install(db_session) -> GitHubInstall | None` and
  `upsert_github_install(db_session, *, installation_id, account_login, account_type, target_owner, target_repo) -> GitHubInstall`,
  with the upsert using
  `pg_insert(...).on_conflict_do_update(constraint="uq_github_installs_account_login", ...)`
  so a second call with the same `account_login` overwrites
  `installation_id`/`target_owner`/`target_repo` (no duplicate row).
  No inline `session.query`.
- `backend/tests/unit/onyx/db/test_github_install.py` asserts: GitHubInstall
  has the expected columns and NO `tenant_id`; the unique constraint
  exists; upsert self-heals on re-install; `get_github_install` returns
  the single row or None. `uv run pytest backend/tests/unit/onyx/db/test_github_install.py -xv`
  exits 0.
- A migration file matching
  `backend/alembic/versions/*_add_github_installs.py` exists (NOT under
  `backend/alembic_tenants/`), with `upgrade()` creating
  `github_installs` with the same columns + the unique constraint, and
  `downgrade()` dropping the table. `down_revision` matches the prior
  default-tree head (resolved via the `db-migration` skill /
  `alembic heads`, not a guessed/fake hex).
- `cd backend && python -m alembic heads` reports a SINGLE default-tree
  head (the new revision did not split the tree — fake-hex collisions
  are the documented failure mode of the two-tree trap).
- `uv run ty check backend/onyx/db/github_install.py` exits 0.
- A summary at
  `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-02-SUMMARY.md`
  records what landed.
