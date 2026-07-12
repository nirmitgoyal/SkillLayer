# Executable Skill Scripts — Phase B3: Reviewer Surface

> **For agentic workers:** REQUIRED SUB-SKILL: `superpowers:subagent-driven-development`. Execute task-by-task; each ends in an independently testable deliverable and a single commit. Every commit MUST leave the touched suite green. Run the FULL backend scoped suite (`uv run pytest backend/tests/unit/onyx/skills -xv`) at final verification — a per-task `-k` subset missed a cross-file regression in an earlier phase.

**Goal:** Surface a generated action skill's script, capability manifest, machine-extracted **egress summary**, and a recomputed **scan verdict** to the `/app/skills` human reviewer — with the LLM-authored script body rendered **XSS-safe** (HR-X), the egress summary as the **primary** review artifact (HR-FATIGUE), and a flagged scan verdict **blocking readiness** (OD-8). The final task flips `TRUST_PACKET_ACTION_CODEGEN_ENABLED` on, now that the escaped reviewer surface exists.

**Architecture:** B1 (scanner) + B2 (gated codegen) are merged; B2 persists only `scripts/<name>.py` + `scripts/manifest.json` + `scripts/manifest.sha256` — **no scan verdict is on disk**. So B3 **recomputes** the verdict at projection-build by re-running the shipped, pure `scan_action_script` on the on-disk script bytes (via `get_card(manifest.action)`), and derives the egress summary from `manifest.json` (which B2 reconciled equal to the scanner-observed set). New fields ride the existing `TrustPacketProjection` model (no new route). OD-8 is enforced **server-side** by turning a flagged verdict into a readiness blocker (the pill is a dumb renderer of server-computed `readiness`). The script body is transported as a plain JSON string and rendered on the frontend via plain JSX text interpolation inside `<pre>` — React escapes text children; **no `dangerouslySetInnerHTML`, no highlight.js, no markdown interpreter** ever touches it.

**Tech Stack:** Python 3.11 (`uv`, pydantic v2, pytest) for `backend/onyx/skills/trust_packet/`; Next.js + React + TypeScript (`jest`, `tsgo`) for `web/src/sections/skilllayer/`.

## Global Constraints

- Backend tests: `uv run pytest backend/tests/unit/onyx/skills/trust_packet -xv`. Type: `uv run ty check`. Lint: `uv run ruff check --fix && uv run ruff format`. Run from repo root.
- Web: `cd web && npm test` (jest), `cd web && npm run types:check` (tsgo), `cd web && npm run lint`. **Brand-leakage guard (MANDATORY when touching `/app/skills`/skilllayer sections): `cd web && npm run brand:leakage:check`.** It greps `src/sections/skilllayer/**` for forbidden tokens including the literal `"Onyx"` — do NOT write that token in any new/edited skilllayer file (comments, names, copy all count).
- Backend: raise `OnyxError` via `onyx_error_for(code)`, never `HTTPException`. New pydantic models on the projection stay `frozen=True, extra="forbid"` (match `_ProjectionBase`). No FastAPI `response_model=` — annotate the return type.
- **HR-X (security core):** the LLM-authored script body is untrusted. It is rendered ONLY via plain JSX child interpolation inside a `<pre>`/monospace `Text` — never `dangerouslySetInnerHTML`, never `hljs`, never `InlineMarkdown`/`resolveStr`/`RichStr`/react-markdown.
- Multi-tenant: projection build runs under the request's tenant contextvar; do not open new sessions.
- The new reviewer fields appear ONLY for **codegen** packets (`manifest.json` has a non-null `action`). Placeholder packets are unaffected (fields stay empty/None) — this keeps every existing projection test green.

**Verified ground truth (B1+B2 merged on main):**

- B2 persists per codegen packet: `scripts/<name>.py` (0o755, body already screened by `_safe_disclosure_text` at write, `artifacts.py:366`), `scripts/manifest.json`, `scripts/manifest.sha256`. NO scan-result/verdict file. `manifest.json` codegen keys: `manifest_version, runtime, entrypoint, description, action, reversible, allowed_hosts, allowed_endpoints, required_env_vars, required_scopes` (`artifacts.py:375-400`).
- `scan_action_script(source, card) -> ScanReport` and `scan_and_observe(source, card)` are pure, stdlib-only, sync, no I/O (`script_safety.py`). `get_card(action_key) -> ApiContextCard` (fail-closed) — `action_cards.py`. `ScanReport` has `status: str` (`"passed"|"flagged"|"error"`) + `findings: tuple[ScanFinding,...]` + `.passed`; `ScanFinding` = `rule_id/severity/message/line/col/symbol`.
- `projection.py`: `TrustPacketProjection` model (`:146-168`, `frozen`+`extra="forbid"`); `build_trust_packet_projection` (`:248-306`) reads only `trust_packet.json` + validator + directory listing — it does NOT read `scripts/` bodies today; `_directory_entries` (`:408-437`) returns path+kind only (no bodies); `_ready_blockers` (`:874-940`, append-only, deduped) + `_compute_projection_readiness` (`:541-618`) feed `ReadinessSignals` → `compute_readiness_status`; `_projection_etag` payload built at `_build_projection_freshness` (`:620-660`) — new fields MUST be added there or the client cache won't invalidate.
- API: `get_trust_packet_skill` (`api.py:204-211`), `Depends(require_permission(Permission.BASIC_ACCESS))`, return-type annotation (no `response_model`). New fields on the model serialize automatically — no route change.
- `_render_runtime_profile` (`artifacts.py:511-533`) renders only from `DraftRuntimeProfileSpec`, manifest-blind. `DraftSkillArtifactSpec.capability_manifest` exists (`artifact_specs.py:125`) — available at spec-build time for B7.
- Flag: `app_configs.py:1673-1679` `TRUST_PACKET_ACTION_CODEGEN_ENABLED` (env, default off); gate at `authoring_lifecycle.py:282-298`. Tests monkeypatch the module constant directly, so flipping the default won't break them — but audit any test relying on the implicit `False`.
- Web: `web/src/sections/skilllayer/SkilllayerSkillDetailPage.tsx` (`DirectoryOverview` at `:24-63` renders `{entry.path}` via safe JSX interpolation, no bodies). Types: `web/src/lib/trustPacket/types.ts` (`TrustPacketProjection` `:98-121`, 1:1 snake_case, cast directly from JSON). Pill: `web/src/sections/skilllayer/StatusPill.tsx` — dumb server-`readiness` renderer, NO client readiness logic. Unsafe precedents to AVOID: `web/src/app/craft/components/RawOutputBlock.tsx` + `.../PythonToolRenderer.tsx` (`hljs`→`dangerouslySetInnerHTML`). Sanitized-but-interpreting markdown: `web/lib/opal/src/components/text/InlineMarkdown.tsx` (do NOT use for the body). Web tests: jest, mock `next/navigation` + `@/lib/trustPacket/svc`, fixture typed against the interface.

---

## T1 — Backend: scan-verdict recompute + egress-summary value objects

**Deliverable:** a pure module-private helper that, given an artifact root, reads a codegen packet's on-disk script + `manifest.json`, recomputes the scan verdict (`scan_action_script` on the on-disk bytes), and returns typed value objects for the verdict, egress summary, script artifact, and parsed manifest. No projection wiring yet (T2).

### Files

- Create: `backend/onyx/skills/trust_packet/reviewer_surface.py`
- Test: `backend/tests/unit/onyx/skills/trust_packet/test_reviewer_surface.py`

### Interfaces

- **Consumes:** `scan_action_script`, `ScanReport`, `ScanFinding` (`script_safety.py`); `get_card` (`action_cards.py`); on-disk `scripts/manifest.json` (codegen keys) + `scripts/<name>.py`.
- **Produces (consumed by T2/T3/T4):**
  - `@dataclass(frozen=True, slots=True) class ScanFindingView`: `rule_id: str`, `severity: str`, `message: str`, `line: int`.
  - `@dataclass(frozen=True, slots=True) class ScanVerdictView`: `status: str` (`"passed"|"flagged"|"error"`), `findings: tuple[ScanFindingView, ...]`; property `is_flagged: bool` (`status != "passed"`).
  - `@dataclass(frozen=True, slots=True) class EgressSummaryView`: `action: str`, `reversible: bool`, `allowed_hosts: tuple[str, ...]`, `allowed_endpoints: tuple[str, ...]`, `required_env_vars: tuple[str, ...]`, `required_scopes: tuple[str, ...]`.
  - `@dataclass(frozen=True, slots=True) class ScriptArtifactView`: `path: str`, `language: str`, `body: str`.
  - `@dataclass(frozen=True, slots=True) class ReviewerSurface`: `script_artifacts: tuple[ScriptArtifactView, ...]`, `capability_manifest: Mapping[str, object]`, `scan_verdict: ScanVerdictView`, `egress_summary: EgressSummaryView`.
  - `build_reviewer_surface(artifact_root: Path) -> ReviewerSurface | None` — returns `None` for non-codegen packets (no `scripts/manifest.json`, or `manifest.json` has no non-null `"action"`).

### Step 1.1 — Write the failing test

Create `test_reviewer_surface.py`:

```python
from __future__ import annotations

import json
from pathlib import Path

from onyx.skills.trust_packet.reviewer_surface import build_reviewer_surface

# A clean Razorpay refund body that passes the shipped scanner. Reuse the golden.
from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
    GOOD_RAZORPAY_REFUND_SCRIPT,
)

_MANIFEST = {
    "manifest_version": "capability_manifest.v1",
    "runtime": "payments",
    "entrypoint": "scripts/refund.py",
    "description": "Issue a TEST-mode Razorpay refund.",
    "action": "razorpay.refund.create",
    "reversible": True,
    "allowed_hosts": ["api.razorpay.com"],
    "allowed_endpoints": ["POST /v1/payments/{payment_id}/refund"],
    "required_env_vars": ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET"],
    "required_scopes": [],
}


def _write_codegen_scripts(root: Path, body: str = GOOD_RAZORPAY_REFUND_SCRIPT) -> None:
    scripts = root / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "refund.py").write_text(body, encoding="utf-8")
    (scripts / "manifest.json").write_text(
        json.dumps(_MANIFEST, indent=2, sort_keys=True), encoding="utf-8"
    )


def test_returns_none_for_non_codegen_packet(tmp_path: Path) -> None:
    # Placeholder packet: scripts/ absent (or manifest without action).
    assert build_reviewer_surface(tmp_path) is None


def test_codegen_surface_passes_and_summarizes_egress(tmp_path: Path) -> None:
    _write_codegen_scripts(tmp_path)
    surface = build_reviewer_surface(tmp_path)
    assert surface is not None
    assert surface.scan_verdict.status == "passed"
    assert surface.scan_verdict.is_flagged is False
    assert surface.egress_summary.action == "razorpay.refund.create"
    assert surface.egress_summary.allowed_hosts == ("api.razorpay.com",)
    assert surface.egress_summary.required_env_vars == (
        "RAZORPAY_KEY_ID",
        "RAZORPAY_KEY_SECRET",
    )
    assert surface.script_artifacts[0].path == "scripts/refund.py"
    assert surface.script_artifacts[0].body == GOOD_RAZORPAY_REFUND_SCRIPT


def test_tampered_script_recomputes_flagged(tmp_path: Path) -> None:
    # A body that the scanner blocks (import not on the card allowlist) →
    # verdict recomputed as flagged, proving post-publish tamper detection.
    tampered = "import socket\n\n\ndef run():\n    socket.socket()\n"
    _write_codegen_scripts(tmp_path, body=tampered)
    surface = build_reviewer_surface(tmp_path)
    assert surface is not None
    assert surface.scan_verdict.status == "flagged"
    assert surface.scan_verdict.is_flagged is True
    assert any(f.rule_id for f in surface.scan_verdict.findings)
```

### Step 1.2 — Run it, watch it fail

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_reviewer_surface.py -xv
```

Expected: `ModuleNotFoundError: No module named 'onyx.skills.trust_packet.reviewer_surface'`.

### Step 1.3 — Implement

Create `backend/onyx/skills/trust_packet/reviewer_surface.py`:

```python
"""Reviewer-surface value objects for generated action skills (Phase B3).

Pure, read-only. Given a codegen packet's artifact root, recomputes the scan
verdict (the B1 scanner is pure/stdlib) on the ON-DISK script bytes and derives
the egress summary from the reconciled manifest.json. Returns None for
placeholder (non-codegen) packets. No I/O beyond reading the packet folder.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from onyx.skills.trust_packet.action_cards import get_card
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.script_safety import scan_action_script

__all__ = [
    "EgressSummaryView",
    "ReviewerSurface",
    "ScanFindingView",
    "ScanVerdictView",
    "ScriptArtifactView",
    "build_reviewer_surface",
]


@dataclass(frozen=True, slots=True)
class ScanFindingView:
    rule_id: str
    severity: str
    message: str
    line: int


@dataclass(frozen=True, slots=True)
class ScanVerdictView:
    status: str
    findings: tuple[ScanFindingView, ...]

    @property
    def is_flagged(self) -> bool:
        return self.status != "passed"


@dataclass(frozen=True, slots=True)
class EgressSummaryView:
    action: str
    reversible: bool
    allowed_hosts: tuple[str, ...]
    allowed_endpoints: tuple[str, ...]
    required_env_vars: tuple[str, ...]
    required_scopes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ScriptArtifactView:
    path: str
    language: str
    body: str


@dataclass(frozen=True, slots=True)
class ReviewerSurface:
    script_artifacts: tuple[ScriptArtifactView, ...]
    capability_manifest: Mapping[str, object]
    scan_verdict: ScanVerdictView
    egress_summary: EgressSummaryView


def _str_tuple(value: object) -> tuple[str, ...]:
    if isinstance(value, list):
        return tuple(str(item) for item in value)
    return ()


def build_reviewer_surface(artifact_root: Path) -> ReviewerSurface | None:
    manifest_path = artifact_root / "scripts" / "manifest.json"
    if not manifest_path.is_file():
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    action = manifest.get("action")
    if not isinstance(action, str) or not action:
        return None  # placeholder packet — no reviewer surface

    entrypoint = manifest.get("entrypoint")
    if not isinstance(entrypoint, str):
        raise onyx_error_for("TP_SCHEMA_INVALID")
    script_path = artifact_root.joinpath(*entrypoint.split("/"))
    body = script_path.read_text(encoding="utf-8")

    card = get_card(action)  # fail-closed on an unknown action
    report = scan_action_script(body, card)
    verdict = ScanVerdictView(
        status=report.status,
        findings=tuple(
            ScanFindingView(
                rule_id=f.rule_id,
                severity=str(f.severity),
                message=f.message,
                line=f.line,
            )
            for f in report.findings
        ),
    )
    egress = EgressSummaryView(
        action=action,
        reversible=bool(manifest.get("reversible", False)),
        allowed_hosts=_str_tuple(manifest.get("allowed_hosts")),
        allowed_endpoints=_str_tuple(manifest.get("allowed_endpoints")),
        required_env_vars=_str_tuple(manifest.get("required_env_vars")),
        required_scopes=_str_tuple(manifest.get("required_scopes")),
    )
    script_view = ScriptArtifactView(path=entrypoint, language="python", body=body)
    return ReviewerSurface(
        script_artifacts=(script_view,),
        capability_manifest=manifest,
        scan_verdict=verdict,
        egress_summary=egress,
    )
```

### Step 1.4 — Run it, watch it pass

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_reviewer_surface.py -xv
uv run ty check && uv run ruff check --fix && uv run ruff format
```

### Step 1.5 — Commit

```
feat(trust-packet): reviewer-surface value objects + scan-verdict recompute (B3)

build_reviewer_surface reads a codegen packet on disk, recomputes the scan
verdict on the on-disk bytes (tamper-detecting), and derives the egress summary
from the reconciled manifest. Pure/read-only; None for placeholder packets.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T2 — Backend: projection DTO fields + populate + etag

**Deliverable:** `TrustPacketProjection` gains `script_artifacts`/`capability_manifest`/`scan_verdict`/`egress_summary` (all default-empty/None), populated by `build_trust_packet_projection` from `build_reviewer_surface(artifact_root)` for codegen packets, and folded into the etag so the client cache invalidates. Placeholder packets: fields stay empty → existing tests green.

### Files

- Modify: `backend/onyx/skills/trust_packet/projection.py` (`TrustPacketProjection` model `:146-168`; `build_trust_packet_projection` `:248-306`; the etag payload in `_build_projection_freshness` `:620-660`)
- Test: `backend/tests/unit/onyx/skills/trust_packet/test_projection.py`

### Interfaces

- **Consumes:** `build_reviewer_surface`, `ReviewerSurface`, `ScanVerdictView`, `EgressSummaryView`, `ScriptArtifactView` (T1). The projection value objects are surfaced directly (they are frozen dataclasses; FastAPI serializes dataclasses to JSON).
- **Produces (consumed by T3 readiness + T5 web):** `TrustPacketProjection.script_artifacts: tuple[ScriptArtifactView, ...] = ()`, `.capability_manifest: Mapping[str, object] | None = None`, `.scan_verdict: ScanVerdictView | None = None`, `.egress_summary: EgressSummaryView | None = None`.

### Step 2.1 — Write the failing test

Add to `test_projection.py` (reuse the shipped fixture-copy helper `_copy_fixture` / whatever the file uses to build an artifact_root; place a codegen `scripts/` set into it as in T1):

```python
def test_projection_surfaces_reviewer_fields_for_codegen_packet(tmp_path: Path) -> None:
    root = _codegen_artifact_root(tmp_path)  # helper: valid packet + T1's codegen scripts/
    projection = build_trust_packet_projection(_projection_input(root))
    assert projection.scan_verdict is not None
    assert projection.scan_verdict.status == "passed"
    assert projection.egress_summary is not None
    assert projection.egress_summary.allowed_hosts == ("api.razorpay.com",)
    assert projection.script_artifacts[0].path == "scripts/refund.py"
    assert projection.capability_manifest["action"] == "razorpay.refund.create"


def test_projection_reviewer_fields_empty_for_placeholder(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)  # the shipped placeholder refund_eligibility fixture
    projection = build_trust_packet_projection(_projection_input(root))
    assert projection.scan_verdict is None
    assert projection.egress_summary is None
    assert projection.script_artifacts == ()
    assert projection.capability_manifest is None
```

`_codegen_artifact_root` builds a valid packet then writes the T1 codegen `scripts/` set; `_projection_input` mirrors the shipped projection-input builder used by existing tests in this file. Reuse existing helpers — do not hand-construct `ProjectionInput`.

### Step 2.2 — Run it, watch it fail

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_projection.py -xv -k "reviewer_fields"
```

Expected: `AttributeError: 'TrustPacketProjection' object has no attribute 'scan_verdict'`.

### Step 2.3 — Implement

In `projection.py`, import the T1 types:

```python
from onyx.skills.trust_packet.reviewer_surface import build_reviewer_surface
from onyx.skills.trust_packet.reviewer_surface import EgressSummaryView
from onyx.skills.trust_packet.reviewer_surface import ScanVerdictView
from onyx.skills.trust_packet.reviewer_surface import ScriptArtifactView
```

Add fields to `TrustPacketProjection` (after `claim_evidence_test_rows`, keeping `frozen`+`extra="forbid"`):

```python
    script_artifacts: tuple[ScriptArtifactView, ...] = ()
    capability_manifest: Mapping[str, object] | None = None
    scan_verdict: ScanVerdictView | None = None
    egress_summary: EgressSummaryView | None = None
```

(Add `from collections.abc import Mapping` if not already imported.)

In `build_trust_packet_projection`, after the artifacts/validation are loaded and BEFORE the `TrustPacketProjection(...)` construction, compute the surface and pass the fields:

```python
    reviewer_surface = build_reviewer_surface(projection_input.artifact_root)
    # ... existing readiness computation (T3 consumes reviewer_surface.scan_verdict) ...
    return TrustPacketProjection(
        # ... all existing kwargs ...
        script_artifacts=(
            reviewer_surface.script_artifacts if reviewer_surface else ()
        ),
        capability_manifest=(
            reviewer_surface.capability_manifest if reviewer_surface else None
        ),
        scan_verdict=reviewer_surface.scan_verdict if reviewer_surface else None,
        egress_summary=reviewer_surface.egress_summary if reviewer_surface else None,
    )
```

Add the four fields to the etag payload dict in `_build_projection_freshness` (so a change to any of them invalidates the client cache). `_normalize_for_etag` already unwraps dataclasses via `model_dump`/recursion — for the frozen dataclasses use `dataclasses.asdict(...)` when adding to the payload, or include them as-is if `_normalize_for_etag` handles dataclasses; if it does NOT (verify — it handles `BaseModel`/`Mapping`/`tuple`/`StrEnum`/`datetime`), convert via `dataclasses.asdict` before adding:

```python
        "scan_verdict": dataclasses.asdict(scan_verdict) if scan_verdict else None,
        "egress_summary": dataclasses.asdict(egress_summary) if egress_summary else None,
        "script_artifacts": [dataclasses.asdict(s) for s in script_artifacts],
        "capability_manifest": dict(capability_manifest) if capability_manifest else None,
```

(Thread the computed `reviewer_surface` values through to `_build_projection_freshness`, or recompute the etag inputs from the same `reviewer_surface`. VERIFY `_normalize_for_etag`'s dataclass handling before choosing `asdict` vs raw.)

### Step 2.4 — Run it, watch it pass

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_projection.py -xv
uv run pytest backend/tests/unit/onyx/skills/trust_packet -xv
uv run ty check && uv run ruff check --fix && uv run ruff format
```

The full trust_packet run confirms no existing projection/etag test regressed (placeholder packets keep empty fields).

### Step 2.5 — Commit

```
feat(trust-packet): surface reviewer fields on the projection (B3)

TrustPacketProjection gains script_artifacts/capability_manifest/scan_verdict/
egress_summary, populated from build_reviewer_surface for codegen packets and
folded into the etag. Placeholder packets unaffected.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T3 — Backend: OD-8 — flagged scan verdict blocks readiness

**Deliverable:** a flagged/error `scan_verdict` becomes a readiness blocker so the server-computed `readiness` leaves `READY` (the pill renders blocked with no client logic). Passed verdict / placeholder packets are unaffected.

### Files

- Modify: `backend/onyx/skills/trust_packet/projection.py` (`_ready_blockers` `:874-940`; `_compute_projection_readiness` `:541-618` where `ReadinessSignals` is built)
- Test: `backend/tests/unit/onyx/skills/trust_packet/test_projection.py`

### Interfaces

- **Consumes:** the computed `ScanVerdictView` from T2 (thread it into `_ready_blockers` / `_compute_projection_readiness`).
- **Produces:** when `scan_verdict.is_flagged`, `ready_blockers` includes a human string and `ReadinessSignals(has_blocker=True, ...)` forces a non-`READY` status.

### Step 3.1 — Write the failing test

```python
def test_flagged_scan_verdict_blocks_readiness(tmp_path: Path) -> None:
    root = _codegen_artifact_root(tmp_path, body="import socket\ndef run():\n    socket.socket()\n")
    projection = build_trust_packet_projection(_projection_input(root))
    assert projection.scan_verdict.status == "flagged"
    assert projection.readiness != ReadinessStatus.READY
    assert any("scan" in b.lower() for b in projection.ready_blockers)
```

### Step 3.2 — Run it, watch it fail

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_projection.py -xv -k "flagged_scan_verdict_blocks"
```

Expected: `projection.readiness == READY` (blocker not wired) → assertion fails.

### Step 3.3 — Implement

Thread the T2 `scan_verdict` into the readiness path. In `_ready_blockers` (append-only, deduped), add:

```python
    if scan_verdict is not None and scan_verdict.is_flagged:
        blockers.append("Generated action script failed the safety scan")
```

In `_compute_projection_readiness`, include the flagged verdict in the `has_blocker` signal fed to `ReadinessSignals` (mirror the existing `has_blocker=bool(packet.blockers) or ...` expression, OR-in `(scan_verdict is not None and scan_verdict.is_flagged)`). Pass `scan_verdict` as a new parameter to both functions from `build_trust_packet_projection` (default `None` so placeholder callers are unaffected).

### Step 3.4 — Run it, watch it pass

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_projection.py -xv
uv run pytest backend/tests/unit/onyx/skills/trust_packet -xv
uv run ty check && uv run ruff check --fix && uv run ruff format
```

### Step 3.5 — Commit

```
feat(trust-packet): OD-8 — flagged scan verdict blocks readiness (B3)

A flagged/error recomputed scan verdict adds a ready-blocker so server-computed
readiness leaves READY. Passed/placeholder unaffected.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T4 — Backend: B7 — NAMES-only egress/env install prose from the manifest

**Deliverable:** for a codegen packet, `_render_runtime_profile` appends NAMES-only install lines derived from the capability manifest (egress hosts, env-var NAMES, scopes) — never values. Placeholder packets render exactly as before.

### Files

- Modify: `backend/onyx/skills/trust_packet/artifacts.py` (`_render_runtime_profile` `:511-533`; its caller in `_write_packet_folder` `:341-345` to pass the manifest)
- Test: `backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py`

### Interfaces

- **Consumes:** `DraftSkillArtifactSpec.capability_manifest` (`artifact_specs.py:125`) — its `allowed_hosts`/`required_env_vars`/`required_scopes`/`action`.
- **Produces:** runtime profile markdown gains a "## Egress (declared)" section listing host allowlist + env-var NAMES + scopes when the manifest is a codegen manifest (`action is not None`); NAMES only, each line through `_safe_disclosure_text`.

### Step 4.1 — Write the failing test

```python
def test_runtime_profile_renders_names_only_egress_for_codegen(tmp_path: Path) -> None:
    root = write_draft_skill_artifacts(spec=_razorpay_codegen_spec(), output_root=tmp_path)
    profile_md = (root / "runtimes" / "payments.md").read_text(encoding="utf-8")
    assert "RAZORPAY_KEY_ID" in profile_md          # env NAME surfaced
    assert "api.razorpay.com" in profile_md          # egress host surfaced
    assert "rzp_test_" not in profile_md             # never a value/secret shape
```

`_razorpay_codegen_spec()` builds a `DraftSkillArtifactSpec` whose `capability_manifest` has the codegen security fields + a `payments` runtime profile. Reuse the shipped codegen-spec builder if one exists in the test file; otherwise construct via the shipped `_placeholder_capability_manifest`-style helper with security fields set.

### Step 4.2 — Run it, watch it fail

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py -xv -k "names_only_egress"
```

Expected: `RAZORPAY_KEY_ID` not in the rendered profile (no manifest-derived section).

### Step 4.3 — Implement

Change `_render_runtime_profile` to accept the manifest and append the egress section for codegen manifests. Before:

```python
def _render_runtime_profile(profile: DraftRuntimeProfileSpec) -> str:
```

After (add the optional manifest param + section; update the caller at `:341-345` to pass `spec.capability_manifest`):

```python
def _render_runtime_profile(
    profile: DraftRuntimeProfileSpec,
    capability_manifest: DraftCapabilityManifestSpec | None = None,
) -> str:
    rows = [ ... existing rows ... ]
    # ... existing guidance + install/test sections ...
    if capability_manifest is not None and capability_manifest.action is not None:
        rows.extend(
            [
                "## Egress (declared — NAMES only, never values)",
                "",
                "Set these environment variable NAMES in your runtime (values are yours, never committed):",
                "",
            ]
        )
        for env_name in capability_manifest.required_env_vars:
            rows.append(f"- `{_safe_disclosure_text(env_name)}`")
        rows.append("")
        rows.append("Allow network egress ONLY to:")
        rows.append("")
        for host in capability_manifest.allowed_hosts:
            rows.append(f"- `{_safe_disclosure_text(host)}`")
        rows.append("")
    return "\n".join(rows).rstrip() + "\n"
```

Update the caller in `_write_packet_folder` (`:341-345`): `_render_runtime_profile(profile, spec.capability_manifest)`.

### Step 4.4 — Run it, watch it pass

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet -xv
uv run ty check && uv run ruff check --fix && uv run ruff format
```

### Step 4.5 — Commit

```
feat(trust-packet): B7 — NAMES-only egress/env install prose from manifest (B3)

_render_runtime_profile appends a declared-egress section (host allowlist + env
NAMES + scopes) for codegen packets. NAMES only; placeholder unchanged.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T5 — Web: TS interfaces for the reviewer fields

**Deliverable:** `types.ts` mirrors the four new backend fields on `TrustPacketProjection` so the frontend can consume them type-safely.

### Files

- Modify: `web/src/lib/trustPacket/types.ts` (`TrustPacketProjection` `:98-121`)
- Test: `cd web && npm run types:check` (no jest test — type-only change)

### Interfaces

- **Produces:** `ScanVerdict`, `EgressSummary`, `ScriptArtifact` interfaces + the four optional fields on `TrustPacketProjection`.

### Step 5.1 — Add the interfaces

In `types.ts`, add near the other projection types:

```ts
export interface ScanFinding {
  rule_id: string;
  severity: string;
  message: string;
  line: number;
}

export interface ScanVerdict {
  status: "passed" | "flagged" | "error";
  findings: ScanFinding[];
}

export interface EgressSummary {
  action: string;
  reversible: boolean;
  allowed_hosts: string[];
  allowed_endpoints: string[];
  required_env_vars: string[];
  required_scopes: string[];
}

export interface ScriptArtifact {
  path: string;
  language: string;
  body: string;
}
```

Add to `TrustPacketProjection` (all optional — placeholder packets omit them; the backend emits `()`/`null`):

```ts
  script_artifacts?: ScriptArtifact[];
  capability_manifest?: Record<string, unknown> | null;
  scan_verdict?: ScanVerdict | null;
  egress_summary?: EgressSummary | null;
```

### Step 5.2 — Verify types

```bash
cd web && npm run types:check
```

Expected: clean (no consumer references them yet).

### Step 5.3 — Commit

```
feat(web): reviewer-surface TS interfaces for action-script fields (B3)

script_artifacts/capability_manifest/scan_verdict/egress_summary on
TrustPacketProjection, mirroring the backend.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T6 — Web: `SkilllayerActionScriptReview` — egress summary primary + XSS-safe script body

**Deliverable:** a new component that renders, for a codegen packet, the **egress summary as the primary artifact** (HR-FATIGUE), the **scan-verdict badge**, and the **script body XSS-safe** (HR-X — plain `<pre>` JSX text interpolation, never `dangerouslySetInnerHTML`/`hljs`/markdown). Wired into `SkilllayerSkillDetailPage`. A jest test proves the body is escaped.

### Files

- Create: `web/src/sections/skilllayer/SkilllayerActionScriptReview.tsx`
- Modify: `web/src/sections/skilllayer/SkilllayerSkillDetailPage.tsx` (render the new component when `data.script_artifacts?.length`)
- Test: `web/src/sections/skilllayer/SkilllayerActionScriptReview.test.tsx`

### Interfaces

- **Consumes:** `TrustPacketProjection` + `ScanVerdict`/`EgressSummary`/`ScriptArtifact` (T5).
- **Produces:** `<SkilllayerActionScriptReview projection={data} />`.

### Step 6.1 — Write the failing test (HR-X escaping is the load-bearing assertion)

Create `SkilllayerActionScriptReview.test.tsx`:

```tsx
import { render, screen } from "@tests/setup/test-utils";

import { SkilllayerActionScriptReview } from "./SkilllayerActionScriptReview";
import type { TrustPacketProjection } from "@/lib/trustPacket/types";

const XSS = "<script>alert(1)</script><img src=x onerror=alert(2)>";

function projection(
  overrides: Partial<TrustPacketProjection> = {},
): TrustPacketProjection {
  return {
    projection_kind: "artifact",
    // ...minimal required fields (copy from the shipped SkilllayerSkillDetailPage.test fixture)...
    script_artifacts: [
      { path: "scripts/refund.py", language: "python", body: XSS },
    ],
    capability_manifest: { action: "razorpay.refund.create" },
    scan_verdict: { status: "passed", findings: [] },
    egress_summary: {
      action: "razorpay.refund.create",
      reversible: true,
      allowed_hosts: ["api.razorpay.com"],
      allowed_endpoints: ["POST /v1/payments/{payment_id}/refund"],
      required_env_vars: ["RAZORPAY_KEY_ID"],
      required_scopes: [],
    },
    ...overrides,
  } as TrustPacketProjection;
}

describe("SkilllayerActionScriptReview", () => {
  it("renders the egress summary and script body", () => {
    render(<SkilllayerActionScriptReview projection={projection()} />);
    expect(screen.getByText("api.razorpay.com")).toBeVisible();
    expect(screen.getByText("RAZORPAY_KEY_ID")).toBeVisible();
  });

  it("renders the script body as ESCAPED TEXT — never parses HTML (HR-X)", () => {
    const { container } = render(
      <SkilllayerActionScriptReview projection={projection()} />,
    );
    // The literal string appears as a text node...
    expect(screen.getByText(XSS)).toBeInTheDocument();
    // ...and NO <script>/<img> element was ever created from it.
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
  });

  it("shows a flagged badge when the scan verdict is flagged", () => {
    render(
      <SkilllayerActionScriptReview
        projection={projection({
          scan_verdict: { status: "flagged", findings: [] },
        })}
      />,
    );
    expect(screen.getByText(/flagged/i)).toBeVisible();
  });
});
```

### Step 6.2 — Run it, watch it fail

```bash
cd web && npx jest src/sections/skilllayer/SkilllayerActionScriptReview.test.tsx
```

Expected: cannot find module `./SkilllayerActionScriptReview`.

### Step 6.3 — Implement (SAFE rendering only)

Create `web/src/sections/skilllayer/SkilllayerActionScriptReview.tsx`:

```tsx
import { Text } from "@/opal";
import type { TrustPacketProjection } from "@/lib/trustPacket/types";

// HR-X: the script body is untrusted LLM-authored code. It is rendered ONLY as a
// JSX string child inside <pre> — React escapes text children. NEVER use
// dangerouslySetInnerHTML, highlight.js, or any markdown interpreter here.
export function SkilllayerActionScriptReview({
  projection,
}: {
  projection: TrustPacketProjection;
}) {
  const scripts = projection.script_artifacts ?? [];
  if (scripts.length === 0) return null;
  const egress = projection.egress_summary ?? null;
  const verdict = projection.scan_verdict ?? null;

  return (
    <section className="flex flex-col gap-04">
      {/* HR-FATIGUE: egress summary is the PRIMARY review artifact — first + prominent. */}
      {egress ? (
        <div className="flex flex-col gap-02">
          <Text font="main-content-title">What this script can do</Text>
          <Text font="secondary-body" color="text-03">
            Action: {egress.action} · Reversible: {String(egress.reversible)}
          </Text>
          <Text font="secondary-action" color="text-03">
            Network egress (allowlist)
          </Text>
          <ul>
            {egress.allowed_endpoints.map((ep) => (
              <li key={ep}>
                <Text font="secondary-mono" color="text-04">
                  {ep}
                </Text>
              </li>
            ))}
          </ul>
          <Text font="secondary-action" color="text-03">
            Credentials it reads (NAMES only)
          </Text>
          <ul>
            {egress.required_env_vars.map((name) => (
              <li key={name}>
                <Text font="secondary-mono" color="text-04">
                  {name}
                </Text>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {verdict ? (
        <Text
          font="secondary-action"
          color={verdict.status === "passed" ? "text-03" : "text-01"}
        >
          Safety scan: {verdict.status}
        </Text>
      ) : null}

      {/* HR-X: raw JSX text child inside <pre>. No dangerouslySetInnerHTML, no hljs, no markdown. */}
      {scripts.map((s) => (
        <div key={s.path} className="flex flex-col gap-01">
          <Text font="secondary-action" color="text-03">
            {s.path}
          </Text>
          <pre className="whitespace-pre-wrap wrap-break-word overflow-auto text-01 font-mono text-sm">
            {s.body}
          </pre>
        </div>
      ))}
    </section>
  );
}
```

> Confirm the exact Opal `Text` import path + font presets against the shipped `SkilllayerSkillDetailPage.tsx` (it uses `font="secondary-mono"`, `color="text-04"`, etc.). If Opal exposes a monospace BLOCK `Text` variant, use `<Text as="pre" font="...">{s.body}</Text>` instead of a bare `<pre>` — either is safe as long as the body is a JSX child (never `dangerouslySetInnerHTML`). Do NOT write the token `Onyx` anywhere in this file.

Wire into `SkilllayerSkillDetailPage.tsx` — in the artifact branch, after `<DirectoryOverview .../>` (`:170`):

```tsx
{
  data.script_artifacts?.length ? (
    <SkilllayerActionScriptReview projection={data} />
  ) : null;
}
```

(import it at the top).

### Step 6.4 — Run it, watch it pass

```bash
cd web && npx jest src/sections/skilllayer/SkilllayerActionScriptReview.test.tsx
cd web && npm run types:check
```

### Step 6.5 — Brand-leakage guard + commit

```bash
cd web && npm run brand:leakage:check
```

Expected: passes (no forbidden tokens in the new/edited skilllayer files).

```
feat(web): action-script reviewer surface — egress-primary + XSS-safe body (B3)

SkilllayerActionScriptReview renders the egress summary as the primary review
artifact, a scan-verdict badge, and the untrusted script body via plain <pre>
JSX interpolation (HR-X: never dangerouslySetInnerHTML/hljs/markdown). Wired
into the skill detail page for codegen packets.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T7 — Web + backend integration verification (pre-flag)

**Deliverable:** the full web + backend suites are green with the reviewer surface in place, BEFORE the flag flips. This confirms the surface works end-to-end while codegen is still dormant (no real generated packets exist yet in any environment).

### Steps

1. `cd web && npm test` — full jest.
2. `cd web && npm run types:check && npm run lint`.
3. `cd web && npm run brand:leakage:check` — must pass.
4. `uv run pytest backend/tests/unit/onyx/skills -xv` — full scoped suite; **baseline-diff** (this feature's branch family has a known-red baseline of a handful of pre-existing ty/ruff/test failures — assert NO NEW failures vs the base commit, not absolute green).
5. `uv run ty check && uv run ruff check --fix && uv run ruff format`.
6. Commit any formatting churn: `chore(trust-packet): B3 reviewer-surface verification pass`.

---

## T8 — Flip the codegen flag ON (FINAL — gated on T1–T7)

**Deliverable:** `TRUST_PACKET_ACTION_CODEGEN_ENABLED` defaults to on, now that the HR-X-escaped reviewer surface exists. This is the exit criterion the flag comment (`app_configs.py:1675-1676`) names. **Only after T1–T7 are merged + reviewed.**

### Files

- Modify: `backend/onyx/configs/app_configs.py:1677-1679`
- Test: `backend/tests/unit/onyx/skills/trust_packet/test_authoring_lifecycle.py`

### Step 8.1 — Audit tests relying on the implicit default

```bash
grep -n "TRUST_PACKET_ACTION_CODEGEN_ENABLED" backend/tests/unit/onyx/skills/trust_packet/test_authoring_lifecycle.py
```

The shipped tests monkeypatch the constant explicitly (True/False), so the default flip does not break them. Confirm no test relies on the implicit `False` (i.e. exercises the razorpay slug without monkeypatching + asserts a placeholder). If one exists, pin it to `False` explicitly.

### Step 8.2 — Flip the default

Change `app_configs.py:1677-1679`:

```python
TRUST_PACKET_ACTION_CODEGEN_ENABLED = (
    os.environ.get("TRUST_PACKET_ACTION_CODEGEN_ENABLED", "true").lower() == "true"
)
```

(default string `""` → `"true"`; the env var can still force it off with `"false"`.) Update the comment to note codegen is now on-by-default because the B3 reviewer surface shipped.

### Step 8.3 — Add a default-state test

```python
def test_codegen_enabled_by_default() -> None:
    # Reload the config module's constant reflects the new default (no env override).
    from onyx.configs import app_configs
    # If the env var is unset in the test env, the default is True.
    assert app_configs.TRUST_PACKET_ACTION_CODEGEN_ENABLED is True
```

(If the test env sets the var, skip/adjust; assert the default-string logic instead.)

### Step 8.4 — Run + commit

```bash
uv run pytest backend/tests/unit/onyx/skills -xv
uv run ty check && uv run ruff check --fix && uv run ruff format
```

```
feat(trust-packet): enable action codegen by default (B3 reviewer surface shipped)

Flip TRUST_PACKET_ACTION_CODEGEN_ENABLED default to on now that the HR-X-escaped
reviewer surface (egress summary primary, safe script-body render, OD-8 readiness
gate) exists. Env var can still force off.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## T9 — Final verification

### Steps

1. `uv run pytest backend/tests/unit/onyx/skills -xv` — baseline-diff (no NEW failures).
2. `uv run ty check && uv run ruff check --fix && uv run ruff format`.
3. `cd web && npm test && npm run types:check && npm run lint && npm run brand:leakage:check`.
4. **Manual end-to-end (backend, no DB/network):** build a codegen artifact folder in a tmp dir (valid packet + the T1 codegen `scripts/`), call `build_trust_packet_projection`, assert `scan_verdict.status == "passed"`, `egress_summary.allowed_hosts == ("api.razorpay.com",)`, `readiness` is a ready state, and `script_artifacts[0].body` round-trips the on-disk bytes. Then tamper the on-disk script (swap in a banned import), rebuild, assert `scan_verdict.status == "flagged"` and `readiness != READY`.
5. `.github/scripts/check-pr-quality.sh`; commit formatting fixes. PR title: `feat(trust-packet): executable-skill reviewer surface + enable codegen (Phase B3)`.

### Acceptance checklist (spec HRs)

- [ ] HR-X: script body rendered ONLY via `<pre>` JSX interpolation; jest test proves `<script>`/`<img>` payloads render as text, never DOM elements. No `dangerouslySetInnerHTML`/`hljs`/markdown in the path. (T6)
- [ ] HR-FATIGUE: egress summary (hosts/endpoints/env NAMES) is the PRIMARY, first-rendered artifact. (T6)
- [ ] OD-8: flagged/error scan verdict → server-side ready-blocker → `readiness != READY`. (T3)
- [ ] Scan verdict RECOMPUTED on on-disk bytes (tamper-detecting); not trusted from B2. (T1)
- [ ] B9 projection DTO: `script_artifacts/capability_manifest/scan_verdict/egress_summary` on `TrustPacketProjection`, in the etag, no new route. (T2)
- [ ] B7: NAMES-only egress/env install prose from the manifest for codegen packets. (T4)
- [ ] Codegen flag flipped on ONLY after the surface exists. (T8)
- [ ] Placeholder packets unaffected across the whole change (empty fields, no new readiness gate, unchanged runtime prose). Full scoped suite green (baseline-diff).
- [ ] Brand-leakage guard green (no `Onyx` token in new skilllayer files).

### Deferred / out of scope

- HR-MERGE (CODEOWNERS/branch-protection) and HR-RUNTIME (customer egress-allowlist) are CI/runtime + the T8b onboarding doc from B2 — not B3 code.
- Syntax highlighting of the script body is intentionally NOT added (highlight.js + `dangerouslySetInnerHTML` is the unsafe precedent B3 must avoid). Plain monospace only.

---

## Notes for the executor (verify against real code)

- T2 etag: confirm whether `_normalize_for_etag` handles frozen dataclasses; if not, `dataclasses.asdict(...)` the reviewer views before adding to the payload.
- T3: `_ready_blockers` and `_compute_projection_readiness` gain a `scan_verdict` parameter (default `None`) — thread it from `build_trust_packet_projection`; every other caller stays `None`.
- T4: confirm the codegen packet's runtime profile filename (`runtimes/payments.md` vs the actual runtime slug the authoring flow attaches) before asserting the path in the test.
- T6: confirm the Opal `Text` import + font preset names against `SkilllayerSkillDetailPage.tsx`; the security invariant (JSX child, no `dangerouslySetInnerHTML`) holds regardless of the preset chosen.
