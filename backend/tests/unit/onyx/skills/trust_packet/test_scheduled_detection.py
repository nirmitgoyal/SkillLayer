from __future__ import annotations

import datetime
from types import SimpleNamespace
from typing import Any
from typing import cast

import pytest
from sqlalchemy.orm import Session

from onyx.db.enums import HierarchyNodeType
from onyx.key_value_store.interface import KvKeyNotFoundError
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryStatus
from onyx.skills.trust_packet.scheduled_detection import _quarantine_count_key
from onyx.skills.trust_packet.scheduled_detection import (
    run_scheduled_detection_for_tenant,
)
from onyx.skills.trust_packet.scheduled_detection import (
    TRUST_PACKET_DETECTION_WATERMARK_KEY,
)


class _Node:
    def __init__(
        self,
        raw_node_id: str,
        display_name: str,
        node_type: HierarchyNodeType = HierarchyNodeType.CHANNEL,
    ) -> None:
        self.raw_node_id = raw_node_id
        self.display_name = display_name
        self.node_type = node_type


class _Cluster:
    def __init__(self, cluster_hash: str) -> None:
        self.cluster_hash = cluster_hash


class _Result:
    def __init__(self, clusters: tuple[Any, ...]) -> None:
        self.state = SlackSkillDiscoveryStatus.CANDIDATES_READY
        self.channel_id = "C1ABC"
        self.channel_name = "support"
        self.workspace_domain = "acme"
        self.documents_considered = 2
        self.clusters = clusters


class _FakeDiscovery:
    def __init__(self, per_channel: dict[str, tuple[Any, ...]]) -> None:
        self._per_channel = per_channel
        self.calls: list[str] = []
        self.captured_requests: list[Any] = []

    def detect_candidate_clusters(
        self,
        *,
        db_session: Any,  # noqa: ARG002
        user: Any,  # noqa: ARG002
        request: Any,
        full_sweep: bool = False,
        business_types: Any = None,
    ) -> _Result:
        channel_id = request.channel.channel_id
        self.calls.append(channel_id)
        self.captured_requests.append(
            SimpleNamespace(
                time_window=request.time_window,
                full_sweep=full_sweep,
                business_types=business_types,
            )
        )
        return _Result(self._per_channel.get(channel_id, ()))


class _FakeKV:
    def __init__(self, initial: dict[str, object] | None = None) -> None:
        self.data: dict[str, object] = dict(initial or {})

    def store(self, key: str, val: object, encrypt: bool = False) -> None:  # noqa: ARG002
        self.data[key] = val

    def load(self, key: str, refresh_cache: bool = False) -> object:  # noqa: ARG002
        if key not in self.data:
            raise KvKeyNotFoundError
        return self.data[key]

    def delete(self, key: str) -> None:
        self.data.pop(key, None)


class _FakeSession:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    def commit(self) -> None:  # orchestrator commits per channel
        self.commits += 1

    def rollback(self) -> None:  # per-channel failures roll back before continuing
        self.rollbacks += 1


class _Actor:
    def __init__(self, email: str = "detection-actor@example.com") -> None:
        self.email = email


def _actor() -> Any:
    return _Actor()


def _run(**overrides: Any) -> tuple[Any, Any, list[str]]:
    nodes = overrides.pop("nodes", [_Node("C1ABC", "support"), _Node("C2DEF", "sales")])
    discovery = overrides.pop(
        "discovery",
        _FakeDiscovery({"C1ABC": (_Cluster("h1"),), "C2DEF": (_Cluster("h2"),)}),
    )
    written: list[str] = []

    def writer(
        db_session: Any,  # noqa: ARG001
        *,
        cluster: Any,
        **kwargs: Any,  # noqa: ARG001
    ) -> None:
        written.append(cluster.cluster_hash)

    summary = run_scheduled_detection_for_tenant(
        db_session=cast(Session, _FakeSession()),
        tenant_id="public",
        discovery_service=discovery,
        actor_provider=overrides.pop("actor_provider", lambda _s: _actor()),
        external_group_provider=overrides.pop(
            "external_group_provider", lambda _s, _u: []
        ),
        channel_provider=overrides.pop(
            "channel_provider", lambda _s, _src, _email, _groups: nodes
        ),
        candidate_writer=writer,
        kv_store_provider=overrides.pop(
            "kv_store_provider", lambda: cast(Any, _FakeKV())
        ),
        **overrides,
    )
    return summary, discovery, written


def test_writes_one_candidate_per_cluster() -> None:
    summary, discovery, written = _run()
    assert discovery.calls == ["C1ABC", "C2DEF"]
    assert written == ["h1", "h2"]
    assert summary.channels_processed == 2
    assert summary.candidates_written == 2
    assert summary.deadline_exceeded is False


def test_skips_source_root_node_and_only_mines_channels() -> None:
    # The accessible-node query returns the connector ROOT node (node_type=SOURCE,
    # raw_node_id='slack') next to the real CHANNEL nodes. Its raw_node_id='slack'
    # fails the SlackChannelReference id regex and would be quarantined every run,
    # pinning the watermark. The SOURCE node must be filtered out before mining: it
    # is never passed to detection, never counted, and never quarantined.
    nodes = [
        _Node("slack", "Slack", node_type=HierarchyNodeType.SOURCE),
        _Node("C1ABC", "support"),
        _Node("C2DEF", "sales"),
    ]
    summary, discovery, written = _run(nodes=nodes)

    assert discovery.calls == ["C1ABC", "C2DEF"]  # SOURCE root never mined
    assert "slack" not in discovery.calls
    assert written == ["h1", "h2"]
    # Counts reflect real channels only — the SOURCE node is excluded from both.
    assert summary.channels_total == 2
    assert summary.channels_considered == 2
    assert summary.channels_processed == 2
    # The SOURCE node never failed validation, so nothing was quarantined.
    assert summary.quarantined_channels == 0


def test_skips_tenant_when_no_actor() -> None:
    summary, discovery, written = _run(actor_provider=lambda _s: None)
    assert discovery.calls == []
    assert written == []
    assert summary.actor_email is None
    assert summary.channels_processed == 0


def test_respects_max_channels_cap() -> None:
    nodes = [_Node(f"C{i}ABC", f"chan{i}") for i in range(5)]
    summary, discovery, _ = _run(nodes=nodes, max_channels=2)
    assert discovery.calls == ["C0ABC", "C1ABC"]
    assert summary.channels_considered == 2
    # channels_total surfaces the full accessible count so the cap is visible
    # rather than concealed by the capped count alone.
    assert summary.channels_total == 5


def test_aborts_on_deadline_and_logs() -> None:
    nodes = [_Node("C1ABC", "a"), _Node("C2DEF", "b"), _Node("C3GHI", "c")]
    times = iter(
        [
            datetime.datetime(2026, 6, 10, 0, 0, 0, tzinfo=datetime.timezone.utc),
            datetime.datetime(2026, 6, 10, 0, 0, 0, tzinfo=datetime.timezone.utc),
            datetime.datetime(2026, 6, 10, 0, 0, 30, tzinfo=datetime.timezone.utc),
            datetime.datetime(2026, 6, 10, 9, 0, 0, tzinfo=datetime.timezone.utc),
        ]
    )

    def now_fn() -> datetime.datetime:
        return next(times)

    summary, discovery, written = _run(nodes=nodes, now_fn=now_fn, deadline_seconds=60)
    # Channel 1 runs (t=0), channel 2 runs (t=0), before channel 3 the clock is
    # past the 60s budget -> abort.
    assert discovery.calls == ["C1ABC", "C2DEF"]
    assert summary.deadline_exceeded is True


def test_per_channel_error_does_not_abort_run() -> None:
    from onyx.error_handling.error_codes import OnyxErrorCode
    from onyx.error_handling.exceptions import OnyxError

    class _Boom(_FakeDiscovery):
        def detect_candidate_clusters(
            self,
            *,
            db_session: Any,  # noqa: ARG002
            user: Any,  # noqa: ARG002
            request: Any,
            full_sweep: bool = False,
            business_types: Any = None,  # noqa: ARG002
        ) -> _Result:
            self.calls.append(request.channel.channel_id)
            self.captured_requests.append(
                SimpleNamespace(time_window=request.time_window, full_sweep=full_sweep)
            )
            if request.channel.channel_id == "C1ABC":
                raise OnyxError(OnyxErrorCode.VALIDATION_ERROR, "boom")
            return _Result((_Cluster("h2"),))

    discovery = _Boom({})
    summary, _, written = _run(discovery=discovery)
    assert discovery.calls == ["C1ABC", "C2DEF"]  # C1 failed, C2 still ran
    assert written == ["h2"]
    assert summary.channels_processed == 2


def test_per_channel_write_failure_does_not_abort_run() -> None:
    # M1: a flush/commit failure on one channel must be isolated like a
    # detection failure — roll back, skip that channel, keep mining the rest.
    nodes = [_Node("C1ABC", "support"), _Node("C2DEF", "sales")]
    discovery = _FakeDiscovery({"C1ABC": (_Cluster("h1"),), "C2DEF": (_Cluster("h2"),)})
    session = _FakeSession()
    written: list[str] = []

    def writer(
        db_session: Any,  # noqa: ARG001
        *,
        cluster: Any,
        **kwargs: Any,  # noqa: ARG001
    ) -> None:
        if cluster.cluster_hash == "h1":
            raise RuntimeError("flush failed: serialization error")
        written.append(cluster.cluster_hash)

    summary = run_scheduled_detection_for_tenant(
        db_session=cast(Session, session),
        tenant_id="public",
        discovery_service=discovery,
        actor_provider=lambda _s: _actor(),
        external_group_provider=lambda _s, _u: [],
        channel_provider=lambda _s, _src, _email, _groups: nodes,
        candidate_writer=writer,
        kv_store_provider=lambda: cast(Any, _FakeKV()),
    )

    assert discovery.calls == ["C1ABC", "C2DEF"]  # C1 write failed, C2 still ran
    assert written == ["h2"]
    assert summary.channels_processed == 2
    assert summary.candidates_written == 1  # only the committed channel counts
    assert session.rollbacks == 1  # the failed channel rolled back
    assert session.commits == 1  # only the successful channel committed


def test_per_channel_unexpected_error_does_not_abort_run() -> None:
    class _Boom(_FakeDiscovery):
        def detect_candidate_clusters(
            self,
            *,
            db_session: Any,  # noqa: ARG002
            user: Any,  # noqa: ARG002
            request: Any,
            full_sweep: bool = False,
            business_types: Any = None,  # noqa: ARG002
        ) -> _Result:
            self.calls.append(request.channel.channel_id)
            self.captured_requests.append(
                SimpleNamespace(time_window=request.time_window, full_sweep=full_sweep)
            )
            if request.channel.channel_id == "C1ABC":
                raise RuntimeError("llm rate limited")
            return _Result((_Cluster("h2"),))

    discovery = _Boom({})
    summary, _, written = _run(discovery=discovery)
    assert discovery.calls == ["C1ABC", "C2DEF"]  # C1 failed, C2 still ran
    assert written == ["h2"]
    assert summary.channels_processed == 2


def test_incremental_run_derives_time_window_and_writes_watermark() -> None:
    watermark = datetime.datetime(2026, 6, 12, 10, 0, tzinfo=datetime.timezone.utc)
    run_start = datetime.datetime(2026, 6, 12, 12, 0, tzinfo=datetime.timezone.utc)
    kv = _FakeKV(
        {TRUST_PACKET_DETECTION_WATERMARK_KEY: {"value": watermark.isoformat()}}
    )
    discovery = _FakeDiscovery({"C1ABC": ()})

    run_scheduled_detection_for_tenant(
        db_session=cast(Session, _FakeSession()),
        tenant_id="t1",
        mode="incremental",
        now_fn=lambda: run_start,
        discovery_service=cast(Any, discovery),
        actor_provider=lambda _s: cast(Any, SimpleNamespace(email="a@x.test")),
        external_group_provider=lambda _s, _u: [],
        channel_provider=lambda *_: [_Node("C1ABC", "#support")],
        kv_store_provider=lambda: cast(Any, kv),
    )

    captured = discovery.captured_requests[0]
    assert captured.full_sweep is False
    expected_start = (watermark - datetime.timedelta(hours=1)).isoformat()
    assert captured.time_window is not None
    assert captured.time_window.start_at == expected_start
    assert captured.time_window.end_at == run_start.isoformat()
    assert kv.data[TRUST_PACKET_DETECTION_WATERMARK_KEY] == {
        "value": run_start.isoformat()
    }


def test_incremental_holds_watermark_when_channel_cap_truncates_coverage() -> None:
    # >max_channels accessible: the alphabetical tail is never mined, so advancing
    # the watermark would move every future window past a window those channels
    # were never mined in — permanently skipping their docs. The watermark must
    # stay pinned at the prior value instead.
    watermark = datetime.datetime(2026, 6, 12, 10, 0, tzinfo=datetime.timezone.utc)
    run_start = datetime.datetime(2026, 6, 12, 12, 0, tzinfo=datetime.timezone.utc)
    kv = _FakeKV(
        {TRUST_PACKET_DETECTION_WATERMARK_KEY: {"value": watermark.isoformat()}}
    )
    nodes = [_Node(f"C{i}ABC", f"chan{i}") for i in range(5)]
    discovery = _FakeDiscovery({n.raw_node_id: () for n in nodes})

    summary, _, _ = _run(
        nodes=nodes,
        max_channels=2,
        mode="incremental",
        now_fn=lambda: run_start,
        discovery=discovery,
        kv_store_provider=lambda: cast(Any, kv),
    )

    assert summary.channels_total == 5
    assert summary.channels_considered == 2
    # Watermark unchanged — still the prior value, not run_start.
    assert kv.data[TRUST_PACKET_DETECTION_WATERMARK_KEY] == {
        "value": watermark.isoformat()
    }


def test_incremental_holds_watermark_when_deadline_truncates_coverage() -> None:
    # Deadline break leaves later channels unattempted; same reasoning — pin the
    # watermark so a later fully-covering run re-mines the window for them.
    watermark = datetime.datetime(2026, 6, 10, 0, 0, 0, tzinfo=datetime.timezone.utc)
    times = iter(
        [
            datetime.datetime(2026, 6, 10, 1, 0, 0, tzinfo=datetime.timezone.utc),
            datetime.datetime(2026, 6, 10, 1, 0, 0, tzinfo=datetime.timezone.utc),
            datetime.datetime(2026, 6, 10, 9, 0, 0, tzinfo=datetime.timezone.utc),
        ]
    )
    kv = _FakeKV(
        {TRUST_PACKET_DETECTION_WATERMARK_KEY: {"value": watermark.isoformat()}}
    )
    nodes = [_Node("C1ABC", "a"), _Node("C2DEF", "b")]
    discovery = _FakeDiscovery({n.raw_node_id: () for n in nodes})

    summary, _, _ = _run(
        nodes=nodes,
        mode="incremental",
        now_fn=lambda: next(times),
        deadline_seconds=60,
        discovery=discovery,
        kv_store_provider=lambda: cast(Any, kv),
    )

    assert summary.deadline_exceeded is True
    assert kv.data[TRUST_PACKET_DETECTION_WATERMARK_KEY] == {
        "value": watermark.isoformat()
    }


def test_incremental_holds_watermark_when_a_channel_is_quarantined() -> None:
    # TD-B / finding 2: a per-channel fill failure quarantines that channel; the
    # watermark must NOT advance even though every channel was attempted and the
    # deadline was not hit. Otherwise the next incremental window skips the failed
    # channel's unprocessed evidence forever (silent candidate loss).
    watermark = datetime.datetime(2026, 6, 12, 10, 0, tzinfo=datetime.timezone.utc)
    run_start = datetime.datetime(2026, 6, 12, 12, 0, tzinfo=datetime.timezone.utc)
    kv = _FakeKV(
        {TRUST_PACKET_DETECTION_WATERMARK_KEY: {"value": watermark.isoformat()}}
    )

    class _Boom(_FakeDiscovery):
        def detect_candidate_clusters(
            self,
            *,
            db_session: Any,  # noqa: ARG002
            user: Any,  # noqa: ARG002
            request: Any,
            full_sweep: bool = False,  # noqa: ARG002
            business_types: Any = None,  # noqa: ARG002
        ) -> _Result:
            self.calls.append(request.channel.channel_id)
            if request.channel.channel_id == "C1ABC":
                raise RuntimeError("fill parse failed after fence-strip")
            return _Result((_Cluster("h2"),))

    nodes = [_Node("C1ABC", "support"), _Node("C2DEF", "sales")]
    discovery = _Boom({})
    summary, _, written = _run(
        nodes=nodes,
        mode="incremental",
        now_fn=lambda: run_start,
        discovery=discovery,
        kv_store_provider=lambda: cast(Any, kv),
    )

    assert discovery.calls == ["C1ABC", "C2DEF"]  # both attempted
    assert written == ["h2"]  # only the healthy channel persisted
    assert summary.deadline_exceeded is False
    # Watermark held at the prior value because C1ABC was quarantined.
    assert kv.data[TRUST_PACKET_DETECTION_WATERMARK_KEY] == {
        "value": watermark.isoformat()
    }


def test_incremental_holds_watermark_when_a_channel_write_fails() -> None:
    # A flush/commit failure on one channel is also a quarantine: its candidates
    # rolled back, so its window evidence is unprocessed -> hold the watermark.
    watermark = datetime.datetime(2026, 6, 12, 10, 0, tzinfo=datetime.timezone.utc)
    run_start = datetime.datetime(2026, 6, 12, 12, 0, tzinfo=datetime.timezone.utc)
    kv = _FakeKV(
        {TRUST_PACKET_DETECTION_WATERMARK_KEY: {"value": watermark.isoformat()}}
    )
    nodes = [_Node("C1ABC", "support"), _Node("C2DEF", "sales")]
    discovery = _FakeDiscovery({"C1ABC": (_Cluster("h1"),), "C2DEF": (_Cluster("h2"),)})

    def writer(
        db_session: Any,  # noqa: ARG001
        *,
        cluster: Any,
        **kwargs: Any,  # noqa: ARG001
    ) -> None:
        if cluster.cluster_hash == "h1":
            raise RuntimeError("flush failed: serialization error")

    summary = run_scheduled_detection_for_tenant(
        db_session=cast(Session, _FakeSession()),
        tenant_id="public",
        mode="incremental",
        now_fn=lambda: run_start,
        discovery_service=discovery,
        actor_provider=lambda _s: _actor(),
        external_group_provider=lambda _s, _u: [],
        channel_provider=lambda _s, _src, _email, _groups: nodes,
        candidate_writer=writer,
        kv_store_provider=lambda: cast(Any, kv),
    )

    assert summary.channels_processed == 2
    assert kv.data[TRUST_PACKET_DETECTION_WATERMARK_KEY] == {
        "value": watermark.isoformat()
    }


def test_summary_reports_quarantined_channel_count() -> None:
    # Observability (CEO 2A): the summary surfaces how many channels were
    # quarantined so the task log / alert can flag a run that lost evidence.
    class _Boom(_FakeDiscovery):
        def detect_candidate_clusters(
            self,
            *,
            db_session: Any,  # noqa: ARG002
            user: Any,  # noqa: ARG002
            request: Any,
            full_sweep: bool = False,  # noqa: ARG002
            business_types: Any = None,  # noqa: ARG002
        ) -> _Result:
            self.calls.append(request.channel.channel_id)
            if request.channel.channel_id == "C1ABC":
                raise RuntimeError("fill failed")
            return _Result((_Cluster("h2"),))

    summary, _, _ = _run(discovery=_Boom({}))
    assert summary.quarantined_channels == 1


def test_incremental_advances_watermark_when_no_channel_quarantined() -> None:
    # Control: a fully-covered run with NO failures still advances the watermark.
    watermark = datetime.datetime(2026, 6, 12, 10, 0, tzinfo=datetime.timezone.utc)
    run_start = datetime.datetime(2026, 6, 12, 12, 0, tzinfo=datetime.timezone.utc)
    kv = _FakeKV(
        {TRUST_PACKET_DETECTION_WATERMARK_KEY: {"value": watermark.isoformat()}}
    )
    nodes = [_Node("C1ABC", "support"), _Node("C2DEF", "sales")]
    discovery = _FakeDiscovery({n.raw_node_id: () for n in nodes})

    _run(
        nodes=nodes,
        mode="incremental",
        now_fn=lambda: run_start,
        discovery=discovery,
        kv_store_provider=lambda: cast(Any, kv),
    )

    assert kv.data[TRUST_PACKET_DETECTION_WATERMARK_KEY] == {
        "value": run_start.isoformat()
    }


def test_full_mode_uses_full_sweep_and_skips_watermark() -> None:
    kv = _FakeKV()
    discovery = _FakeDiscovery({"C1ABC": ()})

    run_scheduled_detection_for_tenant(
        db_session=cast(Session, _FakeSession()),
        tenant_id="t1",
        mode="full",
        now_fn=lambda: datetime.datetime(
            2026, 6, 12, 12, 0, tzinfo=datetime.timezone.utc
        ),
        discovery_service=cast(Any, discovery),
        actor_provider=lambda _s: cast(Any, SimpleNamespace(email="a@x.test")),
        external_group_provider=lambda _s, _u: [],
        channel_provider=lambda *_: [_Node("C1ABC", "#support")],
        kv_store_provider=lambda: cast(Any, kv),
    )

    assert discovery.captured_requests[0].full_sweep is True
    assert discovery.captured_requests[0].time_window is None
    assert TRUST_PACKET_DETECTION_WATERMARK_KEY not in kv.data


def test_business_types_are_forwarded_to_detection() -> None:
    # Catalog-fill wiring: when the orchestrator is given business_types it must
    # thread them into detect_candidate_clusters so the miner runs catalog-fill
    # mode (T5 filter + T9 re-key). A None default keeps the legacy path.
    from onyx.skills.trust_packet.catalog import BusinessType

    captured: list[Any] = []

    class _Capturing(_FakeDiscovery):
        def detect_candidate_clusters(
            self,
            *,
            db_session: Any,  # noqa: ARG002
            user: Any,  # noqa: ARG002
            request: Any,
            full_sweep: bool = False,  # noqa: ARG002
            business_types: Any = None,
        ) -> _Result:
            self.calls.append(request.channel.channel_id)
            captured.append(business_types)
            return _Result(())

    discovery = _Capturing({})
    _run(discovery=discovery, business_types=(BusinessType.ECOMMERCE,))

    assert captured  # detection ran
    assert all(bt == (BusinessType.ECOMMERCE,) for bt in captured)


def test_catalog_mode_builds_service_with_relaxed_caps() -> None:
    # When no discovery_service is injected, catalog mode must construct the
    # service with the relaxed catalog window caps (C8) so known catalog evidence
    # is not capped out by the open-ended defaults.
    from onyx.configs.app_configs import (
        TRUST_PACKET_DETECTION_CATALOG_MAX_WINDOWS_PER_CHANNEL,
    )
    from onyx.configs.app_configs import TRUST_PACKET_DETECTION_CATALOG_WINDOW_DOCS
    from onyx.skills.trust_packet.catalog import BusinessType

    captured: dict[str, int] = {}

    def _fake_service_factory(**kwargs: Any) -> Any:
        captured["window_docs"] = kwargs["window_docs"]
        captured["max_windows_per_channel"] = kwargs["max_windows_per_channel"]
        return _FakeDiscovery({})

    run_scheduled_detection_for_tenant(
        db_session=cast(Session, _FakeSession()),
        tenant_id="public",
        business_types=(BusinessType.ECOMMERCE,),
        service_factory=_fake_service_factory,
        actor_provider=lambda _s: _actor(),
        external_group_provider=lambda _s, _u: [],
        channel_provider=lambda _s, _src, _email, _groups: [_Node("C1ABC", "support")],
        kv_store_provider=lambda: cast(Any, _FakeKV()),
    )

    assert captured["window_docs"] == TRUST_PACKET_DETECTION_CATALOG_WINDOW_DOCS
    assert (
        captured["max_windows_per_channel"]
        == TRUST_PACKET_DETECTION_CATALOG_MAX_WINDOWS_PER_CHANNEL
    )


def test_run_trust_packet_detection_defaults_to_incremental() -> None:
    import inspect

    from onyx.background.celery.tasks.trust_packet_generation.detection import (
        run_trust_packet_detection,
    )

    sig = inspect.signature(run_trust_packet_detection)
    assert sig.parameters["mode"].default == "incremental"


def test_beat_detection_entry_has_no_mode_kwarg() -> None:
    from onyx.background.celery.tasks.beat_schedule import beat_task_templates

    entry = next(
        e
        for e in beat_task_templates
        if e["name"] == "check-for-trust-packet-detection"
    )
    assert "kwargs" not in entry
    assert "args" not in entry.get("options", {})


def _boom_on_c1() -> Any:
    class _Boom(_FakeDiscovery):
        def detect_candidate_clusters(
            self,
            *,
            db_session: Any,  # noqa: ARG002
            user: Any,  # noqa: ARG002
            request: Any,
            full_sweep: bool = False,  # noqa: ARG002
            business_types: Any = None,  # noqa: ARG002
        ) -> _Result:
            self.calls.append(request.channel.channel_id)
            if request.channel.channel_id == "C1ABC":
                raise RuntimeError("poison channel: fill always fails")
            return _Result((_Cluster("h2"),))

    return _Boom({})


def test_quarantine_gives_up_and_advances_watermark_after_threshold() -> None:
    # Finding 1 (livelock): a channel that has already failed N-1 consecutive runs
    # and fails again hits the give-up threshold. It must STOP pinning the
    # watermark so a permanently-broken channel cannot livelock detection forever.
    watermark = datetime.datetime(2026, 6, 12, 10, 0, tzinfo=datetime.timezone.utc)
    run_start = datetime.datetime(2026, 6, 12, 12, 0, tzinfo=datetime.timezone.utc)
    # Seed C1ABC's streak at 2 so this run (the 3rd consecutive failure) gives up.
    kv = _FakeKV(
        {
            TRUST_PACKET_DETECTION_WATERMARK_KEY: {"value": watermark.isoformat()},
            _quarantine_count_key("C1ABC"): {"value": "2"},
        }
    )

    summary, _, _ = _run(
        mode="incremental",
        now_fn=lambda: run_start,
        discovery=_boom_on_c1(),
        kv_store_provider=lambda: cast(Any, kv),
        quarantine_giveup_runs=3,
    )

    assert summary.quarantined_channels == 1
    assert summary.given_up_channels == 1
    # Watermark ADVANCES because the only failing channel was given up.
    assert kv.data[TRUST_PACKET_DETECTION_WATERMARK_KEY] == {
        "value": run_start.isoformat()
    }
    # The streak is reset so the next window gets a fresh quarantine budget.
    assert _quarantine_count_key("C1ABC") not in kv.data


def test_quarantine_below_threshold_still_holds_watermark() -> None:
    # A channel that has failed fewer than N consecutive runs is still within its
    # retry budget: it pins the watermark and its streak is incremented.
    watermark = datetime.datetime(2026, 6, 12, 10, 0, tzinfo=datetime.timezone.utc)
    run_start = datetime.datetime(2026, 6, 12, 12, 0, tzinfo=datetime.timezone.utc)
    kv = _FakeKV(
        {TRUST_PACKET_DETECTION_WATERMARK_KEY: {"value": watermark.isoformat()}}
    )

    summary, _, _ = _run(
        mode="incremental",
        now_fn=lambda: run_start,
        discovery=_boom_on_c1(),
        kv_store_provider=lambda: cast(Any, kv),
        quarantine_giveup_runs=3,
    )

    assert summary.quarantined_channels == 1
    assert summary.given_up_channels == 0
    # Watermark HELD; streak recorded as the first consecutive failure.
    assert kv.data[TRUST_PACKET_DETECTION_WATERMARK_KEY] == {
        "value": watermark.isoformat()
    }
    assert kv.data[_quarantine_count_key("C1ABC")] == {"value": "1"}


def test_successful_mine_resets_quarantine_streak() -> None:
    # A channel that recovers must reset its consecutive-quarantine counter so a
    # later isolated failure starts counting from zero (no premature give-up).
    kv = _FakeKV({_quarantine_count_key("C1ABC"): {"value": "2"}})

    _run(kv_store_provider=lambda: cast(Any, kv))

    assert _quarantine_count_key("C1ABC") not in kv.data


def test_empty_business_types_is_rejected() -> None:
    # Finding 2 companion guard: an empty tuple is not legacy mode and would drop
    # every candidate in catalog mode — reject it loudly at the orchestrator.
    with pytest.raises(ValueError, match="business_types must be non-empty"):
        _run(business_types=())


def test_resolve_business_types_parses_and_filters() -> None:
    # Finding 4 plumbing: the celery task coerces caller-supplied strings into the
    # catalog enum. None/empty/all-unrecognized -> None (legacy, never an empty
    # catalog that would drop everything); unknown members are dropped.
    from onyx.background.celery.tasks.trust_packet_generation.detection import (
        _resolve_business_types,
    )
    from onyx.skills.trust_packet.catalog import BusinessType

    assert _resolve_business_types(None, tenant_id="t") is None
    assert _resolve_business_types([], tenant_id="t") is None
    assert _resolve_business_types(["nonsense"], tenant_id="t") is None
    assert _resolve_business_types(
        [BusinessType.ECOMMERCE.value, "nonsense"], tenant_id="t"
    ) == (BusinessType.ECOMMERCE,)
