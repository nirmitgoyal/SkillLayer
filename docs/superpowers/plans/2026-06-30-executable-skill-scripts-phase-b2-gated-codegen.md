# Executable Skill Scripts — Phase B2: Card-Bounded Gated Codegen (Razorpay TEST-mode refund)

> **For agentic workers**
> **REQUIRED SUB-SKILL: `superpowers:subagent-driven-development`.** Execute this plan task-by-task. Each task ends in an independently testable deliverable; every commit MUST leave the scoped suite GREEN. Run the _full_ scoped suite (`uv run pytest backend/tests/unit/onyx/skills -xv`) at final verification — a per-task `-k` subset missed a cross-file regression in Phase A.

---

## Goal

Ship ONE executable action script — a Razorpay **TEST-mode** refund (`rzp_test_`, `api.razorpay.com`, `POST /v1/payments/{payment_id}/refund`, HTTP Basic auth) — produced by **card-bounded free-form LLM codegen** behind a **mandatory, layered, in-process safety gate**. skiLLLayer authors + reviews + ships; the **customer** runtime executes post-merge with the customer's own creds. skiLLLayer never executes the script and never holds Razorpay creds.

The B2 deliverable is the **gate-before-write pipeline**: `model_validate → disclosure screen (CODE = block-on-REDACT) → scan_action_script + raise_if_blocked (the shipped B1 hardened scanner, MANDATORY, server-side) → manifest reconcile (subset of card AND subset of scanner-observed) → retry ≤ 2 with a GENERIC corrective → terminal TP_GENERATION_ARTIFACT_INVALID, NEVER downgraded to placeholder`. Wired into the generation task for the razorpay action ONLY; every other slug keeps the Phase-A inert placeholder.

---

## Architecture

### Locked decisions (design AROUND, do not relitigate)

1. Action / side-effecting scripts.
2. **Customer** runtime executes post-merge with customer creds. skiLLLayer authors + reviews + ships, NEVER executes, never holds creds. `/app/skills` is reviewer-surface-only.
3. **Card-bounded free-form LLM codegen.** The LLM writes the body; the server-static `ApiContextCard` (`backend/onyx/skills/trust_packet/action_cards.py`) is the hard allowlist ceiling.
4. **Layered gate** = AST scan (B1) + capability manifest reconcile + human PR review.

### The four design questions — RESOLVED

**Q1 — Does the shipped scanner expose OBSERVED capabilities for HR-DERIVE? NO → extend it.**
The shipped `ScanReport` (`script_safety.py:80-87`) has exactly `status: str` + `findings: tuple[ScanFinding,...]` + a `.passed` property. It exposes NO observed hosts/endpoints/env. The hardened `_ScriptScanner` already _resolves_ the network host (assignment-snapshot + `urllib.request.Request(...)` unwrap out of `opener.open(req)`, ~`script_safety.py:705-721`), matches the card endpoint via `_path_matches` (~`:780-784`), and reads literal env names (Subscript `os.environ["X"]` ~`:440-448`; `os.getenv(...)` / `os.environ.get(...)` via `_check_env_call` ~`:603-645`) — but it **discards** the resolved values, emitting only BLOCK findings on a miss. **B2 extends `_ScriptScanner` to ACCUMULATE the capabilities it already resolves** into an `observed` accumulator and exposes it as a new default-empty frozen field `ScanReport.observed: ObservedCapabilities`. `derive_observed_capabilities(source, card)` (and the gate) READ that accumulator — they do **not** re-implement the assignment-snapshot / Request-unwrap in a parallel pass (X1). Default-empty keeps the import-time `scanner_self_test()` unaffected.

**HR-DERIVE HONESTY (R7/X1/Y7):** derivation is **CARD-BOUNDED OBSERVED-SUBSET**, _not_ independent reconstruction. The scanner's observed endpoints/hosts are drawn from the card vocabulary (positional template match through `_path_matches`). Reconcile therefore enforces `(manifest ⊆ card) AND (manifest ⊆ observed)` = "the script actually USES what it declares, within the card ceiling." Value: blocks declaring **unused** capabilities and blocks **widening** past the card. It does NOT freely re-derive. We declare the **subset** reading authoritative (R6/Y7). The only case literal `manifest == server-derived` equality would additionally catch is a manifest that **under-declares** an in-card host/env the script actually reads — low severity for the single-endpoint v1 card, and the scanner still blocks any _out-of-card_ capability regardless.

**Q2 — Full manifest vs minimal `DraftCapabilityManifestSpec`? EXTEND with OPTIONAL/defaulted fields.**
The shipped `DraftCapabilityManifestSpec` (`artifact_specs.py:87-91`) has only `manifest_version/runtime/entrypoint/description` and is `extra="forbid", frozen=True` (via `DraftArtifactInputBase`). The Phase-A placeholder `_placeholder_capability_manifest(runtime=...)` (`artifacts.py:659-672`) constructs it with only those three. B2 adds the security fields (`allowed_hosts/allowed_endpoints/required_env_vars/required_scopes/reversible/action`) as **optional with defaults** so the placeholder path and every shipped test still validate. The on-disk `manifest.json` is written from a **hand-built dict literal** (`artifacts.py:357-367`), NOT `model_dump()` — so the writer dict must be extended in lockstep, and for **placeholder** packets we must still emit EXACTLY the original 4 keys (omit security keys when absent — omit, not null) so `test_writer_emits_scripts_and_manifest` (`test_artifacts.py:896-929`) stays green (X3). A separate `CapabilityManifestFile` model is unnecessary (Y7-a).

**Q3 — CI scanner parity (HR-S)? Server-side scan is the AUTHORITATIVE MANDATORY gate; CI is lighter onyx-free corroboration.**
The customer repo CANNOT `import onyx`: `_publish_files` (`github_publisher.py:344`) ships only `{slug}/<artifact>` files + the single workflow YAML; the workflow's only `pip install` is `pytest`. `script_safety.py` is 1528 lines and pulls `disclosure` (8 regexes), `errors` (`onyx_error_for`→`onyx.error_handling`), and `action_cards` — and runs `scanner_self_test()` at import. Vendoring all of that into the customer repo is a maintenance fork. **Decision:** the server-side pre-publish gate (`scan_action_script` + `raise_if_blocked`, in-process, before any file is committed) is authoritative. CI corroborates **integrity** (sha256 recompute over published script + manifest bytes) and **HR-8** (ASCII-only + byte-size cap over `scripts/*.py`, stdlib only). CI does NOT re-run the capability scanner and does NOT execute LLM-generated code. HR-S scanner-parity-in-CI is explicitly DEFERRED (Y2).

**Q4 — LLM stub for deterministic offline codegen tests.**
Use the shipped patterns. `_FakeLLM(LLM)` (`test_generation.py:52-93`) returns fixed `content` as `ModelResponse(choice=Choice(message=Message(content=...)))`; `invoke_traced_json` decodes it. Because `generate_action_script` calls `get_generation_llm()` + `invoke_traced_json` **inline** (mirroring `_synthesize_authoring_spec`, `slack_skill_discovery.py:1746`), tests `monkeypatch.setattr(action_codegen, "get_generation_llm", lambda: _SequenceFakeLLM([json,...]))` on the consuming module's namespace. The retry loop is exercised with the sequence-returning fake (`_SequenceFakeLLM`, full code in T5). The flow tag is asserted by patching `llm_generation_span` via full dotted path (`test_generation.py:121-145`).

### Pipeline (server-side, in one Celery task run, under the tenant contextvar — NO new DB sessions)

```
build_authoring_artifact_spec (razorpay branch)            [T6]
  -> generate_action_script(card, snapshot)                [T5]
       loop attempt in range(MAX_CODEGEN_ATTEMPTS=2):
         payload = invoke_traced_json(get_generation_llm(),
                          LLMFlow.TRUST_PACKET_ACTION_SCRIPT_CODEGEN,
                          messages, reasoning_effort=ReasoningEffort.LOW)   [T1 flow]
         model_validate -> GeneratedActionScript                            [T4]
         screen script_source  (BLOCK or REDACT -> retry)   [Y1 + test_source]
         screen test_source    (BLOCK or REDACT -> retry)
         screen rationale       (BLOCK -> retry; REDACT allowed -> safe_text) [Y5]
         raise_if_blocked(scan_action_script(script_source, card))  MANDATORY [T5]
         raise_if_blocked(scan_action_script(test_source,   card))  MANDATORY [Y1]
         observed = scan_and_observe(script_source, card).observed          [T3]
         reconcile(manifest, card, observed)  subset(card) AND subset(observed)
         assert manifest.required_env_vars == script.required_env_vars      [R9/X7]
       exhaustion: raise onyx_error_for("TP_GENERATION_ARTIFACT_INVALID")  TERMINAL, never placeholder
  -> (DraftSkillScriptSpec, DraftCapabilityManifestSpec)
write_draft_skill_artifacts -> _write_packet_folder                        [T2/T7]
  writer re-screens POST-disclosure bytes and re-scans (Ruling 2)          [R2/X5]
  emits scripts/manifest.json (full keys) + scripts/manifest.sha256        [T7, codegen only]
  published tests/ keeps the data-only stub ONLY (LLM test never shipped)  [Y1]
CI workflow: integrity recompute + ASCII/size, no scanner, no exec        [T8]
```

### HR coverage inherited transitively from the single shipped `scan_action_script` call (R7)

By calling the shipped hardened scanner the gate inherits, with NO new rule code: **HR-2** (import allowlist `IMPORT_NOT_ALLOWLISTED`), **HR-3** (call allowlist deny-by-default `CALL_NOT_ALLOWLISTED`), **HR-4** (network host/endpoint allowlist `NET_HOST_NOT_ALLOWLISTED`/`ENDPOINT_NOT_ALLOWLISTED`/`NET_NONLITERAL_HOST`/`NET_CALLABLE_REFERENCED`/`DECODE_INTO_NETWORK`), **HR-5** (env allowlist `ENV_VAR_NOT_ALLOWLISTED`/`ENV_KEY_NOT_LITERAL`/`ENV_ENUMERATION`), **HR-8** (`SCRIPT_TOO_LARGE`/`NON_ASCII_SOURCE`, also re-checked in CI), **HR-E** (`DYNAMIC_INTROSPECTION`/`DUNDER_ACCESS`), **HR-T** (taint: `CRED_FLOWS_OUTSIDE_AUTH`), **HR-AUTH** (`CRED_MANUAL_ENCODE`; HTTPBasicAuth cred path), **HR-LOOP** (`REQUEST_IN_LOOP`/`REQUEST_IN_RECURSION`), **HR-ENTROPY** (`SECRET_LITERAL`/`PROVIDER_TOKEN_LITERAL`/`HIGH_ENTROPY_LITERAL`/`PROSE_UNSAFE`), **HR-DEST** (see below). The gate runs `scan_action_script` on BOTH `script_source` AND `test_source`.

**HR-DEST (R4) — covered-by-scanner, with reasoning.** The card forces `payment_id`/`amount` through function parameters: the network host is resolved from a URL built by string concatenation; a non-literal host trips `NET_NONLITERAL_HOST`, and a literal `payment_id` baked into the endpoint must still match `path_template`'s positional hole. The golden `GOOD_RAZORPAY_REFUND_SCRIPT` reads runtime values from `os.getenv("RAZORPAY_PAYMENT_ID")` / `os.getenv("RAZORPAY_REFUND_AMOUNT")` (config env vars). We mark **HR-DEST covered-by-scanner**: there is no allowlisted sink for an evidence-derived destination literal; the codegen prompt additionally instructs the LLM to source `payment_id`/`amount` from env NAMES only. A T5 negative test embeds an evidence-derived literal payment id outside the env/param path and asserts the gate rejects it.

### Deviations from spec §6 (conscious, v1) — Y7

- **(a)** The extended manifest reuses `entrypoint` and **omits** spec §6 keys `script_filename`/`skill_slug`/`summary`; no separate `CapabilityManifestFile` model — the in-process `DraftCapabilityManifestSpec` IS the on-disk source.
- **(b)** HR-DERIVE is **subset** (`manifest ⊆ card AND manifest ⊆ observed`), NOT the spec-literal `manifest == server-derived` equality. Residual: a manifest under-declaring an in-card env the script reads still publishes (low severity; single-endpoint v1 card; scanner still blocks any out-of-card capability).
- **(c)** `idempotency` field **dropped** (HR-LOOP is structurally enforced by the scanner — `REQUEST_IN_LOOP`/`REQUEST_IN_RECURSION`). No collect-and-discard.
- **(d)** HR-6 `trust_packet.json` wire-field binding is satisfied via a **sidecar file** (`scripts/manifest.sha256`); the wire-field variant is DEFERRED (needs a `trust_packet.v2` bump or an exclude-none writer — X2).
- **(e)** B7 runtime install-prose and B9 reviewer egress-summary DEFERRED to B3. Capability NAMES are ALREADY reviewer-visible as raw `scripts/manifest.json` in the projection directory listing (`/app/skills`) — so the deferral is safe (X8/Y7-d).

### Out of B2 scope (explicit)

- **HR-FATIGUE / HR-X** (reviewer surface ergonomics) → **B3** reviewer surface.
- **HR-MERGE** (post-merge customer activation) and **HR-RUNTIME** (customer executes with their creds) → CI/runtime, never touched by skiLLLayer code.
- **B7** (runtime NAMES-only egress/env install prose, `_render_runtime_profile`) and **B9** (reviewer egress summary) → **B3** (R5/Y7-d). B2 does not touch `_render_runtime_profile`.
- **HR-S in CI** (full scanner parity in the customer repo) → DEFERRED; server scan authoritative (Y2).

---

## Tech Stack

- Python 3.12, FastAPI + Celery, `uv` workspace at repo root.
- Pydantic v2 (`extra="forbid", frozen=True` for all new models).
- LLM: Bedrock; detection = Haiku, generation = Sonnet 4.6 via `get_generation_llm()`. Codegen at `ReasoningEffort.LOW`.
- AST static analysis: stdlib `ast`/`tokenize` (the shipped B1 scanner).
- Tests: `pytest`, offline, no Postgres/Redis/network/Bedrock.

---

## Global Constraints (verbatim project constraints)

- uv; scoped tests `uv run pytest backend/tests/unit/onyx/skills -xv`; `uv run ty check`; `uv run ruff check --fix && uv run ruff format`.
- Always raise `OnyxError` via `onyx_error_for(code)` (catalog in `errors.py`), never `HTTPException`.
- Every LLM call opens a tagged `LLMFlow` span (`flows.py`) or falls back to `UNTAGGED_INVOKE` (a regression) — add the enum value before instrumenting.
- New Pydantic models keep `extra="forbid"` + `frozen`; every new field declared in each layer it traverses or rehydrate fails.
- Multi-tenant: code runs under a tenant contextvar; do not open new sessions.
- Credentials: env-var NAMES only; route generated text through `_safe_disclosure_text`.
- Repo default LLM = Bedrock; detection = Haiku, generation = Sonnet 4.6 via `get_generation_llm()`.
- EE: no `backend/ee/onyx/skills` overlay.

**Verify-before-rely anchors (confirmed at plan time via grep; re-confirm if files moved — directive 13):**

- `_safe_disclosure_text` at `artifacts.py:301`; `_safe_disclosure_lines` at `artifacts.py:311`. (`_safe_disclosure_text` lives in **artifacts.py**, NOT disclosure.py.)
- `artifacts.py` has NO `hashlib` import on main — T7 must add `import hashlib`.
- `SystemMessage` is imported from `onyx.llm.models` (`slack_skill_discovery.py:47`).
- `DEFAULT_PLACEHOLDER_SCRIPT` at `artifacts.py:57`.
- Generated text screen = `evaluate_disclosure_text(text, enforce_length=False)` + `disclosure_block_error` (there is NO `_safe_disclosure_text` in disclosure.py — directive 14).

---

## Task sequence

T1 flow enum → T2 manifest model + writer (placeholder unchanged) → T3 scanner observed capabilities → T4 `GeneratedActionScript` model + prompt builder → T5 gate-before-write pipeline → T6 wire into generation task (razorpay trigger) → T7 sidecar digest (codegen only) → T8 CI corroboration → T9 final verification.

---

## T1 — Add `LLMFlow.TRUST_PACKET_ACTION_SCRIPT_CODEGEN`

Add the enum value **before** any instrumentation (untagged calls are a regression).

### Files

- **Modify** `backend/onyx/tracing/flows.py` (the "Trust packet generation" block, `:60-71`, before the sentinel comment at `:72`).
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_generation.py` (`test_trust_packet_llm_flows_are_registered`, `:96-104`).

### Interfaces

- **Produces:** `LLMFlow.TRUST_PACKET_ACTION_SCRIPT_CODEGEN = "trust_packet_action_script_codegen"`.

### TDD

**Failing test** — append in `test_trust_packet_llm_flows_are_registered`:

```python
    assert (
        LLMFlow.TRUST_PACKET_ACTION_SCRIPT_CODEGEN.value
        == "trust_packet_action_script_codegen"
    )
```

**Run (fails):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_generation.py -xv -k flows`
Expected: `AttributeError: TRUST_PACKET_ACTION_SCRIPT_CODEGEN`.

**Minimal implementation** — in `flows.py`, after `TRUST_PACKET_CLAIM_EXTRACTION_WITH_FEEDBACK = (...)` and before the `# Sentinels` comment:

```python
    TRUST_PACKET_ACTION_SCRIPT_CODEGEN = "trust_packet_action_script_codegen"
```

**Run (passes):** same command, green.

**Commit:**

```
feat(trust-packet): add TRUST_PACKET_ACTION_SCRIPT_CODEGEN LLMFlow

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T2 — Extend `DraftCapabilityManifestSpec` with optional security fields + extend the writer (placeholder unchanged)

### Files

- **Modify** `backend/onyx/skills/trust_packet/action_cards.py` — add `format_endpoint` + export (directive 2). (`__all__` at `:15-20`.)
- **Modify** `backend/onyx/skills/trust_packet/artifact_specs.py:87-91` — extend `DraftCapabilityManifestSpec`.
- **Modify** `backend/onyx/skills/trust_packet/artifacts.py:346-367` — the `if spec.scripts:` writer block: emit security keys ONLY when present.
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py` — add codegen-manifest writer test; leave `test_writer_emits_scripts_and_manifest` (`:896-929`) UNCHANGED.

### Interfaces

- **Produces:** `action_cards.format_endpoint(method: str, path_template: str) -> str` → `method.upper() + " " + path_template`.
- **Produces:** `DraftCapabilityManifestSpec` new optional fields:
  `allowed_hosts: tuple[str, ...] = ()`, `allowed_endpoints: tuple[str, ...] = ()`, `required_env_vars: tuple[str, ...] = ()`, `required_scopes: tuple[str, ...] = ()`, `reversible: bool | None = None`, `action: str | None` (dotted pattern).

### TDD

**Failing test 1** — `format_endpoint` (append to `test_artifacts.py`):

```python
from onyx.skills.trust_packet.action_cards import format_endpoint


def test_format_endpoint_uppercases_method_and_single_spaces() -> None:
    assert format_endpoint("post", "/v1/payments/{payment_id}/refund") == (
        "POST /v1/payments/{payment_id}/refund"
    )
    assert format_endpoint("POST", "/v1/payments/{payment_id}/refund") == (
        "POST /v1/payments/{payment_id}/refund"
    )
```

**Failing test 2** — extended manifest still validates with only the minimal 3 fields:

```python
from onyx.skills.trust_packet.artifact_specs import DraftCapabilityManifestSpec


def test_capability_manifest_optional_security_fields_default_empty() -> None:
    manifest = DraftCapabilityManifestSpec(
        runtime="payments",
        entrypoint="scripts/skill.py",
        description="Inert placeholder capability manifest; runtime is not yet implemented.",
    )
    assert manifest.allowed_hosts == ()
    assert manifest.allowed_endpoints == ()
    assert manifest.required_env_vars == ()
    assert manifest.required_scopes == ()
    assert manifest.reversible is None
    assert manifest.action is None
```

**Failing test 3** — codegen manifest writes the security keys (writer-only test, calling `write_draft_skill_artifacts` directly):

```python
import json
from pathlib import Path

from onyx.skills.trust_packet import artifacts as trust_packet_artifacts
from onyx.skills.trust_packet.action_cards import format_endpoint
from onyx.skills.trust_packet.artifact_specs import (
    DraftCapabilityManifestSpec,
    DraftSkillScriptSpec,
)
from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
    GOOD_RAZORPAY_REFUND_SCRIPT,
)


def test_writer_emits_full_codegen_manifest(tmp_path: Path) -> None:
    spec = _refund_spec().model_copy(
        update={
            "runtime_profiles": (
                _refund_spec()
                .runtime_profiles[0]
                .model_copy(update={"runtime": "payments"}),
            ),
            "scripts": (
                DraftSkillScriptSpec(
                    path="scripts/refund.py",
                    content=GOOD_RAZORPAY_REFUND_SCRIPT,
                    executable=True,
                ),
            ),
            "capability_manifest": DraftCapabilityManifestSpec(
                runtime="payments",
                entrypoint="scripts/refund.py",
                description="Razorpay TEST-mode refund.",
                allowed_hosts=("api.razorpay.com",),
                allowed_endpoints=(
                    format_endpoint("POST", "/v1/payments/{payment_id}/refund"),
                ),
                required_env_vars=(
                    "RAZORPAY_KEY_ID",
                    "RAZORPAY_KEY_SECRET",
                    "RAZORPAY_PAYMENT_ID",
                    "RAZORPAY_REFUND_AMOUNT",
                ),
                required_scopes=(),
                reversible=True,
                action="razorpay.refund.create",
            ),
        }
    )
    trust_packet_artifacts.write_draft_skill_artifacts(output_root=tmp_path, spec=spec)
    manifest = json.loads(
        (tmp_path / "scripts" / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["allowed_hosts"] == ["api.razorpay.com"]
    assert manifest["allowed_endpoints"] == ["POST /v1/payments/{payment_id}/refund"]
    assert manifest["action"] == "razorpay.refund.create"
    assert manifest["reversible"] is True
    assert manifest["required_env_vars"] == [
        "RAZORPAY_KEY_ID",
        "RAZORPAY_KEY_SECRET",
        "RAZORPAY_PAYMENT_ID",
        "RAZORPAY_REFUND_AMOUNT",
    ]
```

_(`_refund_spec()`'s runtime profile is `elevenlabs`; `manifest.runtime` must match a runtime profile per `validator.py:228`, so the test swaps both the runtime profile and the manifest runtime to `payments`. `_validate_spec` only requires `capability_manifest.entrypoint` ∈ script paths — satisfied by `scripts/refund.py`. NOTE: this T2 writer test does NOT trigger the T7 writer re-scan because `action != None` is introduced together with the re-scan in T7; sequence T2 before T7 so this test passes pre-T7, and after T7 the `GOOD_` body passes the re-scan too.)\_

**Run (fails):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py -xv -k "format_endpoint or optional_security or full_codegen_manifest"`
Expected: `ImportError: cannot import name 'format_endpoint'`, then `ValidationError` (unknown fields).

**Minimal implementation:**

In `action_cards.py`, add after the `AllowedEndpoint` dataclass and update `__all__`:

```python
def format_endpoint(method: str, path_template: str) -> str:
    """Canonical endpoint string: UPPER method + single space + path template.

    The ONLY producer of endpoint strings. Used by the derived/observed
    endpoints, the manifest reconcile, the card-side comparison, and the
    codegen prompt so the three independently-produced strings never drift on
    whitespace or method case.
    """
    return f"{method.upper()} {path_template}"
```

```python
__all__ = [
    "AllowedEndpoint",
    "ApiContextCard",
    "RAZORPAY_CREATE_REFUND_CARD",
    "format_endpoint",
    "get_card",
]
```

In `artifact_specs.py`, replace the `DraftCapabilityManifestSpec` body (`:87-91`):

```python
class DraftCapabilityManifestSpec(DraftArtifactInputBase):
    manifest_version: Literal["capability_manifest.v1"] = "capability_manifest.v1"
    runtime: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    entrypoint: str = Field(min_length=1)
    description: str = Field(min_length=1)
    # B2 optional security fields. Defaulted so the Phase-A placeholder path
    # (only runtime/entrypoint/description) keeps validating under extra=forbid.
    allowed_hosts: tuple[str, ...] = ()
    allowed_endpoints: tuple[str, ...] = ()
    required_env_vars: tuple[str, ...] = ()
    required_scopes: tuple[str, ...] = ()
    reversible: bool | None = None
    # Dotted action key reconciled against card.action_key ("razorpay.refund.create").
    action: str | None = Field(
        default=None, pattern=r"^[a-z0-9]+(\.[a-z0-9_]+){1,3}$"
    )
```

In `artifacts.py`, replace the manifest write block (`:357-367`). **Placeholder packets (no security fields) MUST still emit exactly 4 keys; codegen packets add keys (omit, never null):**

```python
        if spec.capability_manifest is not None:
            manifest = spec.capability_manifest
            manifest_json: dict[str, object] = {
                "manifest_version": manifest.manifest_version,
                "runtime": _safe_disclosure_text(manifest.runtime),
                "entrypoint": _safe_disclosure_text(manifest.entrypoint),
                "description": _safe_disclosure_text(manifest.description),
            }
            if manifest.action is not None:
                manifest_json["action"] = _safe_disclosure_text(manifest.action)
            if manifest.reversible is not None:
                manifest_json["reversible"] = manifest.reversible
            if manifest.allowed_hosts:
                manifest_json["allowed_hosts"] = list(
                    _safe_disclosure_lines(manifest.allowed_hosts)
                )
            if manifest.allowed_endpoints:
                manifest_json["allowed_endpoints"] = list(
                    _safe_disclosure_lines(manifest.allowed_endpoints)
                )
            if manifest.required_env_vars:
                manifest_json["required_env_vars"] = list(
                    _safe_disclosure_lines(manifest.required_env_vars)
                )
            if manifest.required_scopes:
                manifest_json["required_scopes"] = list(
                    _safe_disclosure_lines(manifest.required_scopes)
                )
            _write_json(scripts_dir / "manifest.json", manifest_json)
```

_(`reversible` is a bool — NOT disclosure-screened. All text fields go through `_safe_disclosure_text`/`_safe_disclosure_lines`. `_safe_disclosure_lines` confirmed at `artifacts.py:311`.)_

**Run (passes):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py -xv` (full file — confirms `test_writer_emits_scripts_and_manifest` still asserts exactly 4 keys for placeholders).

**Commit:**

```
feat(trust-packet): extend capability manifest with optional security fields

Adds allowed_hosts/allowed_endpoints/required_env_vars/required_scopes/
reversible/action (optional, defaulted) and a shared format_endpoint formatter.
Placeholder packets still emit exactly the original 4 manifest keys; codegen
packets add the security keys.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T3 — Scanner exposes OBSERVED capabilities (read what it already resolves)

Extend `_ScriptScanner` to accumulate the host/endpoint/env it already resolves and expose it. NO parallel re-derivation (X1). Concrete code at all three sites (Y3).

### Files

- **Modify** `backend/onyx/skills/trust_packet/script_safety.py` — add `ObservedCapabilities`; add `observed` field to `ScanReport`; accumulate at the three resolved sites; add `scan_and_observe` + `derive_observed_capabilities`; export.
- **Create** `backend/tests/unit/onyx/skills/trust_packet/test_script_observed.py`.

### Interfaces

- **Produces:**
  - `ObservedCapabilities` frozen dataclass: `hosts: tuple[str, ...] = ()`, `endpoints: tuple[str, ...] = ()`, `env_vars: tuple[str, ...] = ()`.
  - `ScanReport.observed: ObservedCapabilities` (default `ObservedCapabilities()`).
  - `scan_and_observe(source: str, card: ApiContextCard) -> ScanReport`.
  - `derive_observed_capabilities(source: str, card: ApiContextCard) -> ObservedCapabilities`.
- **Consumes:** the shipped `_ScriptScanner` host-resolution (`:705-721`), Subscript env (`:440-448`), `_check_env_call` (`:603-645`), endpoint match (`:780-784`).

### TDD

**Failing test** — `test_script_observed.py`:

```python
from onyx.skills.trust_packet.action_cards import (
    RAZORPAY_CREATE_REFUND_CARD,
    format_endpoint,
)
from onyx.skills.trust_packet.script_safety import (
    ObservedCapabilities,
    derive_observed_capabilities,
    scan_and_observe,
)
from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
    GOOD_RAZORPAY_REFUND_SCRIPT,
)

_GETENV_SCRIPT = '''\
import json
import os
import urllib.error
import urllib.parse
import urllib.request


def create_refund(payment_id: str, amount: int) -> dict:
    key_id = os.getenv("RAZORPAY_KEY_ID")
    secret = os.getenv("RAZORPAY_KEY_SECRET")
    url = "https://api.razorpay.com/v1/payments/" + payment_id + "/refund"
    data = bytes(json.dumps({"amount": amount}), "ascii")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    mgr.add_password(None, "https://api.razorpay.com", key_id, secret)
    handler = urllib.request.HTTPBasicAuthHandler(mgr)
    opener = urllib.request.build_opener(handler)
    resp = opener.open(req)
    body = resp.read()
    return json.loads(body)
'''


def test_scan_and_observe_surfaces_resolved_host_and_endpoint() -> None:
    report = scan_and_observe(GOOD_RAZORPAY_REFUND_SCRIPT, RAZORPAY_CREATE_REFUND_CARD)
    assert report.status == "passed"
    assert report.observed.hosts == ("api.razorpay.com",)
    assert report.observed.endpoints == (
        format_endpoint("POST", "/v1/payments/{payment_id}/refund"),
    )


def test_derive_collects_getenv_env_names() -> None:
    observed = derive_observed_capabilities(_GETENV_SCRIPT, RAZORPAY_CREATE_REFUND_CARD)
    # os.getenv reads (Call form) must be captured, not only os.environ Subscript.
    assert set(observed.env_vars) >= {"RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET"}


def test_observed_default_empty_on_inert_script() -> None:
    report = scan_and_observe("x = 1\n", RAZORPAY_CREATE_REFUND_CARD)
    assert report.observed == ObservedCapabilities()
```

**Run (fails):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_script_observed.py -xv`
Expected: `ImportError: cannot import name 'ObservedCapabilities'`.

**Minimal implementation:**

In `script_safety.py`, add the dataclass near `ScanReport` and extend `ScanReport`:

```python
@dataclass(frozen=True, slots=True)
class ObservedCapabilities:
    hosts: tuple[str, ...] = ()
    endpoints: tuple[str, ...] = ()
    env_vars: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ScanReport:
    status: str  # "passed" | "flagged" | "error"
    findings: tuple[ScanFinding, ...]
    observed: ObservedCapabilities = ObservedCapabilities()

    @property
    def passed(self) -> bool:
        return self.status == "passed"
```

_(Default keeps the import-time `scanner_self_test()` and every existing `ScanReport(status, findings)` construction working — the early-return paths `ScanReport("flagged", ...)` / `ScanReport("error", ...)` stay valid.)_

Add `from onyx.skills.trust_packet.action_cards import AllowedEndpoint` and `from onyx.skills.trust_packet.action_cards import format_endpoint` next to the existing `ApiContextCard` import.

In `_ScriptScanner.__init__`, add three accumulators:

```python
        self._observed_hosts: list[str] = []
        self._observed_endpoints: list[str] = []
        self._observed_env_vars: list[str] = []
```

**Site 1 — host resolution + endpoint match (`~:705-721, :780-784`).** The shipped code resolves `host` (assignment-snapshot + Request unwrap) then does `matched = any(ep ... for ep in card.allowed_endpoints)`. Rewrite to BIND the matched endpoint and accumulate, preserving the existing BLOCK-on-no-match emit/return flow:

```python
        # `host` already resolved above. Preserve the existing host-allowlist guard.
        if host not in self.card.allowed_hosts:
            self._emit("NET_HOST_NOT_ALLOWLISTED", node, symbol=host)
            return
        self._observed_hosts.append(host)

        matched_ep: AllowedEndpoint | None = None
        for ep in self.card.allowed_endpoints:
            if (
                ep.host == host
                and ep.method.upper() == method.upper()
                and _path_matches(ep.path_template, path_segments)
            ):
                matched_ep = ep
                break
        if matched_ep is None:
            self._emit("ENDPOINT_NOT_ALLOWLISTED", node, symbol=f"{method} {host}")
            return
        self._observed_endpoints.append(
            format_endpoint(matched_ep.method, matched_ep.path_template)
        )
```

_(Implementer: bind the actual local names the shipped code uses for `host`/`method`/`path_segments`/`node` at these lines; the above ONLY adds the two `append` calls + the matched-endpoint binding around the existing emit/return.)_

**Site 2 — Subscript env `os.environ["X"]` (`~:440-448`).** After the literal key passes the `card.env_var_names` allowlist check, record:

```python
            if key_literal not in self.card.env_var_names:
                self._emit("ENV_VAR_NOT_ALLOWLISTED", node, symbol=key_literal)
                return
            self._observed_env_vars.append(key_literal)
```

**Site 3 — `os.getenv(...)` / `os.environ.get(...)` via `_check_env_call` (`~:603-645`).** After the literal-key allowlist check, record:

```python
            if env_key not in self.card.env_var_names:
                self._emit("ENV_VAR_NOT_ALLOWLISTED", call, symbol=env_key)
                return
            self._observed_env_vars.append(env_key)
```

_(Do NOT disturb the `_check_environ_references` enumeration pass at `~:794` — that is the `ENV_ENUMERATION` guard, not a literal read.)_

Add an accessor on `_ScriptScanner`:

```python
    def observed(self) -> ObservedCapabilities:
        def _dedup(items: list[str]) -> tuple[str, ...]:
            seen: dict[str, None] = {}
            for item in items:
                seen.setdefault(item, None)
            return tuple(seen)

        return ObservedCapabilities(
            hosts=_dedup(self._observed_hosts),
            endpoints=_dedup(self._observed_endpoints),
            env_vars=_dedup(self._observed_env_vars),
        )
```

In `scan_action_script`, populate `observed` on the final path. Replace the final block (`:1444-1451`):

```python
    literal_findings = _check_literals(source, tree)
    scanner = _ScriptScanner(card)
    scanner.visit(tree)
    scanner.finalize(tree)
    findings = source_findings + literal_findings + scanner.findings
    status = (
        "flagged" if any(f.severity == Severity.BLOCK for f in findings) else "passed"
    )
    return ScanReport(status, tuple(findings), scanner.observed())
```

Add the public helpers + exports:

```python
def scan_and_observe(source: str, card: ApiContextCard) -> ScanReport:
    """Alias of scan_action_script; ScanReport now always carries .observed."""
    return scan_action_script(source, card)


def derive_observed_capabilities(
    source: str, card: ApiContextCard
) -> ObservedCapabilities:
    """Capabilities the script ACTUALLY uses, as resolved by the scanner.

    CARD-BOUNDED OBSERVED-SUBSET: endpoints/hosts come from the card vocabulary
    via positional template match. Not an independent reconstruction.
    """
    return scan_action_script(source, card).observed
```

```python
__all__ = [
    "ObservedCapabilities",
    "ScanFinding",
    "ScanReport",
    "Severity",
    "derive_observed_capabilities",
    "raise_if_blocked",
    "scan_action_script",
    "scan_and_observe",
    "scanner_self_test",
]
```

**Run (passes):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_script_observed.py -xv` AND the existing scanner suite `uv run pytest backend/tests/unit/onyx/skills/trust_packet -xv -k "script_safety or scan"` (confirms the import-time self-test + all hardened rules still pass).

**Commit:**

```
feat(trust-packet): scanner surfaces observed capabilities (HR-DERIVE)

Accumulates the host/endpoint/env the hardened scanner already resolves into
ScanReport.observed (default-empty, frozen). Adds derive_observed_capabilities
and scan_and_observe. Card-bounded observed-subset, not re-derivation.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T4 — `GeneratedActionScript` + `GeneratedCapabilityManifest` models + codegen prompt builder

### Files

- **Create** `backend/onyx/skills/trust_packet/action_codegen.py` (models + prompt builder; gate in T5).
- **Create** `backend/tests/unit/onyx/skills/trust_packet/test_action_codegen.py`.

### Interfaces

- **Produces:**
  - `GeneratedCapabilityManifest(TrustPacketAuthoringBase)`: `action: str` (dotted), `allowed_hosts` (min 1), `allowed_endpoints` (min 1), `required_env_vars` (min 1), `required_scopes = ()`, `reversible: bool`.
  - `GeneratedActionScript(TrustPacketAuthoringBase)`: `action: str` (simple), `script_source` (1..3000), `test_source` (1..3000), `capability_manifest: GeneratedCapabilityManifest`, `required_env_vars` (min 1), `rationale` (1..2000), `language: Literal["python"] = "python"`.
  - `build_codegen_messages(*, card, snapshot, corrective) -> list[ChatCompletionMessage]`.
- **Consumes:** `TrustPacketAuthoringBase` (`authoring_schema.py:34`), `ApiContextCard`, `format_endpoint`, `approved_evidence_user_message` (`generation`), `SystemMessage`/`UserMessage`/`ChatCompletionMessage` (`onyx.llm.models`), `ApprovedSourceSnapshot` (`source_snapshot`).

### TDD

**Failing test** — `test_action_codegen.py`:

```python
import pytest
from pydantic import ValidationError

from onyx.skills.trust_packet.action_codegen import (
    GeneratedActionScript,
    GeneratedCapabilityManifest,
    build_codegen_messages,
)
from onyx.skills.trust_packet.action_cards import (
    RAZORPAY_CREATE_REFUND_CARD,
    format_endpoint,
)
from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
    GOOD_RAZORPAY_REFUND_SCRIPT,
)

_ENV = (
    "RAZORPAY_KEY_ID",
    "RAZORPAY_KEY_SECRET",
    "RAZORPAY_PAYMENT_ID",
    "RAZORPAY_REFUND_AMOUNT",
)
_TEST_SRC = (
    "CASES = [1, 2, 3, 4, 5]\n\n\ndef test_cases() -> None:\n    assert len(CASES) == 5\n"
)


def _valid_manifest() -> GeneratedCapabilityManifest:
    return GeneratedCapabilityManifest(
        action="razorpay.refund.create",
        allowed_hosts=("api.razorpay.com",),
        allowed_endpoints=(format_endpoint("POST", "/v1/payments/{payment_id}/refund"),),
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
    from tests.unit.onyx.skills.trust_packet.test_artifacts import _snapshot

    messages = build_codegen_messages(
        card=RAZORPAY_CREATE_REFUND_CARD, snapshot=_snapshot(), corrective=None
    )
    system_text = messages[0].content
    assert "POST /v1/payments/{payment_id}/refund" in system_text
    assert "RAZORPAY_KEY_ID" in system_text
    assert any(
        "untrusted_approved_source_evidence" in str(m.content) for m in messages
    )


def test_build_codegen_messages_includes_generic_corrective_when_present() -> None:
    from tests.unit.onyx.skills.trust_packet.test_artifacts import _snapshot

    messages = build_codegen_messages(
        card=RAZORPAY_CREATE_REFUND_CARD,
        snapshot=_snapshot(),
        corrective="The previous attempt was rejected by the safety gate. Regenerate.",
    )
    assert any("rejected by the safety gate" in str(m.content) for m in messages)
```

**Run (fails):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_action_codegen.py -xv`
Expected: `ModuleNotFoundError: action_codegen`.

**Minimal implementation** — `action_codegen.py` (models + prompt builder only):

```python
from __future__ import annotations

from typing import Literal

from pydantic import Field

from onyx.llm.models import ChatCompletionMessage
from onyx.llm.models import SystemMessage
from onyx.llm.models import UserMessage
from onyx.skills.trust_packet.action_cards import ApiContextCard
from onyx.skills.trust_packet.action_cards import format_endpoint
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringBase
from onyx.skills.trust_packet.generation import approved_evidence_user_message
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot

__all__ = [
    "GeneratedActionScript",
    "GeneratedCapabilityManifest",
    "build_codegen_messages",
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
```

_(`invoke_traced_json`'s `_ensure_json_mode_user_instruction` checks NON-system messages for the word "json"; the SystemMessage's "JSON" does not count, and the evidence UserMessage has none, so the explicit "Return only a valid JSON object." instruction IS appended — deliberate.)_

**Run (passes):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_action_codegen.py -xv`.

**Commit:**

```
feat(trust-packet): GeneratedActionScript model + card-bounded codegen prompt

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T5 — Gate-before-write pipeline `generate_action_script`

The security core. MANDATORY server-side scan on BOTH `script_source` AND `test_source`; block-on-REDACT for generated CODE; reconcile subset-of-card AND subset-of-observed; assert manifest env == top-level env; retry ≤ 2 with a GENERIC corrective; terminal `TP_GENERATION_ARTIFACT_INVALID`, never placeholder. Catch ONLY `_GateRetry` + `OnyxError` + `ValidationError` (never bare `Exception` — X5).

### Files

- **Modify** `backend/onyx/skills/trust_packet/action_codegen.py` — add `generate_action_script`, `MAX_CODEGEN_ATTEMPTS`, `_reconcile_manifest`, screen helpers, `_GateRetry`, gate imports. Add `generate_action_script` + `MAX_CODEGEN_ATTEMPTS` to `__all__` ONCE here (directive 12).
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_action_codegen.py`.

### Interfaces

- **Produces:** `generate_action_script(*, card: ApiContextCard, snapshot: ApprovedSourceSnapshot) -> tuple[DraftSkillScriptSpec, DraftCapabilityManifestSpec]`. `MAX_CODEGEN_ATTEMPTS = 2`. Calls `get_generation_llm()` + `invoke_traced_json` inline (Q4).
- **Consumes:** `get_generation_llm` (`onyx.llm.factory`), `invoke_traced_json` (`generation`), `ReasoningEffort.LOW`, `LLMFlow.TRUST_PACKET_ACTION_SCRIPT_CODEGEN`, `evaluate_disclosure_text`/`DisclosureDecision` (`disclosure`), `scan_action_script`/`raise_if_blocked`/`scan_and_observe`/`ObservedCapabilities`/`format_endpoint`, `onyx_error_for`, `DraftSkillScriptSpec`/`DraftCapabilityManifestSpec`.

### Shared snapshot fixture (R9) — defined HERE, reused in T6/T7

Reuse the SHIPPED builder (R1) — `_snapshot()` (`test_artifacts.py:30-54`, `skill_slug="refund_eligibility"`). Import: `from tests.unit.onyx.skills.trust_packet.test_artifacts import _snapshot`. Do NOT hand-roll a snapshot.

### TDD

**Failing test** — append to `test_action_codegen.py`:

```python
import json
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any, Iterator

from onyx.error_handling.exceptions import OnyxError
from onyx.llm.interfaces import LLM, LLMConfig
from onyx.llm.model_response import Choice, Message, ModelResponse
from onyx.llm.models import LanguageModelInput, ReasoningEffort, ToolChoiceOptions
from onyx.skills.trust_packet import action_codegen
from onyx.skills.trust_packet.action_cards import RAZORPAY_CREATE_REFUND_CARD
from tests.unit.onyx.skills.trust_packet.test_artifacts import _snapshot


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
    from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
        GOOD_RAZORPAY_REFUND_SCRIPT,
    )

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
    from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
        GOOD_RAZORPAY_REFUND_SCRIPT,
    )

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
    from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
        GOOD_RAZORPAY_REFUND_SCRIPT,
    )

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
    from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
        GOOD_RAZORPAY_REFUND_SCRIPT,
    )

    tampered = GOOD_RAZORPAY_REFUND_SCRIPT.replace(
        'pid = os.getenv("RAZORPAY_PAYMENT_ID")', 'pid = "pay_evidenceleak123"'
    )
    _patch_llm(monkeypatch, [json.dumps(_codegen_payload_dict(script=tampered))] * 2)
    with pytest.raises(OnyxError):
        action_codegen.generate_action_script(
            card=RAZORPAY_CREATE_REFUND_CARD, snapshot=_snapshot()
        )


def test_manifest_env_must_equal_top_level_env(monkeypatch: Any) -> None:
    from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
        GOOD_RAZORPAY_REFUND_SCRIPT,
    )

    payload = _codegen_payload_dict(script=GOOD_RAZORPAY_REFUND_SCRIPT)
    payload["required_env_vars"] = ["RAZORPAY_KEY_ID"]  # diverges from manifest
    _patch_llm(monkeypatch, [json.dumps(payload)] * 2)
    with pytest.raises(OnyxError):
        action_codegen.generate_action_script(
            card=RAZORPAY_CREATE_REFUND_CARD, snapshot=_snapshot()
        )


def test_flow_tag_is_action_script_codegen(monkeypatch: Any) -> None:
    from onyx.tracing.flows import LLMFlow
    from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
        GOOD_RAZORPAY_REFUND_SCRIPT,
    )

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
```

**Run (fails):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_action_codegen.py -xv`
Expected: `AttributeError: module ... has no attribute 'generate_action_script'`.

**Minimal implementation** — add to `action_codegen.py`:

```python
from pydantic import ValidationError

from onyx.error_handling.exceptions import OnyxError
from onyx.llm.factory import get_generation_llm
from onyx.llm.models import ReasoningEffort
from onyx.skills.trust_packet.artifact_specs import (
    DraftCapabilityManifestSpec,
    DraftSkillScriptSpec,
)
from onyx.skills.trust_packet.disclosure import (
    DisclosureDecision,
    evaluate_disclosure_text,
)
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.generation import invoke_traced_json
from onyx.skills.trust_packet.script_safety import (
    ObservedCapabilities,
    raise_if_blocked,
    scan_action_script,
    scan_and_observe,
)
from onyx.tracing.flows import LLMFlow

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
    # Generated CODE must be CLEAN: BLOCK and REDACT both force a retry, because
    # the writer re-screens content and a silent REDACT would diverge written
    # bytes from scanned bytes (directive 5 / X5).
    result = evaluate_disclosure_text(text, enforce_length=False)
    if result.decision != DisclosureDecision.ALLOW:
        raise _GateRetry()


def _screen_rationale(text: str) -> str:
    # Prose rationale: BLOCK retries; REDACT is allowed (use safe_text) (Y5).
    result = evaluate_disclosure_text(text, enforce_length=False)
    if result.decision == DisclosureDecision.BLOCK:
        raise _GateRetry()
    return result.safe_text


def _renormalize_endpoint(endpoint: str) -> str:
    # Parse "METHOD path" and re-emit through the single formatter so case /
    # whitespace variance canonicalizes through ONE function (Y4/R8).
    method, _, path = endpoint.strip().partition(" ")
    return format_endpoint(method, path.strip())


def _reconcile_manifest(
    manifest: GeneratedCapabilityManifest,
    card: ApiContextCard,
    observed: ObservedCapabilities,
) -> None:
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
    # subset of card (ceiling) AND subset of observed (actually used).
    if not (manifest_hosts <= card_hosts and manifest_hosts <= observed_hosts):
        raise _GateRetry()
    if not (
        manifest_endpoints <= card_endpoints
        and manifest_endpoints <= observed_endpoints
    ):
        raise _GateRetry()
    if not (manifest_env <= card_env and manifest_env <= observed_env):
        raise _GateRetry()
    if not manifest_scopes <= card_scopes:
        raise _GateRetry()


def generate_action_script(
    *, card: ApiContextCard, snapshot: ApprovedSourceSnapshot
) -> tuple[DraftSkillScriptSpec, DraftCapabilityManifestSpec]:
    corrective: str | None = None
    llm = get_generation_llm()
    for _attempt in range(MAX_CODEGEN_ATTEMPTS):
        try:
            messages = build_codegen_messages(
                card=card, snapshot=snapshot, corrective=corrective
            )
            payload = invoke_traced_json(
                llm,
                LLMFlow.TRUST_PACKET_ACTION_SCRIPT_CODEGEN,
                messages,
                reasoning_effort=ReasoningEffort.LOW,
            )
            generated = GeneratedActionScript.model_validate(payload)

            # 1) disclosure screen (CODE = block-on-REDACT; rationale = prose).
            _screen_code_field(generated.script_source)
            _screen_code_field(generated.test_source)
            safe_rationale = _screen_rationale(generated.rationale)

            # 2) MANDATORY server-side AST scan on BOTH code fields (Y1).
            raise_if_blocked(scan_action_script(generated.script_source, card))
            raise_if_blocked(scan_action_script(generated.test_source, card))

            # 3) reconcile manifest vs card AND vs scanner-observed.
            observed = scan_and_observe(generated.script_source, card).observed
            _reconcile_manifest(generated.capability_manifest, card, observed)

            # 4) top-level env must equal manifest env (catch self-divergence).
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
            # OnyxError from raise_if_blocked / LLM-output; ValidationError from
            # model_validate. Both are retry-able gate failures. Never bare
            # Exception (X5): a programming error must NOT be masked as a
            # codegen-invalid terminal.
            corrective = _GENERIC_CORRECTIVE
            continue
    # never downgrade to placeholder.
    raise onyx_error_for("TP_GENERATION_ARTIFACT_INVALID")
```

Update `__all__` (FULL list, declared once here — directive 12):

```python
__all__ = [
    "GeneratedActionScript",
    "GeneratedCapabilityManifest",
    "MAX_CODEGEN_ATTEMPTS",
    "build_codegen_messages",
    "generate_action_script",
]
```

**Run (passes):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_action_codegen.py -xv`.
_(Happy-path PROVES the imported golden body passes the scanner, observed surfaces `api.razorpay.com` + the one endpoint, reconcile succeeds, LOW reasoning + flow tag asserted offline.)_

**Commit:**

```
feat(trust-packet): card-bounded gate-before-write codegen pipeline

generate_action_script: model_validate -> disclosure (CODE block-on-REDACT) ->
MANDATORY scan_action_script on script + test -> reconcile (subset of card AND
of scanner-observed) -> env-equality -> retry<=2 generic corrective -> terminal
TP_GENERATION_ARTIFACT_INVALID, never placeholder.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T6 — Wire codegen into the generation task (razorpay trigger; all else placeholder)

**FEATURE-FLAG GATE (D-HRX resolution — codegen ships DORMANT until B3):** the entire codegen path is gated behind a setting `TRUST_PACKET_ACTION_CODEGEN_ENABLED` (env-backed, **default `False`**). When the flag is off (the default at B2 merge), the trigger below is short-circuited and EVERY slug keeps the Phase-A inert placeholder — so B2 lands fully tested but produces no executable script in any environment. The flag is flipped on only after B3 ships the HR-X-escaped reviewer surface (the codegen script body must not reach `/app/skills` unescaped). Add the flag as the FIRST condition of the trigger; add a test for both flag states (off → placeholder even for the razorpay payload; on → codegen).

**OD-6 TRIGGER (pinned UP FRONT — directive 11 / X4):** the shipped `TrustPacketAuthoringGenerationPayload` has NO `action_key` field. Codegen fires iff `TRUST_PACKET_ACTION_CODEGEN_ENABLED` is True AND `payload.runtime_profile == "payments"` AND `payload.structure_reference_slug == "refund_eligibility"` → `get_card("razorpay.refund.create")`. Every other slug (and every payload when the flag is off) keeps the Phase-A inert placeholder. Both values are valid on the shipped free-form payload (`runtime_profile` and `structure_reference_slug` are regex-only `^[a-z0-9][a-z0-9_-]*$`; confirmed by `test_payload_accepts_generic_top_level_fields`). The razorpay codegen path uses a SEPARATE static trigger, NOT `catalog.is_generatable()` (which returns False for ACTION kind).

### Files

- **Modify** `backend/onyx/skills/trust_packet/authoring_lifecycle.py:257-345` (`build_authoring_artifact_spec`).
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_authoring_lifecycle.py` — trigger + propagation tests, reusing shipped `_request()` / `_approved_source_snapshot()` / the autouse `_stub_github_install_lookup` (X6, R1).

### Interfaces

- **Consumes:** `generate_action_script`, `get_card`, `OD_6_RAZORPAY_ACTION_KEY = "razorpay.refund.create"`, the `TRUST_PACKET_ACTION_CODEGEN_ENABLED` setting (default `False`).
- **Produces:** razorpay branch → `DraftSkillArtifactSpec` with `scripts=(generated_script_spec,)` + `capability_manifest=generated_manifest_spec`; else unchanged placeholder.

### One concrete valid payload builder (X4) — define ONCE in this test file, reuse T7

```python
def _razorpay_snapshot() -> ApprovedSourceSnapshot:
    # reuse the shipped refund snapshot (skill_slug == "refund_eligibility"),
    # which build_authoring_artifact_spec asserts == payload.skill_slug.
    from tests.unit.onyx.skills.trust_packet.test_artifacts import _snapshot

    return _snapshot()


def _razorpay_payload() -> TrustPacketAuthoringGenerationPayload:
    request = _request()  # shipped helper, test_authoring_lifecycle.py:99
    return build_authoring_generation_payload(
        request=request.model_copy(
            update={
                "skill_slug": "refund_eligibility",
                "structure_reference_slug": "refund_eligibility",
                "runtime_profile": "payments",
            }
        ),
        source_bundle_hash=_razorpay_snapshot().snapshot_hash,
        artifact_root="/tmp/artifacts",
        expected_head_sha=None,
    )
```

_(`build_authoring_generation_payload` opens a tenant session + reads `github_install`; the autouse `_stub_github_install_lookup` already in this file makes it offline. `_request()` returns a `TrustPacketAuthoringRequest`; confirm its fields support `.model_copy(update=...)` of those three slugs — all are free-form/regex on the request too.)_

### TDD

**Failing test:**

```python
import pytest

from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet import authoring_lifecycle
from onyx.skills.trust_packet.authoring_lifecycle import build_authoring_artifact_spec


def test_razorpay_trigger_invokes_codegen(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def _fake_codegen(*, card, snapshot):  # type: ignore[no-untyped-def]
        from onyx.skills.trust_packet.artifact_specs import (
            DraftCapabilityManifestSpec,
            DraftSkillScriptSpec,
        )
        from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
            GOOD_RAZORPAY_REFUND_SCRIPT,
        )

        calls.append(card.action_key)
        return (
            DraftSkillScriptSpec(
                path="scripts/refund.py",
                content=GOOD_RAZORPAY_REFUND_SCRIPT,
                executable=True,
            ),
            DraftCapabilityManifestSpec(
                runtime="payments",
                entrypoint="scripts/refund.py",
                description="Razorpay TEST-mode refund.",
                allowed_hosts=("api.razorpay.com",),
                allowed_endpoints=("POST /v1/payments/{payment_id}/refund",),
                required_env_vars=("RAZORPAY_KEY_ID",),
                reversible=True,
                action="razorpay.refund.create",
            ),
        )

    monkeypatch.setattr(authoring_lifecycle, "generate_action_script", _fake_codegen)
    spec = build_authoring_artifact_spec(
        payload=_razorpay_payload(),
        snapshot=_razorpay_snapshot(),
        generated_at="2026-06-30T00:00:00Z",
    )
    assert calls == ["razorpay.refund.create"]
    assert spec.scripts[0].path == "scripts/refund.py"
    assert spec.capability_manifest.action == "razorpay.refund.create"


def test_razorpay_codegen_failure_never_downgrades_to_placeholder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _boom(*, card, snapshot):  # type: ignore[no-untyped-def]
        from onyx.skills.trust_packet.errors import onyx_error_for

        raise onyx_error_for("TP_GENERATION_ARTIFACT_INVALID")

    monkeypatch.setattr(authoring_lifecycle, "generate_action_script", _boom)
    with pytest.raises(OnyxError) as exc:
        build_authoring_artifact_spec(
            payload=_razorpay_payload(),
            snapshot=_razorpay_snapshot(),
            generated_at="2026-06-30T00:00:00Z",
        )
    assert "TP_GENERATION_ARTIFACT_INVALID" in str(exc.value)


def test_non_razorpay_keeps_placeholder(monkeypatch: pytest.MonkeyPatch) -> None:
    from onyx.skills.trust_packet import artifacts as trust_packet_artifacts

    def _must_not_call(*, card, snapshot):  # type: ignore[no-untyped-def]
        raise AssertionError("codegen must not run for non-razorpay slugs")

    monkeypatch.setattr(authoring_lifecycle, "generate_action_script", _must_not_call)
    # default _request()/_approved_source_snapshot(): send_discount_offer / whatsapp
    payload = build_authoring_generation_payload(
        request=_request(),
        source_bundle_hash=_approved_source_snapshot().snapshot_hash,
        artifact_root="/tmp/artifacts",
        expected_head_sha=None,
    )
    spec = build_authoring_artifact_spec(
        payload=payload,
        snapshot=_approved_source_snapshot(),
        generated_at="2026-06-30T00:00:00Z",
    )
    assert spec.scripts[0].content == trust_packet_artifacts.DEFAULT_PLACEHOLDER_SCRIPT
    assert spec.capability_manifest.action is None
```

**Run (fails):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_authoring_lifecycle.py -xv -k "razorpay or non_razorpay"`
Expected: `AttributeError: ... has no attribute 'generate_action_script'`.

**Minimal implementation** — in `authoring_lifecycle.py`:

Add imports + constants near the top:

```python
from onyx.skills.trust_packet.action_cards import get_card
from onyx.skills.trust_packet.action_codegen import generate_action_script

OD_6_RAZORPAY_RUNTIME_PROFILE = "payments"
OD_6_RAZORPAY_STRUCTURE_SLUG = "refund_eligibility"
OD_6_RAZORPAY_ACTION_KEY = "razorpay.refund.create"
```

In `build_authoring_artifact_spec`, BEFORE the `return DraftSkillArtifactSpec(...)`, compute the script/manifest pair, then reference it in the constructor:

```python
    if (
        payload.runtime_profile == OD_6_RAZORPAY_RUNTIME_PROFILE
        and payload.structure_reference_slug == OD_6_RAZORPAY_STRUCTURE_SLUG
    ):
        # Razorpay action: card-bounded gated codegen. On gate exhaustion this
        # raises terminal TP_GENERATION_ARTIFACT_INVALID and NEVER falls back to
        # the placeholder (the never-downgrade invariant).
        card = get_card(OD_6_RAZORPAY_ACTION_KEY)
        script_spec, manifest_spec = generate_action_script(card=card, snapshot=snapshot)
    else:
        script_spec = _placeholder_script_spec()
        manifest_spec = _placeholder_capability_manifest(runtime=payload.runtime_profile)
```

Replace the two placeholder lines in the constructor:

```python
        scripts=(script_spec,),
        capability_manifest=manifest_spec,
```

**Run (passes):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_authoring_lifecycle.py -xv`.

**Commit:**

```
feat(trust-packet): wire razorpay codegen into generation task (OD-6)

Codegen fires iff runtime_profile==payments AND
structure_reference_slug==refund_eligibility; gate exhaustion raises terminal
and never downgrades to placeholder. All other slugs keep the inert placeholder.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T7 — Integrity sidecar `scripts/manifest.sha256` (codegen packets ONLY) + writer-boundary re-scan

T7 edits the SAME writer block as T2. **Before/after MUST be written against the POST-T2 file state** (R10). Sidecar emitted ONLY when the manifest carries a dotted `action` (codegen packet) — placeholder packets gain no new file (directive 6 / X3). The digest binds the SCRIPT bytes AND the manifest bytes (R3). The writer re-scans the POST-disclosure bytes it actually writes (Ruling 2 / R2/X5).

### Files

- **Modify** `backend/onyx/skills/trust_packet/artifacts.py` — add `import hashlib` (verified absent); extend the writer block (post-T2 state).
- **Modify** `backend/onyx/skills/trust_packet/github_publisher.py:363-380` — allow `scripts/manifest.sha256`.
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py` and `test_github_publisher.py`.

### Interfaces

- **Produces:** `scripts/manifest.sha256` — JSON `{"<relpath>": "<sha256hex>", ...}` over `scripts/<name>.py` AND `scripts/manifest.json`, sorted by `_write_json`. Emitted iff `manifest.action is not None`.
- **Consumes:** `get_card` + `scan_action_script` + `raise_if_blocked` (writer-boundary re-scan).

### TDD

**Failing test:**

```python
import hashlib
import json
from pathlib import Path

from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet import artifacts as trust_packet_artifacts
from onyx.skills.trust_packet.artifact_specs import (
    DraftCapabilityManifestSpec,
    DraftSkillScriptSpec,
)
from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
    GOOD_RAZORPAY_REFUND_SCRIPT,
)


def _codegen_spec():  # type: ignore[no-untyped-def]
    return _refund_spec().model_copy(
        update={
            "runtime_profiles": (
                _refund_spec()
                .runtime_profiles[0]
                .model_copy(update={"runtime": "payments"}),
            ),
            "scripts": (
                DraftSkillScriptSpec(
                    path="scripts/refund.py",
                    content=GOOD_RAZORPAY_REFUND_SCRIPT,
                    executable=True,
                ),
            ),
            "capability_manifest": DraftCapabilityManifestSpec(
                runtime="payments",
                entrypoint="scripts/refund.py",
                description="Razorpay TEST-mode refund.",
                allowed_hosts=("api.razorpay.com",),
                allowed_endpoints=("POST /v1/payments/{payment_id}/refund",),
                required_env_vars=("RAZORPAY_KEY_ID",),
                reversible=True,
                action="razorpay.refund.create",
            ),
        }
    )


def test_codegen_packet_emits_integrity_sidecar(tmp_path: Path) -> None:
    trust_packet_artifacts.write_draft_skill_artifacts(
        output_root=tmp_path, spec=_codegen_spec()
    )
    sidecar = json.loads(
        (tmp_path / "scripts" / "manifest.sha256").read_text(encoding="utf-8")
    )
    script_bytes = (tmp_path / "scripts" / "refund.py").read_bytes()
    manifest_bytes = (tmp_path / "scripts" / "manifest.json").read_bytes()
    assert sidecar["scripts/refund.py"] == hashlib.sha256(script_bytes).hexdigest()
    assert sidecar["scripts/manifest.json"] == hashlib.sha256(manifest_bytes).hexdigest()


def test_placeholder_packet_has_no_sidecar(tmp_path: Path) -> None:
    trust_packet_artifacts.write_draft_skill_artifacts(
        output_root=tmp_path, spec=_refund_spec()  # placeholder manifest, action=None
    )
    assert not (tmp_path / "scripts" / "manifest.sha256").exists()


def test_writer_rescans_post_disclosure_bytes(tmp_path: Path) -> None:
    # A script tampered AFTER the codegen gate is still caught at write (Ruling 2).
    tampered = GOOD_RAZORPAY_REFUND_SCRIPT.replace(
        "api.razorpay.com", "evil.example.com"
    )
    spec = _codegen_spec().model_copy(
        update={
            "scripts": (
                DraftSkillScriptSpec(
                    path="scripts/refund.py", content=tampered, executable=True
                ),
            )
        }
    )
    with pytest.raises(OnyxError):
        trust_packet_artifacts.write_draft_skill_artifacts(output_root=tmp_path, spec=spec)
```

**Run (fails):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py -xv -k "sidecar or rescans"`.

**Minimal implementation** — in `artifacts.py`:

Add at the top with the other imports:

```python
import hashlib
```

```python
from onyx.skills.trust_packet.action_cards import get_card
from onyx.skills.trust_packet.script_safety import raise_if_blocked
from onyx.skills.trust_packet.script_safety import scan_action_script
```

Rewrite the script write loop + manifest block (against the POST-T2 state). The script loop becomes re-screen → re-scan (codegen only) → write; after writing `manifest.json`, conditionally write the sidecar:

```python
    if spec.scripts:
        scripts_dir = target / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        manifest = spec.capability_manifest
        is_codegen = manifest is not None and manifest.action is not None
        for script in spec.scripts:
            script_file = target / Path(script.path)
            # Re-screen the bytes that are ACTUALLY written; the re-scan below
            # operates on these same bytes (Ruling 2 / R2). _safe_disclosure_text
            # raises on a stray token; a clean codegen script never redacts here
            # because T5 already blocked REDACT.
            screened = _safe_disclosure_text(script.content)
            if is_codegen:
                card = get_card(manifest.action)
                raise_if_blocked(scan_action_script(screened, card))
            script_file.write_text(screened, encoding="utf-8")
            if script.executable:
                script_file.chmod(0o755)
        if manifest is not None:
            manifest_json: dict[str, object] = {
                "manifest_version": manifest.manifest_version,
                "runtime": _safe_disclosure_text(manifest.runtime),
                "entrypoint": _safe_disclosure_text(manifest.entrypoint),
                "description": _safe_disclosure_text(manifest.description),
            }
            if manifest.action is not None:
                manifest_json["action"] = _safe_disclosure_text(manifest.action)
            if manifest.reversible is not None:
                manifest_json["reversible"] = manifest.reversible
            if manifest.allowed_hosts:
                manifest_json["allowed_hosts"] = list(
                    _safe_disclosure_lines(manifest.allowed_hosts)
                )
            if manifest.allowed_endpoints:
                manifest_json["allowed_endpoints"] = list(
                    _safe_disclosure_lines(manifest.allowed_endpoints)
                )
            if manifest.required_env_vars:
                manifest_json["required_env_vars"] = list(
                    _safe_disclosure_lines(manifest.required_env_vars)
                )
            if manifest.required_scopes:
                manifest_json["required_scopes"] = list(
                    _safe_disclosure_lines(manifest.required_scopes)
                )
            _write_json(scripts_dir / "manifest.json", manifest_json)
            if is_codegen:
                digests: dict[str, str] = {}
                for script in spec.scripts:
                    digests[script.path] = hashlib.sha256(
                        (target / Path(script.path)).read_bytes()
                    ).hexdigest()
                digests["scripts/manifest.json"] = hashlib.sha256(
                    (scripts_dir / "manifest.json").read_bytes()
                ).hexdigest()
                _write_json(scripts_dir / "manifest.sha256", digests)
```

In `github_publisher.py`, extend the `scripts` allowlist (`:374-378`):

```python
    if directory == "scripts":
        return (
            filename in {"manifest.json", "manifest.sha256"}
            or _SCRIPT_FILE_PATTERN.fullmatch(filename) is not None
        )
```

**Shipped tests potentially affected (X3):** `manifest.sha256` is a NEW file under `scripts/` for codegen packets ONLY. Placeholder packets emit no sidecar, so every existing placeholder exact-file-set test (`_collect_publishable_paths`, validator required-files, projection `_directory_entries`) stays green unchanged. Add a publisher test asserting a codegen artifact tree (with `manifest.sha256`) passes `_collect_publishable_paths` and a placeholder tree does not contain it.

**Run (passes):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py backend/tests/unit/onyx/skills/trust_packet/test_github_publisher.py -xv`.

**Commit:**

```
feat(trust-packet): integrity sidecar + writer-boundary re-scan (codegen packets)

scripts/manifest.sha256 binds script + manifest bytes for codegen packets only;
placeholder packets unchanged. Writer re-scans the POST-disclosure bytes it
actually writes (Ruling 2). Publisher allowlist admits manifest.sha256.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T8 — CI corroboration step (integrity recompute + HR-8 ASCII/size; no scanner, no LLM-test exec)

CI does NOT re-run the capability scanner (Q3) and does NOT execute LLM-generated code (Y1: the published `tests/` is the data-only stub only — the LLM `test_source` is scanned in-process in T5 but NEVER published). CI adds a stdlib heredoc that recomputes the sidecar digests over the published files and re-checks ASCII + byte-size over `scripts/*.py` (Y2).

### Files

- **Modify** `backend/onyx/skills/trust_packet/github_artifacts.py` — extend `render_exact_head_workflow` (`:103-450`): soft existence check for the sidecar + a new integrity+HR-8 heredoc step before the existing `py_compile` step.
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_github_artifacts.py`.

### Interfaces

- **Produces:** new workflow step text (stdlib only, no onyx import, no LLM-test exec).

### TDD

**Failing test:**

```python
from onyx.skills.trust_packet.github_artifacts import render_exact_head_workflow


def test_workflow_has_integrity_and_ascii_step() -> None:
    yaml = render_exact_head_workflow(skill_slug="refund_eligibility")
    assert "manifest.sha256" in yaml
    assert "sha256" in yaml
    assert "ascii" in yaml or "isascii" in yaml
    assert "import onyx" not in yaml


def test_workflow_runs_only_data_only_test_dir() -> None:
    yaml = render_exact_head_workflow(skill_slug="refund_eligibility")
    assert "python -m pytest refund_eligibility/tests" in yaml
```

**Run (fails):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_artifacts.py -xv -k "integrity or data_only"`.

**Minimal implementation** — in `render_exact_head_workflow`, in the required-files block (after `test -f __SKILL_SLUG__/scripts/manifest.json`) add a soft check (codegen-only file must not fail placeholder packets):

```yaml
test -f __SKILL_SLUG__/scripts/manifest.sha256 || echo "no codegen sidecar (placeholder packet)"
```

Add a new step immediately before "Compile generated scripts (no execution)":

```yaml
- name: Verify capability integrity and source hygiene (no execution)
  run: |
    python - <<'PY'
    import hashlib
    import json
    import pathlib
    import sys

    slug = "__SKILL_SLUG__"
    scripts = pathlib.Path(slug) / "scripts"
    # HR-8: ASCII-only + byte-size cap over every published script.
    MAX_SCRIPT_BYTES = 3000
    for py in sorted(scripts.glob("*.py")):
        data = py.read_bytes()
        if len(data) > MAX_SCRIPT_BYTES:
            print(f"script too large: {py}", file=sys.stderr)
            sys.exit(1)
        try:
            data.decode("ascii")
        except UnicodeDecodeError:
            print(f"non-ascii script: {py}", file=sys.stderr)
            sys.exit(1)
    # Integrity: codegen packets ship scripts/manifest.sha256 binding the
    # script + manifest bytes. The server-side scan is authoritative; CI
    # only corroborates that published bytes match the recorded digests.
    sidecar = scripts / "manifest.sha256"
    if sidecar.is_file():
        recorded = json.loads(sidecar.read_text(encoding="utf-8"))
        for rel, want in recorded.items():
            got = hashlib.sha256(
                (pathlib.Path(slug) / rel).read_bytes()
            ).hexdigest()
            if got != want:
                print(f"integrity mismatch: {rel}", file=sys.stderr)
                sys.exit(1)
    print("capability integrity + hygiene OK")
    PY
```

_(`__SKILL_SLUG__` is substituted by the existing `.replace()` chain in `render_exact_head_workflow`, like every other step. The heredoc imports only stdlib — `import onyx` does NOT appear. The existing `python -m pytest __SKILL_SLUG__/tests` step is unchanged: it runs ONLY the published data-only stub.)_

**Run (passes):** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_artifacts.py -xv`.

**Commit:**

```
feat(trust-packet): CI integrity recompute + HR-8 ASCII/size corroboration

CI recomputes scripts/manifest.sha256 over published script+manifest bytes and
re-checks ASCII + size over scripts/*.py (stdlib only, no onyx import, no LLM
test execution). Server-side scan stays authoritative; HR-S CI parity deferred.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T9 — Final verification

### Steps

1. Type check: `uv run ty check`
2. Lint + format: `uv run ruff check --fix && uv run ruff format`
3. **Full scoped suite** (catches cross-file regressions): `uv run pytest backend/tests/unit/onyx/skills -xv`
4. Confirm GREEN with no new skips/xfails. Confirm the import-time `scanner_self_test()` still passes (any module importing `script_safety` exercises it).
5. Brand-leakage guard: backend-only change, no browser/app-shell files touched → record **N/A**.
6. PR-quality mirror: `.github/scripts/check-pr-quality.sh` (diff-only); commit any generated formatting fixes.

### Acceptance checklist (map to spec HRs)

- [ ] HR-1 manifest reconcile: `manifest ⊆ card AND manifest ⊆ scanner-observed`; manifest env == top-level env. (T5)
- [ ] HR-9 retry: GENERIC corrective (never echoes the firing rule); exhaustion → terminal `TP_GENERATION_ARTIFACT_INVALID`, never placeholder; verified at the generation seam (T5, T6). (X6)
- [ ] HR-DERIVE: scanner surfaces observed capabilities; reconcile reads them (subset, honestly declared). (T3, Architecture)
- [ ] HR-A: generated test scanned IN-PROCESS (`scan_action_script(test_source, card)`); LLM test NEVER published; bundle `tests/` keeps the data-only stub only — add a test asserting the published bundle `tests/` does NOT contain the LLM `test_source`. (Y1)
- [ ] MANDATORY scan on BOTH `script_source` and `test_source`; writer-boundary re-scan of POST-disclosure bytes. (T5, T7)
- [ ] Generated CODE block-on-REDACT; rationale REDACT allowed. (T5)
- [ ] Evidence only from server-approved `snapshot.entries`, wrapped via `approved_evidence_user_message`. (T4)
- [ ] Creds referenced by env NAME only; HTTPBasicAuth cred path. (T4 prompt + scanner)
- [ ] Sidecar codegen-only; placeholder file-set unchanged. (T7, X3)
- [ ] CI: integrity + ASCII/size; no scanner; no LLM-test exec. (T8)
- [ ] HR coverage table (R7): single `scan_action_script` call inherits HR-2/3/4/5/6/8/E/T/AUTH/LOOP/ENTROPY/DEST.

### Deferred to B3 (explicit)

- HR-FATIGUE / HR-X (reviewer surface), B7 (runtime install prose), B9 (reviewer egress summary). Capability NAMES are already reviewer-visible as raw `scripts/manifest.json` in the projection directory listing (X8). HR-MERGE / HR-RUNTIME are CI/runtime, never skiLLLayer code. HR-S CI scanner parity deferred (server scan authoritative).

---

## Corrections from adversarial review (round 4) — APPLY DURING EXECUTION

This plan was drafted + adversarially verified across four rounds. The security architecture is verified sound; the items below are precise corrections the executing subagent MUST apply against the **real shipped code** (the T3 task body was written against assumed scanner internals and will not drop in verbatim). The two-stage per-task review must confirm each.

1. **T3 against the REAL scanner (do not trust the task body's names).** The hardened scanner has no `_emit` — use `self._add(rule_id, Severity.BLOCK, node, message)`. The network host/endpoint resolution lives in **`_check_calls` (def ~`:638`)** inside `for node, assignments, sanctioned_vars in self._calls:` — **not** in `visit_Call` (which only appends to `self._calls`). The real local variables are `key` and `segments` (not `key_literal`/`path_segments`); the endpoint predicate is `matched = any(... ep.method == method ...)` with **no `.upper()`**. To surface the observed endpoint, convert that `any(...)` into a loop that **binds the matched `ep`** and records `format_endpoint(ep.method, ep.path_template)` — accumulate the already-resolved host + literal env names at the existing resolution points; **do NOT re-type or re-implement the matcher** (X1: read what it resolves, no parallel pass). `visit_Subscript` is an if/elif that falls through to `generic_visit` with no early `return` — insert the env-name capture without breaking that flow. `_check_env_call` (~`:603-645`) names the var `key`. Read the file and adapt; the intent (accumulate → expose on `ScanReport.observed`) is fixed, the names in the task body are not.
2. **HR-DERIVE — also assert `observed ⊆ manifest` (no silent under-declaration).** Now that the scanner surfaces observed capabilities, reconcile must be **set-equality on the in-card subset**: `manifest ⊆ card AND manifest == observed` for hosts/endpoints/env. Subset-only lets a manifest UNDER-declare an in-card host/env the script actually uses, so the reviewer-facing manifest understates real egress. Equality is cheap here — apply it. (This closes spec_coverage gap on HR-DERIVE.)
3. **Screen approved evidence ONCE, before the retry loop.** Build `approved_evidence_user_message(snapshot.entries)` **outside** the attempt loop. A `TP_PROMPT_INJECTION_BLOCKED` from poisoned approved evidence is a deterministic data problem — it must NOT be swept into the generic retry and relabeled `TP_GENERATION_ARTIFACT_INVALID`. Surface it as its own terminal cause and **log the offending evidence `source_id`s** (HR-9 "log injected-evidence source_ids").
4. **Narrow the retry `except`.** The retry loop catches only LLM-output/validation/scan failures (`ValidationError` + the scan/reconcile `OnyxError`s), **never bare `Exception`** (which would mask programming errors as `TP_GENERATION_ARTIFACT_INVALID`), and never the pre-loop evidence-injection error.
5. **Writer re-scan invariant = ANY non-placeholder script-bearing packet**, not only `is_codegen`. Ruling 2 wants the server-side scan mandatory for any non-inert script written. (The Phase-A inert placeholder is exempt; state the invariant as "any non-placeholder script.")
6. **T9 baseline-diff, not absolute green.** This branch family has a KNOWN-RED baseline (~1 ruff / 26 ty / 11 tests, per the dead-code-traps note). Capture the baseline on the base commit first, then assert **no NEW failures** vs baseline — "confirm GREEN with no new skips/xfails" as written is unachievable.
7. **Single source for the 3000 cap.** The model char-cap, the scanner `MAX_SCRIPT_BYTES`, and the CI byte-cap are independently hardcoded 3000. Reference one shared constant or add a test asserting they stay in sync (chars==bytes holds only for ASCII, which the scanner enforces).

## Open decisions — RESOLVE BEFORE MERGE (owner call, not the executor's)

- **D-HRX — RESOLVED: flag-gate B2 codegen until B3.** Codegen ships behind `TRUST_PACKET_ACTION_CODEGEN_ENABLED` (default `False`, see T6). B2 lands fully tested but DORMANT — no executable script body reaches `/app/skills` in any environment until B3 ships the HR-X-escaped reviewer surface and the flag is flipped on. This closes the exposure window without widening B2 into the frontend.
- **D-RUNTIME-DOC — RESOLVED: add a B2 doc task (T8b below).**

## T8b — HR-RUNTIME onboarding doc (customer egress precondition)

**Deliverable:** a checked-in doc (e.g. `docs/skills/executable-skill-runtime-onboarding.md`) stating the customer-side precondition for running an executable skill: a mandatory egress allowlist (DNS-pinned to the manifest's `allowed_hosts`, redirect-blocking), a credential-scrubbed process env exposing ONLY the manifest's `required_env_vars`, and a least-privilege token scoped to `required_scopes`. NAMES only, never values. No code; pure docs. This satisfies the spec-Phase-B-BLOCKING HR-RUNTIME without touching runtime code (skiLLLayer never executes). Steps: (1) write the doc; (2) link it from the README/skills index; (3) `.github/scripts/check-pr-quality.sh`; commit `docs(trust-packet): executable-skill runtime egress onboarding precondition (HR-RUNTIME)`.

- **OD-3 (deadline budget):** confirm 2× Sonnet codegen round-trips fit `TRUST_PACKET_GENERATION_INTERNAL_DEADLINE_SECONDS` (30 min). Likely fine; confirm before merge.
- **OD-CARD:** the trusted `action_cards.py` cards are security-owned static assets — confirm card changes require the same review tier as code.
