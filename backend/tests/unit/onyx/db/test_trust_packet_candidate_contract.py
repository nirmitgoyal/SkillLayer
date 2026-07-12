from __future__ import annotations

import inspect

from onyx.db import trust_packet_candidate


def test_helpers_never_accept_a_tenant_argument() -> None:
    """Isolation is via the session schema; no helper may take a tenant id."""
    for name in (
        "upsert_candidate_skill",
        "get_candidate_skill_by_cluster_hash",
        "get_candidate_skill_by_id",
        "list_candidate_skills",
    ):
        fn = getattr(trust_packet_candidate, name)
        params = set(inspect.signature(fn).parameters)
        assert "tenant_id" not in params, f"{name} must not take tenant_id"
        assert "tenant" not in params, f"{name} must not take tenant"
        assert "db_session" in params, f"{name} must take db_session"


def test_candidate_payload_serializes_full_candidate() -> None:
    from onyx.skills.trust_packet.authoring_schema import SlackSkillCandidate
    from onyx.skills.trust_packet.authoring_schema import SlackSkillDiscoveryEvidenceRef
    from onyx.skills.trust_packet.slack_skill_discovery import DetectedCandidateCluster

    candidate = SlackSkillCandidate(
        candidate_id="cand_1",
        title="Refund eligibility",
        skill_slug="refund_eligibility",
        structure_reference_slug="refund_eligibility_structure",
        skill_summary="Decide refund eligibility.",
        likely_trigger="customer asks for a refund",
        required_inputs=("customer_id",),
        runtime_hint="python",
        confidence=0.9,
        evidence_refs=(
            SlackSkillDiscoveryEvidenceRef(
                rank=1,
                source_id="src_slack_1",
                document_id="slack://C123MARKETING/msg1",
                channel_id="C123MARKETING",
                channel_name="support",
                message_ts="1716400000.000100",
                content_hash="sha256:" + "9" * 64,
                excerpt="Refund policy excerpt.",
                summary="Decisive refund policy guidance.",
            ),
        ),
    )
    cluster = DetectedCandidateCluster(
        cluster_hash="hash_abc",
        candidate=candidate,
        confidence=0.9,
        member_candidate_ids=("cand_1",),
    )
    values = trust_packet_candidate.candidate_skill_values(
        cluster=cluster,
        channel_id="C123MARKETING",
        channel_name="support",
        workspace_domain="acme",
        documents_considered=3,
    )
    assert values["cluster_hash"] == "hash_abc"
    assert values["skill_slug"] == "refund_eligibility"
    assert values["confidence"] == 0.9
    assert values["candidate_payload"]["candidate_id"] == "cand_1"
    assert list(values["member_candidate_ids"]) == ["cand_1"]
    assert values["evidence_refs"][0]["document_id"] == "slack://C123MARKETING/msg1"


def test_state_helpers_never_accept_a_tenant_argument() -> None:
    import inspect

    from onyx.db import trust_packet_candidate

    for name in (
        "update_candidate_status",
        "list_detected_candidates",
        "list_candidate_skills_by_status",
    ):
        fn = getattr(trust_packet_candidate, name)
        params = set(inspect.signature(fn).parameters)
        assert "tenant_id" not in params
        assert "tenant" not in params
        assert "db_session" in params


def test_projection_mapper_is_reviewer_safe() -> None:
    """The Phase 14 projection must not leak raw evidence or candidate_payload."""
    from onyx.db.trust_packet_candidate import CandidateSkillProjection

    fields = set(CandidateSkillProjection.model_fields)
    assert "evidence_refs" not in fields
    assert "candidate_payload" not in fields
    assert "member_candidate_ids" not in fields
    assert {"status", "pr_url"}.issubset(fields)


def test_get_candidate_skill_by_id_is_tenant_arg_free() -> None:
    import inspect

    from onyx.db import trust_packet_candidate

    fn = trust_packet_candidate.get_candidate_skill_by_id
    params = set(inspect.signature(fn).parameters)
    assert "tenant_id" not in params and "tenant" not in params
    assert "db_session" in params
    assert "candidate_id" in params
