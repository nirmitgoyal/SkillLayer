import datetime

from celery import shared_task
from celery import Task

from onyx.background.celery.apps.app_base import task_logger
from onyx.configs.app_configs import TRUST_PACKET_DRIFT_JACCARD_THRESHOLD
from onyx.configs.app_configs import TRUST_PACKET_DRIFT_MAX_SKILLS
from onyx.configs.app_configs import TRUST_PACKET_DRIFT_MIN_INTERVAL_HOURS
from onyx.configs.constants import OnyxCeleryTask
from onyx.db.engine.sql_engine import get_session_with_current_tenant
from onyx.db.models import CandidateSkill
from onyx.db.users import get_detection_actor_user
from onyx.skills.trust_packet.authoring_schema import SlackChannelReference
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryRequest
from onyx.skills.trust_packet.drift_detection import DriftCheckSummary
from onyx.skills.trust_packet.drift_detection import run_drift_check_for_tenant
from onyx.skills.trust_packet.slack_skill_discovery import (
    IndexedSlackSkillDiscoveryService,
)
from shared_configs.contextvars import get_current_tenant_id

__all__ = ["run_trust_packet_drift", "DriftCheckSummary"]


@shared_task(
    name=OnyxCeleryTask.CHECK_FOR_TRUST_PACKET_DRIFT,
    ignore_result=True,
    bind=True,
    acks_late=False,
    track_started=True,
)
def run_trust_packet_drift(
    self: Task,  # noqa: ARG001
    *,
    tenant_id: str | None = None,
) -> None:
    resolved_tenant = tenant_id or get_current_tenant_id()
    task_logger.info(
        "Accepted scheduled trust packet drift check tenant_id=%s", resolved_tenant
    )
    try:
        with get_session_with_current_tenant() as db_session:
            service = IndexedSlackSkillDiscoveryService()
            actor = get_detection_actor_user(db_session)
            if actor is None:
                task_logger.info(
                    "Drift check skipped: no eligible actor tenant_id=%s",
                    resolved_tenant,
                )
                return

            def _redetect(
                *,
                channel_id: str,
                candidate_skill: CandidateSkill,  # noqa: ARG001
            ):  # type: ignore[no-untyped-def]
                request = SlackSkillDiscoveryRequest(
                    channel=SlackChannelReference(channel_id=channel_id)
                )
                return service.detect_candidate_clusters(
                    db_session=db_session, user=actor, request=request
                )

            summary = run_drift_check_for_tenant(
                db_session=db_session,
                tenant_id=resolved_tenant,
                threshold=TRUST_PACKET_DRIFT_JACCARD_THRESHOLD,
                min_interval=datetime.timedelta(
                    hours=TRUST_PACKET_DRIFT_MIN_INTERVAL_HOURS
                ),
                max_skills=TRUST_PACKET_DRIFT_MAX_SKILLS,
                redetect_fn=_redetect,
            )
        task_logger.info(
            "Scheduled trust packet drift check complete tenant_id=%s "
            "considered=%s checked=%s evidence_refs=%s created=%s suppressed=%s "
            "errors=%s deadline_exceeded=%s",
            resolved_tenant,
            summary.skills_considered,
            summary.skills_checked,
            summary.evidence_refs_scanned,
            summary.drift_candidates_created,
            summary.suppressed,
            summary.errors,
            summary.deadline_exceeded,
        )
    except Exception:
        task_logger.exception(
            "Scheduled trust packet drift check failed tenant_id=%s",
            resolved_tenant,
        )
