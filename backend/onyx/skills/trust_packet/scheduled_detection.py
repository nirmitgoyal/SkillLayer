from __future__ import annotations

import datetime
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from onyx.access.hierarchy_access import get_user_external_group_ids
from onyx.background.celery.apps.app_base import task_logger
from onyx.configs.app_configs import (
    TRUST_PACKET_DETECTION_CATALOG_MAX_WINDOWS_PER_CHANNEL,
)
from onyx.configs.app_configs import TRUST_PACKET_DETECTION_CATALOG_WINDOW_DOCS
from onyx.configs.app_configs import TRUST_PACKET_DETECTION_MAX_CHANNELS
from onyx.configs.app_configs import TRUST_PACKET_DETECTION_MAX_WINDOWS_PER_CHANNEL
from onyx.configs.app_configs import TRUST_PACKET_DETECTION_QUARANTINE_GIVEUP_RUNS
from onyx.configs.app_configs import TRUST_PACKET_DETECTION_WINDOW_DOCS
from onyx.configs.constants import DocumentSource
from onyx.db.enums import HierarchyNodeType
from onyx.db.hierarchy import get_accessible_hierarchy_nodes_for_source
from onyx.db.models import HierarchyNode
from onyx.db.models import User
from onyx.db.trust_packet_candidate import upsert_candidate_skill
from onyx.db.users import get_detection_actor_user
from onyx.key_value_store.factory import get_kv_store
from onyx.key_value_store.interface import KeyValueStore
from onyx.key_value_store.interface import KvKeyNotFoundError
from onyx.key_value_store.interface import unwrap_str
from onyx.llm.interfaces import LLM
from onyx.llm.models import ReasoningEffort
from onyx.skills.trust_packet.authoring_schema import SlackChannelReference
from onyx.skills.trust_packet.authoring_schema import SlackDiscoveryTimeWindow
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryRequest
from onyx.skills.trust_packet.catalog import BusinessType
from onyx.skills.trust_packet.slack_skill_discovery import DetectedCandidateCluster
from onyx.skills.trust_packet.slack_skill_discovery import (
    IndexedSlackSkillDiscoveryService,
)

# Internal wall-clock budget per run. Enforced in-task because thread-pool
# Celery workers silently disable soft_time_limit/time_limit.
TRUST_PACKET_DETECTION_INTERNAL_DEADLINE_SECONDS = 30 * 60

DetectionMode = Literal["full", "incremental"]
VALID_DETECTION_MODES: frozenset[str] = frozenset({"full", "incremental"})

# Per-tenant KV key holding the UTC ISO timestamp of the last successful
# incremental detection run. The incremental pass mines only documents modified
# since (watermark - 1h overlap); full sweeps ignore it.
TRUST_PACKET_DETECTION_WATERMARK_KEY = "trust_packet_detection_watermark"
TRUST_PACKET_DETECTION_WATERMARK_OVERLAP = datetime.timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class ScheduledDetectionSummary:
    tenant_id: str
    actor_email: str | None
    channels_total: int
    channels_considered: int
    channels_processed: int
    candidates_written: int
    deadline_exceeded: bool
    # Channels whose evidence window went unprocessed this run (fill/parse/write
    # failure, rolled back). Non-zero pins the watermark and flags a lossy run.
    quarantined_channels: int = 0
    # Channels that hit the consecutive-quarantine give-up threshold this run. The
    # watermark is allowed to advance past these (their window may be permanently
    # skipped) to bound the livelock from a channel that fails every run.
    given_up_channels: int = 0


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(tz=datetime.timezone.utc)


def _read_detection_watermark(
    kv_store: KeyValueStore,
) -> datetime.datetime | None:
    try:
        raw = kv_store.load(TRUST_PACKET_DETECTION_WATERMARK_KEY)
    except KvKeyNotFoundError:
        return None
    try:
        value = unwrap_str(raw)
    except (ValueError, TypeError):
        return None
    try:
        parsed = datetime.datetime.fromisoformat(value)
    except (ValueError, TypeError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=datetime.timezone.utc)
    return parsed.astimezone(datetime.timezone.utc)


def _write_detection_watermark(
    kv_store: KeyValueStore, *, watermark: datetime.datetime
) -> None:
    kv_store.store(
        TRUST_PACKET_DETECTION_WATERMARK_KEY,
        {"value": watermark.isoformat()},
    )


# Per-channel consecutive-quarantine counter. Keyed per channel under the
# tenant-scoped KV store so a channel that fails every run can be "given up"
# after N consecutive failures instead of pinning the watermark forever.
TRUST_PACKET_DETECTION_QUARANTINE_COUNT_PREFIX = (
    "trust_packet_detection_quarantine_count:"
)


def _quarantine_count_key(channel_id: str) -> str:
    return f"{TRUST_PACKET_DETECTION_QUARANTINE_COUNT_PREFIX}{channel_id}"


def _read_quarantine_count(kv_store: KeyValueStore, channel_id: str) -> int:
    try:
        raw = kv_store.load(_quarantine_count_key(channel_id))
    except KvKeyNotFoundError:
        return 0
    try:
        return int(unwrap_str(raw))
    except (ValueError, TypeError):
        return 0


def _write_quarantine_count(
    kv_store: KeyValueStore, channel_id: str, count: int
) -> None:
    kv_store.store(_quarantine_count_key(channel_id), {"value": str(count)})


def _clear_quarantine_count(kv_store: KeyValueStore, channel_id: str) -> None:
    try:
        kv_store.delete(_quarantine_count_key(channel_id))
    except KvKeyNotFoundError:
        pass


def _write_detected_cluster(
    db_session: Session,
    *,
    cluster: DetectedCandidateCluster,
    channel_id: str | None,
    channel_name: str | None,
    workspace_domain: str | None,
    documents_considered: int,
    detected_at: datetime.datetime,
) -> None:
    upsert_candidate_skill(
        db_session,
        cluster=cluster,
        channel_id=channel_id,
        channel_name=channel_name,
        workspace_domain=workspace_domain,
        documents_considered=documents_considered,
        detected_at=detected_at,
    )


def run_scheduled_detection_for_tenant(
    *,
    db_session: Session,
    tenant_id: str,
    deadline_seconds: int = TRUST_PACKET_DETECTION_INTERNAL_DEADLINE_SECONDS,
    max_channels: int = TRUST_PACKET_DETECTION_MAX_CHANNELS,
    now_fn: Callable[[], datetime.datetime] = _utc_now,
    mode: DetectionMode = "incremental",
    kv_store_provider: Callable[[], KeyValueStore] = get_kv_store,
    discovery_service: IndexedSlackSkillDiscoveryService | None = None,
    llm: LLM | None = None,
    reasoning_effort: ReasoningEffort = ReasoningEffort.MEDIUM,
    actor_provider: Callable[[Session], User | None] = get_detection_actor_user,
    external_group_provider: Callable[
        [Session, User], list[str]
    ] = get_user_external_group_ids,
    channel_provider: Callable[
        [Session, DocumentSource, str, list[str]], list[HierarchyNode]
    ] = get_accessible_hierarchy_nodes_for_source,
    candidate_writer: Callable[..., None] = _write_detected_cluster,
    business_types: tuple[BusinessType, ...] | None = None,
    service_factory: Callable[..., IndexedSlackSkillDiscoveryService] = (
        IndexedSlackSkillDiscoveryService
    ),
    quarantine_giveup_runs: int = TRUST_PACKET_DETECTION_QUARANTINE_GIVEUP_RUNS,
) -> ScheduledDetectionSummary:
    """Mine each accessible Slack channel for candidate clusters and persist them.

    Pure orchestration over Phase 11 detection — the detection/clustering logic
    is untouched. Isolation comes from the caller's tenant-scoped session.

    When ``business_types`` is supplied the run is catalog-fill mode: the service
    is built with the relaxed catalog window caps (C8) and the types are threaded
    into ``detect_candidate_clusters`` so the miner applies the catalog filter
    (T5) and slug-aware re-key (T9). ``None`` keeps the legacy open-ended sweep.
    """
    actor = actor_provider(db_session)
    if actor is None:
        task_logger.info(
            "Scheduled detection skipped: no eligible actor tenant_id=%s",
            tenant_id,
        )
        return ScheduledDetectionSummary(
            tenant_id=tenant_id,
            actor_email=None,
            channels_total=0,
            channels_considered=0,
            channels_processed=0,
            candidates_written=0,
            deadline_exceeded=False,
        )

    if business_types is not None and len(business_types) == 0:
        # An empty tuple is NOT legacy mode (that is None); catalog_for(()) is
        # empty, so catalog-fill mode would silently drop EVERY candidate. Reject
        # it loudly — the caller must pass None for the legacy open-ended sweep.
        raise ValueError(
            "business_types must be non-empty in catalog-fill mode; "
            "pass None for legacy mode"
        )

    catalog_mode = business_types is not None
    window_docs = (
        TRUST_PACKET_DETECTION_CATALOG_WINDOW_DOCS
        if catalog_mode
        else TRUST_PACKET_DETECTION_WINDOW_DOCS
    )
    max_windows_per_channel = (
        TRUST_PACKET_DETECTION_CATALOG_MAX_WINDOWS_PER_CHANNEL
        if catalog_mode
        else TRUST_PACKET_DETECTION_MAX_WINDOWS_PER_CHANNEL
    )
    service = discovery_service or service_factory(
        llm=llm,
        window_docs=window_docs,
        max_windows_per_channel=max_windows_per_channel,
        reasoning_effort=reasoning_effort,
    )
    external_group_ids = external_group_provider(db_session, actor)
    raw_nodes = channel_provider(
        db_session, DocumentSource.SLACK, actor.email or "", external_group_ids
    )
    # The accessible-node query returns the connector ROOT node (node_type=SOURCE,
    # raw_node_id='slack') alongside the real CHANNEL nodes. Only channels carry a
    # mineable Slack channel id; the SOURCE root's raw_node_id='slack' fails the
    # SlackChannelReference id regex and would be quarantined every run (pinning the
    # watermark forever). Drop non-channel nodes before counting or mining so the
    # totals reflect real channels only.
    all_nodes = [
        node for node in raw_nodes if node.node_type == HierarchyNodeType.CHANNEL
    ]
    channels_total = len(all_nodes)
    nodes = all_nodes[:max_channels]
    if channels_total > len(nodes):
        # The channel query is ordered by display_name, so the cap keeps a stable
        # alphabetical prefix and the tail is never mined. Surface the truncation
        # instead of silently dropping channels (channels_considered alone hides it).
        task_logger.warning(
            "Scheduled detection channel cap truncated coverage tenant_id=%s "
            "considering=%s of total=%s max_channels=%s (alphabetical prefix; "
            "tail not mined this cycle)",
            tenant_id,
            len(nodes),
            channels_total,
            max_channels,
        )

    started_at = now_fn()
    deadline_at = started_at + datetime.timedelta(seconds=deadline_seconds)

    full_sweep = mode == "full"
    kv_store = kv_store_provider()
    incremental_time_window: SlackDiscoveryTimeWindow | None = None
    if not full_sweep:
        watermark = _read_detection_watermark(kv_store)
        if watermark is not None:
            incremental_time_window = SlackDiscoveryTimeWindow(
                start_at=(
                    watermark - TRUST_PACKET_DETECTION_WATERMARK_OVERLAP
                ).isoformat(),
                end_at=started_at.isoformat(),
            )

    channels_processed = 0
    candidates_written = 0
    deadline_exceeded = False
    quarantined_channels = 0
    given_up_channels = 0
    # Quarantined channels that have NOT yet hit the give-up threshold — these
    # still pin the watermark. Given-up channels are excluded so a permanently
    # failing channel cannot livelock the watermark forever.
    pinning_quarantined_channels = 0

    for node in nodes:
        check_at = now_fn()
        if check_at >= deadline_at:
            deadline_exceeded = True
            task_logger.warning(
                "Scheduled detection hit internal deadline tenant_id=%s "
                "processed=%s budget_seconds=%s",
                tenant_id,
                channels_processed,
                deadline_seconds,
            )
            break

        channels_processed += 1
        # The write loop and commit sit INSIDE the try so a flush/commit failure
        # on one channel (connection blip, serialization error, constraint race)
        # is isolated like a detection failure — it rolls back and the remaining
        # channels still run, instead of aborting the whole tenant cycle.
        try:
            request = SlackSkillDiscoveryRequest(
                channel=SlackChannelReference(channel_id=node.raw_node_id),
                time_window=incremental_time_window,
            )
            result = service.detect_candidate_clusters(
                db_session=db_session,
                user=actor,
                request=request,
                full_sweep=full_sweep,
                business_types=business_types,
            )
            written_this_channel = 0
            for cluster in result.clusters:
                candidate_writer(
                    db_session,
                    cluster=cluster,
                    channel_id=result.channel_id,
                    channel_name=result.channel_name,
                    workspace_domain=result.workspace_domain,
                    documents_considered=result.documents_considered,
                    detected_at=check_at,
                )
                written_this_channel += 1
            db_session.commit()
            # Count only after a successful commit so the summary reflects
            # persisted candidates, not rolled-back ones.
            candidates_written += written_this_channel
            # A successful mine clears any prior quarantine streak so a channel
            # that recovers starts counting from zero again (best-effort delete).
            _clear_quarantine_count(kv_store, node.raw_node_id)
        except Exception:
            db_session.rollback()
            # Quarantine this channel: its evidence window went unprocessed (a
            # fill/parse/LLM error or a rolled-back write), so the watermark must
            # not advance past it or the next incremental window skips it forever
            # (CEO TD-B + finding 2 — wire quarantine to the fill path). The
            # remaining channels still run.
            quarantined_channels += 1
            consecutive = _read_quarantine_count(kv_store, node.raw_node_id) + 1
            if consecutive >= quarantine_giveup_runs:
                # The channel has failed this many runs in a row. Stop pinning the
                # watermark for it (bounding the livelock) and let a later run
                # advance past — its window may be permanently skipped. Reset the
                # streak so the next window gets a fresh quarantine budget.
                given_up_channels += 1
                _clear_quarantine_count(kv_store, node.raw_node_id)
                task_logger.exception(
                    "Scheduled detection giving up on channel after %s consecutive "
                    "runs tenant_id=%s channel=%s (advancing past; its window may "
                    "be permanently skipped)",
                    consecutive,
                    tenant_id,
                    node.raw_node_id,
                )
            else:
                pinning_quarantined_channels += 1
                _write_quarantine_count(kv_store, node.raw_node_id, consecutive)
                task_logger.exception(
                    "Scheduled detection quarantined channel tenant_id=%s "
                    "channel=%s consecutive=%s (watermark held; retried next run)",
                    tenant_id,
                    node.raw_node_id,
                    consecutive,
                )
            continue

    # Only advance the watermark when this run actually mined EVERY accessible
    # channel successfully. Three things pin the watermark, each because some
    # channel's evidence window went unprocessed and a later run must re-mine it:
    #   - the alphabetical tail dropped by the channel cap (never attempted),
    #   - the unprocessed remainder after a deadline break (never attempted),
    #   - any quarantined channel still within its retry budget — a per-channel
    #     fill/parse/write failure whose candidates were rolled back (attempted
    #     but not persisted). A channel that has exhausted its retry budget is
    #     "given up" (see the loop): it no longer pins the watermark, so a
    #     permanently failing channel cannot livelock detection forever.
    # Advancing past a window any of those channels were not mined in would move
    # every future incremental window forward too, permanently skipping their
    # documents (the silent-loss bug the sonnet-fence learning hit in prod).
    fully_covered = (
        not deadline_exceeded
        and channels_total <= len(nodes)
        and pinning_quarantined_channels == 0
    )
    if not full_sweep and fully_covered:
        _write_detection_watermark(kv_store, watermark=started_at)

    return ScheduledDetectionSummary(
        tenant_id=tenant_id,
        actor_email=actor.email,
        channels_total=channels_total,
        channels_considered=len(nodes),
        channels_processed=channels_processed,
        candidates_written=candidates_written,
        deadline_exceeded=deadline_exceeded,
        quarantined_channels=quarantined_channels,
        given_up_channels=given_up_channels,
    )
