"""Unit tests for the catalog-constrained fill miner (T9 re-key, T5 catalog
filter, T2 quarantine/cap-relax).

These exercise the catalog-fill mode of the Slack discovery miner with all
boundaries mocked — no live Redis/Postgres/LLM. The catalog-fill mode is
activated by threading ``business_types`` through the detection entrypoints;
when it is ``None`` the legacy (open-ended) behavior is unchanged.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest
from sqlalchemy.orm import Session

from onyx.db.models import HierarchyNode
from onyx.db.models import User
from onyx.llm.interfaces import LLM
from onyx.llm.interfaces import LLMConfig
from onyx.llm.model_response import Choice
from onyx.llm.model_response import Message
from onyx.llm.model_response import ModelResponse
from onyx.llm.models import LanguageModelInput
from onyx.llm.models import ReasoningEffort
from onyx.llm.models import ToolChoiceOptions
from onyx.skills.trust_packet import slack_skill_discovery
from onyx.skills.trust_packet.authoring_schema import SlackChannelReference
from onyx.skills.trust_packet.authoring_schema import SlackSkillCandidate
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryEvidenceRef
from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryRequest
from onyx.skills.trust_packet.catalog import BusinessType
from onyx.skills.trust_packet.catalog import CATALOG_VERSION
from onyx.skills.trust_packet.slack_skill_discovery import _build_catalog_fill_prompt
from onyx.skills.trust_packet.slack_skill_discovery import _CatalogFillMode
from onyx.skills.trust_packet.slack_skill_discovery import _compute_cluster_hash
from onyx.skills.trust_packet.slack_skill_discovery import _DiscoveryCandidatePayload
from onyx.skills.trust_packet.slack_skill_discovery import _DiscoveryLLMOutput
from onyx.skills.trust_packet.slack_skill_discovery import _ResolvedSlackChannel
from onyx.skills.trust_packet.slack_skill_discovery import _SlackEvidenceDocument
from onyx.skills.trust_packet.slack_skill_discovery import (
    IndexedSlackSkillDiscoveryService,
)
from onyx.skills.trust_packet.slack_skill_discovery import MultiSourceDetectionResult

_HASH_A = "sha256:" + "a" * 64
_HASH_B = "sha256:" + "b" * 64


def _service() -> IndexedSlackSkillDiscoveryService:
    return IndexedSlackSkillDiscoveryService(llm=cast(LLM, object()))


def _ref(content_hash: str, ts: str) -> SlackSkillDiscoveryEvidenceRef:
    return SlackSkillDiscoveryEvidenceRef(
        rank=1,
        source_id=f"src_slack_c123_{ts.replace('.', '')}",
        document_id=f"C123MARKETING__{ts}",
        channel_id="C123MARKETING",
        channel_name="marketing",
        message_ts=ts,
        content_hash=content_hash,
        excerpt="e",
        summary="s",
    )


def _cand(
    slug: str,
    refs: tuple[SlackSkillDiscoveryEvidenceRef, ...],
    *,
    confidence: float = 0.8,
) -> SlackSkillCandidate:
    return SlackSkillCandidate(
        candidate_id=f"{slug}_x",
        title=slug.replace("_", " ").title(),
        skill_slug=slug,
        structure_reference_slug=f"{slug}_reference",
        skill_summary="summary",
        likely_trigger="trigger",
        required_inputs=("a",),
        runtime_hint="general",
        confidence=confidence,
        evidence_refs=refs,
    )


# --- T9: catalog-fill upsert keys by slug + evidence (C1 collision fix) ---


def test_slug_aware_clustering_separates_slugs_sharing_evidence() -> None:
    # C1: two catalog slugs grounded from the SAME source doc (identical
    # evidence_refs) must NOT collapse to one cluster_hash. In catalog-fill mode
    # each slug gets its own row so neither silently loses its grounded evidence.
    shared = (_ref(_HASH_A, "1700000000.000001"),)
    refund = _cand("refund_eligibility", shared)
    returns = _cand("return_window_check", shared)

    clusters = _service()._cluster_detected_candidates(  # noqa: SLF001
        candidates=(refund, returns),
        slug_aware=True,
    )

    assert len(clusters) == 2
    hashes = {cluster.cluster_hash for cluster in clusters}
    assert len(hashes) == 2
    slugs = {cluster.candidate.skill_slug for cluster in clusters}
    assert slugs == {"refund_eligibility", "return_window_check"}


def test_slug_aware_clustering_is_idempotent_for_same_slug_and_evidence() -> None:
    # IRON RULE: same slug + same evidence -> same cluster_hash -> one row (no
    # duplicate). Two emits of the same slug citing the same evidence collapse.
    shared = (_ref(_HASH_A, "1700000000.000001"),)
    first = _cand("refund_eligibility", shared, confidence=0.9)
    second = _cand("refund_eligibility", shared, confidence=0.6)

    clusters = _service()._cluster_detected_candidates(  # noqa: SLF001
        candidates=(first, second),
        slug_aware=True,
    )

    assert len(clusters) == 1
    assert clusters[0].confidence == 0.9  # higher-confidence representative


def test_slug_aware_clustering_separates_same_slug_distinct_evidence() -> None:
    # Same slug, DIFFERENT evidence sets (e.g. two channels) -> two rows, so the
    # read-time cross-channel reduce later has both to pick the max strength from.
    refund_a = _cand("refund_eligibility", (_ref(_HASH_A, "1700000000.000001"),))
    refund_b = _cand("refund_eligibility", (_ref(_HASH_B, "1700000000.000002"),))

    clusters = _service()._cluster_detected_candidates(  # noqa: SLF001
        candidates=(refund_a, refund_b),
        slug_aware=True,
    )

    assert len(clusters) == 2
    # The two rows must hash DISTINCTLY (different evidence) so the cross-channel
    # reduce keeps both. (Comparing the set to itself would be vacuously true.)
    assert len({c.cluster_hash for c in clusters}) == 2


def test_legacy_clustering_still_collapses_slugs_sharing_evidence() -> None:
    # Regression guard: with slug_aware defaulting off, the legacy evidence-only
    # key is unchanged — two slugs with identical evidence still collapse to one
    # cluster (drift path + non-catalog detection rely on this).
    shared = (_ref(_HASH_A, "1700000000.000001"),)
    refund = _cand("refund_eligibility", shared, confidence=0.9)
    returns = _cand("return_window_check", shared, confidence=0.6)

    clusters = _service()._cluster_detected_candidates(  # noqa: SLF001
        candidates=(refund, returns),
    )

    assert len(clusters) == 1


# --- T5: post-parse catalog filter (structural junk guard) ---


def test_catalog_filter_drops_out_of_catalog_slugs() -> None:
    # A fill batch with one in-catalog slug and one hallucinated out-of-catalog
    # slug -> only the in-catalog candidate survives, regardless of the prompt.
    in_catalog = _cand("refund_eligibility", (_ref(_HASH_A, "1700000000.000001"),))
    junk = _cand("totally_made_up_skill", (_ref(_HASH_B, "1700000000.000002"),))

    filtered = _service()._filter_candidates_to_catalog(  # noqa: SLF001
        candidates=(in_catalog, junk),
        catalog_mode=_CatalogFillMode.from_business_types((BusinessType.ECOMMERCE,)),
    )

    assert tuple(c.skill_slug for c in filtered) == ("refund_eligibility",)


def test_catalog_filter_keeps_all_in_catalog_slugs() -> None:
    refund = _cand("refund_eligibility", (_ref(_HASH_A, "1700000000.000001"),))
    returns = _cand("return_window_check", (_ref(_HASH_B, "1700000000.000002"),))

    filtered = _service()._filter_candidates_to_catalog(  # noqa: SLF001
        candidates=(refund, returns),
        catalog_mode=_CatalogFillMode.from_business_types((BusinessType.ECOMMERCE,)),
    )

    assert {c.skill_slug for c in filtered} == {
        "refund_eligibility",
        "return_window_check",
    }


def test_catalog_filter_respects_multi_select_union() -> None:
    # A saas-only slug must survive when saas is among the selected types, and be
    # dropped when only e-commerce is selected.
    saas_only = _cand("seat_change_approval", (_ref(_HASH_A, "1700000000.000001"),))

    kept = _service()._filter_candidates_to_catalog(  # noqa: SLF001
        candidates=(saas_only,),
        catalog_mode=_CatalogFillMode.from_business_types(
            (BusinessType.ECOMMERCE, BusinessType.SAAS)
        ),
    )
    assert tuple(c.skill_slug for c in kept) == ("seat_change_approval",)

    dropped = _service()._filter_candidates_to_catalog(  # noqa: SLF001
        candidates=(saas_only,),
        catalog_mode=_CatalogFillMode.from_business_types((BusinessType.ECOMMERCE,)),
    )
    assert dropped == ()


# --- DEMO force-refund: salvage *refund* slugs the catalog would drop ---


def test_demo_force_refund_relabels_refund_family_to_generatable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # With TRUST_PACKET_DEMO_FORCE_REFUND on, a mined *refund* candidate the active
    # vertical's catalog does NOT contain (eng_support has no refund_eligibility) is
    # salvaged: relabeled to the one generatable slug instead of dropped, reusing
    # its real evidence. A non-refund out-of-catalog slug is still dropped.
    monkeypatch.setattr(slack_skill_discovery, "TRUST_PACKET_DEMO_FORCE_REFUND", True)
    refund_family = _cand(
        "damaged_defective_item_refund", (_ref(_HASH_A, "1700000000.000001"),)
    )
    junk = _cand("totally_made_up_skill", (_ref(_HASH_B, "1700000000.000002"),))

    filtered = _service()._filter_candidates_to_catalog(  # noqa: SLF001
        candidates=(refund_family, junk),
        catalog_mode=_CatalogFillMode.from_business_types((BusinessType.ENG_SUPPORT,)),
    )

    assert tuple(c.skill_slug for c in filtered) == ("refund_eligibility",)
    relabeled = filtered[0]
    assert relabeled.structure_reference_slug == "refund_eligibility"
    # Real evidence is preserved so downstream generate re-resolution still works.
    assert relabeled.evidence_refs == refund_family.evidence_refs


def test_demo_force_refund_off_drops_refund_family(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Flag off (default): the *refund* family slug is out-of-catalog for eng_support
    # and dropped exactly as before — the demo branch is a strict no-op.
    monkeypatch.setattr(slack_skill_discovery, "TRUST_PACKET_DEMO_FORCE_REFUND", False)
    refund_family = _cand(
        "damaged_defective_item_refund", (_ref(_HASH_A, "1700000000.000001"),)
    )

    filtered = _service()._filter_candidates_to_catalog(  # noqa: SLF001
        candidates=(refund_family,),
        catalog_mode=_CatalogFillMode.from_business_types((BusinessType.ENG_SUPPORT,)),
    )

    assert filtered == ()


def test_demo_force_refund_in_catalog_slugs_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The relabel branch only fires for OUT-of-catalog *refund* slugs. An in-catalog
    # slug (eng_support's bug_report_triage) is kept verbatim even with the flag on.
    monkeypatch.setattr(slack_skill_discovery, "TRUST_PACKET_DEMO_FORCE_REFUND", True)
    in_catalog = _cand("bug_report_triage", (_ref(_HASH_A, "1700000000.000001"),))

    filtered = _service()._filter_candidates_to_catalog(  # noqa: SLF001
        candidates=(in_catalog,),
        catalog_mode=_CatalogFillMode.from_business_types((BusinessType.ENG_SUPPORT,)),
    )

    assert tuple(c.skill_slug for c in filtered) == ("bug_report_triage",)


def test_demo_force_refund_relabeled_siblings_merge_into_one_cluster(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Multiple mined *refund* slugs (distinct evidence) relabel to the same
    # generatable slug and then MERGE into one strong refund_eligibility cluster
    # whose evidence is the union — so a single auto-generatable candidate results.
    monkeypatch.setattr(slack_skill_discovery, "TRUST_PACKET_DEMO_FORCE_REFUND", True)
    first = _cand("shipping_failure_refund", (_ref(_HASH_A, "1700000000.000001"),))
    second = _cand("prorated_plan_refund_calc", (_ref(_HASH_B, "1700000000.000002"),))

    clusters = _service()._catalog_filter_merge_and_cluster(  # noqa: SLF001
        candidates=(first, second),
        catalog_mode=_CatalogFillMode.from_business_types((BusinessType.ENG_SUPPORT,)),
        merge_always=True,
    )

    assert len(clusters) == 1
    assert clusters[0].candidate.skill_slug == "refund_eligibility"
    # Union of both refs -> one strong candidate grounded on all refund evidence.
    assert len(clusters[0].candidate.evidence_refs) == 2


def test_demo_force_refund_salvages_synonym_via_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The salvage predicate matches refund intent across slug OR title OR summary,
    # so a synonym the open-ended miner free-forms with NO literal "refund" token
    # in the slug is still relabeled — closing the brittle bare-substring gap.
    monkeypatch.setattr(slack_skill_discovery, "TRUST_PACKET_DEMO_FORCE_REFUND", True)
    synonym = SlackSkillCandidate(
        candidate_id="x",
        title="Money back eligibility",
        skill_slug="customer_compensation_check",
        structure_reference_slug="customer_compensation_check_policy",
        skill_summary="Decide whether the customer qualifies.",
        likely_trigger="trigger",
        required_inputs=("a",),
        runtime_hint="slack",
        confidence=0.8,
        evidence_refs=(_ref(_HASH_A, "1700000000.000001"),),
    )

    filtered = _service()._filter_candidates_to_catalog(  # noqa: SLF001
        candidates=(synonym,),
        catalog_mode=_CatalogFillMode.from_business_types((BusinessType.ENG_SUPPORT,)),
    )

    assert tuple(c.skill_slug for c in filtered) == ("refund_eligibility",)


def test_demo_force_refund_ignores_non_refund_out_of_catalog(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The salvage is refund-scoped: an out-of-catalog candidate with no refund
    # intent in slug/title/summary is still dropped (not a blanket keep-all).
    monkeypatch.setattr(slack_skill_discovery, "TRUST_PACKET_DEMO_FORCE_REFUND", True)
    unrelated = _cand(
        "incident_severity_assessment", (_ref(_HASH_A, "1700000000.000001"),)
    )

    filtered = _service()._filter_candidates_to_catalog(  # noqa: SLF001
        candidates=(unrelated,),
        catalog_mode=_CatalogFillMode.from_business_types((BusinessType.ECOMMERCE,)),
    )

    assert filtered == ()


# --- T5 + T9 wired into the full-sweep fill path end-to-end ---


def _resolved_channel() -> _ResolvedSlackChannel:
    node = cast(
        HierarchyNode,
        SimpleNamespace(id=1, raw_node_id="C123MARKETING", display_name="#support"),
    )
    return _ResolvedSlackChannel(
        node=node,
        channel_id="C123MARKETING",
        channel_name="support",
        workspace_domain="acme",
    )


def _user() -> User:
    from onyx.auth.schemas import UserRole

    return cast(User, SimpleNamespace(role=UserRole.ADMIN, email="admin@example.com"))


def _make_doc(document_id: str) -> _SlackEvidenceDocument:
    channel_id, _, message_ts = document_id.partition("__")
    return _SlackEvidenceDocument(
        document_id=document_id,
        source_id=f"src_slack_{channel_id.lower()}_{message_ts.replace('.', '')}",
        channel_id=channel_id,
        channel_name="support",
        message_ts=message_ts,
        permalink=f"https://acme.slack.com/archives/{channel_id}/p{message_ts.replace('.', '')}",
        workspace_domain="acme",
        semantic_identifier="evidence",
        content="content body",
        excerpt="content body",
        content_hash="sha256:" + message_ts.replace(".", "").ljust(64, "0")[:64],
    )


def _fill_payload(*, doc_id: str, slugs: tuple[str, ...]) -> _DiscoveryLLMOutput:
    return _DiscoveryLLMOutput(
        candidates=tuple(
            _DiscoveryCandidatePayload(
                title=slug.replace("_", " ").title(),
                skill_slug=slug,
                structure_reference_slug=f"{slug}_policy",
                skill_summary="summary",
                likely_trigger="trigger",
                required_inputs=("customer_id",),
                runtime_hint="slack",
                confidence=0.8,
                evidence_document_ids=(doc_id,),
                evidence_summaries=("s",),
            )
            for slug in slugs
        )
    )


_DOC_ID = "C123MARKETING__1700000000.000001"


def _wire_full_sweep(
    monkeypatch: pytest.MonkeyPatch,
    service: IndexedSlackSkillDiscoveryService,
    *,
    slugs: tuple[str, ...],
) -> None:
    """Mock every boundary the full-sweep fill path touches so it runs with no
    live services and one window returning ``slugs`` grounded from one doc."""
    monkeypatch.setattr(
        service,
        "_collect_accessible_document_ids",
        lambda **_kwargs: ((_DOC_ID,), False),
    )
    monkeypatch.setattr(
        service,
        "_retrieve_evidence_documents",
        lambda **kwargs: tuple(_make_doc(d) for d in kwargs["document_ids"]),
    )
    monkeypatch.setattr(
        service,
        "_extract_detection_candidates",
        lambda **_kwargs: _fill_payload(doc_id=_DOC_ID, slugs=slugs),
    )
    monkeypatch.setattr(service, "_resolve_channel", lambda **_: _resolved_channel())
    monkeypatch.setattr(
        service, "_user_access_info", lambda **_: ("admin@example.com", [])
    )
    monkeypatch.setattr(
        service, "_resolve_feedback_for_extraction", lambda **_: (None, False)
    )
    monkeypatch.setattr(
        slack_skill_discovery, "list_known_candidate_identifiers", lambda _s: ()
    )


def _run_full_sweep(
    service: IndexedSlackSkillDiscoveryService,
    *,
    business_types: tuple[BusinessType, ...] | None,
) -> object:
    return service.detect_candidate_clusters(
        db_session=cast(Session, SimpleNamespace()),
        user=_user(),
        request=SlackSkillDiscoveryRequest(
            channel=SlackChannelReference(channel_id="C123MARKETING")
        ),
        full_sweep=True,
        business_types=business_types,
    )


def test_full_sweep_catalog_mode_filters_junk_and_keeps_sibling_slugs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # End-to-end fill path: one window returns two in-catalog slugs grounded from
    # the SAME doc plus one out-of-catalog junk slug. T5 drops the junk; T9
    # slug-aware clustering keeps both catalog slugs as distinct rows.
    service = IndexedSlackSkillDiscoveryService(
        llm=cast(LLM, object()), window_docs=2, max_windows_per_channel=2
    )
    _wire_full_sweep(
        monkeypatch,
        service,
        slugs=("refund_eligibility", "return_window_check", "made_up_junk"),
    )

    result = _run_full_sweep(service, business_types=(BusinessType.ECOMMERCE,))

    clusters = cast(MultiSourceDetectionResult, result).clusters
    slugs = sorted(cluster.candidate.skill_slug for cluster in clusters)
    assert slugs == ["refund_eligibility", "return_window_check"]  # junk dropped
    # Both catalog slugs share the same evidence doc but survive as 2 distinct rows.
    assert len({cluster.cluster_hash for cluster in clusters}) == 2


def test_catalog_mode_stamps_catalog_version_on_clusters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # T15: catalog-fill clusters carry the current CATALOG_VERSION so the row
    # written from them is stamped, letting the read-time compose flag a fill
    # against a superseded catalog version as stale.
    service = IndexedSlackSkillDiscoveryService(
        llm=cast(LLM, object()), window_docs=2, max_windows_per_channel=2
    )
    _wire_full_sweep(monkeypatch, service, slugs=("refund_eligibility",))

    result = _run_full_sweep(service, business_types=(BusinessType.ECOMMERCE,))

    clusters = cast(MultiSourceDetectionResult, result).clusters
    assert clusters
    assert all(cluster.catalog_version == CATALOG_VERSION for cluster in clusters)


def test_legacy_mode_leaves_catalog_version_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # business_types=None -> legacy mode: clusters are not stamped (None), so the
    # write path leaves candidate_payload unstamped, byte-for-byte as before.
    service = IndexedSlackSkillDiscoveryService(
        llm=cast(LLM, object()), window_docs=2, max_windows_per_channel=2
    )
    _wire_full_sweep(monkeypatch, service, slugs=("made_up_junk",))

    result = _run_full_sweep(service, business_types=None)

    clusters = cast(MultiSourceDetectionResult, result).clusters
    assert clusters
    assert all(cluster.catalog_version is None for cluster in clusters)


def test_empty_business_types_is_rejected_not_silently_dropped() -> None:
    # An empty tuple is NOT legacy mode (that is None) and catalog_for(()) is
    # empty, so treating it as catalog mode would silently drop EVERY candidate.
    # The entry point must reject it loudly instead (finding 2).
    service = IndexedSlackSkillDiscoveryService(
        llm=cast(LLM, object()), window_docs=2, max_windows_per_channel=2
    )
    with pytest.raises(ValueError, match="business_types must be non-empty"):
        _run_full_sweep(service, business_types=())


def test_cluster_hash_slug_aware_is_explicit_not_slug_none_overload() -> None:
    # slug_aware is the mode signal, not `skill_slug is None`. An empty catalog
    # slug in catalog mode must still hash distinctly from the legacy
    # evidence-only key (finding 5), and legacy mode must ignore the slug.
    refs = (_ref(_HASH_A, "1700000000.000001"),)

    legacy = _compute_cluster_hash(refs, slug_aware=False)
    legacy_with_slug = _compute_cluster_hash(refs, skill_slug="x", slug_aware=False)
    catalog_empty_slug = _compute_cluster_hash(refs, skill_slug="", slug_aware=True)

    # Legacy hash ignores the slug entirely -> byte-for-byte unchanged.
    assert legacy == legacy_with_slug
    # An empty slug in catalog mode does NOT fall back to the legacy key.
    assert catalog_empty_slug != legacy


def test_full_sweep_without_business_types_is_legacy_unfiltered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # business_types=None -> legacy mode: no catalog filter, evidence-only hash.
    # Two slugs sharing one doc collapse to a single cluster (no slug re-key).
    service = IndexedSlackSkillDiscoveryService(
        llm=cast(LLM, object()), window_docs=2, max_windows_per_channel=2
    )
    _wire_full_sweep(monkeypatch, service, slugs=("made_up_junk", "another_junk"))

    result = _run_full_sweep(service, business_types=None)

    # No catalog filtering -> junk slugs kept; evidence-only hash collapses them.
    assert len(cast(MultiSourceDetectionResult, result).clusters) == 1


# --- T5 + T9 wired into the INCREMENTAL (single-pass) fill path end-to-end ---
#
# T2's watermark/quarantine lives on the incremental beat, so when business_types
# is threaded into the incremental beat (T6/T12) catalog-fill MUST hold on this
# path too — same guarantees the full-sweep end-to-end test checks, but without
# full_sweep. These run with every boundary mocked (no live Redis/Postgres/LLM).


def _wire_incremental(
    monkeypatch: pytest.MonkeyPatch,
    service: IndexedSlackSkillDiscoveryService,
    *,
    slugs: tuple[str, ...],
) -> None:
    """Mock every boundary the single-pass (incremental) path touches so it runs
    with no live services and one extraction returning ``slugs`` grounded from
    one doc. ``_materialize_candidates`` runs for real so slug-aware clustering
    and the catalog filter operate on genuinely materialized candidates."""
    monkeypatch.setattr(
        service,
        "_load_channel_documents",
        lambda **_kwargs: (_make_doc(_DOC_ID),),
    )
    monkeypatch.setattr(
        service,
        "_extract_detection_candidates",
        lambda **_kwargs: _fill_payload(doc_id=_DOC_ID, slugs=slugs),
    )
    monkeypatch.setattr(service, "_resolve_channel", lambda **_: _resolved_channel())
    monkeypatch.setattr(
        service, "_user_access_info", lambda **_: ("admin@example.com", [])
    )
    monkeypatch.setattr(
        service, "_resolve_feedback_for_extraction", lambda **_: (None, False)
    )
    monkeypatch.setattr(
        slack_skill_discovery, "list_known_candidate_identifiers", lambda _s: ()
    )


def _run_incremental(
    service: IndexedSlackSkillDiscoveryService,
    *,
    business_types: tuple[BusinessType, ...] | None,
) -> object:
    return service.detect_candidate_clusters(
        db_session=cast(Session, SimpleNamespace()),
        user=_user(),
        request=SlackSkillDiscoveryRequest(
            channel=SlackChannelReference(channel_id="C123MARKETING")
        ),
        full_sweep=False,
        business_types=business_types,
    )


def test_incremental_catalog_mode_filters_junk_and_keeps_sibling_slugs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # End-to-end INCREMENTAL path: one extraction returns two in-catalog slugs
    # grounded from the SAME doc plus one out-of-catalog junk slug. T5 must drop
    # the junk and T9 slug-aware clustering must keep both catalog slugs as
    # distinct rows — exactly the full-sweep guarantees, but on the incremental
    # beat where T2's watermark/quarantine actually lives.
    service = IndexedSlackSkillDiscoveryService(llm=cast(LLM, object()))
    _wire_incremental(
        monkeypatch,
        service,
        slugs=("refund_eligibility", "return_window_check", "made_up_junk"),
    )

    result = _run_incremental(service, business_types=(BusinessType.ECOMMERCE,))

    clusters = cast(MultiSourceDetectionResult, result).clusters
    slugs = sorted(cluster.candidate.skill_slug for cluster in clusters)
    assert slugs == ["refund_eligibility", "return_window_check"]  # junk dropped
    # Both catalog slugs share the same evidence doc but survive as 2 distinct rows.
    assert len({cluster.cluster_hash for cluster in clusters}) == 2


def test_incremental_without_business_types_is_legacy_unfiltered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # business_types=None on the incremental path -> legacy mode unchanged: no
    # catalog filter (junk kept) and the evidence-only hash collapses two slugs
    # sharing one doc to a single cluster (no slug re-key).
    service = IndexedSlackSkillDiscoveryService(llm=cast(LLM, object()))
    _wire_incremental(monkeypatch, service, slugs=("made_up_junk", "another_junk"))

    result = _run_incremental(service, business_types=None)

    assert len(cast(MultiSourceDetectionResult, result).clusters) == 1


# --- T2: fenced-JSON fill response still parses (sonnet fence regression) ---


class _FakeLLM(LLM):
    """Minimal LLM returning a fixed string body — mirrors test_generation's."""

    def __init__(self, content: str) -> None:
        self.content = content
        self.invoke_kwargs: list[dict[str, object]] = []

    @property
    def config(self) -> LLMConfig:
        return LLMConfig(
            model_provider="fake",
            model_name="fake-model",
            temperature=0,
            max_input_tokens=4096,
        )

    def invoke(
        self,
        prompt: LanguageModelInput,
        tools: list[dict] | None = None,
        tool_choice: ToolChoiceOptions | None = None,
        structured_response_format: dict | None = None,
        timeout_override: int | None = None,
        max_tokens: int | None = None,
        reasoning_effort: ReasoningEffort = ReasoningEffort.AUTO,
        user_identity: object | None = None,
    ) -> ModelResponse:
        self.invoke_kwargs.append(
            {
                "prompt": prompt,
                "tools": tools,
                "tool_choice": tool_choice,
                "structured_response_format": structured_response_format,
                "timeout_override": timeout_override,
                "max_tokens": max_tokens,
                "reasoning_effort": reasoning_effort,
                "user_identity": user_identity,
            }
        )
        return ModelResponse(
            id="fake-response",
            created="0",
            choice=Choice(message=Message(content=self.content)),
        )


def test_fenced_json_fill_response_still_parses() -> None:
    # REGRESSION (codex/learning sonnet46_json_fence): sonnet-4-6 wraps JSON in a
    # ```json fence even under json_object. The fill call must parse it via the
    # shared _strip_json_code_fence (no duplicate helper) -> candidates, not a
    # TP_LLM_OUTPUT_INVALID. Drives the real fill code path
    # (_discover_candidates_from_evidence -> invoke_traced_json).
    fenced = (
        "```json\n"
        '{"candidates":[{"title":"Refund eligibility",'
        '"skill_slug":"refund_eligibility",'
        '"structure_reference_slug":"refund_eligibility",'
        '"skill_summary":"Is this refund within policy?",'
        '"likely_trigger":"customer asks for a refund",'
        '"required_inputs":["order_id"],"runtime_hint":"slack",'
        '"confidence":0.8,'
        f'"evidence_document_ids":["{_DOC_ID}"],'
        '"evidence_summaries":["refund rule"]}]}'
        "\n```"
    )
    service = IndexedSlackSkillDiscoveryService(llm=_FakeLLM(fenced))

    payload = service._discover_candidates_from_evidence(  # noqa: SLF001
        llm=_FakeLLM(fenced),
        request=SlackSkillDiscoveryRequest(
            channel=SlackChannelReference(channel_id="C123MARKETING")
        ),
        resolved_channel=_resolved_channel(),
        evidence_documents=(_make_doc(_DOC_ID),),
    )

    assert len(payload.candidates) == 1
    assert payload.candidates[0].skill_slug == "refund_eligibility"


# --- catalog-constrained MINER PROMPT (free-form-slug drop fix) ---


def test_catalog_fill_prompt_constrains_miner_to_allowed_slugs() -> None:
    # ROOT CAUSE (2026-06-23): the miner free-formed skill_slugs while the T5
    # post-parse filter required an EXACT catalog match -> 0 overlap -> every
    # mined candidate dropped -> nothing generated. Fix feeds the allowed catalog
    # slugs into the miner prompt. Guard both halves: catalog mode injects them;
    # legacy (catalog_fill_prompt=None) leaves the prompt free-form unchanged.
    catalog_prompt = _build_catalog_fill_prompt(
        _CatalogFillMode.from_business_types((BusinessType.ECOMMERCE,))
    )
    assert "refund_eligibility" in catalog_prompt
    assert "EXACTLY" in catalog_prompt

    response = (
        '{"candidates":[{"title":"Refund eligibility",'
        '"skill_slug":"refund_eligibility",'
        '"structure_reference_slug":"refund_eligibility",'
        '"skill_summary":"s","likely_trigger":"t",'
        '"required_inputs":["order_id"],"runtime_hint":"slack",'
        '"confidence":0.8,'
        f'"evidence_document_ids":["{_DOC_ID}"],"evidence_summaries":["e"]}}]}}'
    )
    request = SlackSkillDiscoveryRequest(
        channel=SlackChannelReference(channel_id="C123MARKETING")
    )

    constrained = _FakeLLM(response)
    IndexedSlackSkillDiscoveryService(
        llm=constrained
    )._discover_candidates_from_evidence(  # noqa: SLF001
        llm=constrained,
        request=request,
        resolved_channel=_resolved_channel(),
        evidence_documents=(_make_doc(_DOC_ID),),
        catalog_fill_prompt=catalog_prompt,
    )
    assert "refund_eligibility" in str(constrained.invoke_kwargs[0]["prompt"])

    legacy = _FakeLLM(response)
    IndexedSlackSkillDiscoveryService(llm=legacy)._discover_candidates_from_evidence(  # noqa: SLF001
        llm=legacy,
        request=request,
        resolved_channel=_resolved_channel(),
        evidence_documents=(_make_doc(_DOC_ID),),
    )
    assert "refund_eligibility" not in str(legacy.invoke_kwargs[0]["prompt"])
