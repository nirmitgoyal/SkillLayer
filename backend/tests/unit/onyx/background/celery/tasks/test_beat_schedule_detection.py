from __future__ import annotations

from datetime import timedelta

from onyx.background.celery.tasks import beat_schedule
from onyx.configs.constants import OnyxCeleryTask


def _detection_template() -> dict:
    matches = [
        t
        for t in beat_schedule.beat_task_templates
        if t["name"] == "check-for-trust-packet-detection"
    ]
    assert len(matches) == 1, "exactly one detection beat template expected"
    return matches[0]


def test_detection_template_runs_hourly() -> None:
    template = _detection_template()
    assert template["task"] == OnyxCeleryTask.CHECK_FOR_TRUST_PACKET_DETECTION
    assert template["schedule"] == timedelta(hours=1)


def test_detection_template_sets_expires() -> None:
    # SCHED-01 / acceptance #3: every enqueue must carry expires=.
    template = _detection_template()
    assert template["options"]["expires"] == beat_schedule.BEAT_EXPIRES_DEFAULT


def test_detection_template_is_vector_db_gated() -> None:
    # Detection reads indexed evidence; drop it when the vector DB is disabled.
    assert (
        "check-for-trust-packet-detection" in beat_schedule._VECTOR_DB_BEAT_TASK_NAMES
    )
