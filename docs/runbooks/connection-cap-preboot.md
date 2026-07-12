# Connection-cap permanent fix — preboot OFF (standing config)

App: skilllayer-onyx-api (Heroku, Postgres essential-2, 40-connection role cap)

Spec: `docs/superpowers/specs/2026-06-23-connection-cap-disable-preboot-design.md`

## Standing configuration — DO NOT re-enable preboot

Web **preboot is intentionally OFF** on `skilllayer-onyx-api`. It is the
permanent fix for the recurring `too many connections for role
"u3p90mgarbuljm"` deploy stampede (v218, v242, v278). With preboot ON, a deploy
runs old+new web simultaneously (4→8 dynos) and the combined pool re-warm peak
exceeds the 40-connection cap.

**Do not run `heroku features:enable preboot` without revisiting the spec.**
Re-enabling reintroduces the stampede.

Trade-off accepted: backend web deploys lose zero-downtime and carry a ~10–30s
blip of 503s while old web is replaced. **Deploy in low-traffic windows.**

## Guardrail — connection-pressure early warning

A Celery beat task (registered as `cloud_monitor_db_connection_pressure`) runs
every 60s on the `primary` worker and logs:

```
db_connection_pressure count=NN threshold=NN
```

at INFO each run, and at **WARNING** when `count > POSTGRES_CONNECTION_WARN_THRESHOLD`
(default **32** = 80% of the 40 cap). Watch for sustained WARNING:

```sh
heroku logs -t -a skilllayer-onyx-api | grep db_connection_pressure
```

Tune the threshold per-env with `POSTGRES_CONNECTION_WARN_THRESHOLD` if the role
cap changes. The task is system-wide (role-global count) and runs once per
minute regardless of tenant count; cost is ~1 transient connection per minute.

## Verification after any deploy (acceptance test)

In a low-traffic window with `heroku logs -t` and `heroku pg:info` streaming,
trigger one release and confirm:

1. Connection count stays **< 40** throughout (watch `pg:info` / the guardrail log).
2. **Zero web dyno crashes** during the release (`heroku ps` shows no `crashed`).
3. Alembic release command **promotes** (no `TooManyConnectionsError`).
4. `/me` → 200 for an authenticated session; `/health` → 200.
5. The guardrail emits an INFO `db_connection_pressure` line and does **not**
   sustain WARNING.

## Rollback

Re-enable preboot instantly (reintroduces the stampede risk — last resort):

```sh
heroku features:enable preboot -a skilllayer-onyx-api
```

The guardrail task and `POSTGRES_CONNECTION_WARN_THRESHOLD` env var are inert
no-ops if the rest is reverted.

## Escalation (only if the guardrail fires sustained WARNING)

Direct connections have no hard per-dyno cap. If sustained pressure appears,
escalate in this order (see spec "Out of scope"):

1. Per-process-type PgBouncer pool sizing (web 4–5 / workers 1–2) — requires a
   staging concurrency load-test, not a flag flip. See `pgbouncer-rollout.md`
   (parked).
2. Formation reduction (web 4→2–3, consolidate workers) or a DB plan upgrade.
