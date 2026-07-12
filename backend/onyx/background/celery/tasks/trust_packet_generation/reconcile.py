"""Re-enqueue wedged trust-packet generation runs (lost-publish recovery).

``create_generation_run`` commits a run row as ``queued`` *before*
``bridge_candidate_to_generation`` publishes the Celery message. If that publish
fails or the message is lost/expires before a worker claims it, the row sits
``queued`` forever — beat only schedules detection/drift/retention, so nothing
re-drives a queued run. This per-tenant sweep re-enqueues queued runs that were
never claimed, recovering them on the next cycle. Idempotent:
``claim_generation_run`` blocks a double-run, so a re-enqueue that races a
late-arriving original message is a no-op.
"""

from __future__ import annotations

from datetime import datetime
from datetime import timedelta
from datetime import UTC

from celery import shared_task
from celery import Task

from onyx.background.celery.apps.app_base import task_logger
from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    enqueue_trust_packet_generation,
)
from onyx.configs.constants import OnyxCeleryTask
from onyx.db.engine.sql_engine import get_session_with_current_tenant
from onyx.db.trust_packet_generation import list_stale_queued_generation_runs
from shared_configs.contextvars import get_current_tenant_id

__all__ = ["run_trust_packet_generation_reconcile"]

# A freshly-created run is claimed within seconds; only re-drive a queued run
# once it has clearly outlived a normal publish -> claim. Comfortably above
# normal claim latency, below the message ``expires`` (15 min).
TRUST_PACKET_GENERATION_RECONCILE_MIN_AGE_SECONDS = 5 * 60


@shared_task(
    name=OnyxCeleryTask.CHECK_FOR_TRUST_PACKET_GENERATION_RECONCILE,
    ignore_result=True,
    bind=True,
    acks_late=False,
    track_started=True,
)
def run_trust_packet_generation_reconcile(
    self: Task,
    *,
    tenant_id: str | None = None,
    min_age_seconds: int = TRUST_PACKET_GENERATION_RECONCILE_MIN_AGE_SECONDS,
) -> None:
    """Re-enqueue this tenant's wedged ``queued`` generation runs (committed but
    never published/claimed). Isolated so a failure never affects the detection /
    auto-PR cycles, and resilient per-run so one bad re-enqueue does not starve
    the rest of the backlog."""
    resolved_tenant = tenant_id or get_current_tenant_id()
    try:
        with get_session_with_current_tenant() as db_session:
            cutoff = datetime.now(UTC) - timedelta(seconds=min_age_seconds)
            run_ids = [
                row.id
                for row in list_stale_queued_generation_runs(
                    db_session, older_than=cutoff
                )
            ]

        recovered = 0
        for run_id in run_ids:
            try:
                enqueue_trust_packet_generation(
                    app=self.app,
                    run_id=run_id,
                    tenant_id=resolved_tenant,
                )
                recovered += 1
            except Exception:
                task_logger.exception(
                    "Trust packet generation reconcile re-enqueue failed "
                    "tenant_id=%s run_id=%s",
                    resolved_tenant,
                    run_id,
                )

        if recovered:
            # A wedged run means a publish was lost — WARNING so a recurring
            # broker/publish fault is visible, not silently papered over.
            task_logger.warning(
                "Re-enqueued wedged trust packet generation runs "
                "tenant_id=%s recovered=%s of_found=%s",
                resolved_tenant,
                recovered,
                len(run_ids),
            )
    except Exception:
        task_logger.exception(
            "Trust packet generation reconcile failed tenant_id=%s", resolved_tenant
        )
