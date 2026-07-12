# PgBouncer B-lite — rollout & rollback runbook

> **⚠️ PARKED (2026-06-23).** PgBouncer is **not** the chosen connection-cap
> fix. It failed twice in prod (v273 logout loop; v279 `pool_size=2` web
> starvation). The standing fix is **preboot OFF on direct connections** — see
> [`connection-cap-preboot.md`](./connection-cap-preboot.md). Re-enabling
> PgBouncer requires (a) per-process pool sizing **and** (b) preboot staying
> off, **plus** a concurrency load-test on staging — not a flag flip. The code
> is left in place (a proven no-op while `PGBOUNCER_ENABLED` is unset); do not
> delete it yet.

App: skilllayer-onyx-api (Heroku, essential-2, 40-conn cap)

## What this does

Per-dyno in-container PgBouncer (transaction mode) fronts the app's sync+async
DB engines, capping backend server connections per dyno. Cache advisory lock +
alembic stay on direct connections. Solves deploy-time `TooManyConnectionsError`.

## Enable (staged)

1. Deploy the image (PGBOUNCER_ENABLED unset → no behavior change; ship dark).
2. No staging backend app exists and `PGBOUNCER_ENABLED` is app-wide (can't be
   scoped to one live dyno). Gate instead with the **Pre-enable dry-run** below
   (zero user traffic), then enable on prod in a **low-traffic window** with
   `heroku logs -t` streaming and the one-command rollback armed.
3. Enable on prod:
   ```sh
   heroku config:set PGBOUNCER_ENABLED=true -a skilllayer-onyx-api
   ```
   (this restarts all dynos; each now starts a local bouncer.)

## Tuning

- `PGBOUNCER_DEFAULT_POOL_SIZE` (default 2): upstream server conns per dyno.
  Combined cap for that dyno's `(user, db)` pool — sync + async app engines
  share it (NOT 2-each). Keep at 2: inflating multiplies across 11+ dynos.
- `reserve_pool_size = 0` (set in the template): makes the per-dyno upstream cap
  **exactly** `default_pool_size`. Sizing is then deterministic:
  fleet 11 dynos × 2 = 22 steady; preboot (web 4→8) 15 × 2 = 30; + carve-outs
  (cache-lock NullPool, readonly direct, alembic on the release dyno) ≈ a few →
  well under the 40-conn cap. (With `reserve_pool_size = 1` the pathological
  preboot worst case is 15×3 = 45 > 40, which is why it is 0.)
- `server_check_delay` (env `PGBOUNCER_SERVER_CHECK_DELAY`, default 10): pgbouncer
  sanity-checks (`server_check_query = select 1`) any upstream conn idle longer
  than this before reusing it — prevents handing a transaction a dead conn
  ("server closed the connection unexpectedly"). Drop to 0 (check on every
  reuse) if logs still show stale handoffs.
- `query_wait_timeout` (env `PGBOUNCER_QUERY_WAIT_TIMEOUT`, default 10): a query
  that can't get an upstream slot fails fast with a logged pooler error instead
  of stalling into a 30s Heroku H12 (which the frontend reads as a logout).
- `PGBOUNCER_HOST` / `PGBOUNCER_PORT` (default `127.0.0.1` / `6432`) must stay at
  their defaults: the bouncer listener and the entrypoint readiness probe are
  fixed at `127.0.0.1:6432`.
- App pool env vars (`POSTGRES_API_SERVER_POOL_SIZE`/`_OVERFLOW`) affect localhost
  client-side contention/latency, NOT the upstream cap — leave them as-is.

## Verification (run after enabling)

### Pre-enable dry-run (one-off dyno, zero user traffic)

PgBouncer is per-dyno and self-contained, so validate the whole config on a
one-off dyno before flipping the app-wide flag:

```sh
heroku run -a skilllayer-onyx-api -- bash -c '
  export PGBOUNCER_ENABLED=true
  python /app/deployment/pgbouncer/render_pgbouncer_config.py
  pgbouncer /tmp/pgbouncer.ini &      # foreground in background, logs to stderr
  sleep 2
  # (a) upstream SCRAM auth round-trip through the local bouncer:
  PGPASSWORD="$(printf %s "$DATABASE_URL" | sed -E "s#.*://[^:]+:([^@]+)@.*#\1#")" \
    psql "host=127.0.0.1 port=6432 dbname=$(printf %s "$DATABASE_URL" | sed -E "s#.*/##") \
      user=$(printf %s "$DATABASE_URL" | sed -E "s#.*://([^:]+):.*#\1#")" -c "select 1"
  # (b) admin console telemetry:
  PGPASSWORD="$(printf %s "$DATABASE_URL" | sed -E "s#.*://[^:]+:([^@]+)@.*#\1#")" \
    psql "host=127.0.0.1 port=6432 dbname=pgbouncer \
      user=$(printf %s "$DATABASE_URL" | sed -E "s#.*://([^:]+):.*#\1#")" -c "SHOW POOLS"
  # (c) crash -> supervisor would respawn (here we just confirm the pid + kill):
  cat /tmp/pgbouncer.pid && kill -9 "$(cat /tmp/pgbouncer.pid)" && echo "killed (a dyno would respawn in ~1s)"
'
```

Expect: `select 1` returns `1` (not an auth error), `SHOW POOLS` prints a row,
and the kill succeeds. On a real dyno the entrypoint's restart loop respawns
pgbouncer within ~1s and logs `pgbouncer: exited, respawning in 1s`.

0. **Bouncer can authenticate to the upstream Postgres** (do this FIRST — a
   failure here means every pooled query is dead). The bouncer presents the
   userlist credential to the real DB; Heroku Postgres uses `scram-sha-256`,
   which the render script's plaintext userlist supports. Confirm a query
   round-trips _through the local bouncer_ on an app dyno:
   ```sh
   heroku run -a skilllayer-onyx-api -- \
     bash -c 'PGPASSWORD="$(printf %s "$DATABASE_URL" | sed -E "s#.*://[^:]+:([^@]+)@.*#\1#")" \
       psql "host=127.0.0.1 port=6432 dbname=$(printf %s "$DATABASE_URL" | sed -E "s#.*/##") \
       user=$(printf %s "$DATABASE_URL" | sed -E "s#.*://([^:]+):.*#\1#")" -c "select 1"'
   ```
   Expect `1`, not an auth error. (Simpler alternative: confirm the app's own
   `/health` DB check passes and step 5's logs show no auth failures right after
   enable.)
1. Connection count holds under cap during a deploy. Run from a one-off dyno
   (most reliable — no local Heroku auth / MFA tunnel needed by `watch`). The
   command runs inside the dyno's shell, so single-quote it to keep your local
   shell from expanding `$DATABASE_URL` before it reaches the dyno:
   ```sh
   heroku run -a skilllayer-onyx-api -- \
     bash -c 'psql "$DATABASE_URL" -c "select count(*) from pg_stat_activity where usename=current_user"'
   ```
   Re-run it a few times across a deploy, or to poll continuously from a
   pre-authenticated local Heroku session:
   ```sh
   watch -n2 "heroku pg:psql -a skilllayer-onyx-api -c \"select count(*) from pg_stat_activity where usename=current_user\""
   ```
   Expect < 40 throughout, including preboot overlap. (See **Tuning** above for
   the expected steady/peak numbers.)
2. Tenant isolation: log in, load data for two tenants, confirm no cross-tenant
   leakage (schema_translate_map rides each statement → must be correct through
   the multiplexed bouncer connection).
3. Cache lock path (if NO_VECTOR_DB / postgres cache active): exercise a lock,
   confirm acquire/release works (direct engine).
4. Alembic: a deploy's release phase (`alembic upgrade head`) completes — it
   connects direct, unaffected by the bouncer.
5. App logs: no `prepared statement` / `MissingGreenlet` / pooler errors.

## Rollback (instant, no code change)

```sh
heroku config:set PGBOUNCER_ENABLED=false -a skilllayer-onyx-api
```

Dynos restart and connect directly to Postgres again.

## Notes

- asyncpg `statement_cache_size=0` is already set (`backend/onyx/db/engine/async_sql_engine.py`) — required
  for transaction-mode pooling.
- Tenant scoping uses SQLAlchemy schema_translate_map (per-statement, stateless),
  NOT SET search_path — safe under transaction pooling.
- The render script writes the DB password to the userlist in **plaintext**
  (umask 0077 + chmod 0600, in `/tmp` on the dyno). This is required: pgbouncer
  presents the userlist credential to the upstream server, and an md5 hash
  cannot satisfy Heroku Postgres's `scram-sha-256` challenge. The secret already
  lives in the dyno's `DATABASE_URL`.
