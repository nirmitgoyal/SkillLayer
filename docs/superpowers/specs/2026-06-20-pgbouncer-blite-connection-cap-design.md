# PgBouncer "B-lite" — permanent fix for Postgres connection-cap exhaustion

**Date:** 2026-06-20
**Status:** Approved (design) — pending implementation plan
**App:** `skilllayer-onyx-api` (Heroku, container stack)
**Author:** Nirmit (via Claude debug + brainstorming)

---

## Problem

Prod errors on `skilllayer-onyx-api`:

```
asyncpg.exceptions.TooManyConnectionsError: too many connections for role "u3p90mgarbuljm"
```

Observed `2026-06-20 10:31 UTC`, web.3, `tenant_tracking.py:43` (tenant-ID
middleware). Coincided with release `v242` ("release command failed" — the
alembic release command) at `10:29:58 UTC`.

### Root cause (diagnosed, not a code bug)

Deploy-time connection stampede against a fixed cap:

- Heroku Postgres plan `essential-2` → **40 connection hard cap** on role
  `u3p90mgarbuljm`. This plan is the ceiling — **no upgrade allowed** (explicit
  constraint).
- Steady-state usage ≈ **23/40** — fits at rest.
- **Web preboot is ON** → during deploy, 4 OLD + 4 NEW web dynos run
  simultaneously (web doubles 4→8).
- The **alembic release command** opens its own connections at the same instant.
- 8×web + 5 worker dynos + alembic ≫ 40 → role cap hit → asyncpg raises in the
  async tenant middleware AND the alembic release command fails.

Self-heals once preboot finishes (old dynos retire). Pressure is **deploy-only**;
traffic is flat. Matches prior incident memory (`heroku-deploy-connection-cap`,
`heroku-prod-topology`).

### Constraints

- Stay on `essential-2` (40-conn cap is fixed).
- Deploy-only pressure, flat traffic (per user).
- App is a **container/Docker deploy** (`heroku.yml`, `stack=container`) → the
  Heroku `pgbouncer` **buildpack is unavailable**.

---

## Goal

Make the worst-case deploy peak fit under 40 connections **deterministically and
permanently**, without leaving `essential-2`, by placing a per-dyno PgBouncer
(transaction mode) in front of the app's normal request/response DB engines while
keeping connection-state-dependent paths on direct connections.

Non-goals: plan upgrade, schema changes, disabling preboot, solving for large
future traffic growth (revisit "Full B" / centralized bouncer if that changes).

---

## Key codebase facts that make this safe

(Verified during design — these are why transaction-mode pooling is viable here.)

| Fact                                                                             | Location                                     | Implication                                                                                     |
| -------------------------------------------------------------------------------- | -------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| Tenant scoping uses SQLAlchemy `schema_translate_map`, **not** `SET search_path` | `db/engine/sql_engine.py:471,519`            | Schema name rewritten inline per statement → **stateless** → txn-mode safe for tenant isolation |
| asyncpg `statement_cache_size=0` already set                                     | `db/engine/async_sql_engine.py:59`           | The primary asyncpg-vs-pooler blocker is already neutralized                                    |
| Sync driver = `psycopg2`                                                         | `db/engine/sql_engine.py:61`                 | No server-side prepared statements → txn-mode safe                                              |
| Pools already small: sync + async api both `2+2`, readonly `1+0`                 | config vars                                  | Problem is multiplicity × preboot, not fat pools                                                |
| `POSTGRES_HOST = env.get("POSTGRES_HOST") or parse(DATABASE_URL)`                | `configs/app_configs.py:455`                 | Can route via a flag without clobbering the real-PG fallback                                    |
| `yield_per` server-side cursors consumed within one transaction                  | `redis/*`, `background/.../document_sync.py` | Fine in txn mode (single-txn iteration)                                                         |

### Paths that are NOT txn-mode safe (require direct/session connections)

| Path                       | Location                                                                                                               | Why                                                    | Action                                                                                                                         |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------ |
| Postgres-backed cache lock | `cache/postgres_backend.py` (`pg_try_advisory_lock` / `pg_advisory_unlock`, held across a poll loop until `release()`) | Session-scoped advisory lock held across statements    | **Carve-out to direct engine**                                                                                                 |
| Alembic migrations         | `alembic/env.py:210` (`SET search_path` + DDL); `env.py:277` already NullPool                                          | Session-level state; runs in one-off release dyno      | **No change** — builds its own engine via `build_connection_string()`, whose `use_pooler` defaults to `False` → already direct |
| Trust-packet publish lock  | `db/trust_packet_github.py:18` (`pg_try_advisory_xact_lock`)                                                           | **Transaction-scoped** lock (auto-released at txn end) | **No change** — already txn-mode safe                                                                                          |

**Net: one real carve-out** — `cache/postgres_backend.py`. (Verified against code; supersedes the earlier 3-path framing.)

---

## Design

### Topology

```
app engines (sync psycopg2 + async asyncpg)
        └─► 127.0.0.1:6432  PgBouncer (transaction mode)  ──► real Postgres (essential-2)
carve-outs (alembic release, advisory-lock sessions)
        └──────────────────────── direct ───────────────────────────► real Postgres
```

Every **app dyno** (web + all celery workers) runs its own in-container PgBouncer.
Each bouncer caps its backend server connections to `default_pool_size`, so the
total across all dynos is bounded by arithmetic regardless of app-pool overflow or
boot-warmup bursts.

### Component 1 — Connection routing (config-flagged, reversible)

New config in `configs/app_configs.py`:

- `PGBOUNCER_ENABLED: bool` (default `false`)
- `PGBOUNCER_HOST: str` (default `127.0.0.1`)
- `PGBOUNCER_PORT: int` (default `6432`)

`build_connection_string(..., use_pooler: bool)` (`db/engine/sql_engine.py`):

- When `PGBOUNCER_ENABLED and use_pooler` → swap host/port to
  `PGBOUNCER_HOST`/`PGBOUNCER_PORT`.
- Otherwise → real PG (existing behavior).
- **`POSTGRES_HOST` stays = real PG everywhere.** Only app engines opt into the
  bouncer via `use_pooler=True`. No global host override → no path can
  accidentally hit the bouncer.

Engine builders:

- Sync app engine (`get_sql_engine`) → `use_pooler=True`.
- Async app engine (`async_sql_engine.py`) → `use_pooler=True`.

### Component 2 — Carve-outs on direct connections

- **Alembic** (`alembic/env.py`): build its connection string with
  `use_pooler=False`. Release dyno connects direct; no bouncer in the release path.
- **Advisory-lock sessions**: add `get_direct_session()` (new factory) bound to a
  dedicated **direct, non-pooled sync engine** (`use_pooler=False`). Reroute the
  two call-sites:
  - `cache/postgres_backend.py` lock acquire/release.
  - `db/trust_packet_github.py` publish lock.
  - These hold session-scoped locks on a stable server connection (not multiplexed).

### Component 3 — PgBouncer config (`pgbouncer.ini`)

- `pool_mode = transaction`
- `max_client_conn = 500` (localhost client conns are cheap)
- `default_pool_size = 2` (server conns per user/db, per dyno) — **tunable**
- `min_pool_size = 0`
- `ignore_startup_parameters = extra_float_digits` (extend if a driver sends
  others)
- `auth_type` + `userlist.txt` rendered at boot from `DATABASE_URL` credentials.

### Component 4 — Container / entrypoint

- **Dockerfile**: install `pgbouncer`; add `pgbouncer.ini` template + a render
  script.
- **`scripts/heroku_backend_entrypoint.sh`**: when `PGBOUNCER_ENABLED`, render
  `pgbouncer.ini`/`userlist.txt` from `DATABASE_URL`, start pgbouncer in the
  background, wait until it accepts connections, then `exec` the app process
  (web/uvicorn or celery). The release command (alembic) path does **not** start
  the bouncer — it connects direct.

### Component 5 — Connection budget (`default_pool_size = 2`)

- Steady: 11 app dynos × 2 = **22** server conns max.
- Preboot peak (web 4→8): 15 app dynos × 2 = **30**.
- Direct carve-outs: advisory locks (occasional, few) + alembic release (one-off
  dyno) ≈ **5**.
- **Worst-case peak ≈ 35 < 40**, with margin. Transaction mode holds server conns
  only during active transactions → typical concurrent usage well below the cap.
- If headroom needs tuning later: differentiate `default_pool_size` per process
  type (e.g. web=2, workers=1) via per-dyno env, or adjust `reserve_pool_size`.

### Component 6 — Rollout / rollback

- Ship dark behind `PGBOUNCER_ENABLED=false`.
- Enable in prod via config var (`heroku config:set PGBOUNCER_ENABLED=true`),
  which restarts dynos.
- **Rollback = `PGBOUNCER_ENABLED=false` + restart** → instant revert to direct
  connections. No code rollback needed.
- Stay on `essential-2` throughout.

---

## Verification

**Staging (bouncer ON):**

1. Tenant isolation through the bouncer — multiplexed connections still resolve
   the correct schema via `schema_translate_map` (run a cross-tenant read/write,
   confirm no leakage).
2. Advisory locks still acquire/release correctly (direct path) — cache lock +
   trust-packet publish lock.
3. Alembic migration runs to head (direct path).
4. `SELECT count(*) FROM pg_stat_activity WHERE usename='...'` stays < 40 across a
   full deploy (including preboot overlap).

**CI:** `PGBOUNCER_ENABLED=false` (unchanged behavior); bouncer path validated in
staging, not unit/integration CI.

---

## Implementation surface (files)

- `backend/onyx/configs/app_configs.py` — `PGBOUNCER_*` flags.
- `backend/onyx/db/engine/sql_engine.py` — `build_connection_string(use_pooler=...)`,
  sync app engine, new direct sync engine + `get_direct_session()`.
- `backend/onyx/db/engine/async_sql_engine.py` — async app engine `use_pooler=True`.
- `backend/onyx/cache/postgres_backend.py` — reroute lock session to direct.
- `backend/onyx/db/trust_packet_github.py` — reroute publish lock to direct.
- `backend/alembic/env.py` — `use_pooler=False`.
- `deployment/.../pgbouncer.ini` (+ render script) — new.
- `Dockerfile` (backend image) — install pgbouncer.
- `backend/scripts/heroku_backend_entrypoint.sh` — start bouncer before app when enabled.

No plan change. No schema change.

---

## Open tuning knobs (decide during implementation)

- Final `default_pool_size` (start 2; per-process differentiation optional).
- Exact pgbouncer install method in the container image (distro pkg vs pinned
  binary).
- Where the `pgbouncer.ini` render script lives + how `userlist.txt` auth is
  derived (md5 vs plain from `DATABASE_URL`).
