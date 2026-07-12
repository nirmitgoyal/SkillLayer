# Phase A Implementation Plan: Executable Skill Scripts — Inert Placeholder + Trivial Manifest

**For agentic workers:** REQUIRED SUB-SKILL — before executing this plan you MUST read and follow `superpowers:subagent-driven-development` (executing in the current session with independent tasks) or `superpowers:executing-plans` (separate session with review checkpoints). Execute tasks in order. Each task is a checkbox; do not check it off until its `run-it-passes` command is green AND the commit is made.

- [ ] Task 1 — A1: New spec models + extend `_validate_spec`
- [ ] Task 2 — A2: Placeholder renderer + writer emits `scripts/`
- [ ] Task 3 — A3: Wire both spec-construction sites + extend test builders
- [ ] Task 4 — A4: Publisher allowlist accepts `scripts/`
- [ ] Task 5 — A5: Validator REQUIRES `scripts/` + manifest cross-check
- [ ] Task 6 — A6: CI workflow checks `scripts/` + `py_compile`
- [ ] Task 7 — A7: Projection scripts-surface assertion (no production change)
- [ ] Task 8 — Final Verification

## Goal

Make `scripts/` a first-class trust-packet artifact. Every generated/refund/authoring packet ships a deterministic **inert placeholder** Python script plus a **trivial real manifest** (`scripts/manifest.json`). The placeholder is LLM-free, reads required env-var **NAMES** (never values), prints "not yet implemented", and is `py_compile`-clean. The validator REQUIRES the files, the publisher allowlists them, and CI compiles them. No scanner strictness, no execution.

## Architecture

```
DraftSkillScriptSpec / DraftCapabilityManifestSpec  (artifact_specs.py — A1)
        │  scripts=(...) + capability_manifest=...  (optional, default ()/None)
        ▼
DraftSkillArtifactSpec ── _validate_spec extended (dup paths, safe-rel-path, entrypoint∈paths)
        │
        ├── build_authoring_artifact_spec      (authoring_lifecycle.py — A3)
        └── _build_refund_eligibility_spec      (artifacts.py — A3)
        │   both pass scripts=(placeholder,) + capability_manifest=placeholder
        ▼
_write_packet_folder  (artifacts.py — A2)
        │  mkdir scripts/; write scripts/<path basename>.py via _safe_disclosure_text
        │  write scripts/manifest.json via _write_json (string values screened first)
        ▼
validate_trust_packet_folder  (validator.py — A5)  REQUIRES scripts/*.py + scripts/manifest.json
        │  cross-check manifest.runtime ∈ runtime_profiles, manifest.entrypoint file exists
        ├── github_publisher._is_allowed_publish_relative_path  (A4) depth==2 scripts branch
        ├── render_exact_head_workflow  (github_artifacts.py — A6) test -d + py_compile step
        └── _directory_entries  (projection.py — A7) already surfaces scripts/* (test-only)
```

## Tech Stack

- Python 3.11, managed by `uv` from the repo root. Pydantic v2 spec models.
- Trust-packet package: `backend/onyx/skills/trust_packet/`. Tests: `backend/tests/unit/onyx/skills/trust_packet/`. Fixture: `backend/tests/fixtures/trust_packet/refund_eligibility_valid/`.

## Global Constraints (verbatim project constraints — do not deviate)

- Python via uv. Scoped tests only: `uv run pytest backend/tests/unit/onyx/skills -xv` (skills module). Type check: `uv run ty check`. Lint: `uv run ruff check --fix && uv run ruff format`.
- Always raise `OnyxError` (codes in `backend/onyx/error_handling/error_codes.py` + trust_packet `errors.py` catalog), NEVER `HTTPException`.
- New Pydantic spec/manifest models keep `extra=forbid` + `frozen` (match `DraftArtifactInputBase`). Every new field must be declared in each layer it traverses or rehydrate fails.
- Multi-tenant: code runs under a tenant contextvar; do not open new sessions in helpers.
- Credentials: env-var NAMES only, never literal values; all generated/written text routed through `_safe_disclosure_text` (secret screen).
- Phase A is LLM-FREE. No scanner strictness. The placeholder script is inert.
- EE may overlay OSS via `fetch_versioned_implementation` — check if a touched symbol has an `ee/` override.

**Verified for this plan:** `backend/ee/onyx/skills/` does **not** exist — none of the touched symbols are EE-overlaid. Edit OSS only. Error codes `TP_MISSING_REQUIRED_FILE`, `TP_SCHEMA_INVALID`, and `TP_UNSAFE_DISCLOSURE` all exist in the catalog (`errors.py` lines 43, 54, 197) — **no new error code is needed**.

**Validator/emitter coupling (spec Risk R-V):** `write_draft_skill_artifacts` validates the staging folder via `validate_trust_packet_folder(staging)` BEFORE the atomic replace and raises `TP_GENERATION_ARTIFACT_INVALID` if invalid. If A5 (validator REQUIRES `scripts/`) lands before A2/A3 (writer emits `scripts/`), **every generation hard-fails and rolls back**. This plan therefore sequences A2/A3 (emit) before A5 (require), and A5 is in the same plan. The `scripts=`/`capability_manifest=` model fields (A1) default to `()`/`None`, so Task 1 commits with **zero** broken construction sites.

---

## Task 1 — A1: New spec models + extend `_validate_spec`

**Deliverable:** `DraftSkillScriptSpec` and `DraftCapabilityManifestSpec` exist, are re-exported, and `DraftSkillArtifactSpec` carries optional `scripts`/`capability_manifest` fields validated for dup paths and entrypoint membership (safe-path is guaranteed by the `path` field regex). All existing construction sites still build (fields are optional) — scoped suite stays green; only new model tests are exercised.

### Files

- **Modify** `backend/onyx/skills/trust_packet/artifact_specs.py`
  - Insert the two new model classes **immediately after the `DraftRuntimeProfileSpec` class closes** (verified: class spans lines 71–76, blank lines 77–78, `DraftReviewCopy` begins line 79 — insert between them).
  - Add imports `Literal` (stdlib `typing`) at the top import block.
  - Add `scripts` + `capability_manifest` fields to `DraftSkillArtifactSpec` (after `review_copy`, verified at line 99/region 87–117).
  - Extend `_validate_spec` (verified `@model_validator(mode="after")`, region 102–117) with two checks (duplicate `script.path`; `entrypoint` ∈ script paths when a manifest is present). Safe-path is guaranteed by the `path` field regex — do not add an unreachable `..`/absolute check here.
  - Add `"DraftCapabilityManifestSpec"` and `"DraftSkillScriptSpec"` to `__all__` (verified 8-entry list, 120–129) in alpha position.
- **Modify** `backend/onyx/skills/trust_packet/artifacts.py` — add the two new names to imports (region 10–17) and to its own `__all__` (verified closing bracket at L46) so re-export tests pass.
- **Modify** `backend/onyx/skills/trust_packet/__init__.py` — re-export both new models (imports L3–10, `__all__` L98–116), matching the existing `Draft*` re-export convention.
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py` — new model unit tests (append after existing tests).

### Interfaces

- **Consumes:** `DraftArtifactInputBase` (`model_config = ConfigDict(extra="forbid", frozen=True)`, overridden re-validating `model_copy`). The inline slug regex `r"^[a-z0-9][a-z0-9_-]*$"` (same one used by `DraftRuntimeProfileSpec.runtime`).
- **Produces:**
  - `DraftSkillScriptSpec(path: str, content: str, language: Literal["python"] = "python", executable: bool = False)`
  - `DraftCapabilityManifestSpec(manifest_version: Literal["capability_manifest.v1"] = "capability_manifest.v1", runtime: str, entrypoint: str, description: str)`
  - `DraftSkillArtifactSpec.scripts: tuple[DraftSkillScriptSpec, ...] = ()` and `DraftSkillArtifactSpec.capability_manifest: DraftCapabilityManifestSpec | None = None`

### Step 1.1 — Write failing tests

Append to `backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py`:

```python
from onyx.skills.trust_packet.artifact_specs import DraftCapabilityManifestSpec
from onyx.skills.trust_packet.artifact_specs import DraftSkillScriptSpec


def test_draft_skill_script_spec_defaults() -> None:
    script = DraftSkillScriptSpec(path="scripts/skill.py", content="print('x')\n")
    assert script.language == "python"
    assert script.executable is False


def test_draft_skill_script_spec_rejects_bad_path() -> None:
    with pytest.raises(ValidationError):
        DraftSkillScriptSpec(path="scripts/../evil.py", content="x\n")
    with pytest.raises(ValidationError):
        DraftSkillScriptSpec(path="skill.py", content="x\n")
    with pytest.raises(ValidationError):
        DraftSkillScriptSpec(path="scripts/Skill.py", content="x\n")


def test_capability_manifest_spec_defaults_and_required() -> None:
    manifest = DraftCapabilityManifestSpec(
        runtime="elevenlabs",
        entrypoint="scripts/skill.py",
        description="Inert placeholder capability manifest.",
    )
    assert manifest.manifest_version == "capability_manifest.v1"
    with pytest.raises(ValidationError):
        DraftCapabilityManifestSpec(
            runtime="elevenlabs", entrypoint="", description="d"
        )


def test_artifact_spec_script_fields_default_optional() -> None:
    # Optionality must NOT depend on _refund_spec(): Task 3 makes that builder
    # pass scripts, so assert the model field defaults directly (stable across tasks).
    assert DraftSkillArtifactSpec.model_fields["scripts"].default == ()
    assert DraftSkillArtifactSpec.model_fields["capability_manifest"].default is None


def test_artifact_spec_rejects_duplicate_script_paths() -> None:
    dup = DraftSkillScriptSpec(path="scripts/skill.py", content="x\n")
    with pytest.raises(ValidationError, match="duplicate script"):
        _refund_spec().model_copy(update={"scripts": (dup, dup)})


def test_artifact_spec_rejects_entrypoint_not_in_scripts() -> None:
    script = DraftSkillScriptSpec(path="scripts/skill.py", content="x\n")
    manifest = DraftCapabilityManifestSpec(
        runtime="elevenlabs",
        entrypoint="scripts/missing.py",
        description="d",
    )
    with pytest.raises(ValidationError, match="entrypoint"):
        _refund_spec().model_copy(
            update={"scripts": (script,), "capability_manifest": manifest}
        )
```

(`_refund_spec`, `pytest`, `ValidationError` already imported/defined in the file per verified imports.)

### Step 1.2 — Run it, watch it fail

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py -xv -k "script or manifest or scripts or entrypoint"
```
Expected: `ImportError: cannot import name 'DraftCapabilityManifestSpec'` (collection error).

### Step 1.3 — Minimal implementation

In `artifact_specs.py`, add to the typing import block (after `from typing import Self`):

```python
from typing import Literal
```

Insert immediately after `DraftRuntimeProfileSpec` closes (line 76) and before `DraftReviewCopy` (line 79):

```python
class DraftSkillScriptSpec(DraftArtifactInputBase):
    path: str = Field(pattern=r"^scripts/[a-z0-9][a-z0-9_-]*\.py$")
    content: str = Field(min_length=1)
    language: Literal["python"] = "python"
    executable: bool = False


class DraftCapabilityManifestSpec(DraftArtifactInputBase):
    manifest_version: Literal["capability_manifest.v1"] = "capability_manifest.v1"
    runtime: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    entrypoint: str = Field(min_length=1)
    description: str = Field(min_length=1)
```

The `path` pattern already rejects `..`, absolute paths, uppercase, and any path not starting with `scripts/`. Add the two fields to `DraftSkillArtifactSpec` immediately after `review_copy: DraftReviewCopy`:

```python
    review_copy: DraftReviewCopy
    scripts: tuple[DraftSkillScriptSpec, ...] = ()
    capability_manifest: DraftCapabilityManifestSpec | None = None
```

Extend `_validate_spec` — add before `return self`:

```python
        script_paths = [script.path for script in self.scripts]
        duplicate_script_paths = sorted(
            path for path in set(script_paths) if script_paths.count(path) > 1
        )
        if duplicate_script_paths:
            raise ValueError(f"duplicate script paths {duplicate_script_paths}")
        if (
            self.capability_manifest is not None
            and self.capability_manifest.entrypoint not in set(script_paths)
        ):
            raise ValueError(
                "capability_manifest.entrypoint must be one of the script paths"
            )

        return self
```

No new stdlib import is needed for `_validate_spec`: the `DraftSkillScriptSpec.path` field regex (`^scripts/[a-z0-9][a-z0-9_-]*\.py$`) already guarantees a safe single-segment path under `scripts/` at field-construction time, so a separate `..`/absolute/parts check in `_validate_spec` would be unreachable dead code — only the duplicate-path and entrypoint-membership checks belong here.

Update `__all__` (insert in alpha order — `DraftCapabilityManifestSpec` before `DraftEvidenceInput`; `DraftSkillScriptSpec` after `DraftSkillBehaviorSpec`):

```python
__all__ = [
    "DraftCapabilityManifestSpec",
    "DraftEvidenceInput",
    "DraftPilotCaseInput",
    "DraftPolicyClaimInput",
    "DraftReviewBlockerInput",
    "DraftReviewCopy",
    "DraftRuntimeProfileSpec",
    "DraftSkillArtifactSpec",
    "DraftSkillBehaviorSpec",
    "DraftSkillScriptSpec",
]
```

In `artifacts.py`, add to the `artifact_specs` import group (alpha within group):

```python
from onyx.skills.trust_packet.artifact_specs import DraftCapabilityManifestSpec
...
from onyx.skills.trust_packet.artifact_specs import DraftSkillScriptSpec
```

and add both names to `artifacts.py`'s own `__all__` (verified bracket at L46) in alpha order:

```python
    "DraftCapabilityManifestSpec",
    "DraftEvidenceInput",
    ...
    "DraftSkillBehaviorSpec",
    "DraftSkillScriptSpec",
    "write_draft_skill_artifacts",
    "write_draft_trust_packet_artifacts",
```

Finally, re-export both models through the package root `backend/onyx/skills/trust_packet/__init__.py` (it re-exports every other `Draft*` spec — verified imports at L3–10, `__all__` at L98–116). Add the imports in alpha position (`DraftCapabilityManifestSpec` before `DraftEvidenceInput`; `DraftSkillScriptSpec` after `DraftSkillBehaviorSpec`):

```python
from onyx.skills.trust_packet.artifacts import DraftCapabilityManifestSpec
from onyx.skills.trust_packet.artifacts import DraftSkillScriptSpec
```

and add `"DraftCapabilityManifestSpec"` and `"DraftSkillScriptSpec"` to its `__all__` in alpha order. (The `test_slack_source_intake` re-export check uses `expected_exports <= set(__all__)`, so adding names is safe.)

### Step 1.4 — Run it, watch it pass

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py -xv -k "script or manifest or scripts or entrypoint"
uv run pytest backend/tests/unit/onyx/skills -xv
uv run ty check && uv run ruff check --fix && uv run ruff format
```
All green; full scoped suite green because `scripts`/`capability_manifest` default to `()`/`None` (no construction site passes them yet).

### Step 1.5 — Commit

```
feat(trust-packet): add DraftSkillScriptSpec + DraftCapabilityManifestSpec models

Optional scripts/capability_manifest on DraftSkillArtifactSpec; _validate_spec
rejects duplicate/unsafe script paths and entrypoint-not-in-scripts.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## Task 2 — A2: Placeholder renderer + writer emits `scripts/`

**Deliverable:** `_render_placeholder_script`, `DEFAULT_PLACEHOLDER_SCRIPT`, a placeholder-spec/manifest factory exist, and `_write_packet_folder` writes `scripts/<basename>.py` (through `_safe_disclosure_text`, chmod 0o755 iff `executable`) and `scripts/manifest.json` (through `_write_json`, every string value screened first) — but **only when `spec.scripts` is non-empty**. Since no caller passes scripts yet (Task 3 does that), validation still passes and the scoped suite stays green. Unit-test the writer directly by constructing a spec with scripts.

### Files

- **Modify** `backend/onyx/skills/trust_packet/artifacts.py`
  - Add module constant `DEFAULT_PLACEHOLDER_SCRIPT` + `_render_placeholder_script` (near other render helpers, e.g. after `_render_generated_tests`, verified region 383–401).
  - Add `_placeholder_script_spec()` and `_placeholder_capability_manifest(runtime: str)` factories (near `_refund_runtime_profile_spec`, verified region 574–598).
  - Extend `_write_packet_folder` (verified region 278–308) to emit `scripts/`.
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py` — writer-emits-scripts test + secret-redaction-blocks test.

### Interfaces

- **Consumes:** `DraftSkillArtifactSpec.scripts: tuple[DraftSkillScriptSpec, ...]`, `.capability_manifest: DraftCapabilityManifestSpec | None` (Task 1). `_safe_disclosure_text(text: str) -> str`, `_write_json(path: Path, payload: object) -> None`, `_python_safe_slug` (all verified). `disclosure_block_error` raises `TP_UNSAFE_DISCLOSURE`.
- **Produces:**
  - `DEFAULT_PLACEHOLDER_SCRIPT: str` (inert, `py_compile`-clean)
  - `_render_placeholder_script() -> str`
  - `_placeholder_script_spec() -> DraftSkillScriptSpec` (path `"scripts/skill.py"`, content `DEFAULT_PLACEHOLDER_SCRIPT`, `executable=False`)
  - `_placeholder_capability_manifest(*, runtime: str) -> DraftCapabilityManifestSpec` (entrypoint `"scripts/skill.py"`)
  - On disk: `scripts/skill.py` + `scripts/manifest.json` with keys `{manifest_version, runtime, entrypoint, description}`.

### Step 2.1 — Write failing tests

Append to `test_artifacts.py`:

```python
def test_writer_emits_scripts_and_manifest(tmp_path: Path) -> None:
    from onyx.skills.trust_packet.artifacts import _placeholder_capability_manifest
    from onyx.skills.trust_packet.artifacts import _placeholder_script_spec

    script = _placeholder_script_spec()
    spec = _refund_spec().model_copy(
        update={
            "scripts": (script,),
            "capability_manifest": _placeholder_capability_manifest(
                runtime="elevenlabs"
            ),
        }
    )
    root = write_draft_skill_artifacts(output_root=tmp_path, spec=spec)

    script_path = root / "scripts" / "skill.py"
    manifest_path = root / "scripts" / "manifest.json"
    assert script_path.is_file()
    assert manifest_path.is_file()

    body = script_path.read_text(encoding="utf-8")
    assert 'if __name__ == "__main__":' in body
    assert "not yet implemented" in body
    assert "os.environ.get(" in body
    # py_compile-clean
    compile(body, str(script_path), "exec")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest == {
        "manifest_version": "capability_manifest.v1",
        "runtime": "elevenlabs",
        "entrypoint": "scripts/skill.py",
        "description": "Inert placeholder capability manifest; runtime is not yet implemented.",
    }


def test_writer_blocks_script_with_secret_literal(tmp_path: Path) -> None:
    secret_script = DraftSkillScriptSpec(
        path="scripts/skill.py",
        content='aws = "AKIAABCD1234EFGH5678"\n',  # AKIA + 16 [A-Z0-9] = matches disclosure AWS_ACCESS_KEY_RE
    )
    spec = _refund_spec().model_copy(
        update={
            "scripts": (secret_script,),
            "capability_manifest": DraftCapabilityManifestSpec(
                runtime="elevenlabs",
                entrypoint="scripts/skill.py",
                description="d",
            ),
        }
    )
    with pytest.raises(OnyxError, match="TP_UNSAFE_DISCLOSURE"):
        write_draft_skill_artifacts(output_root=tmp_path, spec=spec)
```

> `AKIA` + 16 `[A-Z0-9]` chars matches `AWS_ACCESS_KEY_RE = \b(?:AKIA|ASIA)[A-Z0-9]{16}\b` in `disclosure.py` (verified — the value must be UPPERCASE/digits only and word-bounded by the quotes; lowercase or extra trailing chars break the match). If you change the literal, keep a token the screen actually blocks; the intent — a secret-bearing script raises `TP_UNSAFE_DISCLOSURE` — must hold.

### Step 2.2 — Run it, watch it fail

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py -xv -k "emits_scripts or secret_literal"
```
Expected: `ImportError: cannot import name '_placeholder_script_spec'`.

### Step 2.3 — Minimal implementation

Add at module top (after `__all__`/`_RUNTIME_DISPLAY_NAMES`, with the other module constants). Add `import os` is not needed in this module — the constant is a string. The placeholder body is verbatim:

```python
DEFAULT_PLACEHOLDER_SCRIPT = '''\
"""Inert placeholder skill script.

Phase A ships a deterministic, non-executable placeholder. It performs no
network calls, reads no secret VALUES, and is replaced by a real generated
script in a later phase. It exists so scripts/ is a first-class trust-packet
artifact that the validator, publisher, and CI can enforce today.
"""

from __future__ import annotations

import os

# Required runtime environment-variable NAMES (never their values).
REQUIRED_ENV_VAR_NAMES = (
    "SKILL_RUNTIME_API_BASE_URL",
    "SKILL_RUNTIME_API_KEY_NAME",
)


def main() -> None:
    for env_var_name in REQUIRED_ENV_VAR_NAMES:
        # Read the NAME's presence only; never print or log the value.
        _is_present = os.environ.get(env_var_name) is not None
    print("not yet implemented")


if __name__ == "__main__":
    main()
'''
```

Add render helper near `_render_generated_tests`:

```python
def _render_placeholder_script() -> str:
    return DEFAULT_PLACEHOLDER_SCRIPT
```

Add factories near `_refund_runtime_profile_spec`:

```python
def _placeholder_script_spec() -> DraftSkillScriptSpec:
    return DraftSkillScriptSpec(
        path="scripts/skill.py",
        content=_render_placeholder_script(),
        executable=False,
    )


def _placeholder_capability_manifest(*, runtime: str) -> DraftCapabilityManifestSpec:
    return DraftCapabilityManifestSpec(
        runtime=runtime,
        entrypoint="scripts/skill.py",
        description="Inert placeholder capability manifest; runtime is not yet implemented.",
    )
```

Extend `_write_packet_folder` — add a `scripts/` block after the `REVIEW.md` write (before the function returns). Before:

```python
    (target / "REVIEW.md").write_text(
        _render_review_md(spec, packet),
        encoding="utf-8",
    )
```

After:

```python
    (target / "REVIEW.md").write_text(
        _render_review_md(spec, packet),
        encoding="utf-8",
    )
    if spec.scripts:
        scripts_dir = target / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        for script in spec.scripts:
            script_file = target / Path(script.path)
            script_file.write_text(
                _safe_disclosure_text(script.content),
                encoding="utf-8",
            )
            if script.executable:
                script_file.chmod(0o755)
        if spec.capability_manifest is not None:
            manifest = spec.capability_manifest
            _write_json(
                scripts_dir / "manifest.json",
                {
                    "manifest_version": manifest.manifest_version,
                    "runtime": _safe_disclosure_text(manifest.runtime),
                    "entrypoint": _safe_disclosure_text(manifest.entrypoint),
                    "description": _safe_disclosure_text(manifest.description),
                },
            )
```

`script.path` is already validated to start with `scripts/`, so `target / Path(script.path)` lands inside `scripts_dir`. Each manifest string value is screened through `_safe_disclosure_text` before `_write_json` serializes.

### Step 2.4 — Run it, watch it pass

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py -xv -k "emits_scripts or secret_literal"
uv run pytest backend/tests/unit/onyx/skills -xv
uv run ty check && uv run ruff check --fix && uv run ruff format
```
Full scoped suite green — no caller passes `scripts=` yet, so the byte-equality and projection pinned tests are untouched.

### Step 2.5 — Commit

```
feat(trust-packet): inert placeholder script + scripts/ writer

DEFAULT_PLACEHOLDER_SCRIPT (env-var NAMES only, prints "not yet implemented",
py_compile-clean); _write_packet_folder emits scripts/<name>.py via
_safe_disclosure_text and scripts/manifest.json via _write_json. Gated on
spec.scripts being non-empty.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## Task 3 — A3: Wire both spec-construction sites + extend test builders

**Deliverable:** Both `_build_refund_eligibility_spec` (artifacts.py) and `build_authoring_artifact_spec` (authoring_lifecycle.py) pass `scripts=(placeholder,)` + a placeholder manifest whose `runtime` matches the packet's runtime profile. The test builders are updated so the writers emit scripts. The writer-vs-writer byte-equality regression stays equal (both writers gain identical `scripts/`). **No fixture change here** — the fixture gains `scripts/` in Task 4. Scoped suite green.

> **Why this commit must update the byte-equality test:** `test_spec_writer_preserves_refund_eligibility_regression_shape` asserts `_artifact_text_map(spec_root) == _artifact_text_map(wrapper_root)` over all files. Once both writers emit `scripts/`, both maps gain identical `scripts/` entries — they stay equal **only if both construction sites emit the same scripts**. Both call the same `_placeholder_script_spec()`/`_placeholder_capability_manifest(runtime="elevenlabs")`, so equality holds. No expected-literal map exists to edit (the test compares two live maps), so it self-updates; confirm it still passes.

### Files

- **Modify** `backend/onyx/skills/trust_packet/artifacts.py` — `_build_refund_eligibility_spec` (verified region 123–164): add `scripts=`/`capability_manifest=` kwargs **immediately after the `runtime_profiles=(_refund_runtime_profile_spec(),)` tuple closes**.
- **Modify** `backend/onyx/skills/trust_packet/authoring_lifecycle.py` — `build_authoring_artifact_spec` (verified region 255–339): add the two kwargs **immediately after the `runtime_profiles=(...)` tuple closes** (verified the tuple is `runtime_profiles=(DraftRuntimeProfileSpec(...),)`); import `DraftCapabilityManifestSpec` + `DraftSkillScriptSpec` and the placeholder factories.
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py` — `_send_discount_spec` builder: pass `scripts=` + `capability_manifest=` with `runtime="whatsapp"`. **Also**: if `_refund_spec()` constructs `DraftSkillArtifactSpec` directly (rather than delegating to `_build_refund_eligibility_spec`), add the same `scripts=(placeholder,)` + `capability_manifest=` (runtime `"elevenlabs"`) so the writer-vs-writer regression stays equal and the citation-free test sees `scripts/`. (If `_refund_spec()` delegates to `_build_refund_eligibility_spec`, the Task-3 builder edit already covers it.)
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_authoring_lifecycle.py` — add `spec.scripts` assertion.
- **No fixture change here** — the fixture gains `scripts/` in Task 4 (with the publisher allowlist that accepts it); adding it now would red the publisher fixture-copy tests.

### Interfaces

- **Consumes:** `_placeholder_script_spec()`, `_placeholder_capability_manifest(*, runtime: str)` (Task 2). `_refund_runtime_profile_spec().runtime == "elevenlabs"`; authoring `payload.runtime_profile` (the runtime slug for that path).
- **Produces:** Both `DraftSkillArtifactSpec` builders now carry `scripts=(_placeholder_script_spec(),)` and `capability_manifest=_placeholder_capability_manifest(runtime=<that path's runtime>)`.

### Step 3.1 — Write failing tests

In `test_authoring_lifecycle.py`, add inside the existing valid-spec test (after the last assert):

```python
    assert len(spec.scripts) == 1
    assert spec.scripts[0].path == "scripts/skill.py"
    assert spec.capability_manifest is not None
    assert spec.capability_manifest.entrypoint == "scripts/skill.py"
    assert spec.capability_manifest.runtime == spec.runtime_profiles[0].runtime
```

In `test_artifacts.py`, add an assertion to the existing `test_writer_creates_valid_citation_free_artifacts` (after the `runtimes/elevenlabs.md` assert):

```python
    assert (root / "scripts" / "skill.py").is_file()
    assert (root / "scripts" / "manifest.json").is_file()
```

### Step 3.2 — Run it, watch it fail

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_authoring_lifecycle.py backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py -xv -k "valid_send_discount or citation_free"
```
Expected: `AssertionError` (`spec.scripts` is `()`) and the artifacts test fails because `_refund_spec()` does not yet pass scripts.

### Step 3.3 — Minimal implementation

**`artifacts.py` `_build_refund_eligibility_spec`** — after the `runtime_profiles` tuple closes:

```python
        runtime_profiles=(_refund_runtime_profile_spec(),),
        scripts=(_placeholder_script_spec(),),
        capability_manifest=_placeholder_capability_manifest(runtime="elevenlabs"),
        claims=claims,
```

**`authoring_lifecycle.py`** — add imports (alpha within the `artifact_specs` group):

```python
from onyx.skills.trust_packet.artifact_specs import DraftCapabilityManifestSpec
from onyx.skills.trust_packet.artifact_specs import DraftSkillScriptSpec
```

and import the two factories from `artifacts.py`:

```python
from onyx.skills.trust_packet.artifacts import _placeholder_capability_manifest
from onyx.skills.trust_packet.artifacts import _placeholder_script_spec
```

> If importing private helpers from `artifacts.py` into `authoring_lifecycle.py` introduces a circular import (artifacts already imports validator; authoring_lifecycle imports artifact_specs), verify the import direction first. `authoring_lifecycle` does **not** currently import `artifacts`. If circular, instead inline-construct: `scripts=(DraftSkillScriptSpec(path="scripts/skill.py", content=DEFAULT_PLACEHOLDER_SCRIPT),)` importing `DEFAULT_PLACEHOLDER_SCRIPT` + `DraftCapabilityManifestSpec` from their defining modules. Check `python -c "import onyx.skills.trust_packet.authoring_lifecycle"` after editing.

In `build_authoring_artifact_spec`, after the `runtime_profiles=(...)` tuple closes:

```python
        runtime_profiles=(
            DraftRuntimeProfileSpec(
                runtime=payload.runtime_profile,
                owner=payload.roles.runtime_owner,
                install_instructions=payload.runtime_install_instructions or "",
                test_instructions=payload.runtime_test_instructions or "",
                guidance_lines=payload.runtime_guidance_lines,
            ),
        ),
        scripts=(_placeholder_script_spec(),),
        capability_manifest=_placeholder_capability_manifest(
            runtime=payload.runtime_profile
        ),
        claims=claims,
```

**`test_artifacts.py` `_send_discount_spec`** — verified to construct `DraftSkillArtifactSpec` directly with `runtime="whatsapp"`. Add to its `DraftSkillArtifactSpec(...)` call, after `runtime_profiles=(...)`:

```python
        scripts=(
            DraftSkillScriptSpec(
                path="scripts/skill.py",
                content=trust_packet_artifacts.DEFAULT_PLACEHOLDER_SCRIPT,
            ),
        ),
        capability_manifest=DraftCapabilityManifestSpec(
            runtime="whatsapp",
            entrypoint="scripts/skill.py",
            description="Inert placeholder capability manifest; runtime is not yet implemented.",
        ),
```

(`trust_packet_artifacts`, `DraftSkillScriptSpec`, `DraftCapabilityManifestSpec` imported in Task 1/2.) This keeps the send-discount path emitting scripts with `runtime="whatsapp"` so A5's validator cross-check is exercised on a non-elevenlabs runtime.

### Step 3.4 — Run it, watch it pass

```bash
uv run pytest backend/tests/unit/onyx/skills -xv
uv run ty check && uv run ruff check --fix && uv run ruff format
```
All green. Both writers now emit identical `scripts/` entries, so the writer-vs-writer byte-equality regression (`test_spec_writer_preserves_refund_eligibility_regression_shape`) stays equal — it compares two live writer outputs, not a stored literal, so it self-updates.

**Why no fixture change here (avoids a red commit):** the publisher allowlist (Task 4) does not accept `scripts/` yet, so adding `scripts/` to the shared `refund_eligibility_valid` fixture now would make every publisher fixture-copy test raise `unexpected trust packet artifact: scripts/skill.py`. The fixture gains `scripts/` in Task 4, in the same commit as the allowlist that accepts it — and the projection pinned `directory_entries` tuple (which reads that fixture) is updated there too. At the end of Task 3 the fixture is unchanged, so publisher/validator/projection tests stay green.

### Step 3.5 — Commit

```
feat(trust-packet): wire placeholder scripts into both spec builders

_build_refund_eligibility_spec and build_authoring_artifact_spec now pass
scripts=(placeholder,) + capability_manifest matching the runtime profile;
test builders updated so the writers emit scripts/. No fixture change (the
fixture gains scripts/ in Task 4 with the publisher allowlist).

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## Task 4 — A4: Publisher allowlist accepts `scripts/`

**Deliverable:** The `refund_eligibility_valid` fixture gains `scripts/skill.py` + `scripts/manifest.json`; `_is_allowed_publish_relative_path` permits `scripts/<slug>.py` and `scripts/manifest.json` at depth 2; the fixture publishes without "unexpected trust packet artifact"; the projection pinned `directory_entries` tuple is updated (the fixture change is what shifts it). **All three land in this one commit** so no boundary is left red. Scoped suite green.

### Files

- **Create** `backend/tests/fixtures/trust_packet/refund_eligibility_valid/scripts/skill.py` and `.../scripts/manifest.json` — explicit content in Step 4.1 (hand-written; no test does a byte-compare against writer output, so explicit content is sufficient and avoids a fragile cross-package import).
- **Modify** `backend/onyx/skills/trust_packet/github_publisher.py` — add `_SCRIPT_FILE_PATTERN` near sibling patterns (verified region 23–37) and a `scripts` branch in `_is_allowed_publish_relative_path` (verified region 362–374).
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_github_publisher.py` — assertion that scripts files publish.
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_projection.py` — update the pinned `directory_entries` tuple (fixture now has `scripts/`).

### Interfaces

- **Consumes:** `_collect_publishable_paths` (verified) gates every file through `_is_allowed_publish_relative_path(relative: Path) -> bool`; no change needed there. `_publish_files` reads scripts as UTF-8 text (verified).
- **Produces:** `_SCRIPT_FILE_PATTERN: re.Pattern[str]` matching `^[a-z0-9][a-z0-9_-]*\.py$`; allowlist returns `True` for `scripts/<file>.py` and `scripts/manifest.json`.

### Step 4.1 — Create the fixture `scripts/` files, then write the failing test

First create `backend/tests/fixtures/trust_packet/refund_eligibility_valid/scripts/skill.py` with the **exact** `DEFAULT_PLACEHOLDER_SCRIPT` body from Task 2 Step 2.3:

```python
"""Inert placeholder skill script.

Phase A ships a deterministic, non-executable placeholder. It performs no
network calls, reads no secret VALUES, and is replaced by a real generated
script in a later phase. It exists so scripts/ is a first-class trust-packet
artifact that the validator, publisher, and CI can enforce today.
"""

from __future__ import annotations

import os

# Required runtime environment-variable NAMES (never their values).
REQUIRED_ENV_VAR_NAMES = (
    "SKILL_RUNTIME_API_BASE_URL",
    "SKILL_RUNTIME_API_KEY_NAME",
)


def main() -> None:
    for env_var_name in REQUIRED_ENV_VAR_NAMES:
        # Read the NAME's presence only; never print or log the value.
        _is_present = os.environ.get(env_var_name) is not None
    print("not yet implemented")


if __name__ == "__main__":
    main()
```

Create `.../scripts/manifest.json` (keys alpha-sorted with a trailing newline, matching `_write_json`'s `indent=2, sort_keys=True`; `runtime` is `elevenlabs` to match the fixture's `runtimes/elevenlabs.md`):

```json
{
  "description": "Inert placeholder capability manifest; runtime is not yet implemented.",
  "entrypoint": "scripts/skill.py",
  "manifest_version": "capability_manifest.v1",
  "runtime": "elevenlabs"
}
```

Then in `test_github_publisher.py`, extend `test_publish_creates_draft_pr_when_no_open_pr_exists` (after the existing `assert "refund_eligibility/trust_packet.json" in files`):

```python
    assert "refund_eligibility/scripts/skill.py" in files
    assert "refund_eligibility/scripts/manifest.json" in files
```

### Step 4.2 — Run it, watch it fail

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_publisher.py -xv -k "creates_draft_pr_when_no_open_pr"
```
Expected: `ValueError: unexpected trust packet artifact: scripts/skill.py` (the fixture now has `scripts/` but the allowlist rejects it).

### Step 4.3 — Minimal implementation

Add after `_TEST_FILE_PATTERN` (line 37):

```python
_SCRIPT_FILE_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*\.py$")
```

Add a branch in `_is_allowed_publish_relative_path` before the final `return False`:

```python
    directory, filename = parts
    if directory == "tests":
        return _TEST_FILE_PATTERN.fullmatch(filename) is not None
    if directory == "runtimes":
        return _RUNTIME_PROFILE_PATTERN.fullmatch(filename) is not None
    if directory == "scripts":
        return (
            filename == "manifest.json"
            or _SCRIPT_FILE_PATTERN.fullmatch(filename) is not None
        )
    return False
```

Depth logic (`len(parts) != 2 -> False`) is unchanged, so `scripts/<sub>/x` (depth 3) stays rejected.

Now that the fixture carries `scripts/`, the projection pinned tuple shifts — update it in this same commit. In `test_projection.py`, change the pinned `directory_entries` tuple to insert the scripts entries in alpha-sorted position (`"runtimes"` < `"scripts"` < `"sources.json"`; `"scripts"` < `"scripts/manifest.json"` < `"scripts/skill.py"`):

```python
    assert tuple(entry.path for entry in projection.directory_entries) == (
        "REVIEW.md",
        "SKILL.md",
        "approved_sources.json",
        "edge_cases.md",
        "runtimes",
        "runtimes/elevenlabs.md",
        "scripts",
        "scripts/manifest.json",
        "scripts/skill.py",
        "sources.json",
        "tests",
        "tests/test_refund_eligibility.py",
        "trust_packet.json",
    )
```

### Step 4.4 — Run it, watch it pass

```bash
uv run pytest backend/tests/unit/onyx/skills -xv
uv run ty check && uv run ruff check --fix && uv run ruff format
```
Green, including `test_publish_rejects_unexpected_artifact_without_writing` (a `.env` file at root is still depth-1 and not in `_ROOT_PUBLISH_FILES`).

### Step 4.5 — Commit

```
feat(trust-packet): allowlist scripts/*.py + scripts/manifest.json for publish

_SCRIPT_FILE_PATTERN + depth-2 scripts branch in _is_allowed_publish_relative_path.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## Task 5 — A5: Validator REQUIRES `scripts/` + manifest cross-check

**Deliverable:** `REQUIRED_TRUST_PACKET_FILE_PATTERNS` includes `scripts/*.py` and `scripts/manifest.json`; the validator cross-checks `manifest.runtime ∈ {profile.runtime}` and that `manifest.entrypoint` resolves to an existing file. Missing-file and runtime-mismatch cases append issue codes. The pinned-tuple test updates in this same commit. Scoped suite green.

> **R-V note:** This task makes `scripts/` REQUIRED. It is sequenced AFTER A2/A3 emit `scripts/` and AFTER the fixture has them — so `write_draft_skill_artifacts` (which validates staging before atomic replace) does not hard-fail+roll back. If this had landed before Task 2/3, every generation would raise `TP_GENERATION_ARTIFACT_INVALID`.

### Files

- **Modify** `backend/onyx/skills/trust_packet/validator.py` — append two patterns to `REQUIRED_TRUST_PACKET_FILE_PATTERNS` (verified 17–26); add a scripts/manifest cross-check block inside `if packet is not None:` (verified region, mirror the runtimes block 188–207) reusing `_load_json_file` (72–78) and `_safe_relative_path` (81–85).
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_validator.py` — update pinned tuple (verified 41–51); add missing-scripts + runtime-mismatch tests.

### Interfaces

- **Consumes:** `_load_json_file(path) -> tuple[object | None, issue | None]`, `_safe_relative_path(str) -> PurePosixPath | None`, `packet.runtime_profiles` (each `.runtime`), `_issue(code, message)`. Issue codes reused: `TP_MISSING_REQUIRED_FILE`, `TP_SCHEMA_INVALID` (both verified in catalog).
- **Produces:** validation issues; no new error code.

### Step 5.1 — Write failing tests

Update the pinned tuple in `test_required_file_patterns_are_declared_once`:

```python
    assert REQUIRED_TRUST_PACKET_FILE_PATTERNS == (
        "trust_packet.json",
        "SKILL.md",
        "approved_sources.json",
        "sources.json",
        "edge_cases.md",
        "tests/test_*.py",
        "runtimes/*.md",
        "scripts/*.py",
        "scripts/manifest.json",
        "REVIEW.md",
    )
```

Add:

```python
def test_missing_script_file_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    (root / "scripts" / "skill.py").unlink()

    assert _issue_codes(root) == ["TP_MISSING_REQUIRED_FILE"]


def test_missing_script_manifest_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    (root / "scripts" / "manifest.json").unlink()

    assert _issue_codes(root) == ["TP_MISSING_REQUIRED_FILE"]


def test_manifest_runtime_not_in_profiles_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    manifest_path = root / "scripts" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["runtime"] = "no_such_runtime"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    assert "TP_SCHEMA_INVALID" in _issue_codes(root)


def test_manifest_entrypoint_missing_file_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    manifest_path = root / "scripts" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["entrypoint"] = "scripts/nope.py"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    assert "TP_SCHEMA_INVALID" in _issue_codes(root)
```

### Step 5.2 — Run it, watch it fail

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_validator.py -xv -k "patterns_are_declared or script or manifest_runtime or entrypoint"
```
Expected: pinned-tuple assertion fails (old 8-tuple); the manifest cross-check tests fail (no manifest logic exists).

### Step 5.3 — Minimal implementation

Append to `REQUIRED_TRUST_PACKET_FILE_PATTERNS` (before `"REVIEW.md"` to match the test order — but order in the tuple is cosmetic for `root.glob`; match the pinned tuple exactly):

```python
REQUIRED_TRUST_PACKET_FILE_PATTERNS: Final[tuple[str, ...]] = (
    "trust_packet.json",
    "SKILL.md",
    "approved_sources.json",
    "sources.json",
    "edge_cases.md",
    "tests/test_*.py",
    "runtimes/*.md",
    "scripts/*.py",
    "scripts/manifest.json",
    "REVIEW.md",
)
```

Add a cross-check block inside `if packet is not None:`, after the runtimes profile_path loop (mirror its `has_*` gating so a missing `scripts/` dir is reported only once by the REQUIRED-patterns loop):

```python
        manifest_path = root / "scripts" / "manifest.json"
        if manifest_path.is_file():
            manifest, manifest_issue = _load_json_file(manifest_path)
            if manifest_issue is not None:
                issues.append(manifest_issue)
            elif not isinstance(manifest, dict):
                issues.append(
                    _issue(
                        "TP_SCHEMA_INVALID",
                        "scripts/manifest.json must be a JSON object",
                    )
                )
            else:
                runtime_names = {
                    profile.runtime for profile in packet.runtime_profiles
                }
                manifest_runtime = manifest.get("runtime")
                if manifest_runtime not in runtime_names:
                    issues.append(
                        _issue(
                            "TP_SCHEMA_INVALID",
                            "scripts/manifest.json runtime must match a runtime profile",
                        )
                    )
                entrypoint = manifest.get("entrypoint")
                entrypoint_path = (
                    _safe_relative_path(entrypoint)
                    if isinstance(entrypoint, str)
                    else None
                )
                if entrypoint_path is None or not root.joinpath(
                    *entrypoint_path.parts
                ).is_file():
                    issues.append(
                        _issue(
                            "TP_SCHEMA_INVALID",
                            "scripts/manifest.json entrypoint must reference an existing script file",
                        )
                    )
```

The model (A1) does **not** do the runtime-in-profiles check — that lives only here, per directive 4. No duplication.

### Step 5.4 — Run it, watch it pass

```bash
uv run pytest backend/tests/unit/onyx/skills -xv
uv run ty check && uv run ruff check --fix && uv run ruff format
```
All green — the valid fixture now satisfies the new REQUIRED patterns and the cross-check (`runtime="elevenlabs"` ∈ profiles, `entrypoint="scripts/skill.py"` exists). Generation round-trips because emission (Task 2/3) precedes this requirement.

### Step 5.5 — Commit

```
feat(trust-packet): validator requires scripts/ and cross-checks manifest

REQUIRED patterns gain scripts/*.py + scripts/manifest.json; validator
cross-checks manifest.runtime against runtime profiles and that the
entrypoint script file exists (TP_SCHEMA_INVALID). Pinned-tuple test updated.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## Task 6 — A6: CI workflow checks `scripts/` + `py_compile`

**Deliverable:** `render_exact_head_workflow` emits `test -d <slug>/scripts`, `test -f <slug>/scripts/manifest.json` in the "Check required trust-packet files" step, and a new `py_compile` step. No scan, no exec. Scoped suite green.

### Files

- **Modify** `backend/onyx/skills/trust_packet/github_artifacts.py` — edit the YAML literal in `render_exact_head_workflow` (verified region 103–444; the "Check required trust-packet files" step is the `test -f`/`test -d` block; add a new `- name:` step after it). Use the `__SKILL_SLUG__` placeholder token, not the resolved slug.
- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_github_artifacts.py` — add substring assertions.

### Interfaces

- **Consumes:** the triple-quoted `workflow` literal + `.replace("__SKILL_SLUG__", safe_skill_slug)` chain (verified). `py_compile` must be its own step (Python is already set up by then) — the existing "Check required trust-packet files" step is shell-only `test` lines.
- **Produces:** rendered workflow string containing the scripts checks + compile step.

### Step 6.1 — Write failing test

Extend `test_exact_head_workflow_checks_pr_head_and_required_files`:

```python
    assert "test -d refund_eligibility/scripts" in workflow
    assert "test -f refund_eligibility/scripts/manifest.json" in workflow
    assert "python -m py_compile refund_eligibility/scripts/*.py" in workflow
```

### Step 6.2 — Run it, watch it fail

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_artifacts.py -xv -k "checks_pr_head_and_required_files"
```
Expected: `AssertionError` on `test -d refund_eligibility/scripts`.

### Step 6.3 — Minimal implementation

In the "Check required trust-packet files" step, add two lines after `test -d __SKILL_SLUG__/runtimes`:

```yaml
      - name: Check required trust-packet files
        run: |
          test -f __SKILL_SLUG__/trust_packet.json
          test -f __SKILL_SLUG__/SKILL.md
          test -f __SKILL_SLUG__/approved_sources.json
          test -f __SKILL_SLUG__/sources.json
          test -f __SKILL_SLUG__/edge_cases.md
          test -f __SKILL_SLUG__/REVIEW.md
          test -d __SKILL_SLUG__/tests
          test -d __SKILL_SLUG__/runtimes
          test -d __SKILL_SLUG__/scripts
          test -f __SKILL_SLUG__/scripts/manifest.json
```

Add a new step after the "Run deterministic generated tests" step (a separate step because `py_compile` needs the already-installed Python; no execution of the script body):

```yaml
      - name: Compile generated scripts (no execution)
        run: |
          python -m py_compile __SKILL_SLUG__/scripts/*.py
```

Respect the file's escaping level; these are plain shell lines (no `\\n` needed). The `__SKILL_SLUG__` token is resolved by the existing `.replace(...)` chain — do not hardcode the slug.

### Step 6.4 — Run it, watch it pass

```bash
uv run pytest backend/tests/unit/onyx/skills -xv
uv run ty check && uv run ruff check --fix && uv run ruff format
```

### Step 6.5 — Commit

```
feat(trust-packet): CI workflow checks scripts/ and py_compiles them

render_exact_head_workflow adds test -d scripts / test -f scripts/manifest.json
and a separate `python -m py_compile scripts/*.py` step. No scan, no exec.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## Task 7 — A7: Projection scripts-surface assertion (no production change)

**Deliverable:** An explicit test confirms `scripts/`, `scripts/skill.py`, and `scripts/manifest.json` appear in `TrustPacketProjection.directory_entries`, and that `.py` is not in `_IGNORED_DIRECTORY_ENTRY_SUFFIXES`. **No production code change** — `_directory_entries` already walks recursively (verified). The pinned tuple was already updated in Task 4 (with the fixture change).

> The web-app one-line label is **YAGNI / deferred** — the spec marks it optional and Phase A's reviewer surface already lists directory entries generically. Skip it.

### Files

- **Modify** `backend/tests/unit/onyx/skills/trust_packet/test_projection.py` — add an explicit scripts-surface test.
- **No production file changes.**

### Interfaces

- **Consumes:** `TrustPacketProjection.directory_entries: tuple[TrustPacketDirectoryEntry, ...]`, `_IGNORED_DIRECTORY_ENTRY_SUFFIXES` (verified `(".pyc", ".pyo")`).

### Step 7.1 — Write the test

```python
from onyx.skills.trust_packet.projection import _IGNORED_DIRECTORY_ENTRY_SUFFIXES


def test_projection_surfaces_scripts_directory_entries() -> None:
    projection = build_trust_packet_projection(_projection_input())
    paths = {entry.path for entry in projection.directory_entries}
    assert "scripts" in paths
    assert "scripts/skill.py" in paths
    assert "scripts/manifest.json" in paths
    assert ".py" not in _IGNORED_DIRECTORY_ENTRY_SUFFIXES
```

(`build_trust_packet_projection` is the projection entrypoint already imported in this test file; if the name differs, use the function the existing tests call to obtain `projection`.)

### Step 7.2 — Run it, watch it pass (no red needed — production already supports it)

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_projection.py -xv -k "surfaces_scripts"
uv run pytest backend/tests/unit/onyx/skills -xv
uv run ty check && uv run ruff check --fix && uv run ruff format
```
Green with zero production change (fixture has `scripts/` from Task 4; `_directory_entries` walks them).

### Step 7.3 — Commit

```
test(trust-packet): assert projection surfaces scripts/ directory entries

No production change — _directory_entries already walks scripts/ recursively
and .py is not an ignored suffix.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

---

## Task 8 — Final Verification

**Deliverable:** Scoped suite + type check + lint all green; manual end-to-end confirms `scripts/` + `manifest.json` land and the publisher accepts them.

### Step 8.1 — Automated gates

```bash
uv run pytest backend/tests/unit/onyx/skills -xv
uv run ty check
uv run ruff check --fix && uv run ruff format
```
All must pass. Per `superpowers:verification-before-completion`: do not claim done until you see the green output.

### Step 8.2 — Manual end-to-end note

Run from repo root:

```bash
uv run python - <<'PY'
from pathlib import Path
import shutil, json

from onyx.skills.trust_packet import artifacts as A
from onyx.skills.trust_packet import github_publisher as P
from tests.unit.onyx.skills.trust_packet import test_artifacts as T

tmp = Path("/private/tmp/claude-501/_tp_e2e"); shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
root = A.write_draft_skill_artifacts(output_root=tmp, spec=T._refund_spec())

# 1. scripts/ + manifest.json landed
assert (root / "scripts" / "skill.py").is_file()
manifest = json.loads((root / "scripts" / "manifest.json").read_text())
assert manifest["runtime"] == "elevenlabs"
assert manifest["entrypoint"] == "scripts/skill.py"
print("scripts/ landed; manifest:", manifest)

# 2. placeholder is py_compile-clean and inert
body = (root / "scripts" / "skill.py").read_text()
compile(body, "skill.py", "exec")
assert "not yet implemented" in body
print("placeholder compiles and is inert")

# 3. publisher allowlist accepts scripts/
paths = P._collect_publishable_paths(root)
rel = {p.relative_to(root).as_posix() for p in paths}
assert "scripts/skill.py" in rel and "scripts/manifest.json" in rel
print("publisher accepts:", sorted(r for r in rel if r.startswith("scripts/")))
print("END-TO-END OK")
PY
```

Expected final line: `END-TO-END OK`. Confirms emission, inert+compilable placeholder, manifest runtime/entrypoint, and publisher allowlist — all without LLM, scan, or execution.

### Step 8.3 — Pre-PR quality

```bash
.github/scripts/check-pr-quality.sh
```
Commit any generated formatting fixes. PR title (Conventional Commits): `feat(trust-packet): ship inert executable-skill scripts/ artifact (Phase A)`.