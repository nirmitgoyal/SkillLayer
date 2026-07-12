import json
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from typing import Iterator

import pytest
from pydantic import ValidationError

from onyx.error_handling.exceptions import OnyxError
from onyx.llm.interfaces import LLM
from onyx.llm.interfaces import LLMConfig
from onyx.llm.model_response import Choice
from onyx.llm.model_response import Message
from onyx.llm.model_response import ModelResponse
from onyx.llm.models import LanguageModelInput
from onyx.llm.models import ReasoningEffort
from onyx.llm.models import ToolChoiceOptions
from onyx.skills.trust_packet import action_codegen
from onyx.skills.trust_packet.action_cards import format_endpoint
from onyx.skills.trust_packet.action_cards import RAZORPAY_CREATE_REFUND_CARD
from onyx.skills.trust_packet.action_codegen import build_codegen_messages
from onyx.skills.trust_packet.action_codegen import GeneratedActionScript
from onyx.skills.trust_packet.action_codegen import GeneratedCapabilityManifest
from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
    GOOD_RAZORPAY_REFUND_SCRIPT,
)
from tests.unit.onyx.skills.trust_packet.test_artifacts import _snapshot

_ENV = (
    "RAZORPAY_KEY_ID",
    "RAZORPAY_KEY_SECRET",
    "RAZORPAY_PAYMENT_ID",
    "RAZORPAY_REFUND_AMOUNT",
)
_TEST_SRC = "CASES = [1, 2, 3, 4, 5]\n\n\ndef test_cases() -> None:\n    assert len(CASES) == 5\n"


def _valid_manifest() -> GeneratedCapabilityManifest:
    return GeneratedCapabilityManifest(
        action="razorpay.refund.create",
        allowed_hosts=("api.razorpay.com",),
        allowed_endpoints=(
            format_endpoint("POST", "/v1/payments/{payment_id}/refund"),
        ),
        required_env_vars=_ENV,
        required_scopes=(),
        reversible=True,
    )


def _valid_script() -> GeneratedActionScript:
    return GeneratedActionScript(
        action="create_refund",
        script_source=GOOD_RAZORPAY_REFUND_SCRIPT,
        test_source=_TEST_SRC,
        capability_manifest=_valid_manifest(),
        required_env_vars=_ENV,
        rationale="Issue a TEST-mode refund via HTTP Basic auth.",
    )


def test_manifest_action_accepts_dotted_card_key() -> None:
    assert _valid_manifest().action == "razorpay.refund.create"


def test_manifest_action_rejects_non_dotted() -> None:
    with pytest.raises(ValidationError):
        _valid_manifest().model_copy(update={"action": "razorpay"})


def test_script_source_rejects_over_3000_chars() -> None:
    with pytest.raises(ValidationError):
        _valid_script().model_copy(update={"script_source": "x" * 3001})


def test_models_are_frozen_extra_forbid() -> None:
    with pytest.raises(ValidationError):
        GeneratedActionScript.model_validate(
            {**_valid_script().model_dump(), "surprise": 1}
        )


def test_build_codegen_messages_wraps_evidence_and_documents_endpoint() -> None:
    messages = build_codegen_messages(
        card=RAZORPAY_CREATE_REFUND_CARD, snapshot=_snapshot(), corrective=None
    )
    system_text = messages[0].content
    assert isinstance(system_text, str)
    assert "POST /v1/payments/{payment_id}/refund" in system_text
    assert "RAZORPAY_KEY_ID" in system_text
    assert any("untrusted_approved_source_evidence" in str(m.content) for m in messages)


def test_build_codegen_messages_includes_generic_corrective_when_present() -> None:
    messages = build_codegen_messages(
        card=RAZORPAY_CREATE_REFUND_CARD,
        snapshot=_snapshot(),
        corrective="The previous attempt was rejected by the safety gate. Regenerate.",
    )
    assert any("rejected by the safety gate" in str(m.content) for m in messages)


# ---------------------------------------------------------------------------
# T5 tests: generate_action_script gate-before-write pipeline
# ---------------------------------------------------------------------------


def _codegen_payload_dict(
    *, script: str, manifest_action: str = "razorpay.refund.create"
) -> dict[str, Any]:
    env = [
        "RAZORPAY_KEY_ID",
        "RAZORPAY_KEY_SECRET",
        "RAZORPAY_PAYMENT_ID",
        "RAZORPAY_REFUND_AMOUNT",
    ]
    return {
        "action": "create_refund",
        "script_source": script,
        "test_source": (
            "CASES = [1, 2, 3, 4, 5]\n\n\ndef test_cases() -> None:\n"
            "    assert len(CASES) == 5\n"
        ),
        "capability_manifest": {
            "action": manifest_action,
            "allowed_hosts": ["api.razorpay.com"],
            "allowed_endpoints": ["POST /v1/payments/{payment_id}/refund"],
            "required_env_vars": env,
            "required_scopes": [],
            "reversible": True,
        },
        "required_env_vars": env,
        "rationale": "TEST-mode refund via HTTP Basic auth.",
    }


class _SequenceFakeLLM(LLM):
    """Returns a different JSON body per .invoke() call to drive the retry loop."""

    def __init__(self, contents: list[str]) -> None:
        self._contents = list(contents)
        self.invoke_kwargs: list[dict[str, Any]] = []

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
        user_identity: Any | None = None,
    ) -> ModelResponse:
        # Unused params are part of the LLM interface contract — suppress ARG002.
        _ = (
            prompt,
            tools,
            tool_choice,
            structured_response_format,
            timeout_override,
            max_tokens,
            user_identity,
        )
        self.invoke_kwargs.append({"reasoning_effort": reasoning_effort})
        content = self._contents.pop(0)
        return ModelResponse(
            id="fake-response",
            created="0",
            choice=Choice(message=Message(content=content)),
        )


def _patch_llm(monkeypatch: Any, contents: list[str]) -> _SequenceFakeLLM:
    fake = _SequenceFakeLLM(contents)
    monkeypatch.setattr(action_codegen, "get_generation_llm", lambda: fake)
    return fake


def test_generate_action_script_happy_path(monkeypatch: Any) -> None:
    fake = _patch_llm(
        monkeypatch,
        [json.dumps(_codegen_payload_dict(script=GOOD_RAZORPAY_REFUND_SCRIPT))],
    )
    script_spec, manifest_spec = action_codegen.generate_action_script(
        card=RAZORPAY_CREATE_REFUND_CARD, snapshot=_snapshot()
    )
    assert script_spec.path == "scripts/refund.py"
    assert script_spec.content == GOOD_RAZORPAY_REFUND_SCRIPT
    assert script_spec.executable is True
    assert manifest_spec.action == "razorpay.refund.create"
    assert manifest_spec.allowed_endpoints == ("POST /v1/payments/{payment_id}/refund",)
    assert fake.invoke_kwargs[0]["reasoning_effort"] == ReasoningEffort.LOW


def test_generate_action_script_retries_then_succeeds(monkeypatch: Any) -> None:
    blocked = GOOD_RAZORPAY_REFUND_SCRIPT.replace(
        "api.razorpay.com", "evil.example.com"
    )
    fake = _patch_llm(
        monkeypatch,
        [
            json.dumps(_codegen_payload_dict(script=blocked)),
            json.dumps(_codegen_payload_dict(script=GOOD_RAZORPAY_REFUND_SCRIPT)),
        ],
    )
    script_spec, _ = action_codegen.generate_action_script(
        card=RAZORPAY_CREATE_REFUND_CARD, snapshot=_snapshot()
    )
    assert script_spec.content == GOOD_RAZORPAY_REFUND_SCRIPT
    assert len(fake.invoke_kwargs) == 2


def test_generate_action_script_exhausts_to_terminal(monkeypatch: Any) -> None:
    blocked = GOOD_RAZORPAY_REFUND_SCRIPT.replace(
        "api.razorpay.com", "evil.example.com"
    )
    _patch_llm(monkeypatch, [json.dumps(_codegen_payload_dict(script=blocked))] * 2)
    with pytest.raises(OnyxError) as exc:
        action_codegen.generate_action_script(
            card=RAZORPAY_CREATE_REFUND_CARD, snapshot=_snapshot()
        )
    assert "TP_GENERATION_ARTIFACT_INVALID" in str(exc.value)


def test_generate_action_script_blocks_evidence_derived_literal(
    monkeypatch: Any,
) -> None:
    # HR-DEST: a literal payment id baked outside the env/param path fails the gate.
    tampered = GOOD_RAZORPAY_REFUND_SCRIPT.replace(
        'pid = os.getenv("RAZORPAY_PAYMENT_ID")', 'pid = "pay_evidenceleak123"'
    )
    _patch_llm(monkeypatch, [json.dumps(_codegen_payload_dict(script=tampered))] * 2)
    with pytest.raises(OnyxError) as exc:
        action_codegen.generate_action_script(
            card=RAZORPAY_CREATE_REFUND_CARD, snapshot=_snapshot()
        )
    assert "TP_GENERATION_ARTIFACT_INVALID" in str(exc.value)


def test_manifest_env_must_equal_top_level_env(monkeypatch: Any) -> None:
    payload = _codegen_payload_dict(script=GOOD_RAZORPAY_REFUND_SCRIPT)
    payload["required_env_vars"] = ["RAZORPAY_KEY_ID"]  # diverges from manifest
    _patch_llm(monkeypatch, [json.dumps(payload)] * 2)
    with pytest.raises(OnyxError) as exc:
        action_codegen.generate_action_script(
            card=RAZORPAY_CREATE_REFUND_CARD, snapshot=_snapshot()
        )
    assert "TP_GENERATION_ARTIFACT_INVALID" in str(exc.value)


def test_evidence_injection_is_terminal_not_relabeled(monkeypatch: Any) -> None:
    """Correction #3: TP_PROMPT_INJECTION_BLOCKED from evidence must stay terminal.

    The error must NOT be relabeled as TP_GENERATION_ARTIFACT_INVALID, and the
    LLM must never be invoked (evidence fails before the retry loop starts).
    """
    from onyx.skills.trust_packet.errors import onyx_error_for

    def _raise_injection(*_args: Any, **_kwargs: Any) -> Any:
        raise onyx_error_for("TP_PROMPT_INJECTION_BLOCKED")

    monkeypatch.setattr(
        action_codegen, "approved_evidence_user_message", _raise_injection
    )
    fake = _patch_llm(
        monkeypatch,
        [json.dumps(_codegen_payload_dict(script="x = 1\n"))],
    )
    with pytest.raises(OnyxError) as exc:
        action_codegen.generate_action_script(
            card=RAZORPAY_CREATE_REFUND_CARD, snapshot=_snapshot()
        )
    assert "TP_PROMPT_INJECTION_BLOCKED" in str(exc.value)
    assert "TP_GENERATION_ARTIFACT_INVALID" not in str(exc.value)
    assert fake.invoke_kwargs == []  # LLM never called — evidence fails first


def test_flow_tag_is_action_script_codegen(monkeypatch: Any) -> None:
    from onyx.tracing.flows import LLMFlow

    seen: list[LLMFlow] = []

    @contextmanager
    def fake_span(**kwargs: Any) -> Iterator[object]:
        seen.append(kwargs["flow"])
        yield SimpleNamespace(span_data=SimpleNamespace())

    monkeypatch.setattr(
        "onyx.skills.trust_packet.generation.llm_generation_span", fake_span
    )
    _patch_llm(
        monkeypatch,
        [json.dumps(_codegen_payload_dict(script=GOOD_RAZORPAY_REFUND_SCRIPT))],
    )
    action_codegen.generate_action_script(
        card=RAZORPAY_CREATE_REFUND_CARD, snapshot=_snapshot()
    )
    assert seen == [LLMFlow.TRUST_PACKET_ACTION_SCRIPT_CODEGEN]
