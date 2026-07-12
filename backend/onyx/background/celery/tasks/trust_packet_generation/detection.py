from typing import cast
from uuid import UUID

from celery import shared_task
from celery import Task

from onyx.background.celery.apps.app_base import task_logger
from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    enqueue_trust_packet_generation,
)
from onyx.background.celery.tasks.trust_packet_generation.tasks import (
    enqueue_trust_packet_republish,
)
from onyx.configs.app_configs import TRUST_PACKET_AUTO_PR_EVIDENCE_STRENGTH_THRESHOLD
from onyx.configs.app_configs import TRUST_PACKET_DEMO_FORCE_REFUND
from onyx.configs.app_configs import TRUST_PACKET_DETECTION_MAX_WINDOWS_PER_CHANNEL
from onyx.configs.app_configs import TRUST_PACKET_DETECTION_WINDOW_DOCS
from onyx.configs.constants import OnyxCeleryTask
from onyx.db.engine.sql_engine import get_session_with_current_tenant
from onyx.llm.factory import get_detection_llm
from onyx.llm.interfaces import LLM
from onyx.llm.models import ReasoningEffort
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_STRUCTURE_REFERENCE_SLUG
from onyx.skills.trust_packet.auto_pr import run_auto_pr_cycle_for_tenant
from onyx.skills.trust_packet.business_type_store import get_business_types
from onyx.skills.trust_packet.catalog import BusinessType
from onyx.skills.trust_packet.scheduled_detection import DetectionMode
from onyx.skills.trust_packet.scheduled_detection import (
    run_scheduled_detection_for_tenant,
)
from onyx.skills.trust_packet.scheduled_detection import ScheduledDetectionSummary
from onyx.skills.trust_packet.slack_skill_discovery import (
    IndexedSlackSkillDiscoveryService,
)
from shared_configs.contextvars import get_current_tenant_id

__all__ = ["run_trust_packet_detection", "ScheduledDetectionSummary"]


def _resolve_reasoning_effort(reasoning_effort: str | None) -> ReasoningEffort:
    """Coerce a caller-supplied effort string into a ReasoningEffort.

    Falls back to MEDIUM for missing or unrecognized values so a malformed
    override never aborts the detection cycle."""
    if not reasoning_effort:
        return ReasoningEffort.MEDIUM
    try:
        return ReasoningEffort(reasoning_effort)
    except ValueError:
        task_logger.warning(
            "Ignoring unrecognized trust packet detection reasoning_effort=%s; "
            "falling back to MEDIUM",
            reasoning_effort,
        )
        return ReasoningEffort.MEDIUM


def _resolve_business_types(
    business_types: list[str] | None, *, tenant_id: str
) -> tuple[BusinessType, ...] | None:
    """Coerce a caller-supplied list of business-type strings into the catalog
    ``BusinessType`` tuple that switches detection into catalog-fill mode.

    Returns ``None`` when nothing usable is supplied, so an absent or
    fully-unrecognized override never accidentally enters catalog-fill mode with
    an empty catalog (which would drop every candidate). Unrecognized members are
    dropped with a WARNING rather than aborting.

    Used for the explicit per-run override from the manual Suggest-Skills route;
    the beat path resolves the vertical(s) from the per-tenant business-type
    store instead (T6/T12)."""
    if not business_types:
        return None
    resolved: list[BusinessType] = []
    for raw in business_types:
        try:
            resolved.append(BusinessType(raw))
        except ValueError:
            task_logger.warning(
                "Ignoring unrecognized trust packet detection business_type=%s "
                "tenant_id=%s",
                raw,
                tenant_id,
            )
    return tuple(resolved) or None


def _resolve_detection_llm() -> LLM:
    # SkiLLLayer: detection is pinned to Claude Haiku 4.5 on Bedrock.
    return get_detection_llm()


@shared_task(
    name=OnyxCeleryTask.CHECK_FOR_TRUST_PACKET_DETECTION,
    ignore_result=True,
    bind=True,
    acks_late=False,
    track_started=True,
)
def run_trust_packet_detection(
    self: Task,
    *,
    tenant_id: str | None = None,
    mode: str = "incremental",
    reasoning_effort: str | None = None,
    business_types: list[str] | None = None,
) -> None:
    resolved_tenant = tenant_id or get_current_tenant_id()
    resolved_mode = mode if mode in {"full", "incremental"} else "incremental"
    effort = _resolve_reasoning_effort(reasoning_effort)
    try:
        llm = _resolve_detection_llm()
    except ValueError:
        # No default LLM provider seeded for this tenant yet (e.g. an existing
        # tenant before seed_bedrock_all_tenants has run). Skip this beat run
        # gracefully instead of raising out of the task — both the detection
        # sweep and the auto-PR cycle below need the LLM, so there is nothing
        # to do until the Bedrock provider is seeded.
        task_logger.warning(
            "trust_packet_detection_skipped_no_default_llm tenant_id=%s "
            "(Bedrock provider not seeded; run seed_bedrock_all_tenants)",
            resolved_tenant,
        )
        return
    # An explicit per-run override (manual Suggest-Skills route) wins; otherwise
    # the beat path resolves the vertical(s) from the per-tenant store (T6/T12).
    if business_types is not None:
        resolved_business_types = _resolve_business_types(
            business_types, tenant_id=resolved_tenant
        )
    else:
        resolved_business_types = get_business_types() or None
    if TRUST_PACKET_DEMO_FORCE_REFUND and resolved_business_types is None:
        # DEMO ONLY: ensure the sweep runs (so the *refund* relabel fires) even
        # when no vertical is stored, so the demo works for any tenant. Ecommerce
        # is the vertical that owns the generatable refund_eligibility entry.
        resolved_business_types = (BusinessType.ECOMMERCE,)
    task_logger.info(
        "Accepted scheduled trust packet detection tenant_id=%s mode=%s "
        "reasoning_effort=%s",
        resolved_tenant,
        resolved_mode,
        effort.value,
    )
    # T12: with no vertical selected there is no catalog to fill, so skip the
    # detection sweep entirely (no legacy open-ended mining) and emit a metric
    # marker for monitoring. The auto-PR reconcile below still runs so any
    # in-flight candidates keep advancing.
    if resolved_business_types is None:
        task_logger.info(
            "trust_packet_detection_skipped_business_type_unset tenant_id=%s "
            "mode=%s (no vertical selected; detection sweep skipped)",
            resolved_tenant,
            resolved_mode,
        )
    else:
        try:
            with get_session_with_current_tenant() as db_session:
                summary = run_scheduled_detection_for_tenant(
                    db_session=db_session,
                    tenant_id=resolved_tenant,
                    mode=cast(DetectionMode, resolved_mode),
                    llm=llm,
                    reasoning_effort=effort,
                    business_types=resolved_business_types,
                )
            _log_detection_summary(resolved_tenant, summary)
        except Exception:
            task_logger.exception(
                "Scheduled trust packet detection failed tenant_id=%s",
                resolved_tenant,
            )

    _run_auto_pr_cycle(self, resolved_tenant=resolved_tenant, llm=llm, effort=effort)


def _log_detection_summary(
    resolved_tenant: str, summary: ScheduledDetectionSummary
) -> None:
    task_logger.info(
        "Scheduled trust packet detection complete tenant_id=%s actor=%s "
        "channels=%s of total=%s processed=%s written=%s quarantined=%s "
        "given_up=%s deadline_exceeded=%s",
        resolved_tenant,
        summary.actor_email,
        summary.channels_considered,
        summary.channels_total,
        summary.channels_processed,
        summary.candidates_written,
        summary.quarantined_channels,
        summary.given_up_channels,
        summary.deadline_exceeded,
    )
    if summary.given_up_channels:
        # A channel failed enough consecutive runs that detection gave up and
        # let the watermark advance past it — its evidence window may be
        # permanently skipped. Surface at ERROR so on-call investigates the
        # poison channel (this is the livelock escape valve firing).
        task_logger.error(
            "Scheduled trust packet detection gave up on channels "
            "tenant_id=%s given_up=%s of considered=%s (windows may be "
            "permanently skipped)",
            resolved_tenant,
            summary.given_up_channels,
            summary.channels_considered,
        )
    if summary.quarantined_channels:
        # 0%-grounded alert signal (CEO 2A): a run that quarantined channels
        # lost evidence and held the watermark — surface it at WARNING so the
        # next full sweep / on-call can recover those channels.
        task_logger.warning(
            "Scheduled trust packet detection quarantined channels "
            "tenant_id=%s quarantined=%s of considered=%s (watermark held)",
            resolved_tenant,
            summary.quarantined_channels,
            summary.channels_considered,
        )


def _run_auto_pr_cycle(
    self: Task,
    *,
    resolved_tenant: str,
    llm: LLM | None,
    effort: ReasoningEffort,
) -> None:
    """Phase 13: advance high-confidence candidates toward a draft PR and
    reconcile in-flight ones. Isolated from detection so a failure here does not
    lose this cycle's detection output, and it runs even when the detection
    sweep was skipped (T12) so in-flight candidates keep advancing."""

    def _enqueue_generation(run_id: UUID) -> None:
        enqueue_trust_packet_generation(
            app=self.app,
            run_id=run_id,
            tenant_id=resolved_tenant,
        )

    try:
        with get_session_with_current_tenant() as db_session:
            cycle = run_auto_pr_cycle_for_tenant(
                db_session=db_session,
                tenant_id=resolved_tenant,
                threshold=TRUST_PACKET_AUTO_PR_EVIDENCE_STRENGTH_THRESHOLD,
                # DEMO ONLY: advance ONLY the forced refund slug regardless of
                # evidence strength. Scoped on purpose — every other slug still
                # passes the normal gate, so this is not a blanket gate removal.
                force_advance_slugs=(
                    frozenset({SUPPORTED_STRUCTURE_REFERENCE_SLUG})
                    if TRUST_PACKET_DEMO_FORCE_REFUND
                    else frozenset()
                ),
                discovery_service=IndexedSlackSkillDiscoveryService(
                    llm=llm,
                    window_docs=TRUST_PACKET_DETECTION_WINDOW_DOCS,
                    max_windows_per_channel=TRUST_PACKET_DETECTION_MAX_WINDOWS_PER_CHANNEL,
                    reasoning_effort=effort,
                ),
                enqueue_generation=_enqueue_generation,
                republish_fn=lambda run_id, tid: enqueue_trust_packet_republish(
                    self.app, run_id=run_id, tenant_id=tid
                ),
            )
        task_logger.info(
            "Auto-PR cycle complete tenant_id=%s detected=%s advanced=%s "
            "reconciled=%s opened=%s failed=%s errors=%s",
            resolved_tenant,
            cycle.detected_considered,
            cycle.advanced,
            cycle.reconciled,
            cycle.opened,
            cycle.failed,
            cycle.errors,
        )
    except Exception:
        task_logger.exception("Auto-PR cycle failed tenant_id=%s", resolved_tenant)
