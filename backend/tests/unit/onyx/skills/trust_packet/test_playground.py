from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.playground import PlaygroundRunRequest
from onyx.skills.trust_packet.playground import PlaygroundRunResult
from onyx.skills.trust_packet.playground import run_candidate_playground


def _candidate() -> SimpleNamespace:
    return SimpleNamespace(
        skill_slug="refund_eligibility",
        skill_summary="Decide refund eligibility from policy evidence.",
        candidate_payload={"likely_trigger": "refund asked"},
    )


def test_run_returns_grounded_result() -> None:
    llm = Mock()
    result = run_candidate_playground(
        candidate=_candidate(),
        request=PlaygroundRunRequest(input={"order_id": "A1", "days_since": 10}),
        evidence_texts=("Refunds allowed within 30 days.",),
        llm=llm,
        _invoke=lambda *_args, **_kwargs: {
            "verdict": "eligible",
            "summary": "Within the 30-day window.",
            "reasoning": "Order is 10 days old; policy allows 30.",
            "grounded_source_count": 1,
        },
    )
    assert isinstance(result, PlaygroundRunResult)
    assert result.verdict == "eligible"
    assert result.grounded_source_count == 1
    assert "30-day" in result.summary


def test_run_rejects_non_object_input() -> None:
    with pytest.raises(OnyxError) as exc:
        PlaygroundRunRequest(input=[1, 2, 3])  # type: ignore[arg-type]
    assert "TP_PLAYGROUND_INPUT_INVALID" in exc.value.detail


def test_run_raises_on_unparseable_llm_output() -> None:
    def _boom(*_args, **_kwargs):
        from onyx.skills.trust_packet.errors import onyx_error_for

        raise onyx_error_for("TP_LLM_OUTPUT_INVALID")

    with pytest.raises(OnyxError) as exc:
        run_candidate_playground(
            candidate=_candidate(),
            request=PlaygroundRunRequest(input={"x": 1}),
            evidence_texts=("e",),
            llm=Mock(),
            _invoke=_boom,
        )
    assert "TP_PLAYGROUND_RUN_FAILED" in exc.value.detail


def test_run_service_touches_no_session_publisher_or_credentials() -> None:
    """The run service receives no session/publisher/credential object, so it
    cannot mutate state, open a PR, or dispatch a credential. A tripwire object
    raises if the service ever attempts attribute access on a forbidden dep."""

    class _Tripwire:
        def __getattr__(self, name: str) -> Any:  # pragma: no cover - must never fire
            raise AssertionError(f"playground touched forbidden dependency .{name}")

    result = run_candidate_playground(
        candidate=_candidate(),
        request=PlaygroundRunRequest(input={"x": 1}),
        evidence_texts=("policy",),
        llm=_Tripwire(),  # type: ignore[arg-type]
        _invoke=lambda *_a, **_k: {
            "verdict": "ok",
            "summary": "s",
            "reasoning": "r",
            "grounded_source_count": 1,
        },
    )
    assert result.verdict == "ok"


def test_run_service_signature_has_no_db_or_github_params() -> None:
    import inspect

    params = set(inspect.signature(run_candidate_playground).parameters)
    forbidden = {"db_session", "session", "publisher", "github", "credentials"}
    assert not (params & forbidden), f"forbidden params leaked: {params & forbidden}"
