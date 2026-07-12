from __future__ import annotations

import datetime
from typing import Any
from uuid import UUID
from uuid import uuid4

from onyx.skills.trust_packet.authoring_schema import SlackSkillCandidate
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryEvidenceRef
from onyx.skills.trust_packet.auto_pr import _slack_candidate_from_payload
from onyx.skills.trust_packet.auto_pr import run_auto_pr_cycle_for_tenant
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus


def _utc() -> datetime.datetime:
    return datetime.datetime(2026, 6, 10, tzinfo=datetime.timezone.utc)


def _sample_slack_candidate() -> SlackSkillCandidate:
    return SlackSkillCandidate(
        candidate_id="refund_eligibility_abc123def456",
        title="Refund eligibility",
        skill_slug="refund_eligibility",
        structure_reference_slug="refund_eligibility",
        skill_summary="Is this refund within policy?",
        likely_trigger="customer asks for a refund",
        required_inputs=("order_id",),
        runtime_hint="slack",
        confidence=0.9,
        evidence_refs=(
            SlackSkillDiscoveryEvidenceRef(
                rank=1,
                source_id="src",
                document_id="C0BA1V2K269__1700000000.000001",
                channel_id="C0BA1V2K269",
                message_ts="1700000000.000001",
                content_hash="sha256:" + "a" * 64,
                excerpt="e",
                summary="s",
            ),
        ),
    )


def test_slack_candidate_from_payload_strips_catalog_version() -> None:
    # REGRESSION: candidate_payload for a catalog-fill row is the SlackSkillCandidate
    # dump PLUS a catalog_version metadata key. SlackSkillCandidate is extra="forbid",
    # so the bridge must strip catalog_version before validating — otherwise no
    # catalog-fill candidate could ever bridge to generation (extra_forbidden).
    cand = _sample_slack_candidate()
    payload = {**cand.model_dump(mode="json"), "catalog_version": "2026-06-20-v1"}

    assert _slack_candidate_from_payload(payload) == cand


def test_slack_candidate_from_payload_without_catalog_version() -> None:
    # Legacy payloads (no catalog_version stamp) validate unchanged.
    cand = _sample_slack_candidate()

    assert _slack_candidate_from_payload(cand.model_dump(mode="json")) == cand


class _Candidate:
    def __init__(
        self,
        *,
        cluster_hash: str,
        confidence: float,
        status: str = "detected",
        channel_id: str | None = "C1ABC",
        payload: dict[str, Any] | None = None,
        evidence_docs: int = 3,
        recurrence: int = 1,
    ) -> None:
        self.cluster_hash = cluster_hash
        self.confidence = confidence
        self.status = status
        self.channel_id = channel_id
        self.candidate_payload = payload or {}
        self.skill_slug = "refund_eligibility"
        self.generation_run_id: UUID | None = None
        self.source_bundle_hash: str | None = None
        self.pr_url: str | None = None
        self.status_updated_at = _utc()
        self.dismissed_at: datetime.datetime | None = None
        # Evidence signals the auto-PR gate derives evidence_strength() from.
        # Default (3 distinct docs, 1 member) -> strength 0.5, clears the 0.4
        # default gate; weak/boundary cases override these per test.
        self.evidence_refs: list[dict[str, Any]] = [
            {"document_id": f"D{i}", "content_hash": f"h{i}"}
            for i in range(evidence_docs)
        ]
        self.member_candidate_ids: list[str] = [
            f"m{i}" for i in range(max(recurrence, 1))
        ]


class _Snapshot:
    snapshot_hash = "sha256:" + "a" * 64
    skill_slug = "refund_eligibility"


class _Prepared:
    def __init__(self) -> None:
        self.snapshot = _Snapshot()
        self.request = _FakeRequest()


class _FakeRequest:
    skill_slug = "refund_eligibility"

    def eval_case_ids_dummy(self) -> tuple[str, ...]:
        return ("a",)


class _FakeDiscovery:
    def __init__(self) -> None:
        self.calls = 0

    def prepare_discovered_authoring_request(self, **_kwargs: Any) -> _Prepared:
        self.calls += 1
        return _Prepared()


class _Run:
    def __init__(self, run_id: UUID, status: str) -> None:
        self.id = run_id
        self.status = status


class _Projection:
    def __init__(self, pr_url: str | None, publish_state: str) -> None:
        self.pr_url = pr_url
        self.publish_state = publish_state


class _Session:
    def __init__(self) -> None:
        self.commits = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        pass


class _FakeInstall:
    target_owner = "parthgupta812"
    target_repo = "Skills"


class _FakeRepublish:
    def __init__(self) -> None:
        self.calls: list[tuple[UUID, str]] = []

    def __call__(self, run_id: UUID, tenant_id: str) -> None:
        self.calls.append((run_id, tenant_id))


def _deps(**overrides: Any) -> dict[str, Any]:
    """Default injected collaborators; override per test."""
    enqueued: list[UUID] = []
    transitions: list[tuple[str, str]] = []

    def fake_bridge(
        db_session: Any,  # noqa: ARG001
        *,
        candidate: Any,
        user: Any,  # noqa: ARG001
        discovery_service: Any,  # noqa: ARG001
        actor: str,  # noqa: ARG001
        now: Any,  # noqa: ARG001
        enqueue_generation: Any,
    ) -> UUID:
        run_id = uuid4()
        candidate.generation_run_id = run_id
        candidate.source_bundle_hash = _Snapshot.snapshot_hash
        enqueue_generation(run_id)
        return run_id

    def fake_status_updater(
        _s: Any,
        *,
        candidate: Any,
        requested_status: Any,
        now: Any,  # noqa: ARG001
        generation_run_id: UUID | None = None,
        source_bundle_hash: str | None = None,  # noqa: ARG001
        pr_url: str | None = None,
    ) -> Any:
        transitions.append((candidate.cluster_hash, requested_status.value))
        candidate.status = requested_status.value
        if generation_run_id is not None:
            candidate.generation_run_id = generation_run_id
        if pr_url is not None:
            candidate.pr_url = pr_url
        return candidate

    base: dict[str, Any] = {
        "actor_provider": lambda _s: _Actor(),
        "detected_provider": overrides.pop("detected_provider", lambda _s: []),
        "in_flight_provider": overrides.pop("in_flight_provider", lambda _s: []),
        "orphan_provider": overrides.pop("orphan_provider", lambda _s: []),
        "reset_fn": overrides.pop("reset_fn", _fake_reset),
        "status_updater": overrides.pop("status_updater", fake_status_updater),
        "enqueue_generation": overrides.pop("enqueue_generation", enqueued.append),
        "bridge_fn": overrides.pop("bridge_fn", fake_bridge),
        "run_provider": overrides.pop("run_provider", lambda _s, _rid: None),
        "projection_provider": overrides.pop(
            "projection_provider", lambda _s, _rid: None
        ),
        "install_provider": overrides.pop(
            "install_provider", lambda _s: _FakeInstall()
        ),
        "republish_fn": overrides.pop("republish_fn", _FakeRepublish()),
        "_transitions": transitions,
        "_enqueued": enqueued,
    }
    base.update(overrides)
    base["_republish"] = base["republish_fn"]
    return base


class _Actor:
    email = "actor@example.com"
    id = uuid4()


def _public(deps: dict[str, Any]) -> dict[str, Any]:
    """Strip private test-bookkeeping keys before passing to the cycle."""
    return {k: v for k, v in deps.items() if not k.startswith("_")}


def _fake_reset(_s: Any, *, candidate: Any, now: Any) -> Any:  # noqa: ARG001
    candidate.status = CandidateSkillStatus.DETECTED.value
    candidate.generation_run_id = None
    candidate.source_bundle_hash = None
    candidate.pr_url = None
    return candidate


def test_weak_evidence_candidate_stays_detected_no_enqueue() -> None:
    # 2 distinct docs, seen once -> strength 0.33 < 0.4 gate. High LLM confidence
    # must NOT rescue it: the gate keys on evidence_strength, not self-report.
    low = _Candidate(cluster_hash="low", confidence=0.95, evidence_docs=2, recurrence=1)
    deps = _deps(detected_provider=lambda _s: [low])
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.4,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert low.status == CandidateSkillStatus.DETECTED.value
    assert deps["_enqueued"] == []
    assert summary.advanced == 0


def test_strong_evidence_candidate_advances_and_enqueues() -> None:
    # 3 distinct docs -> strength 0.5 >= 0.4 gate. Low LLM confidence is ignored.
    hi = _Candidate(cluster_hash="hi", confidence=0.05, evidence_docs=3, recurrence=1)
    deps = _deps(detected_provider=lambda _s: [hi])
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.4,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert hi.status == CandidateSkillStatus.PENDING_GENERATION.value
    assert len(deps["_enqueued"]) == 1
    assert summary.advanced == 1


def test_evidence_strength_gate_ignores_llm_confidence() -> None:
    # Single doc seen once -> strength 0.0, despite a near-perfect LLM confidence.
    # Confirms the gate no longer reads candidate.confidence.
    weak = _Candidate(
        cluster_hash="weak", confidence=0.99, evidence_docs=1, recurrence=1
    )
    deps = _deps(detected_provider=lambda _s: [weak])
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.4,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert weak.status == CandidateSkillStatus.DETECTED.value
    assert summary.advanced == 0


def test_evidence_strength_gate_boundary_is_inclusive() -> None:
    # strength == threshold advances (inclusive >=); just-below stays.
    at = _Candidate(cluster_hash="at", confidence=0.0, evidence_docs=3, recurrence=1)
    below = _Candidate(
        cluster_hash="below", confidence=1.0, evidence_docs=2, recurrence=2
    )
    deps = _deps(detected_provider=lambda _s: [at, below])
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.5,  # exactly evidence_strength(docs=3, recur=1)
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert at.status == CandidateSkillStatus.PENDING_GENERATION.value
    assert below.status == CandidateSkillStatus.DETECTED.value
    assert summary.advanced == 1


def test_force_advance_slugs_bypasses_gate_for_listed_slug_only() -> None:
    # DEMO scoping: force_advance_slugs lets a weak (strength 0.0) candidate of a
    # listed slug advance, while a weak candidate of any OTHER slug still obeys the
    # normal gate. Proves the demo bypass is scoped, NOT a blanket gate removal.
    weak_refund = _Candidate(
        cluster_hash="refund", confidence=0.0, evidence_docs=1, recurrence=1
    )
    weak_other = _Candidate(
        cluster_hash="other", confidence=0.0, evidence_docs=1, recurrence=1
    )
    weak_other.skill_slug = "incident_severity_assessment"
    deps = _deps(detected_provider=lambda _s: [weak_refund, weak_other])
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.4,
        force_advance_slugs=frozenset({"refund_eligibility"}),
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert weak_refund.status == CandidateSkillStatus.PENDING_GENERATION.value
    assert weak_other.status == CandidateSkillStatus.DETECTED.value
    assert summary.advanced == 1


def test_force_advance_slugs_defaults_to_normal_gate() -> None:
    # Default (empty set, the normal-operation value) leaves the gate unchanged:
    # a weak refund candidate stays DETECTED — strict no-op.
    weak_refund = _Candidate(
        cluster_hash="refund", confidence=0.0, evidence_docs=1, recurrence=1
    )
    deps = _deps(detected_provider=lambda _s: [weak_refund])
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.4,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert weak_refund.status == CandidateSkillStatus.DETECTED.value
    assert summary.advanced == 0


def test_reconcile_succeeded_run_with_pr_reaches_opened() -> None:
    inflight = _Candidate(
        cluster_hash="x", confidence=0.95, status="pending_generation"
    )
    inflight.generation_run_id = uuid4()
    run = _Run(inflight.generation_run_id, "succeeded")
    proj = _Projection("https://github.com/parthgupta812/Skills/pull/3", "created")
    deps = _deps(
        in_flight_provider=lambda _s: [inflight],
        run_provider=lambda _s, _rid: run,
        projection_provider=lambda _s, _rid: proj,
    )
    run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert inflight.status == CandidateSkillStatus.OPENED.value
    assert inflight.pr_url is not None
    assert inflight.pr_url.endswith("/pull/3")


def test_reconcile_succeeded_run_without_pr_stops_at_pending_pr() -> None:
    inflight = _Candidate(
        cluster_hash="y", confidence=0.95, status="pending_generation"
    )
    inflight.generation_run_id = uuid4()
    run = _Run(inflight.generation_run_id, "succeeded")
    proj = _Projection(None, "publish_not_configured")
    deps = _deps(
        in_flight_provider=lambda _s: [inflight],
        run_provider=lambda _s, _rid: run,
        projection_provider=lambda _s, _rid: proj,
    )
    run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert inflight.status == CandidateSkillStatus.PENDING_PR.value
    assert inflight.pr_url is None


def test_reconcile_running_run_stays_pending_generation() -> None:
    inflight = _Candidate(
        cluster_hash="z", confidence=0.95, status="pending_generation"
    )
    inflight.generation_run_id = uuid4()
    run = _Run(inflight.generation_run_id, "running")
    deps = _deps(
        in_flight_provider=lambda _s: [inflight],
        run_provider=lambda _s, _rid: run,
        projection_provider=lambda _s, _rid: None,
    )
    run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert inflight.status == CandidateSkillStatus.PENDING_GENERATION.value


def test_reconcile_failed_run_parks_candidate_at_failed() -> None:
    inflight = _Candidate(
        cluster_hash="f", confidence=0.95, status="pending_generation"
    )
    inflight.generation_run_id = uuid4()
    run = _Run(inflight.generation_run_id, "failed")
    deps = _deps(
        in_flight_provider=lambda _s: [inflight],
        run_provider=lambda _s, _rid: run,
        projection_provider=lambda _s, _rid: None,
    )
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert inflight.status == CandidateSkillStatus.FAILED.value
    assert summary.failed == 1
    assert summary.opened == 0
    # Exactly one transition into FAILED — no looping back through the ladder.
    assert deps["_transitions"] == [("f", CandidateSkillStatus.FAILED.value)]


def test_reconcile_deadline_exceeded_run_parks_candidate_at_failed() -> None:
    inflight = _Candidate(
        cluster_hash="d", confidence=0.95, status="pending_generation"
    )
    inflight.generation_run_id = uuid4()
    run = _Run(inflight.generation_run_id, "deadline_exceeded")
    deps = _deps(
        in_flight_provider=lambda _s: [inflight],
        run_provider=lambda _s, _rid: run,
        projection_provider=lambda _s, _rid: None,
    )
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert inflight.status == CandidateSkillStatus.FAILED.value
    assert summary.failed == 1


def test_reconcile_already_failed_candidate_is_noop() -> None:
    # A candidate that somehow re-enters reconcile while already FAILED must not
    # raise an invalid-transition error or re-transition.
    inflight = _Candidate(cluster_hash="ff", confidence=0.95, status="failed")
    inflight.generation_run_id = uuid4()
    run = _Run(inflight.generation_run_id, "failed")
    deps = _deps(
        in_flight_provider=lambda _s: [inflight],
        run_provider=lambda _s, _rid: run,
        projection_provider=lambda _s, _rid: None,
    )
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert inflight.status == CandidateSkillStatus.FAILED.value
    assert deps["_transitions"] == []
    assert summary.errors == 0


def test_reconcile_skips_dismissed_in_flight_candidate() -> None:
    # A reviewer dismissed a PENDING_PR candidate whose run succeeded with an
    # open-able PR. The next cycle must NOT advance it to OPENED — that would open
    # the GitHub PR the reviewer just tried to kill.
    dismissed = _Candidate(cluster_hash="dz", confidence=0.95, status="pending_pr")
    dismissed.generation_run_id = uuid4()
    dismissed.dismissed_at = _utc()
    run = _Run(dismissed.generation_run_id, "succeeded")
    proj = _Projection("https://github.com/parthgupta812/Skills/pull/9", "created")
    deps = _deps(
        in_flight_provider=lambda _s: [dismissed],
        run_provider=lambda _s, _rid: run,
        projection_provider=lambda _s, _rid: proj,
    )
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert dismissed.status == CandidateSkillStatus.PENDING_PR.value
    assert dismissed.pr_url is None
    assert summary.opened == 0
    assert deps["_transitions"] == []


def test_no_actor_skips_cycle() -> None:
    hi = _Candidate(cluster_hash="hi", confidence=0.95)
    deps = _deps(detected_provider=lambda _s: [hi])
    deps["actor_provider"] = lambda _s: None
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert hi.status == CandidateSkillStatus.DETECTED.value
    assert summary.advanced == 0


def test_drift_detected_candidate_is_bridged_and_advanced() -> None:
    # A DRIFT_DETECTED, high-confidence candidate must be gated like DETECTED:
    # bridged into a generation run and advanced to PENDING_GENERATION. The auto-PR
    # entry pass must include drift candidates so re-detected clusters ride the
    # same rails as fresh ones (Phase 18).
    drift = _Candidate(cluster_hash="drift", confidence=0.95, status="drift_detected")
    deps = _deps(detected_provider=lambda _s: [drift])
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.4,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert drift.status == CandidateSkillStatus.PENDING_GENERATION.value
    assert len(deps["_enqueued"]) == 1
    assert summary.advanced == 1
    assert deps["_transitions"] == [
        ("drift", CandidateSkillStatus.PENDING_GENERATION.value)
    ]


def test_module_makes_no_direct_llm_calls() -> None:
    """Done #5: the orchestration delegates all LLM use to the traced discovery
    service — it must not call get_default_llm or .invoke itself."""
    import inspect

    from onyx.skills.trust_packet import auto_pr

    src = inspect.getsource(auto_pr)
    assert "get_default_llm" not in src
    assert ".invoke(" not in src


def test_orphan_sweep_resets_failed_candidate_with_null_run() -> None:
    # The 10-stuck-rows case: FAILED with generation_run_id already NULLed by an
    # earlier skill delete (FK ON DELETE SET NULL).
    orphan = _Candidate(cluster_hash="o1", confidence=0.4, status="failed")
    orphan.generation_run_id = None
    deps = _deps(
        in_flight_provider=lambda _s: [],
        detected_provider=lambda _s: [],
        orphan_provider=lambda _s: [orphan],
        reset_fn=_fake_reset,
    )
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert orphan.status == CandidateSkillStatus.DETECTED.value
    assert orphan.generation_run_id is None
    assert summary.orphans_reset == 1


def test_orphan_sweep_resets_pending_candidate_whose_run_vanished() -> None:
    orphan = _Candidate(cluster_hash="o2", confidence=0.9, status="pending_generation")
    orphan.generation_run_id = uuid4()
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(
            _deps(
                in_flight_provider=lambda _s: [],
                detected_provider=lambda _s: [],
                orphan_provider=lambda _s: [orphan],
                reset_fn=_fake_reset,
                run_provider=lambda _s, _rid: None,  # run no longer resolves
            )
        ),
    )
    assert orphan.status == CandidateSkillStatus.DETECTED.value
    assert summary.orphans_reset == 1


def test_orphan_sweep_skips_failed_candidate_with_intact_run() -> None:
    # FAILED with a real failed run must NOT be reset — avoids infinite fail loops.
    keep = _Candidate(cluster_hash="o3", confidence=0.9, status="failed")
    keep.generation_run_id = uuid4()
    run = _Run(keep.generation_run_id, "failed")
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(
            _deps(
                in_flight_provider=lambda _s: [],
                detected_provider=lambda _s: [],
                orphan_provider=lambda _s: [keep],
                reset_fn=_fake_reset,
                run_provider=lambda _s, _rid: run,
            )
        ),
    )
    assert keep.status == CandidateSkillStatus.FAILED.value
    assert summary.orphans_reset == 0


def test_orphan_sweep_default_summary_field_is_zero() -> None:
    # Cycles that don't sweep still expose the new counter.
    summary = run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(_deps()),
    )
    assert summary.orphans_reset == 0


def test_reconcile_pending_pr_enqueues_republish() -> None:
    """A PENDING_PR candidate whose run succeeded but whose projection is in a
    retryable publish state (app_uninstalled) must re-enqueue republish
    instead of wedging the backlog (D-07)."""

    inflight = _Candidate(cluster_hash="wedged", confidence=0.95, status="pending_pr")
    inflight.generation_run_id = uuid4()
    run = _Run(inflight.generation_run_id, "succeeded")
    proj = _Projection(None, "app_uninstalled")
    republish = _FakeRepublish()
    deps = _deps(
        in_flight_provider=lambda _s: [inflight],
        run_provider=lambda _s, _rid: run,
        projection_provider=lambda _s, _rid: proj,
        republish_fn=republish,
    )
    run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert inflight.status == CandidateSkillStatus.PENDING_PR.value
    assert republish.calls == [(inflight.generation_run_id, "public")]


def test_reconcile_pending_pr_terminal_state_does_not_republish() -> None:
    """A non-retryable terminal publish state (pr_merged) must NOT re-enqueue."""

    inflight = _Candidate(cluster_hash="merged", confidence=0.95, status="pending_pr")
    inflight.generation_run_id = uuid4()
    run = _Run(inflight.generation_run_id, "succeeded")
    proj = _Projection(None, "pr_merged")
    republish = _FakeRepublish()
    deps = _deps(
        in_flight_provider=lambda _s: [inflight],
        run_provider=lambda _s, _rid: run,
        projection_provider=lambda _s, _rid: proj,
        republish_fn=republish,
    )
    run_auto_pr_cycle_for_tenant(
        db_session=_Session(),
        tenant_id="public",
        threshold=0.7,
        discovery_service=_FakeDiscovery(),
        now_fn=_utc,
        **_public(deps),
    )
    assert republish.calls == []
