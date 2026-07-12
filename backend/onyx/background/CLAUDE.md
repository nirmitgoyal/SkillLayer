# backend/onyx/background/

Celery worker fleet. **9 workers**, each on its own queue(s), all sharing the
same Redis broker. Plus a fallback in-memory poller for installs that don't
run Celery.

## Workers (defined in `celery/apps/`)

| Worker | Queue(s) | What it does |
|---|---|---|
| `primary` | `celery` | Default sync tasks — connector deletion, vespa sync, LLM provider updates, user-file sync, periodic checks. |
| `light` | `vespa_metadata_sync`, `connector_deletion`, `doc_permissions_upsert`, `checkpoint_cleanup`, `index_attempt_cleanup`, `opensearch_migration` | High-frequency lightweight ops. |
| `heavy` | `connector_pruning`, `connector_doc_permissions_sync`, `connector_external_group_sync`, `csv_generation`, `sandbox` | Long-running / resource-heavy ops (4-thread concurrency). |
| `docfetching` | `connector_doc_fetching` | Runs connectors' `poll_source` / `load_from_state`; emits batches. |
| `docprocessing` | `docprocessing` | Chunks + embeds + indexes the batches `docfetching` produced. |
| `monitoring` | `monitoring` | Health checks, queue depth, memory, cloud-specific monitoring. Single thread. |
| `user_file_processing` | `user_file_processing`, `user_file_project_sync`, `user_file_delete` | User-uploaded files. |
| `scheduled_tasks` | `scheduled_tasks` | Scheduled craft / one-off background runs. |
| `beat` | — | Scheduler. Uses `DynamicTenantScheduler` for multi-tenant fanout. |

Worker entry: `onyx.background.celery.versioned_apps.<worker>` → routed
through `fetch_versioned_implementation` so EE can swap any worker app.
Supervisor config: `backend/supervisord.conf`.

## Defining a task — the rules

Tasks live in `backend/onyx/background/celery/tasks/<area>/`. EE-only tasks
in `backend/ee/onyx/background/celery/tasks/<area>/`.

```python
from celery import shared_task

@shared_task(
    name="my_task",
    bind=True,
    soft_time_limit=None,   # see "Time limits" below
)
def my_task(self, ...) -> ...:
    ...
```

Non-negotiables:

1. **Use `@shared_task`, never `@celery_app.task`.** `@celery_app` couples the
   task to a specific app instance and breaks the versioned-apps pattern.
2. **Always pass `expires=` when enqueuing.** Unbounded queue growth is one
   of the few production-fatal mistakes in this codebase.
   ```python
   my_task.apply_async(args=[...], expires=300, queue="celery")
   ```
   The same rule applies inside the beat schedule — every entry has an
   `expires` (often `BEAT_EXPIRES_DEFAULT`).
3. **Place tasks under the right area in `celery/tasks/`** so the right
   worker picks them up; the worker imports its area at startup.

## Queue routing — pick the right queue

- **Default sync work** → no queue arg (lands in `celery`, picked up by
  `primary`).
- **Sub-second / high-rate op** → `light`'s queue list. Don't park anything
  long-running here.
- **Minutes-long op** → `heavy`'s queue list.
- **Document pipeline** → `connector_doc_fetching` (fetch) → `docprocessing`
  (process). Don't mix them.
- **Monitoring / metrics** → `monitoring`.

If you need a brand-new queue, also update the worker that consumes it
(`celery/apps/<worker>.py`) and `supervisord.conf`.

## Beat schedule

`backend/onyx/background/celery/tasks/beat_schedule.py`. Each entry is a
dict with `task`, `schedule`, `options.queue`, `options.expires`. Indexing
checks fire every 15s; sync checks every 20s; monitoring tasks every 5m;
cleanup tasks hourly.

When adding a periodic task:

1. Define it in `celery/tasks/<area>/`.
2. Add a `BEAT_<NAME>` block to `beat_schedule.py` with an explicit
   `expires` and the right `queue`.
3. For multi-tenant fanout, the `DynamicTenantScheduler` clones the entry
   per tenant — your task receives the tenant id via context, not arg.

## Time limits

All workers use **thread pools**, not subprocess pools. Celery's
`time_limit` / `soft_time_limit` flags are **silently disabled** under
threads. If you need a timeout, implement it inside the task — e.g. wrap
the network call in `concurrent.futures` with a timeout, or use the
underlying client's timeout arg.

## Tenant awareness

The beat scheduler resolves tenant per task and injects the tenant id into
the task's call context. Inside a task, `get_current_tenant_id()` from
`shared_configs.contextvars` returns it. DB sessions opened inside the task
must use `get_session_with_current_tenant()` so they're scoped correctly —
see `backend/onyx/db/CLAUDE.md`.

## Restarting workers

There is **no auto-reload on code change**. After editing a task or worker
config, ask the user to restart that worker — Claude can't restart
supervisor itself in dev.

## Fallback poller

`onyx/background/periodic_poller.py` is a daemon-thread fallback that runs
periodic tasks in-process when Celery is disabled (`CELERY_BROKER=` empty).
Useful for tiny deploys and tests. Don't add a task that *only* works under
Celery — the poller path needs to behave the same.

## Tests

```bash
# Unit (mocks Celery, fast)
uv run pytest backend/tests/unit/onyx/background -xv

# External-dependency unit (real Redis + Postgres; one task at a time)
python -m dotenv -f .vscode/.env run -- pytest backend/tests/external_dependency_unit/background

# Integration (full deployment incl. workers)
python -m dotenv -f .vscode/.env run -- pytest backend/tests/integration -k background
```
