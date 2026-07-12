"""Card-bounded codegen models and prompt builder for action scripts.

T4: GeneratedCapabilityManifest + GeneratedActionScript (Pydantic models) and
build_codegen_messages (prompt constructor).  The LLM call and safety-gate
wiring live in T5.
"""

from __future__ import annotations

import logging
from typing import Literal

from pydantic import Field
from pydantic import ValidationError

from onyx.error_handling.exceptions import OnyxError
from onyx.llm.factory import get_generation_llm
from onyx.llm.models import ChatCompletionMessage
from onyx.llm.models import ReasoningEffort
from onyx.llm.models import SystemMessage
from onyx.llm.models import UserMessage
from onyx.skills.trust_packet.action_cards import ApiContextCard
from onyx.skills.trust_packet.action_cards import format_endpoint
from onyx.skills.trust_packet.artifact_specs import DraftCapabilityManifestSpec
from onyx.skills.trust_packet.artifact_specs import DraftSkillScriptSpec
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringBase
from onyx.skills.trust_packet.disclosure import DisclosureDecision
from onyx.skills.trust_packet.disclosure import evaluate_disclosure_text
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.generation import approved_evidence_user_message
from onyx.skills.trust_packet.generation import invoke_traced_json
from onyx.skills.trust_packet.script_safety import ObservedCapabilities
from onyx.skills.trust_packet.script_safety import raise_if_blocked
from onyx.skills.trust_packet.script_safety import scan_action_script
from onyx.skills.trust_packet.script_safety import scan_and_observe
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.tracing.flows import LLMFlow

logger = logging.getLogger(__name__)

__all__ = [
    "GeneratedActionScript",
    "GeneratedCapabilityManifest",
    "MAX_CODEGEN_ATTEMPTS",
    "build_codegen_messages",
    "generate_action_script",
]

# Equal to script_safety.MAX_SCRIPT_BYTES. This is a CHAR cap that runs before
# the scanner; the scanner (NON_ASCII_SOURCE + size rule) is the real BYTE-cap
# gate. For ASCII-only scripts chars == bytes (R11/Y6).
MAX_GENERATED_SCRIPT_CHARS = 3000


class GeneratedCapabilityManifest(TrustPacketAuthoringBase):
    # Dotted, reconciled against card.action_key ("razorpay.refund.create").
    action: str = Field(pattern=r"^[a-z0-9]+(\.[a-z0-9_]+){1,3}$")
    allowed_hosts: tuple[str, ...] = Field(min_length=1)
    allowed_endpoints: tuple[str, ...] = Field(min_length=1)
    required_env_vars: tuple[str, ...] = Field(min_length=1)
    required_scopes: tuple[str, ...] = ()
    reversible: bool


class GeneratedActionScript(TrustPacketAuthoringBase):
    # A bare action verb; the dotted key lives on the manifest.
    action: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    script_source: str = Field(min_length=1, max_length=MAX_GENERATED_SCRIPT_CHARS)
    test_source: str = Field(min_length=1, max_length=MAX_GENERATED_SCRIPT_CHARS)
    capability_manifest: GeneratedCapabilityManifest
    required_env_vars: tuple[str, ...] = Field(min_length=1)
    rationale: str = Field(min_length=1, max_length=2000)
    language: Literal["python"] = "python"


def _card_contract_text(card: ApiContextCard) -> str:
    endpoints = "; ".join(
        format_endpoint(ep.method, ep.path_template) for ep in card.allowed_endpoints
    )
    return (
        "You write a single Python action script and a deterministic data-only "
        "test. Hard constraints (the server enforces these statically and will "
        "reject any violation):\n"
        f"- action key: {card.action_key}\n"
        f"- allowed host(s): {', '.join(card.allowed_hosts)}\n"
        f"- allowed endpoint(s): {endpoints}\n"
        f"- allowed imports: {', '.join(card.allowed_imports)}\n"
        f"- credential env var NAMES (read via os.getenv, never literal): "
        f"{', '.join(card.credential_env_vars)}\n"
        f"- config env var NAMES (read via os.getenv): "
        f"{', '.join(card.config_env_vars)}\n"
        "- credentials flow ONLY into urllib HTTPBasicAuth; never log, encode, "
        "or embed them; never embed a payment id or amount as a literal — read "
        "them from the config env var NAMES above.\n"
        "- no loops/recursion around the network call; no dynamic import, eval, "
        "exec, getattr, or dunder access.\n"
        "Return STRICT JSON matching this shape: "
        '{"action":"create_refund","script_source":"<python>",'
        '"test_source":"<python>",'
        '"capability_manifest":{"action":"' + card.action_key + '",'
        '"allowed_hosts":["..."],"allowed_endpoints":["METHOD /path"],'
        '"required_env_vars":["..."],"required_scopes":[],"reversible":true},'
        '"required_env_vars":["..."],"rationale":"<why>"}. '
        "capability_manifest.required_env_vars MUST equal the top-level "
        "required_env_vars. Declare ONLY capabilities the script actually uses."
    )


def build_codegen_messages(
    *,
    card: ApiContextCard,
    snapshot: ApprovedSourceSnapshot,
    corrective: str | None,
) -> list[ChatCompletionMessage]:
    evidence_texts = [
        "\n".join(
            (f"[source_id={entry.source_id}]", f"excerpt={entry.approved_excerpt}")
        )
        for entry in snapshot.entries
    ]
    messages: list[ChatCompletionMessage] = [
        SystemMessage(content=_card_contract_text(card))
    ]
    if corrective is not None:
        messages.append(UserMessage(content=corrective))
    messages.append(approved_evidence_user_message(evidence_texts))
    return messages


# ---------------------------------------------------------------------------
# T5: Gate-before-write codegen pipeline
# ---------------------------------------------------------------------------

MAX_CODEGEN_ATTEMPTS = 2

_SCRIPT_PATH = "scripts/refund.py"
# Razorpay action runs on the "payments" runtime profile (OD-6 trigger, T6).
_RAZORPAY_RUNTIME = "payments"
_GENERIC_CORRECTIVE = (
    "The previous attempt was rejected by the safety gate. Regenerate a script "
    "that uses ONLY the allowed host, endpoint, imports, and env var names from "
    "the contract above, reads all credentials and config from os.getenv, and "
    "declares only the capabilities the script actually uses."
)


class _GateRetry(Exception):
    """Internal signal: this attempt failed the gate; retry if budget remains."""


def _screen_code_field(text: str) -> None:
    """Generated CODE must be CLEAN: BLOCK and REDACT both force a retry.

    A silent REDACT would diverge written bytes from scanned bytes (directive 5/X5).
    """
    result = evaluate_disclosure_text(text, enforce_length=False)
    if result.decision != DisclosureDecision.ALLOW:
        raise _GateRetry()


def _screen_rationale(text: str) -> str:
    """Prose rationale: BLOCK retries; REDACT is allowed (use safe_text) (Y5)."""
    result = evaluate_disclosure_text(text, enforce_length=False)
    if result.decision == DisclosureDecision.BLOCK:
        raise _GateRetry()
    return result.safe_text


def _renormalize_endpoint(endpoint: str) -> str:
    """Parse "METHOD path" and re-emit through the single formatter so case /
    whitespace variance canonicalizes through ONE function (Y4/R8)."""
    method, _, path = endpoint.strip().partition(" ")
    return format_endpoint(method, path.strip())


def _reconcile_manifest(
    manifest: GeneratedCapabilityManifest,
    card: ApiContextCard,
    observed: ObservedCapabilities,
) -> None:
    """Reconcile manifest against card ceiling AND observed equality.

    Correction #2: manifest == observed (equality) for hosts/endpoints/env so
    the manifest cannot under-declare capabilities the script actually uses.
    Scopes stay subset-only (card has none, scanner doesn't track scopes).
    """
    card_hosts = {h.lower() for h in card.allowed_hosts}
    card_endpoints = {
        format_endpoint(ep.method, ep.path_template) for ep in card.allowed_endpoints
    }
    card_env = set(card.env_var_names)
    card_scopes = set(card.required_scopes)

    manifest_hosts = {h.lower() for h in manifest.allowed_hosts}
    manifest_endpoints = {_renormalize_endpoint(e) for e in manifest.allowed_endpoints}
    manifest_env = set(manifest.required_env_vars)
    manifest_scopes = set(manifest.required_scopes)

    observed_hosts = {h.lower() for h in observed.hosts}
    observed_endpoints = set(observed.endpoints)
    observed_env = set(observed.env_vars)

    if manifest.action != card.action_key:
        raise _GateRetry()
    if manifest.reversible != card.reversible:
        raise _GateRetry()
    # Ceiling check: manifest must be a subset of card.
    if not manifest_hosts <= card_hosts:
        raise _GateRetry()
    if not manifest_endpoints <= card_endpoints:
        raise _GateRetry()
    if not manifest_env <= card_env:
        raise _GateRetry()
    # Equality check against observed: manifest must equal what scanner saw.
    if manifest_hosts != observed_hosts:
        raise _GateRetry()
    if manifest_endpoints != observed_endpoints:
        raise _GateRetry()
    if manifest_env != observed_env:
        raise _GateRetry()
    # Scopes: subset only (card has none; scanner doesn't track scopes).
    if not manifest_scopes <= card_scopes:
        raise _GateRetry()


def generate_action_script(
    *, card: ApiContextCard, snapshot: ApprovedSourceSnapshot
) -> tuple[DraftSkillScriptSpec, DraftCapabilityManifestSpec]:
    """Card-bounded gate-before-write codegen pipeline.

    Gate order each attempt:
      model_validate -> disclosure screen (CODE block-on-REDACT; rationale BLOCK-
      retries/REDACT-allowed) -> MANDATORY scan_action_script on BOTH script and
      test -> reconcile (manifest == observed for hosts/endpoints/env) -> assert
      top-level env == manifest env -> build specs.

    Evidence is screened ONCE before the retry loop (Correction #3). Injection
    errors from that pre-loop screen are re-raised immediately (terminal).

    Catches inside the loop: _GateRetry, ValidationError, OnyxError from
    raise_if_blocked / reconcile / model_validate only (Correction #4 — no
    bare Exception).

    On exhaustion: raises TP_GENERATION_ARTIFACT_INVALID (terminal, never
    placeholder).
    """
    llm = get_generation_llm()

    # Build the approved-evidence user message ONCE, OUTSIDE the retry loop
    # (Correction #3). If this raises OnyxError(TP_PROMPT_INJECTION_BLOCKED),
    # log the offending source_ids and re-raise as a terminal injection error —
    # never relabel it as TP_GENERATION_ARTIFACT_INVALID.
    evidence_texts = [
        "\n".join(
            (f"[source_id={entry.source_id}]", f"excerpt={entry.approved_excerpt}")
        )
        for entry in snapshot.entries
    ]
    try:
        evidence_msg = approved_evidence_user_message(evidence_texts)
    except OnyxError:
        # Log source_ids involved and re-raise the injection error as-is.
        offending = [entry.source_id for entry in snapshot.entries]
        logger.error(
            "Prompt injection detected in approved evidence; source_ids=%s", offending
        )
        raise

    system_msg = SystemMessage(content=_card_contract_text(card))

    corrective: str | None = None
    for _attempt in range(MAX_CODEGEN_ATTEMPTS):
        try:
            # Assemble messages inside the loop so corrective updates each attempt.
            messages: list[ChatCompletionMessage] = [system_msg]
            if corrective is not None:
                messages.append(UserMessage(content=corrective))
            messages.append(evidence_msg)

            payload = invoke_traced_json(
                llm,
                LLMFlow.TRUST_PACKET_ACTION_SCRIPT_CODEGEN,
                messages,
                reasoning_effort=ReasoningEffort.LOW,
            )
            generated = GeneratedActionScript.model_validate(payload)

            # 1) Disclosure screen: CODE fields — BLOCK or REDACT both force retry.
            _screen_code_field(generated.script_source)
            _screen_code_field(generated.test_source)
            # Rationale: BLOCK retries; REDACT allowed (safe_text).
            safe_rationale = _screen_rationale(generated.rationale)

            # 2) MANDATORY server-side AST scan on BOTH code fields (Y1).
            raise_if_blocked(scan_action_script(generated.script_source, card))
            raise_if_blocked(scan_action_script(generated.test_source, card))

            # 3) Reconcile manifest vs card ceiling AND vs scanner-observed equality.
            observed = scan_and_observe(generated.script_source, card).observed
            _reconcile_manifest(generated.capability_manifest, card, observed)

            # 4) Top-level env must equal manifest env (catch self-divergence).
            if set(generated.required_env_vars) != set(
                generated.capability_manifest.required_env_vars
            ):
                raise _GateRetry()

            script_spec = DraftSkillScriptSpec(
                path=_SCRIPT_PATH,
                content=generated.script_source,
                executable=True,
            )
            manifest_spec = DraftCapabilityManifestSpec(
                runtime=_RAZORPAY_RUNTIME,
                entrypoint=_SCRIPT_PATH,
                description=safe_rationale,
                allowed_hosts=generated.capability_manifest.allowed_hosts,
                allowed_endpoints=tuple(
                    _renormalize_endpoint(e)
                    for e in generated.capability_manifest.allowed_endpoints
                ),
                required_env_vars=generated.capability_manifest.required_env_vars,
                required_scopes=generated.capability_manifest.required_scopes,
                reversible=generated.capability_manifest.reversible,
                action=generated.capability_manifest.action,
            )
            return script_spec, manifest_spec

        except _GateRetry:
            corrective = _GENERIC_CORRECTIVE
            continue
        except (OnyxError, ValidationError):
            # OnyxError from raise_if_blocked / invoke_traced_json parse failure;
            # ValidationError from model_validate. Both are retry-able gate
            # failures. Never bare Exception (Correction #4 / X5): a programming
            # error must NOT be masked as TP_GENERATION_ARTIFACT_INVALID.
            corrective = _GENERIC_CORRECTIVE
            continue

    # Exhausted all attempts — never downgrade to placeholder.
    raise onyx_error_for("TP_GENERATION_ARTIFACT_INVALID")
