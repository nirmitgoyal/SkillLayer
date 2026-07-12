# Connection-cap permanent fix: disable web preboot, stay direct

- **Date:** 2026-06-23
- **Status:** Approved (design)
- **App:** `skilllayer-onyx-api` (Heroku, Postgres `essential-2`, 40-connection role cap)
- **Supersedes strategy of:** `docs/superpowers/specs/2026-06-22-pgbouncer-safe-reenable-design.md` (PgBouncer is parked, not the chosen path — see Housekeeping)

## Problem

The app role `u3p90mgarbuljm` on `essential-2` Postgres is capped at **40 connections**. The fleet is 11 dynos (`web=4`, `docfetching=2`, `docprocessing=2`, `beat=1`, `light=1`, `primary=1`), each holding its own SQLAlchemy pool. **Web preboot is ON**, so during a deploy the web tier runs old+new simultaneously (4→8 dynos), and all dynos re-warm their pools at once. The combined peak exceeds 40 → `psycopg2/asyncpg OperationalError: too many connections for role "u3p90mgarbuljm"`. This has recurred across deploys (v218, v242, v278) and most recently broke an in-flight skill-generation run (`Couldn't load grounding`).

PgBouncer B-lite (PR #239, hardened in #262/#263/#266) was the prior attempt to cap per-dyno connections. It failed twice in production:

- **v273:** pool exhaustion → 30s H12 → frontend logout loop.
- **v279 (2026-06-23):** under real authenticated load the per-dyno `default_pool_size=2` upstream cap starved web concurrency → `query_wait_timeout` → `server closed the connection unexpectedly` → authed routes 500 → users logged out. Rolled back to v280 (PgBouncer OFF).

**Root insight:** at 11 dynos + 40-cap + preboot, **no PgBouncer `pool_size` is simultaneously concurrency-adequate and cap-safe** (2 starves web; 3 → preboot 45>40; 4 → steady 44>40). And the web-starvation failure mode is **specific to PgBouncer's upstream cap** — it cannot occur on direct connections, where each web dyno uses its full local pool. Therefore the only failure that remains on direct connections is the **deploy stampede**, whose dominant cause is preboot.

## Decision

**Disable web preboot. Stay on direct connections. Keep PgBouncer parked (OFF).**

This is the minimal change that targets the proven remaining cause, removes the PgBouncer bug surface entirely, and makes web starvation structurally impossible. Constraint honored: no DB plan bump (stay `essential-2`).

Rejected alternatives:

- **Per-process PgBouncer sizing (web 4-5 / workers 1-2):** more robust/deterministic but re-introduces and extends the machinery that caused three incidents. Held as the escalation path if direct proves insufficient.
- **Shrink formation (web 4→2-3, consolidate workers):** simplest math but reduces request/indexing capacity; only warranted if over-provisioned.

## The change (core fix)

```sh
heroku features:disable preboot -a skilllayer-onyx-api
```

No code change. Removes the web 4→8 deploy overlap. There is no codeable enforcement of "preboot off" (it is a Heroku app feature flag, not in the slug), so durability is via documentation + the deploy runbook.

## Connection budget after the change

| Phase                                                                    | Estimate                     | vs 40-cap |
| ------------------------------------------------------------------------ | ---------------------------- | --------- |
| Steady (observed)                                                        | 12–19                        | safe      |
| Deploy re-warm (11 dynos, warmup 2/dyno)                                 | ~22 initial, fills to steady | safe      |
| Release alembic (own dyno, NullPool/direct per #262) while app holds ~15 | ~20                          | safe      |

Pools stay as-is (sync `2+2`, read-only `1+0`, warmup `1+1`) — already lean and proven at steady 15/40. No pool resizing required.

**Residual risk:** a load spike saturating many dynos' pools simultaneously could approach 40. Steady headroom is large and the failure mode is graceful local pool queueing (`pool_timeout=10`) plus the connect-retry from #266, not a sustained stampede. The guardrail below makes this visible before it becomes an outage.

## Guardrail: connection-pressure early warning

Add a periodic Celery beat task that logs a WARNING when role connection usage approaches the cap.

- **Registration:** `backend/onyx/background/celery/tasks/beat_schedule.py` (the scheduler already running `cloud_beat_task_generator`).
- **Task:** scheduled every 60s in beat; executed on the existing lightweight periodic-task queue (the plan confirms the exact queue routing). Uses `get_session_with_shared_schema()` (`backend/onyx/db/engine/sql_engine.py:539`) to run:
  ```sql
  SELECT count(*) FROM pg_stat_activity WHERE usename = current_user;
  ```
- **Behavior:** `INFO` with the count each run; `WARNING` when `count > POSTGRES_CONNECTION_WARN_THRESHOLD` (new env var, default **32** = 80% of 40). Log line is greppable (e.g. `db_connection_pressure count=NN threshold=NN`).
- **Cost:** one short query per minute (~1 transient connection), negligible against the 40 budget.
- **Tracing:** none required (not an LLM call); standard task logging only.

## Verification (acceptance test)

Perform the toggle in a low-traffic window with `heroku logs -t` and `heroku pg:info` streaming, then trigger one release (empty commit or the guardrail PR deploy) and confirm:

1. Connection count stays **< 40** throughout the deploy (watch `pg:info` / the new guardrail log).
2. **Zero web dyno crashes** during the release (`heroku ps` shows no `crashed`).
3. Alembic release command **promotes** (no `TooManyConnectionsError`).
4. `/me` → 200 for an authenticated session; `/health` → 200.
5. Guardrail task emits an `INFO` count line and does **not** sustain `WARNING`.

## Housekeeping

- **Park PgBouncer.** Leave the code in place (it is a proven no-op when `PGBOUNCER_ENABLED` is unset — `build_connection_string` is gated on the flag). Do **not** delete now. Add a note at the top of `docs/runbooks/pgbouncer-rollout.md`: PgBouncer is parked; re-enabling requires (a) per-process pool sizing **and** (b) preboot staying off, plus a concurrency load-test on staging — not a flag flip.
- **Document the standing fix.** In the runbook and `CONTRIBUTING`/deploy notes: preboot is intentionally OFF on `skilllayer-onyx-api` as the connection-cap fix; do not re-enable without revisiting this spec. Backend web deploys carry a ~10–30s blip — prefer low-traffic windows.
- **Update memory:** `pgbouncer-blite`, `heroku-deploy-connection-cap` — record preboot-off as the permanent fix and PgBouncer as parked.

## Accepted trade-offs

- Backend web deploys lose zero-downtime (~10–30s of 503s while old web is replaced). Acceptable for the current traffic; mitigated by deploying in low-traffic windows.
- No hard connection cap on direct connections — accepted in exchange for removing PgBouncer complexity, mitigated by the guardrail + #266 connect-retry, reversible by escalating to per-process PgBouncer if the guardrail shows sustained pressure.

## Out of scope (future escalation, only if guardrail fires)

- Per-process-type PgBouncer pool sizing (Approach B).
- Formation reduction or DB plan upgrade.
- Deleting the parked PgBouncer machinery.

## Rollback

Re-enable preboot instantly: `heroku features:enable preboot -a skilllayer-onyx-api`. The guardrail task and env var are inert no-ops if reverted.
