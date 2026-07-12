---
status: done
title: Phase 19-03 — App-JWT token mint + tenant publisher target + narrow (None,None) swallow
phase: 19-enterprise-github-app-for-per-repo-skill-authoring
---

## Objective

Replace the global PAT and the hardcoded `parthgupta812/Skills` target with
per-tenant App-installation tokens minted on demand. Three coordinated
changes: (T2) add `mint_installation_token(*, app_id, private_key_pem,
installation_id) -> str` to `github_auth.py` that signs an App JWT (PyJWT
RS256, via PyGithub `AppAuth` so iat backdating is built in) and exchanges
it for a fresh installation token — NO cache (D-14), key NEVER logged
(D-13); (T3) thread a resolved tenant `GitHubRepoTarget` + a fresh-token
callable through `_configured_github_publish_dependencies` and
`_PyGitHubTrustPacketClient` in `tasks.py`, REMOVE the vendor default-arg
at `_PyGitHubTrustPacketClient.__init__` so a missing target is a HARD
error, and route the `api.py:925` projection-refresh read site through the
same seam; (T6) narrow the `(None,None)` swallow to genuine missing-env
only so a revoked App / bad `.pem` raises a typed `OnyxError` →
reconnect state instead of looking "unconfigured".

## Inputs

- Plan: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-03-PLAN.md`
  (three `<task>` blocks, all `type="auto"`; follow each `<read_first>` /
  `<action>` / `<acceptance_criteria>` verbatim).
- Phase context: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-CONTEXT.md`
  (D-02 mint-on-demand, D-13 key env-only never-logged on web AND PRIMARY
  worker, D-14 no cache, D-03 publisher generalization, D-06 narrow
  swallow).
- G1+G2 record: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/G1-G2-SIGNOFF.md`
  — proves the App-JWT → installation-token → draft-PR dance worked end-
  to-end (`app/skill-layer-tech` authored the proof PR with a 60-min
  token); T2 is unblocked.
- Patterns: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-PATTERNS.md`
  (`github_auth.py` mint signature; `tasks.py` T3/T6 sections — `token_fn`
  callable, narrowed except, `GitHubRepoTarget` resolution from install
  row).
- Research pitfalls: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-RESEARCH.md`
  (Pattern 2 App-JWT → token; Pitfall 1 no-cache; Pitfall 2 secret-in-logs
  — never `exc_info=True` on a PyGithub exception; Pitfall 4 clock-skew
  handled by `AppAuth`; api.py:925 read-site section).
- Code anchors (line refs may have drifted — verify on the branch):
  - `backend/onyx/skills/trust_packet/github_auth.py` (today: env reader
    for retired `TRUST_PACKET_GITHUB_TOKEN`; keep `github_token_from_env`
    for compat, add `mint_installation_token` below it).
  - `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py`
    — `_PyGitHubTrustPacketClient.__init__` (~line 109-110, default-arg
    target), `_configured_github_publish_dependencies` (~385-402, the
    `(None,None)` swallow), `V2_AUTHORING_GITHUB_TARGET` import (~69),
    `_log_unknown_github_publish_error` (~357 — audit for `exc_info`),
    `_publish_and_project_authoring_run` (~651-707).
  - `backend/onyx/server/features/trust_packet/api.py` — the
    `_fetch_github_projection_refresh_state` site at ~`:925` (currently
    `token = github_token_from_env()` + `Authorization: Bearer {token}`).
  - `backend/onyx/db/github_install.py` (plan-02 output — `get_github_install`).
- Security suite: `backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py`
  (plan-01 output — the RED `mint`, `no_secret_in_logs_mint`,
  `no_secret_in_logs_publish`, `scope`, `missing_env`, `bad_key` tests
  this plan turns green).
- Local secrets: `GITHUB_APP_ID` and `GITHUB_APP_PRIVATE_KEY` must be in
  the project-root `.env` (web) AND the worker env (Heroku frontend/
  backend split per the dual-process gotcha — covered by plan 07's
  runbook). For local dev the user will need to drop the dev App's
  values in `.vscode/.env` (worktree falls back to the main checkout's
  copy per the `worktree-vscode-env` memo).
- Constraint: `backend/CLAUDE.md` — `OnyxError` never `HTTPException`;
  every LLM call traced (no LLM calls in this plan); never log raw
  credentials. `backend/onyx/server/CLAUDE.md` — DB via `db/` helpers,
  never inline `session.query`.

## Done

- `backend/onyx/skills/trust_packet/github_auth.py` exports
  `mint_installation_token(*, app_id: int, private_key_pem: str, installation_id: int) -> str`
  that builds `AppAuth` + `GithubIntegration` and returns
  `integration.get_access_token(installation_id).token`. Env-name
  constants `GITHUB_APP_ID_ENV = "GITHUB_APP_ID"` and
  `GITHUB_APP_PRIVATE_KEY_ENV = "GITHUB_APP_PRIVATE_KEY"` are exported.
  The compat `github_token_from_env` is retained. NO caching anywhere
  (`grep -ciE "lru_cache|_token_cache|cached_token"` returns 0); NO
  `exc_info=True` on any log call in this file. Module comment documents
  the minimal App scope (contents:write, pull_requests:write, metadata:read).
  Mint failure raises a typed `OnyxError` whose message never embeds the
  key or token.
- `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py -xv -k "mint or no_secret or scope"`
  exits 0 (the formerly-RED mint + no-secret-in-logs + scope tests are
  green).
- `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py`
  — `_PyGitHubTrustPacketClient.__init__` accepts `token_fn:
Callable[[], str]` and `target: GitHubRepoTarget` with NO default on
  `target`; `_github()` calls `self._token_fn()` fresh per call.
  `_configured_github_publish_dependencies(*, tenant_id)` returns
  `(None, None)` ONLY for missing env or no install row; a bad key raises
  a typed `OnyxError` (`TP_GITHUB_APP_KEY_INVALID`-bearing) → reconnect
  state. The `V2_AUTHORING_GITHUB_TARGET` import and references are
  removed (`grep -c V2_AUTHORING_GITHUB_TARGET` returns 0).
  `get_github_install` is the source of the resolved target; no inline
  `session.query`. `expires=` is preserved on every enqueue (backend
  non-negotiable).
- `backend/onyx/server/features/trust_packet/api.py` —
  `_fetch_github_projection_refresh_state` resolves the install row via
  `get_github_install` and mints via `mint_installation_token` instead
  of calling `github_token_from_env`; returns `None` (refresh
  unavailable) when nothing is configured, never a bare 500. No direct
  PAT read site remains; no `session.query` introduced.
- `uv run pytest backend/tests/unit/onyx/background/celery/tasks/ backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py -x -k "configure or no_secret_in_logs_publish or missing_env or bad_key"`
  exits 0.
- `uv run ty check backend/onyx/skills/trust_packet/github_auth.py backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py backend/onyx/server/features/trust_packet/api.py`
  exits 0.
- A summary at
  `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-03-SUMMARY.md`
  records what landed.
