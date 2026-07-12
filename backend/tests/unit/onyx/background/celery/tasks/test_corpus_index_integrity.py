from datetime import timedelta

from onyx.background.celery.tasks import beat_schedule
from onyx.background.celery.tasks.monitoring.corpus_index_integrity import (
    is_corpus_index_divergent,
)
from onyx.configs.constants import OnyxCeleryQueues
from onyx.configs.constants import OnyxCeleryTask
from shared_configs.configs import MULTI_TENANT

FLOOR = 10
LOW_RATIO = 0.01


def test_healthy_full_index_does_not_alarm() -> None:
    assert is_corpus_index_divergent(242, 240, True, FLOOR, LOW_RATIO) is False


def test_catastrophic_empty_index_alarms() -> None:
    assert is_corpus_index_divergent(242, 0, True, FLOOR, LOW_RATIO) is True


def test_count_error_never_alarms() -> None:
    # actual=0 but the index count failed -> conservative: no alarm.
    assert is_corpus_index_divergent(242, 0, False, FLOOR, LOW_RATIO) is False


def test_empty_tenant_does_not_alarm() -> None:
    assert is_corpus_index_divergent(0, 0, True, FLOOR, LOW_RATIO) is False


def test_below_floor_does_not_alarm() -> None:
    assert is_corpus_index_divergent(5, 0, True, FLOOR, LOW_RATIO) is False


def test_partial_index_does_not_alarm() -> None:
    assert is_corpus_index_divergent(242, 120, True, FLOOR, LOW_RATIO) is False


def _template() -> dict:
    matches = [
        t
        for t in beat_schedule.beat_task_templates
        if t["name"] == "monitor-corpus-index-integrity"
    ]
    assert len(matches) == 1, "exactly one corpus-integrity template expected"
    return matches[0]


def test_template_uses_the_corpus_integrity_task() -> None:
    assert _template()["task"] == OnyxCeleryTask.MONITOR_CORPUS_INDEX_INTEGRITY


def test_template_runs_hourly() -> None:
    assert _template()["schedule"] == timedelta(hours=1)


def test_template_routes_to_primary_not_monitoring() -> None:
    # Regression guard for the routing decision: prod runs no monitoring dyno,
    # so a MONITORING-queued guardrail would never fire. PRIMARY is consumed by
    # the primary worker, which imports the monitoring task module.
    assert _template()["options"]["queue"] == OnyxCeleryQueues.PRIMARY


def test_template_sets_expires() -> None:
    assert _template()["options"]["expires"] == beat_schedule.BEAT_EXPIRES_DEFAULT


def test_template_present_in_self_hosted_schedule() -> None:
    if MULTI_TENANT:
        return  # self-hosted schedule is empty under MT; cloud fan-out covers it.
    names = [t["name"] for t in beat_schedule.get_tasks_to_schedule()]
    assert "monitor-corpus-index-integrity" in names
