# PgBouncer B-lite — safe re-enable after the v273 logout-loop incident

App: `skilllayer-onyx-api` (Heroku). Postgres: essential-2, **40-conn hard cap**,
PG 17.9 (verified live 2026-06-22: 19/40 with PgBouncer off).

## Problem

`PGBOUNCER_ENABLED=true` shipped to prod (release v273). Authenticated DB-backed
routes then intermittently failed with:

```
tenant_tracking.py:43 [t:...] Error in tenant ID middleware:
  (psycopg2.OperationalError) server closed the connection unexpectedly
```

`/api/me`, `/api/auth/refresh`, `/api/chat/get-user-chat-sessions` returned 503
(some 10s pool-timeouts, some 30s Heroku H12). The Next.js frontend reads a failed
`/api/me` as "not authenticated" → redirects to `/auth/login` → endless logout
loop. Hit all web dynos intermittently. Mitigated by `PGBOUNCER_ENABLED=false`.
"Leave it off forever" is **not** the fix — B-lite exists to cap upstream
connections during deploy stampedes (prior incident `heroku-deploy-connection-cap`).

### Why the error location is misleading

`ee/onyx/server/middleware/tenant_tracking.py` is **async and only reads Redis** —
it does not touch Postgres. Line 43 is the outermost `except` wrapping
`call_next(request)`. So the `psycopg2` (sync engine) error actually originates in
a **downstream sync route handler** and bubbles up to be logged there.
`server closed the connection unexpectedly` = the local pgbouncer closed the
psycopg2 client socket, or handed the transaction a dead upstream server
connection.

### Root-cause hypotheses (could not be pinned — no pgbouncer logs)

`pgbouncer.ini.template` sets `logfile =` (empty) and the entrypoint runs
`pgbouncer -d` (daemonized), so pgbouncer's own logs were invisible in
`heroku logs`. Two leading mechanisms:

- **H1 — dead upstream-conn handoff (most likely).** Transaction-mode pooling
  churns upstream server connections per transaction. pgbouncer reuses an idle
  upstream connection **without** re-checking it when it was last used less than
  `server_check_delay` ago (default 30s). If the upstream connection died inside
  that window (Heroku PG / network), the client's next statement hits a dead
  connection → "server closed." **`pool_pre_ping` does not protect this** — under
  transaction pooling its `SELECT 1` runs as a _separate_ transaction on _some_
  upstream conn; the real query is the _next_ transaction on a possibly-different
  upstream conn. pre_ping only validates the localhost client→pgbouncer hop.
  H1 fits "intermittent across **all** dynos."
- **H2 — pgbouncer process died.** `pgbouncer -d` runs once at boot; nothing
  restarts it. But a crash is a _persistent_ failure on _one_ dyno (then
  "connection refused"), not intermittent-across-all → H2 is secondary /
  defense-in-depth, not the primary.

The honest engineering response: **make pgbouncer observable first**, ship a
design robust to _both_ hypotheses, then confirm and fine-tune from the
now-visible logs.

## Goal / definition of done

When executed:

- (a) pgbouncer's failure mode is observable in `heroku logs`.
- (b) `server closed the connection unexpectedly` on authed routes is eliminated
  under normal concurrent load.
- (c) The connection-cap property is preserved — total upstream connections across
  all dynos + carve-outs stay **deterministically** under 40.
- (d) A staged re-enable procedure exists; `PGBOUNCER_ENABLED` still defaults off;
  verified on a one-off dyno before flipping prod.
- (e) Tests cover config rendering, entrypoint shape, pool sizing, and app retry.

Non-goals: changing the Postgres plan; changing pool_mode away from transaction;
touching the Redis TLS fix (separate, v274); per-dyno PgBouncer enable (the flag is
app-wide).

## Constraints / decisions (locked with the user)

- **Scope: comprehensive hardening now** — observability + pooler-health knobs +
  sizing + process supervision + app retry-once + staged re-enable.
- **Re-enable gate: one-off dyno dry-run → watched low-traffic prod enable**, no new
  infra (no staging backend app exists; the flag is app-wide so it cannot be
  scoped to one live dyno).
- **Transaction mode is correct and stays.** Verified safe: tenant scoping rides
  each statement via SQLAlchemy `schema_translate_map` (stateless, not `SET
search_path`); asyncpg `statement_cache_size=0` is already set; session-stateful
  paths (cache advisory lock, alembic) already use the **direct** engine
  (`use_pooler=False`). Session mode would defeat the connection-cap goal.
- **Every prod config change is human-approved**, never executed autonomously.

## Architecture — 5 layers, each killing one failure mode

| Layer                    | Fix                                                                    | Kills                                  |
| ------------------------ | ---------------------------------------------------------------------- | -------------------------------------- |
| 1. Observability         | pgbouncer logs → dyno stderr; admin console for `SHOW POOLS/STATS`     | blindness                              |
| 2. Pooler health         | `server_check_delay` low + `server_check_query`                        | H1 — dead upstream-conn handoff        |
| 3. Process supervision   | foreground pgbouncer under a restart loop                              | H2 — crash, no restart                 |
| 4. App safety net        | retry-once-on-disconnect for idempotent reads                          | residual race + restart-in-flight blip |
| 5. Sizing / backpressure | `default_pool_size=2`, `reserve_pool_size=0`, low `query_wait_timeout` | cap breach + 30s H12                   |

**Key insight:** observability and supervision are the _same_ change. `pgbouncer -d`
both detaches stdout (logs vanish) and runs once (no restart). Running pgbouncer
**foreground inside a `while` restart loop** fixes both: stderr flows to
`heroku logs`, and a crash respawns in ~1s.

### Layer 1 — Observability

Files: `backend/deployment/pgbouncer/pgbouncer.ini.template`,
`backend/deployment/pgbouncer/render_pgbouncer_config.py`,
`backend/scripts/heroku_backend_entrypoint.sh`.

- Run pgbouncer **foreground** (drop `-d`, see Layer 3); its stderr inherits the
  dyno's stderr → captured by Heroku logplex. pgbouncer auto-emits a `SHOW STATS`
  summary line every `stats_period` (default 60s) → periodic pool telemetry for
  free.
- Add `admin_users = <DATABASE_URL role>` to `[pgbouncer]` so a one-off dyno can run
  `psql "host=127.0.0.1 port=6432 dbname=pgbouncer user=<role>" -c "SHOW POOLS"`.
  The role is already in the userlist; the render script interpolates it into
  `admin_users` (same source as the userlist user).
- `log_connections` / `log_disconnections` / `log_pooler_errors` default on — they
  just had nowhere to go before.

### Layer 2 — Pooler health (the H1 fix)

File: `backend/deployment/pgbouncer/pgbouncer.ini.template` (value tunable via the
render script + an env var).

- `server_check_query = SELECT 1`
- `server_check_delay = 10` (default; env-overridable as
  `PGBOUNCER_SERVER_CHECK_DELAY`). pgbouncer sanity-checks any upstream conn idle
  > 10s before handing it to a transaction → no dead-conn handoff. Drop to `0`
  > (check on every reuse) if logs still show stale handoffs; the app retry (Layer 4)
  > covers the residual either way.
- Keep `server_idle_timeout = 120` and `server_tls_sslmode = require`. This is
  independent of SQLAlchemy `pool_recycle=1200s`: pgbouncer manages the upstream
  conns, SQLAlchemy manages the localhost client conns — separate layers, no
  conflict.

### Layer 3 — Process supervision

File: `backend/scripts/heroku_backend_entrypoint.sh`, `start_pgbouncer_if_enabled()`.

```sh
start_pgbouncer_if_enabled() {
  # flag check + idempotent "already listening on :6432" check stay as-is
  python /app/deployment/pgbouncer/render_pgbouncer_config.py
  ( while true; do
      pgbouncer /tmp/pgbouncer.ini            # foreground; returns only on exit/crash
      echo "pgbouncer: exited ($?), respawning in 1s" >&2
      sleep 1
    done ) &                                  # background subshell; survives the later exec
  # keep the bounded 15s readiness probe → exit 1 if never ready
}
```

- uvicorn/celery still `exec` as PID 1 → web graceful-shutdown (SIGTERM) preserved.
  The background subshell is reaped on dyno teardown.
- **Fail-fast preserved:** a crash-looping pgbouncer (bad config) never passes the
  15s readiness probe → dyno boot `exit 1`, exactly as today. The supervisor only
  handles _post-boot_ transient crashes.
- Caveat (accepted): the supervisor subshell does not forward SIGTERM to pgbouncer;
  on dyno cycle pgbouncer is cleaned up by container teardown (~SIGKILL after grace).
  Acceptable — the dyno is dying anyway.

### Layer 4 — App retry-once on disconnect (idempotent reads)

File: `backend/onyx/db/engine/` (new helper) + the auth/tenant/user read call sites.

- New small `retry_on_disconnect` helper, attempts=2, predicate =
  `sqlalchemy.exc.DBAPIError` with `connection_invalidated` (psycopg2 disconnect).
- Applied **only to idempotent auth/tenant/user reads** on the logout-loop path
  (`/api/me`, token/refresh lookup, tenant lookup, chat-session list — all
  GET/SELECT). **Not** a blanket retry — non-idempotent writes are never
  auto-replayed.
- Effect: one transient disconnect → silent recovery instead of a 503 → no logout.
  Exact call sites are pinned during planning (grep the read paths behind the four
  named routes; all flow through sync `get_session` / `get_session_with_current_tenant`).

### Layer 5 — Sizing (deterministic, under the 40-cap)

Files: `backend/deployment/pgbouncer/pgbouncer.ini.template`,
`docs/runbooks/pgbouncer-rollout.md`.

Because pgbouncer is **per-dyno**, upstream conns/dyno = `default_pool_size +
reserve_pool_size`, regardless of how many client conns multiplex onto it (the sync
and async app engines share the same `(user, db)` pool). So the cap depends only on
`D`, `R`, and dyno count — **not** the app pool sizes.

- `default_pool_size = 2` (unchanged — inflating multiplies across 11+ dynos and
  blows the cap).
- `reserve_pool_size = 0` → hard per-dyno cap = `D = 2`, **deterministic**.
- Fleet = 11 dynos running pgbouncer (web4 + primary1 + light1 + docfetching2 +
  docprocessing2 + beat1). Steady **11×2 = 22**. Preboot (web 4→8 during deploy
  overlap): **15×2 = 30**. Plus carve-outs that count directly against the cap
  (cache-lock NullPool — opens a conn only while a lock is held; readonly engine —
  direct; alembic — on the separate `release` dyno, before web boots) ≈ a handful →
  **well under 40**.
- With `R=1` the pathological preboot worst case is 15×3 = 45 > 40, so `R=0` is the
  cap-safe choice. Trade-off: less burst headroom (a burst beyond 2 queues instead
  of grabbing a reserve conn), bought back by the app retry (Layer 4) and fast
  failure (below).
- `query_wait_timeout = 10` (< Heroku's 30s H12) → a starved query fails fast **with
  a logged pooler error** instead of a silent 30s H12 → logout.
- App pool env vars (`POSTGRES_API_SERVER_POOL_SIZE=2`,
  `POSTGRES_API_SERVER_POOL_OVERFLOW=2`) **stay as-is** — they affect localhost
  contention/latency, not the upstream cap.

## Error / failure handling

- pgbouncer crash → supervisor respawn ≤1s → in-flight reads retry (Layer 4),
  writes surface a logged error (rare, acceptable).
- bad userlist / upstream auth failure → caught by **dry-run step 0** before prod;
  never reaches users.
- bad config crash-loop → readiness probe `exit 1` (fail-fast at boot).
- upstream conn dies _mid-transaction_ (after the pgbouncer check) → irreducible
  residual → app retry covers reads.
- cap pressure → `query_wait_timeout` fail-fast + logged, never a silent H12.

## Testing

- **Config render** (extend `backend/tests/unit/onyx/db/test_pgbouncer_routing.py`
  - new test for `render_pgbouncer_config.py`): assert the rendered ini contains
    `server_check_query`, `server_check_delay` (env-driven), `query_wait_timeout`,
    `reserve_pool_size = 0`, `admin_users = <role>`, env-driven `default_pool_size`,
    and a plaintext userlist line for the role.
- **Entrypoint shape** (AST/string test, like the existing
  `test_alembic_env_guard_engine_stays_direct`): assert `start_pgbouncer_if_enabled`
  no longer uses `pgbouncer -d`, has a restart loop, and keeps the readiness probe.
- **App retry** (unit): one injected `DBAPIError(connection_invalidated=True)` →
  2nd attempt runs and succeeds; a non-disconnect error → not retried; the write
  path is not wrapped.
- **Sizing**: recorded as a calculation in the runbook (live formation can't be
  asserted in a unit test); a config test pins `reserve_pool_size = 0`.
- Scope: `uv run pytest backend/tests/unit/onyx/db -xv` (plus the new render test).

## Staged re-enable (runbook; every prod change human-approved)

1. **Merge** — flag still defaults **off** → ships dark, zero behavior change.
2. **One-off dyno dry-run** on prod (`heroku run -a skilllayer-onyx-api bash`,
   `PGBOUNCER_ENABLED=true`): render + foreground-start pgbouncer, then
   (a) auth round-trip `psql "host=127.0.0.1 port=6432 ..." -c "select 1"`,
   (b) `psql "...dbname=pgbouncer..." -c "SHOW POOLS"` / `SHOW STATS`,
   (c) `kill -9` the pgbouncer pid → confirm respawn + log line. Zero user traffic.
3. **Low-traffic window:** `heroku config:set PGBOUNCER_ENABLED=true`; stream
   `heroku logs -t`; watch `select count(*) from pg_stat_activity where
usename=current_user` < 40 and the absence of `server closed`.
4. Any pooler error / connection spike → `heroku config:set PGBOUNCER_ENABLED=false`
   (instant rollback, no code change).
5. Soak → keep enabled → update the `pgbouncer-blite` memory.

## Files touched

- `backend/deployment/pgbouncer/pgbouncer.ini.template` — Layers 1, 2, 5.
- `backend/deployment/pgbouncer/render_pgbouncer_config.py` — `admin_users`,
  `server_check_delay` env knob.
- `backend/scripts/heroku_backend_entrypoint.sh` — Layer 3.
- `backend/onyx/db/engine/` (sql_engine or a new small module) — Layer 4 helper.
- auth/tenant/user read call sites — apply Layer 4 (pinned during planning).
- `backend/onyx/configs/app_configs.py` — `PGBOUNCER_SERVER_CHECK_DELAY` (and any
  new knob) defaults.
- `backend/tests/unit/onyx/db/test_pgbouncer_routing.py` + new render/retry tests.
- `docs/runbooks/pgbouncer-rollout.md` — sizing table + dry-run + staged re-enable.
