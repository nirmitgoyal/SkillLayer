"""TDD test: _synthesize_authoring_spec uses get_generation_llm(), not the detection llm.

Task 8 — run synthesis on pinned Sonnet 4.6 (get_generation_llm), keep detection on Haiku.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest

from onyx.llm.interfaces import LLM
from onyx.skills.trust_packet import slack_skill_discovery
from onyx.skills.trust_packet.slack_skill_discovery import _DiscoveryCandidatePayload
from onyx.skills.trust_packet.slack_skill_discovery import _DiscoveryLLMOutput
from onyx.skills.trust_packet.slack_skill_discovery import (
    IndexedSlackSkillDiscoveryService,
)
from tests.unit.onyx.skills.trust_packet.test_slack_skill_discovery import (
    _evidence_documents,
)
from tests.unit.onyx.skills.trust_packet.test_slack_skill_discovery import _llm
from tests.unit.onyx.skills.trust_packet.test_slack_skill_discovery import (
    _resolved_channel,
)


def _min_valid_synthesis_payload() -> dict:  # type: ignore[type-arg]
    return {
        "behavior_summary": "Evaluate refund eligibility.",
        "decision_rules": ["Eligible when within 30 days."],
        "escalation_notes": ["Escalate when facts are missing."],
        "required_customer_fields": ["order_id"],
        "deterministic_tests": [
            {
                "id": "eligible-case",
                "name": "within window",
                "expected_behavior": "eligible",
                "summary": "order within 30 days",
            },
            {
                "id": "ineligible-case",
                "name": "outside window",
                "expected_behavior": "ineligible",
                "summary": "order outside 30 days",
            },
            {
                "id": "escalate-case",
                "name": "missing data",
                "expected_behavior": "needs_escalation",
                "summary": "order facts missing",
            },
            {
                "id": "eligible-2",
                "name": "confirmed eligible",
                "expected_behavior": "eligible",
                "summary": "confirmed within window",
            },
            {
                "id": "ineligible-2",
                "name": "confirmed ineligible",
                "expected_behavior": "ineligible",
                "summary": "confirmed outside window",
            },
        ],
        "edge_cases": [],
        "runtime_guidance_lines": [],
        "runtime_install_instructions": "Install the skill package.",
        "runtime_test_instructions": None,
    }


def test_synthesis_uses_generation_llm_not_detection_llm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """invoke_traced_json must receive the get_generation_llm() return value,
    NOT the llm passed to the service constructor (the detection llm)."""

    # The sentinel objects let us distinguish the two LLMs by identity.
    detection_llm = _llm()
    generation_llm_sentinel = cast(LLM, SimpleNamespace(name="generation-llm-sentinel"))

    # Patch get_generation_llm to return our sentinel.
    monkeypatch.setattr(
        slack_skill_discovery,
        "get_generation_llm",
        lambda: generation_llm_sentinel,
    )

    # Capture what llm arg invoke_traced_json receives.
    captured_llm: list[LLM] = []

    def _fake_invoke_traced_json(llm: LLM, *args: object, **kwargs: object) -> dict:  # type: ignore[type-arg]  # noqa: ARG001
        captured_llm.append(llm)
        return _min_valid_synthesis_payload()

    monkeypatch.setattr(
        slack_skill_discovery,
        "invoke_traced_json",
        _fake_invoke_traced_json,
    )

    service = IndexedSlackSkillDiscoveryService(llm=detection_llm)

    candidate = service._materialize_candidates(  # type: ignore[attr-defined]
        resolved_channel=_resolved_channel(),
        evidence_documents=_evidence_documents(),
        payload=_DiscoveryLLMOutput(
            candidates=(
                _DiscoveryCandidatePayload(
                    title="Refund Gate",
                    skill_slug="refund_eligibility",
                    structure_reference_slug="refund_policy",
                    skill_summary="Evaluate refund eligibility.",
                    likely_trigger="Run when customer requests a refund.",
                    required_inputs=("order_id",),
                    runtime_hint="slack",
                    confidence=0.92,
                    evidence_document_ids=(_evidence_documents()[0].document_id,),
                    evidence_summaries=("Policy doc",),
                ),
            )
        ),
    )[0]

    snapshot = service._build_snapshot_from_selected_documents(  # type: ignore[attr-defined]
        candidate=candidate,
        resolved_channel=_resolved_channel(),
        selected_documents=(_evidence_documents()[0],),
        actor="admin@example.com",
    )

    service._synthesize_authoring_spec(  # type: ignore[attr-defined]
        llm=detection_llm,
        candidate=candidate,
        snapshot=snapshot,
    )

    assert len(captured_llm) == 1, "invoke_traced_json should be called exactly once"
    assert captured_llm[0] is generation_llm_sentinel, (
        "synthesis must use the generation LLM (get_generation_llm()), "
        f"got {captured_llm[0]!r} instead"
    )
    assert captured_llm[0] is not detection_llm, (
        "synthesis must NOT use the detection llm passed to the service"
    )
