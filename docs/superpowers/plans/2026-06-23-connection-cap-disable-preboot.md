# Connection-cap permanent fix (disable preboot + guardrail) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a once-per-minute connection-pressure guardrail (Celery beat task that logs role connection usage against the 40-cap) and document the standing fix — disabling Heroku web preboot — so the recurring `too many connections for role` deploy stampede on `skilllayer-onyx-api` cannot silently return.

**Architecture:** The core fix is an operational Heroku toggle (`heroku features:disable preboot`) with **no code** — it removes the web 4→8 deploy overlap that drives the stampede. The only code deliverable is an early-warning guardrail: a system-wide Celery beat task, scheduled every 60s, that opens a shared-schema session, counts the role's live Postgres connections via `pg_stat_activity`, and logs `INFO` normally / `WARNING` over a threshold. The query lives in `db/`, the pure threshold decision is a separately unit-tested helper, and the task is a thin shell that wires the two together and logs.

**Tech Stack:** Python 3.11, SQLAlchemy (sync `Session` + `text()`), Celery (`@shared_task`, beat schedule), pytest (unit + external-dependency-unit), basedpyright (strict), ruff 0.12.0.

## Global Constraints

Every task's requirements implicitly include this section. Values copied verbatim from the spec (`docs/superpowers/specs/2026-06-23-connection-cap-disable-preboot-design.md`) and the repo CLAUDE.md files.

- **Stay on `essential-2` (40-connection role cap). No DB plan bump.** No pool resizing — pools stay as-is (sync `2+2`, read-only `1+0`, warmup `1+1`).
- **Queue routing MUST be `OnyxCeleryQueues.PRIMARY`.** The prod fleet (confirmed via `heroku ps`: `web=4 docfetching=2 docprocessing=2 beat=1 light=1 primary=1`) has **no `monitoring` worker**. Only the `primary` worker consumes the `celery` queue and imports the `shared` task module. Routing the guardrail to `MONITORING` would make it a dead task in prod.
- **New env var:** `POSTGRES_CONNECTION_WARN_THRESHOLD`, integer, **default 32** (= 80% of 40).
- **Log line is greppable and identical in both cases:** `db_connection_pressure count=NN threshold=NN`. Level is `WARNING` when `count > threshold`, otherwise `INFO` (strictly greater — at the threshold it is still `INFO`).
- **Tracing: none.** This is not an LLM/embedding/rerank call — do **not** open an `LLMFlow` span. Standard task logging only.
- **`@shared_task`, never `@celery_app.task`.** Every beat entry carries an explicit `expires=` (`BEAT_EXPIRES_DEFAULT`).
- **All DB queries live under `backend/onyx/db/`.** The `pg_stat_activity` query goes in a `db/` module; the task calls it — the task never inlines SQL.
- **Strict types everywhere** (basedpyright via `uv run ty check`); annotate every parameter and return. Lint/format with `uv run ruff check --fix && uv run ruff format` (ruff pinned 0.12.0).
- **Workers do not auto-reload.** After editing task/beat code, the `primary` and `beat` dynos/processes must be restarted to pick it up (operational note for Task 4; in local dev, ask the user to restart the worker).

---

## File Structure

| File | Status | Responsibility |
| --- | --- | --- |
| `backend/onyx/db/connection_stats.py` | Create | `get_role_connection_count(session)` (the `pg_stat_activity` query) + pure `evaluate_connection_pressure(count, threshold)` + `ConnectionPressureResult`. |
| `backend/tests/unit/onyx/db/test_connection_stats.py` | Create | Unit tests for the pure `evaluate_connection_pressure` helper (no DB, no services). |
| `backend/tests/external_dependency_unit/db/test_connection_stats.py` | Create | Real-Postgres test of `get_role_connection_count` + an eager smoke test of the task. |
| `backend/onyx/configs/app_configs.py` | Modify | Add `POSTGRES_CONNECTION_WARN_THRESHOLD` (default 32) in the Postgres pool block. |
| `backend/onyx/configs/constants.py` | Modify | Add `OnyxCeleryTask.MONITOR_DB_CONNECTION_PRESSURE`. |
| `backend/onyx/background/celery/tasks/shared/tasks.py` | Modify | Add the `monitor_db_connection_pressure` `@shared_task` (thin shell). |
| `backend/onyx/background/celery/tasks/beat_schedule.py` | Modify | Register the task: one system-wide `beat_cloud_tasks` entry + one self-hosted entry, both → `PRIMARY`, 60s. |
| `backend/tests/unit/onyx/background/celery/tasks/test_connection_pressure_beat.py` | Create | Unit tests asserting the beat registration (queue, cadence, expires). |
| `docs/runbooks/connection-cap-preboot.md` | Create | The durable standing-fix runbook (why preboot is OFF, the guardrail, env var, verification, rollback, escalation). |
| `docs/runbooks/pgbouncer-rollout.md` | Modify | Add a "parked" banner at the top pointing to the new runbook. |

**Deviation from spec, intentional:** the spec says document the fix "In the runbook and `CONTRIBUTING`/deploy notes." `CONTRIBUTING.md` is a local-dev contributor guide with no production-deploy/Heroku section (its only deploy content is local `docker_compose` startup). Putting a Heroku-preboot operational note there would be out of place. The durable, discoverable home is the dedicated runbook created in Task 3, which the parked PgBouncer runbook and the memory entries both link to. `CONTRIBUTING.md` is therefore left untouched.

---

## Task 1: Connection-stats module — query + pure pressure-evaluation helper

**Files:**
- Create: `backend/onyx/db/connection_stats.py`
- Test: `backend/tests/unit/onyx/db/test_connection_stats.py`
- Test: `backend/tests/external_dependency_unit/db/test_connection_stats.py`

**Interfaces:**
- Consumes: nothing (foundation task).
- Produces (later tasks rely on these exact names/types):
  - `class ConnectionPressureResult(NamedTuple)` with fields `count: int`, `threshold: int`, `is_warning: bool`, `message: str`.
  - `def evaluate_connection_pressure(count: int, threshold: int) -> ConnectionPressureResult` — pure; `is_warning = count > threshold`; `message = f"db_connection_pressure count={count} threshold={threshold}"`.
  - `def get_role_connection_count(db_session: Session) -> int` — runs the `pg_stat_activity` count for `current_user`.

- [ ] **Step 1: Write the failing unit test**

Create `backend/tests/unit/onyx/db/test_connection_stats.py`:

```python
from onyx.db.connection_stats import ConnectionPressureResult
from onyx.db.connection_stats import evaluate_connection_pressure


def test_below_threshold_is_info() -> None:
    result = evaluate_connection_pressure(count=10, threshold=32)
    assert result == ConnectionPressureResult(
        count=10,
        threshold=32,
        is_warning=False,
        message="db_connection_pressure count=10 threshold=32",
    )


def test_at_threshold_is_not_warning() -> None:
    # Spec: WARNING only when count > threshold. Equal is still INFO.
    result = evaluate_connection_pressure(count=32, threshold=32)
    assert result.is_warning is False


def test_above_threshold_is_warning() -> None:
    result = evaluate_connection_pressure(count=33, threshold=32)
    assert result.is_warning is True
    assert result.message == "db_connection_pressure count=33 threshold=32"
```

- [ ] **Step 2: Run the unit test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/db/test_connection_stats.py -xv`
Expected: FAIL — `ModuleNotFoundError: No module named 'onyx.db.connection_stats'`.

- [ ] **Step 3: Create the module with the minimal implementation**

Create `backend/onyx/db/connection_stats.py`:

```python
from typing import NamedTuple

from sqlalchemy import text
from sqlalchemy.orm import Session


class ConnectionPressureResult(NamedTuple):
    count: int
    threshold: int
    is_warning: bool
    message: str


def get_role_connection_count(db_session: Session) -> int:
    """Count live backend connections held by the current Postgres role.

    Filters `pg_stat_activity` to `current_user` (the connected role), which on
    the capped Heroku role reflects usage against the 40-connection cap. The
    count includes the ~1 transient connection running this query itself.
    """
    return int(
        db_session.execute(
            text("SELECT count(*) FROM pg_stat_activity WHERE usename = current_user")
        ).scalar_one()
    )


def evaluate_connection_pressure(count: int, threshold: int) -> ConnectionPressureResult:
    """Pure decision: is the role connection count over the warn threshold?

    Emits the same greppable message in both cases; only the intended log level
    differs (WARNING when strictly over threshold, INFO otherwise).
    """
    return ConnectionPressureResult(
        count=count,
        threshold=threshold,
        is_warning=count > threshold,
        message=f"db_connection_pressure count={count} threshold={threshold}",
    )
```

- [ ] **Step 4: Run the unit test to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/db/test_connection_stats.py -xv`
Expected: PASS (3 passed).

- [ ] **Step 5: Write the external-dependency-unit test (real Postgres)**

Create `backend/tests/external_dependency_unit/db/test_connection_stats.py`:

```python
from onyx.db.connection_stats import get_role_connection_count
from onyx.db.engine.sql_engine import get_session_with_shared_schema


def test_get_role_connection_count_is_positive_int() -> None:
    # Proves the pg_stat_activity SQL runs against a real role and returns a
    # sane value — at minimum this test's own connection is counted.
    with get_session_with_shared_schema() as db_session:
        count = get_role_connection_count(db_session)
    assert isinstance(count, int)
    assert count >= 1
```

- [ ] **Step 6: Run the external-dependency-unit test**

Run: `python -m dotenv -f .vscode/.env run -- pytest backend/tests/external_dependency_unit/db/test_connection_stats.py -xv`
Expected: PASS (requires local Postgres up via `deployment/docker_compose/`; the venv must be active — `source .venv/bin/activate`).

- [ ] **Step 7: Type-check and lint**

Run: `uv run ty check backend/onyx/db/connection_stats.py && uv run ruff check --fix backend/onyx/db/connection_stats.py && uv run ruff format backend/onyx/db/connection_stats.py`
Expected: no type errors; ruff clean.

- [ ] **Step 8: Commit**

```bash
git add backend/onyx/db/connection_stats.py \
        backend/tests/unit/onyx/db/test_connection_stats.py \
        backend/tests/external_dependency_unit/db/test_connection_stats.py
git commit -m "feat(db): role connection-count query + pressure-evaluation helper"
```

---

## Task 2: Env var, Celery task, and beat registration

**Files:**
- Modify: `backend/onyx/configs/app_configs.py` (after the `POSTGRES_POOL_TIMEOUT` block, ~line 561)
- Modify: `backend/onyx/configs/constants.py` (`OnyxCeleryTask`, after `CELERY_BEAT_HEARTBEAT`, ~line 603)
- Modify: `backend/onyx/background/celery/tasks/shared/tasks.py` (imports + new task)
- Modify: `backend/onyx/background/celery/tasks/beat_schedule.py` (two new entries)
- Test: `backend/tests/unit/onyx/background/celery/tasks/test_connection_pressure_beat.py`
- Test (extend): `backend/tests/external_dependency_unit/db/test_connection_stats.py`

**Interfaces:**
- Consumes (from Task 1): `get_role_connection_count(db_session: Session) -> int`, `evaluate_connection_pressure(count: int, threshold: int) -> ConnectionPressureResult`.
- Produces: `OnyxCeleryTask.MONITOR_DB_CONNECTION_PRESSURE == "monitor_db_connection_pressure"`; the `monitor_db_connection_pressure` `@shared_task`; beat entries named `cloud_monitor-db-connection-pressure` (in `beat_cloud_tasks`) and `monitor-db-connection-pressure` (in the self-hosted `tasks_to_schedule`).

- [ ] **Step 1: Write the failing beat-schedule unit test**

Create `backend/tests/unit/onyx/background/celery/tasks/test_connection_pressure_beat.py`:

```python
from datetime import timedelta

from onyx.background.celery.tasks import beat_schedule
from onyx.configs.constants import ONYX_CLOUD_CELERY_TASK_PREFIX
from onyx.configs.constants import OnyxCeleryQueues
from onyx.configs.constants import OnyxCeleryTask
from shared_configs.configs import MULTI_TENANT


def _cloud_entry() -> dict:
    name = f"{ONYX_CLOUD_CELERY_TASK_PREFIX}_monitor-db-connection-pressure"
    matches = [t for t in beat_schedule.beat_cloud_tasks if t["name"] == name]
    assert len(matches) == 1, "exactly one connection-pressure cloud entry expected"
    return matches[0]


def test_cloud_entry_runs_every_60s() -> None:
    entry = _cloud_entry()
    assert entry["task"] == OnyxCeleryTask.MONITOR_DB_CONNECTION_PRESSURE
    # beat_cloud_tasks get NO cloud multiplier, so 60s stays 60s — matches spec.
    assert entry["schedule"] == timedelta(seconds=60)


def test_cloud_entry_routes_to_primary_not_monitoring() -> None:
    # Prod has no monitoring worker; primary consumes the celery queue and
    # imports the shared task module. MONITORING would never run.
    entry = _cloud_entry()
    assert entry["options"]["queue"] == OnyxCeleryQueues.PRIMARY


def test_cloud_entry_sets_expires() -> None:
    entry = _cloud_entry()
    assert entry["options"]["expires"] == beat_schedule.BEAT_EXPIRES_DEFAULT


def test_self_hosted_entry_present_when_not_multi_tenant() -> None:
    if MULTI_TENANT:
        return  # self-hosted schedule is empty under MT; cloud entry covers it.
    names = [t["name"] for t in beat_schedule.get_tasks_to_schedule()]
    assert "monitor-db-connection-pressure" in names
```

- [ ] **Step 2: Run the beat test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/background/celery/tasks/test_connection_pressure_beat.py -xv`
Expected: FAIL — `AttributeError: ... MONITOR_DB_CONNECTION_PRESSURE` (constant missing) or assertion error (entry missing).

- [ ] **Step 3: Add the task-name constant**

In `backend/onyx/configs/constants.py`, in `class OnyxCeleryTask`, add the line immediately after `CELERY_BEAT_HEARTBEAT = "celery_beat_heartbeat"`:

```python
    MONITOR_DB_CONNECTION_PRESSURE = "monitor_db_connection_pressure"
```

Resulting block:

```python
    MONITOR_BACKGROUND_PROCESSES = "monitor_background_processes"
    MONITOR_CELERY_QUEUES = "monitor_celery_queues"
    MONITOR_PROCESS_MEMORY = "monitor_process_memory"
    CELERY_BEAT_HEARTBEAT = "celery_beat_heartbeat"
    MONITOR_DB_CONNECTION_PRESSURE = "monitor_db_connection_pressure"
```

- [ ] **Step 4: Add the env var**

In `backend/onyx/configs/app_configs.py`, insert immediately after the `POSTGRES_POOL_TIMEOUT` try/except block (the line `    POSTGRES_POOL_TIMEOUT = POSTGRES_POOL_TIMEOUT_DEFAULT`) and before the `# TCP keepalive settings ...` comment:

```python

# WARNING threshold for the connection-pressure guardrail beat task. When the
# role's live connection count exceeds this, the task logs at WARNING instead of
# INFO. Default 32 = 80% of the essential-2 40-connection role cap. Raise per-env
# via POSTGRES_CONNECTION_WARN_THRESHOLD if the role cap changes.
POSTGRES_CONNECTION_WARN_THRESHOLD_DEFAULT = 32
try:
    POSTGRES_CONNECTION_WARN_THRESHOLD = int(
        os.environ.get(
            "POSTGRES_CONNECTION_WARN_THRESHOLD",
            POSTGRES_CONNECTION_WARN_THRESHOLD_DEFAULT,
        )
    )
except ValueError:
    POSTGRES_CONNECTION_WARN_THRESHOLD = POSTGRES_CONNECTION_WARN_THRESHOLD_DEFAULT
```

- [ ] **Step 5: Add the Celery task**

In `backend/onyx/background/celery/tasks/shared/tasks.py`, add these imports alongside the existing imports (the file already imports `shared_task`, `Task`, `task_logger`, and `OnyxCeleryTask`; it imports `get_session_with_current_tenant` from `sql_engine` — add `get_session_with_shared_schema` to that same import group):

```python
from onyx.configs.app_configs import POSTGRES_CONNECTION_WARN_THRESHOLD
from onyx.db.connection_stats import evaluate_connection_pressure
from onyx.db.connection_stats import get_role_connection_count
from onyx.db.engine.sql_engine import get_session_with_shared_schema
```

Then append this task at the end of the file:

```python
@shared_task(
    name=OnyxCeleryTask.MONITOR_DB_CONNECTION_PRESSURE,
    ignore_result=True,
    bind=True,
)
def monitor_db_connection_pressure(self: Task) -> None:
    """Connection-cap early-warning guardrail.

    Logs the role's live Postgres connection count once per run. On the capped
    Heroku role this surfaces connection pressure before it turns into a deploy
    stampede (`too many connections for role`). Uses the shared-schema session
    because the count is role-global, not tenant-scoped. System-wide task: not
    fanned out per tenant. See
    docs/superpowers/specs/2026-06-23-connection-cap-disable-preboot-design.md.
    """
    with get_session_with_shared_schema() as db_session:
        count = get_role_connection_count(db_session)

    result = evaluate_connection_pressure(count, POSTGRES_CONNECTION_WARN_THRESHOLD)
    if result.is_warning:
        task_logger.warning(result.message)
    else:
        task_logger.info(result.message)
```

- [ ] **Step 6: Register the system-wide cloud beat entry**

In `backend/onyx/background/celery/tasks/beat_schedule.py`, append this dict to the `beat_cloud_tasks` list — after the `cloud_monitor-celery-pidbox` entry, before the closing `]`:

```python
    {
        # Connection-pressure guardrail. System-wide (role-global count), so it
        # lives here, not in beat_task_templates — no per-tenant fan-out, and
        # cloud entries get NO multiplier so the 60s cadence is preserved.
        # Routed to PRIMARY (not MONITORING): the prod fleet has no monitoring
        # worker; the primary worker consumes `celery` and imports shared.tasks.
        "name": f"{ONYX_CLOUD_CELERY_TASK_PREFIX}_monitor-db-connection-pressure",
        "task": OnyxCeleryTask.MONITOR_DB_CONNECTION_PRESSURE,
        "schedule": timedelta(seconds=60),
        "options": {
            "queue": OnyxCeleryQueues.PRIMARY,
            "priority": OnyxCeleryPriority.LOW,
            "expires": BEAT_EXPIRES_DEFAULT,
        },
    },
```

- [ ] **Step 7: Register the self-hosted beat entry**

In the same file, inside the `if not MULTI_TENANT:` block, append this dict to the `tasks_to_schedule.extend([...])` list — after the `celery-beat-heartbeat` entry, before the closing `]`:

```python
            {
                "name": "monitor-db-connection-pressure",
                "task": OnyxCeleryTask.MONITOR_DB_CONNECTION_PRESSURE,
                "schedule": timedelta(seconds=60),
                "options": {
                    "priority": OnyxCeleryPriority.LOW,
                    "expires": BEAT_EXPIRES_DEFAULT,
                    "queue": OnyxCeleryQueues.PRIMARY,
                },
            },
```

- [ ] **Step 8: Run the beat test to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/background/celery/tasks/test_connection_pressure_beat.py -xv`
Expected: PASS (4 passed; the self-hosted assertion runs when `MULTI_TENANT` is unset, which is the default in unit runs).

- [ ] **Step 9: Add the eager task smoke test (real Postgres)**

Append to `backend/tests/external_dependency_unit/db/test_connection_stats.py`:

```python
from onyx.background.celery.tasks.shared.tasks import monitor_db_connection_pressure


def test_monitor_task_runs_without_error() -> None:
    # `.apply()` runs the task body synchronously in-process (no broker), which
    # exercises the full wiring: shared-schema session -> query -> evaluate ->
    # log. Asserting success proves the task does not raise against a real DB.
    result = monitor_db_connection_pressure.apply()
    assert result.successful()
```

- [ ] **Step 10: Run the external-dependency smoke test**

Run: `python -m dotenv -f .vscode/.env run -- pytest backend/tests/external_dependency_unit/db/test_connection_stats.py -xv`
Expected: PASS (2 tests: the count test from Task 1 + the task smoke test).

- [ ] **Step 11: Type-check and lint the changed files**

Run:
```bash
uv run ty check backend/onyx/configs/app_configs.py backend/onyx/configs/constants.py backend/onyx/background/celery/tasks/shared/tasks.py backend/onyx/background/celery/tasks/beat_schedule.py
uv run ruff check --fix backend/onyx/ && uv run ruff format backend/onyx/
```
Expected: no type errors; ruff clean.

- [ ] **Step 12: Commit**

```bash
git add backend/onyx/configs/app_configs.py \
        backend/onyx/configs/constants.py \
        backend/onyx/background/celery/tasks/shared/tasks.py \
        backend/onyx/background/celery/tasks/beat_schedule.py \
        backend/tests/unit/onyx/background/celery/tasks/test_connection_pressure_beat.py \
        backend/tests/external_dependency_unit/db/test_connection_stats.py
git commit -m "feat(celery): connection-pressure guardrail beat task (primary queue, 60s)"
```

---

## Task 3: Standing-fix runbook + park-PgBouncer banner

**Files:**
- Create: `docs/runbooks/connection-cap-preboot.md`
- Modify: `docs/runbooks/pgbouncer-rollout.md` (banner at the very top)

**Interfaces:**
- Consumes: nothing (documentation).
- Produces: the durable operational record the spec's "Housekeeping" section requires.

- [ ] **Step 1: Create the standing-fix runbook**

Create `docs/runbooks/connection-cap-preboot.md`:

```markdown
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

A Celery beat task (`monitor_db_connection_pressure`) runs every 60s on the
`primary` worker and logs:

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
```

- [ ] **Step 2: Add the parked banner to the PgBouncer runbook**

In `docs/runbooks/pgbouncer-rollout.md`, insert this block immediately after the H1 title line (`# PgBouncer B-lite — rollout & rollback runbook`) and its blank line, before `App: skilllayer-onyx-api ...`:

```markdown
> **⚠️ PARKED (2026-06-23).** PgBouncer is **not** the chosen connection-cap
> fix. It failed twice in prod (v273 logout loop; v279 `pool_size=2` web
> starvation). The standing fix is **preboot OFF on direct connections** — see
> [`connection-cap-preboot.md`](./connection-cap-preboot.md). Re-enabling
> PgBouncer requires (a) per-process pool sizing **and** (b) preboot staying
> off, **plus** a concurrency load-test on staging — not a flag flip. The code
> is left in place (a proven no-op while `PGBOUNCER_ENABLED` is unset); do not
> delete it yet.

```

- [ ] **Step 3: Verify the new doc links resolve**

Run: `ls docs/runbooks/connection-cap-preboot.md docs/runbooks/pgbouncer-rollout.md`
Expected: both files listed. Confirm the relative link `./connection-cap-preboot.md` in `pgbouncer-rollout.md` points at the created file (same directory).

- [ ] **Step 4: Commit**

```bash
git add docs/runbooks/connection-cap-preboot.md docs/runbooks/pgbouncer-rollout.md
git commit -m "docs(runbooks): standing connection-cap fix (preboot off); park pgbouncer"
```

---

## Task 4: Operational rollout (manual, human-gated)

> **This task changes production and is NOT auto-runnable.** It has no code and
> no TDD cycle. A human operator runs it in a **low-traffic window**. The code
> from Tasks 1–3 should be merged and deployed **first** (so the guardrail is
> live to observe the toggle), then the preboot toggle is performed.

**Files:** none (Heroku app-feature flag + assistant memory).

- [ ] **Step 1: Ship and deploy Tasks 1–3**

Open the PR (`.github/scripts/check-pr-quality.sh` first; conventional-commit title, e.g. `feat(db): connection-cap guardrail + standing preboot-off runbook`), land it, and let the `primary` + `beat` workers restart on deploy so the guardrail task is registered and scheduled. Confirm in logs that `db_connection_pressure count=...` INFO lines appear ~once per minute before proceeding.

- [ ] **Step 2: Open streaming observability**

In two terminals:
```sh
heroku logs -t -a skilllayer-onyx-api | grep -E "db_connection_pressure|crashed|TooManyConnections"
heroku pg:info -a skilllayer-onyx-api
```

- [ ] **Step 3: Disable preboot (the core fix)**

```sh
heroku features:disable preboot -a skilllayer-onyx-api
```

This removes the web 4→8 deploy overlap. No code change; durability is via the runbook from Task 3.

- [ ] **Step 4: Trigger one release and run the acceptance test**

Deploy an empty commit (or rely on the Task 1–3 deploy if not yet shipped) and confirm all five (from the spec / the new runbook):

1. Connection count stays **< 40** throughout (`pg:info` / guardrail log).
2. **Zero** web dyno crashes (`heroku ps -a skilllayer-onyx-api` — no `crashed`).
3. Alembic release command promotes (no `TooManyConnectionsError`).
4. `/me` → 200 (authenticated); `/health` → 200.
5. Guardrail emits INFO `db_connection_pressure` and does **not** sustain WARNING.

Rollback if any check fails: `heroku features:enable preboot -a skilllayer-onyx-api`.

- [ ] **Step 5: Update assistant memory (operator housekeeping)**

Record the permanent state so future sessions don't re-litigate it. Update these memory files under `/Users/nirmit/.claude/projects/-Users-nirmit-Codebases-skiLLLayer-onyx/memory/`:

- `pgbouncer-blite.md` — note PgBouncer parked; **preboot OFF is the permanent connection-cap fix** (this spec), guardrail beat task added.
- `heroku-deploy-connection-cap.md` — record preboot-off as the standing fix + the `monitor_db_connection_pressure` guardrail + `POSTGRES_CONNECTION_WARN_THRESHOLD` (default 32); link `[[pgbouncer-blite]]`.

(These are assistant memory, not repo files — no commit.)

---

## Self-Review

**1. Spec coverage** (each spec section → task):
- "The change (core fix)" `heroku features:disable preboot` → Task 4 Step 3. ✓
- "Guardrail: connection-pressure early warning" (registration in `beat_schedule.py`; 60s; lightweight queue; `get_session_with_shared_schema()`; the exact `pg_stat_activity` SQL; INFO/WARNING at threshold; new env var default 32; greppable `db_connection_pressure count=NN threshold=NN`; no tracing) → Tasks 1 + 2. ✓ Queue routing resolved to `PRIMARY` (the spec deferred "exact queue routing" to the plan; resolved via the confirmed prod fleet having no monitoring worker).
- "Connection budget" / "Pools stay as-is" → Global Constraints (no pool resizing). ✓
- "Verification (acceptance test)" 5 points → Task 4 Step 4 + duplicated into the runbook. ✓
- "Housekeeping": park PgBouncer note → Task 3 Step 2; document standing fix → Task 3 Step 1; update memory → Task 4 Step 5. ✓ (CONTRIBUTING edit intentionally replaced by the dedicated runbook — see File Structure note.)
- "Rollback" → Task 3 runbook + Task 4 Step 4. ✓

**2. Placeholder scan:** No TBD/TODO/"add error handling"/"write tests for the above". Every code step shows complete code; every test step shows the assertions. ✓

**3. Type consistency:** `ConnectionPressureResult(count, threshold, is_warning, message)`, `evaluate_connection_pressure(count, threshold)`, and `get_role_connection_count(db_session)` are defined in Task 1 and consumed with the same names/signatures in Task 2's task body and tests. `OnyxCeleryTask.MONITOR_DB_CONNECTION_PRESSURE` and the beat entry names (`cloud_monitor-db-connection-pressure`, `monitor-db-connection-pressure`) match between the task, the beat entries, and the beat test. `POSTGRES_CONNECTION_WARN_THRESHOLD` matches between app_configs and the task import. ✓

**Risk notes for the executor:**
- The `primary` worker imports `onyx.background.celery.tasks.shared` via `autodiscover_tasks` (`apps/primary.py`), so the `@shared_task` registers there. If an EE overlay of the primary app narrows that list, confirm `shared` is still discovered. The `light` worker also imports `shared` and will register the task, but only `primary` consumes the `celery` queue, so there is no double-execution.
- `result.scalar_one()` is wrapped in `int(...)` to satisfy strict typing and guard against a driver returning a non-int.
- The self-hosted beat assertion in the unit test is guarded by `MULTI_TENANT`; under MT the self-hosted schedule is empty by design and the cloud entry test carries the coverage.
```
