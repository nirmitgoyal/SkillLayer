"""Retention prune for superseded same-slug candidate rows (T8).

Celery-only wiring: opens a tenant-scoped session and delegates to the
``db.trust_packet_candidate`` helper, which carries all the DB logic and the
safety filter. Kept separate from ``auto_pr`` so that module stays Celery-free.
"""

from __future__ import annotations

from celery import shared_task

from onyx.background.celery.apps.app_base import task_logger
from onyx.configs.app_configs import TRUST_PACKET_CANDIDATE_RETENTION_PER_SLUG
from onyx.configs.constants import OnyxCeleryTask
from onyx.db.engine.sql_engine import get_session_with_current_tenant
from onyx.db.trust_packet_candidate import prune_superseded_candidate_skills
from shared_configs.contextvars import get_current_tenant_id

__all__ = ["run_trust_packet_retention"]


@shared_task(
    name=OnyxCeleryTask.CHECK_FOR_TRUST_PACKET_RETENTION,
    ignore_result=True,
    acks_late=False,
    track_started=True,
)
def run_trust_packet_retention(
    *,
    tenant_id: str | None = None,
    keep_per_slug: int = TRUST_PACKET_CANDIDATE_RETENTION_PER_SLUG,
) -> None:
    """Prune superseded same-slug candidate rows for the current tenant, keeping
    the strongest ``keep_per_slug`` per slug. Isolated from detection so a prune
    failure never affects the detection / auto-PR cycles."""
    resolved_tenant = tenant_id or get_current_tenant_id()
    try:
        with get_session_with_current_tenant() as db_session:
            pruned = prune_superseded_candidate_skills(
                db_session, keep_per_slug=keep_per_slug
            )
            db_session.commit()
        task_logger.info(
            "Trust packet candidate retention complete tenant_id=%s "
            "keep_per_slug=%s pruned=%s",
            resolved_tenant,
            keep_per_slug,
            pruned,
        )
    except Exception:
        task_logger.exception(
            "Trust packet candidate retention failed tenant_id=%s", resolved_tenant
        )
