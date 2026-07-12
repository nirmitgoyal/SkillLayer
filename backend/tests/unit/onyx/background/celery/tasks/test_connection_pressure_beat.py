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
    assert entry["task"] == OnyxCeleryTask.CLOUD_MONITOR_DB_CONNECTION_PRESSURE
    # beat_cloud_tasks get NO cloud multiplier, so 60s stays 60s — matches spec.
    assert entry["schedule"] == timedelta(seconds=60)


def test_task_name_is_cloud_prefixed() -> None:
    # Regression guard: the registered task name MUST start with the cloud
    # prefix so app_base.task_postrun treats it as a tenant-less cloud task and
    # skips the per-tenant kwargs lookup. Without the prefix the task still runs
    # but logs a spurious "missing kwargs" ERROR every 60s (prod regression,
    # 2026-06-23). Same convention as CLOUD_MONITOR_ALEMBIC.
    assert OnyxCeleryTask.CLOUD_MONITOR_DB_CONNECTION_PRESSURE.startswith(
        ONYX_CLOUD_CELERY_TASK_PREFIX
    )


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
