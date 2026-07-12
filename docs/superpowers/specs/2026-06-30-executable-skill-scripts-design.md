# Design: Executable Action Scripts for Trust-Packet Skills

**Status:** Architecture locked, ready for implementation plan
**Date:** 2026-06-30
**Scope:** Add executable action scripts to skiLLLayer's "Suggest Skills" / Trust-Packet generation pipeline
**Audience:** Implementing engineer

---

## 1. Summary

### What we're building

The Trust-Packet pipeline today generates **spec-only** skills (`SKILL.md` + `trust_packet.json` + a data-only pytest stub). We are adding **executable action scripts** — real code that a customer's own agent runtime runs, post-merge, to perform side effects. skiLLLayer **authors, reviews, and ships** the script inside the GitHub PR it already produces; skiLLLayer **never executes it** and **never holds customer credentials**.

### Four locked decisions (design AROUND these)

| ID                 | Decision                                                                                                                                                                                                                                                                                                                                                                  |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **D1 ROLE**        | Scripts are **action / side-effecting** — they perform real effects, not just decide. v1 action = **Razorpay refund in TEST mode** (`rzp_test_` keys, real `api.razorpay.com`, no real money).                                                                                                                                                                            |
| **D2 EXECUTION**   | The **customer's own runtime** runs the script post-merge with the **customer's credentials** (env-var **NAMES** only, never literal values). skiLLLayer authors + reviews + ships; never executes; never holds creds. The repo guardrail "**/app/skills is a reviewer surface only — never an approval/import/runtime/sandbox/execution surface**" stays inviolable.     |
| **D3 GENERATION**  | **Card-bounded free-form LLM codegen** (hybrid). The LLM writes the whole script body from approved indexed evidence, but every _capability_ it may touch (host, endpoint, method, scope, credential-flow) is bounded by a **server-authored per-action API context card**. Pure free-form was ruled unshippable by the red-team; the card is the hard allowlist ceiling. |
| **D4 SAFETY GATE** | Layered, load-bearing: (a) static **AST scan** flagging dangerous calls / undeclared hosts / secret literals / destructive ops; (b) a declared **capability manifest** reconciled against the trusted card (never trusted on its own); (c) **human PR review** of the full script diff as the hard merge gate. Nothing runs until a human merges.                         |

### The 2-phase plan (Approach 1)

- **Phase A — plumbing-first, NO LLM, no new risk.** Make `scripts/` a first-class artifact end-to-end, shipped with a **deterministic inert placeholder** script + a trivial real manifest. Proves the PR → review → merge → runnable rails cold. Small, independently-shippable PR.
- **Phase B — gated codegen for the Razorpay test-mode refund.** Add card-bounded LLM codegen + the full D4 gate together. One action, one vertical (payments / e-commerce).

### Three foundational security rulings (the spine — every layer obeys these)

1. **The trusted per-action API context card is the allowlist ceiling.** The scanner asserts `observed ⊆ card` and `manifest ⊆ card`. The LLM can declare nothing it can widen. Any host/env/scope/endpoint/amount/payment-id originating in _evidence_ is untrusted.
2. **The server-side pre-publish scan is MANDATORY and authoritative** — never optional, even for the Phase-A placeholder path that bears a `scripts/` dir. It is the one layer the customer cannot edit. Customer-repo CI is corroboration, not the boundary.
3. **Static analysis of dynamic values is undecidable — so deny-by-construction + a mandatory customer-runtime egress allowlist are required, not optional.** The runtime egress proxy (DNS-pinned to `allowed_hosts`, redirect-blocking, credential-scrubbed env, least-privilege token) is a documented **hard onboarding precondition** for executable skills.

> **Honest cost of D1+D3 (acknowledged):** "the LLM writes whatever script it wants" is gone. What survives is "the LLM writes the code body; a trusted card bounds what it is allowed to do." This re-introduces light per-action curation (one small card per action) for exactly the security-critical surface — the only shippable form of free-form codegen for side-effecting code with real credentials.

> **Why Razorpay TEST mode as v1:** a refund keeps the financial _shape_ (so the eventual live-mode action is a small, well-understood delta), but TEST mode (`rzp_test_` keys) moves **no real money** and operates on disposable test data → `reversible=true`, lowest blast radius. It still exercises the full dangerous machinery — real egress (`api.razorpay.com`), real credential flow (HTTP **Basic** auth), endpoint pinning, taint — which is the entire point of a de-risk first action. Promotion to live mode (`rzp_live_`, `reversible=false`) re-arms the financial-action review tier (HR-FIN) and is explicitly out of scope for v1 (§8, OD-LIVE).

---

## 2. Architecture — end-to-end pipeline

```
                          ┌─────────────────────────────────────────────────────────┐
                          │  GENERATION (Celery, tenant-scoped, LLM-free in Phase A) │
                          └─────────────────────────────────────────────────────────┘
 run_trust_packet_generation  (tasks.py:896, @shared_task)
   └─ get_session_with_current_tenant()  (tasks.py:915 — tenant contextvar)
      └─ process_trust_packet_generation_run  (try/except OnyxError @ tasks.py:608)
         └─ _write_artifacts_for_run  (tasks.py:687)
            ├─ build_authoring_artifact_spec  (authoring_lifecycle.py:255)  ── deterministic spec
            │     └─ DraftSkillArtifactSpec(...) construction (L294)
            │        ↑ Phase A: scripts=(<placeholder>,) + placeholder manifest
            │        ↑ Phase B: scripts=(generate_action_script(...),)  ── ONE LLM call returns
            │                    {script_source, test_source, manifest, rationale}
            │
            │   ┌──────── PHASE B GATE-BEFORE-WRITE (in-process, on the STRING) ────────┐
            │   │  generate_action_script (action_codegen.py — NEW)                     │
            │   │   1. invoke_traced_json(LLMFlow.TRUST_PACKET_ACTION_SCRIPT_CODEGEN)   │
            │   │   2. GeneratedActionScript.model_validate  (shape + NAME/host regex)  │
            │   │   3. _safe_disclosure_text on script+test+rationale (secret screen)   │
            │   │   4. scan_action_script(source, manifest, card)  (script_safety.py)   │
            │   │      ── observed ⊆ TRUSTED PER-ACTION CARD (not ⊆ manifest!)          │
            │   │   5. manifest match + taint rules (env-cred → auth-header-only)       │
            │   │   6. retry ≤ MAX_CODEGEN_ATTEMPTS, generic corrective only            │
            │   │      else raise → terminal OnyxError (NEVER downgrade to placeholder) │
            │   └──────────────────────────────────────────────────────────────────────┘
            │
            └─ write_draft_skill_artifacts  (artifacts.py:54 — atomic staging + validate + rollback)
                 ├─ _write_packet_folder  (artifacts.py:278)
                 │    └─ NEW: mkdir scripts/; write scripts/<action>.py + scripts/manifest.json
                 │       (each routed through _safe_disclosure_text @ artifacts.py:264)
                 │       └─ Phase B: scan_action_script re-run here = server-side MANDATORY gate
                 └─ validate_trust_packet_folder  (validator.py:88)
                      └─ REQUIRED_TRUST_PACKET_FILE_PATTERNS (validator.py:17)
                         + manifest.runtime ∈ runtime_profiles, script_filename exists on disk

 ────────────────────────────────────────────────────────────────────────────────────────────
 persist_artifact_folder (artifact_store.py:56)  ── whole-tree tar → Postgres FileStore (NO CHANGE)
 ────────────────────────────────────────────────────────────────────────────────────────────

 publish_trust_packet  (github_publisher.py:184)
   └─ _collect_publishable_paths (github_publisher.py:312)
      └─ _is_allowed_publish_relative_path  (github_publisher.py:362 — HARD ALLOWLIST)
         ↑ NEW scripts branch: scripts/<name>.py  OR  scripts/manifest.json  (depth==2 only)
   └─ render_exact_head_workflow  (github_artifacts.py:103) → .github/workflows/skilllayer-trust-packet-validate.yml
         ├─ Phase A: `test -d <slug>/scripts` existence assert (+ py_compile)
         └─ Phase B: AST scan step (same scanner) over scripts/ AND tests/ → corroborating check
                     (NEVER executes the action script; does NOT run LLM-generated tests — see HR-A)

 ────────────────────────────────────────────────────────────────────────────────────────────
 REVIEWER SURFACE (read-only, inviolable)
   GET /app/skills → api.py:204 get_trust_packet_skill → projection.py:248 build_trust_packet_projection
     ├─ _directory_entries (projection.py:408) ── scripts/* auto-listed (NO CHANGE for presence)
     └─ Phase B: script_artifacts / capability_manifest / scan_verdict / egress_summary DTO fields
   web: SkilllayerSkillDetailPage.tsx → DirectoryOverview + (Phase B) SkilllayerActionScriptReview.tsx
        ── NO run/import/approve control, ever. Script body = plain monospace, escaped (HR-X).
           Egress summary is the PRIMARY review artifact. Only action = OpenPrButton → GitHub.

 ────────────────────────────────────────────────────────────────────────────────────────────
 HUMAN MERGE (D4c — the hard gate; CODEOWNERS + branch protection)
 ────────────────────────────────────────────────────────────────────────────────────────────
 CUSTOMER RUNTIME (post-merge, D2)
   reads merged scripts/manifest.json → injects ITS OWN values for required_env_vars (by NAME)
   → runs `python scripts/<action>.py` behind a MANDATORY egress allowlist pinned to allowed_hosts
   skiLLLayer holds NAMES; customer holds VALUES.
```

**Two parallel generation paths exist and must be wired in lockstep:**

- **Authoring path (live):** `build_authoring_artifact_spec` (authoring_lifecycle.py:255).
- **Legacy refund path:** `_build_refund_eligibility_spec` (artifacts.py:123) → `write_draft_trust_packet_artifacts`. Phase A must default `scripts=(<placeholder>,)` on BOTH or behavior diverges.

---

## 3. Phase A — plumbing, no LLM (one small PR)

**Goal:** `scripts/` becomes a first-class artifact carrying a deterministic placeholder + trivial real manifest, proving PR → review → merge → runnable cold. **Zero LLM. No scan strictness that could trip a benign placeholder** (server-side scan is mandatory for script-bearing packets, but the placeholder is inert and passes trivially).

### A1. New typed models — `artifact_specs.py`

- **Anchor:** new model near `DraftRuntimeProfileSpec` (L71), extending `DraftArtifactInputBase` (L19, `extra='forbid'`, frozen).
- Add **`DraftSkillScriptSpec`**: `path` (pattern `scripts/<name>.py`, no `..`), `content` (`min_length=1`), `language: Literal['python']`, `executable: bool=False`.
- Add **`DraftCapabilityManifestSpec`** — **MINIMAL for Phase A**: `manifest_version: Literal['capability_manifest.v1']`, `runtime` (slug; ∈ `runtime_profiles[*].runtime`), `entrypoint` (must equal a declared `script.path`), `description` (`min_length=1`). The **full** security manifest (`allowed_hosts`, `allowed_endpoints`, `required_env_vars`, `required_scopes`, `reversible`, `action` — §6) is **deferred to Phase B**, where those fields are meaningful. Rationale: the Phase-A placeholder is inert (no host/endpoint/credential), so the §6 `min_length=1` constraints on those fields cannot be honestly satisfied — forcing fake values is worse than an honest minimal manifest. Phase A still exercises the manifest **file rail** (write → validate → publish allowlist → projection) end-to-end; Phase B extends the same `manifest.json` with the security fields under the same `manifest_version` (no version bump).
- Add fields to **`DraftSkillArtifactSpec`** (L87): `scripts: tuple[DraftSkillScriptSpec, ...] = ()` and `capability_manifest: DraftCapabilityManifestSpec | None = None` (defaults keep it back-compatible — existing construction sites do not break; presence is enforced at the file layer by the validator A5, not the model).
- Extend `_validate_spec` (L101): reject duplicate `script.path`; enforce each `script.path` is a safe relative path under `scripts/`; when `capability_manifest` is present, enforce `entrypoint` references a declared `script.path`. The `manifest.runtime ∈ runtime_profiles` cross-check lives in the **validator (A5)**, not the model (avoid duplicating it).
- Add new symbols to `__all__` (L120).

### A2. Placeholder renderer + writer — `artifacts.py`

- **Anchor:** new `_render_placeholder_script()` + `DEFAULT_PLACEHOLDER_SCRIPT` near `_render_generated_tests` (L383). Pure string templating keyed on `skill_slug` only — **no LLM**. A no-op `main()` under `if __name__ == "__main__":` that reads required env-var **NAMES** (never values) and prints "not yet implemented".
- **Anchor:** `_write_packet_folder` (L278). After existing `tests/`/`runtimes/` mkdir: when `spec.scripts` non-empty, `mkdir target/'scripts'`; for each script, route `script.content` through `_safe_disclosure_text` (L264) **before** writing (a stray token literal raises `TP_UNSAFE_DISCLOSURE`), then write. Write `scripts/manifest.json` via `_write_json` (also disclosure-screened). Set executable mode iff `script.executable`. All writes stay in the staging temp dir so atomic-replace + `validate_trust_packet_folder` rollback covers `scripts/`.

### A3. Wire both generation paths

- **`authoring_lifecycle.py`** `build_authoring_artifact_spec` (L255) / construction (L294): pass `scripts=(<placeholder>,)` keyed on `payload.skill_slug`, with the trivial placeholder manifest.
- **`artifacts.py`** `_build_refund_eligibility_spec` (L123): default `scripts=(<placeholder>,)` too. (`_build_packet` L167 needs **no** change — scripts are filesystem artifacts, not part of the `TrustPacket` wire schema.)

### A4. Publisher allowlist — `github_publisher.py` (THE hard blocker)

- **Anchor:** `_is_allowed_publish_relative_path` (L362), patterns near L36-38.
- Add `_SCRIPT_FILE_PATTERN = re.compile(r'^[a-z0-9][a-z0-9_]*\.py$')`.
- Add the `scripts` branch, **depth==2 only**:
  ```python
  if directory == "scripts":
      return _SCRIPT_FILE_PATTERN.fullmatch(filename) is not None or filename == "manifest.json"
  ```
- Tight, anchored, `.py`-or-`manifest.json` only. This is an arbitrary-file-injection boundary into customer repos — keep it strict.

### A5. Validator — `validator.py`

- **Anchor:** `REQUIRED_TRUST_PACKET_FILE_PATTERNS` (L17), `validate_trust_packet_folder` (L88).
- Add `'scripts/*.py'` and `'scripts/manifest.json'` to required patterns **only because A2/A3 emit them on every path in the same PR** (otherwise generation hard-fails and rolls back — see Risk R-V).
- Add a cheap cross-check mirroring the existing `profile_path` check (~L188-207): `manifest.runtime ∈ {p.runtime for p in runtime_profiles}` and `scripts/<script_filename>` exists.
- **Do NOT** extend `RUNTIME_CITATION_MARKERS` (L28) to `scripts/` — scripts legitimately reference hosts.

### A6. CI existence assert — `github_artifacts.py`

- **Anchor:** "Check required trust-packet files" step (L136-145) inside `render_exact_head_workflow` (L103).
- Add `test -d __SKILL_SLUG__/scripts` and `python -m py_compile __SKILL_SLUG__/scripts/*.py` to prove valid Python.
- **NO AST scan, NO execution** in Phase A. The placeholder is inert.

### A7. Reviewer surface — verify only

- `projection.py` `_directory_entries` (L408) already rglobs and lists `scripts/*` — **no code change** for presence. Add a test asserting the placeholder surfaces and that `scripts/<name>.py` is not in `_IGNORED_DIRECTORY_ENTRY_SUFFIXES` (L79).
- `web` `DirectoryOverview` (SkilllayerSkillDetailPage.tsx:24) renders the row automatically. Optional one-line "action script" label.

**Phase A persistence:** `persist_artifact_folder` / `hydrate_artifact_folder` (artifact_store.py:56/81) tar the whole tree — `scripts/` rides free, **no change**.

---

## 4. Phase B — gated codegen for the Razorpay test-mode refund

Only the payments / `create_refund` target enters codegen; **every other slug keeps the Phase-A placeholder**. The `action_key` selector is a static map keyed on the skill's vertical+action (OD-6).

### B1. LLMFlow enum — `tracing/flows.py`

- After the existing trust-packet flows: `TRUST_PACKET_ACTION_SCRIPT_CODEGEN = "trust_packet_action_script_codegen"`. Add **before** instrumenting (untagged → `UNTAGGED_INVOKE` regression).

### B2. Trusted API context card — NEW static asset

- `backend/onyx/skills/trust_packet/action_context/razorpay_create_refund.md` — server-authored, **trusted** (not wrapped in untrusted delimiters). Pins:
  - **Single endpoint:** `POST https://api.razorpay.com/v1/payments/{payment_id}/refund` — method + path exact; any other path = BLOCK (HR-E). (`payment_id` is a path param from validated input, not evidence.)
  - **Host:** exact `api.razorpay.com` (no subdomain wrinkle — exact-match, OD-9 default). Constructed host must be this literal; any other = BLOCK.
  - **Auth:** HTTP **Basic** auth, username = `RAZORPAY_KEY_ID`, password = `RAZORPAY_KEY_SECRET` (by NAME). **Must use the native basic-auth mechanism** (`urllib.request.HTTPBasicAuthHandler` / `HTTPPasswordMgrWithDefaultRealm`, or a client lib's `auth=` kwarg) — **NOT** manual `base64(key:secret)`, which HR-2 blocks. The scanner whitelists this single sanctioned basic-auth construction reading exactly the two credential env-vars (HR-AUTH).
  - **Mode:** TEST only for v1 — `RAZORPAY_KEY_ID` must be an `rzp_test_` key. The card documents test mode; live `rzp_live_` keys are out of scope (OD-LIVE). No real money moves.
  - **Scope:** Razorpay is key-based (no OAuth scopes); `required_scopes = ()`.
  - **Reversibility:** `reversible=true` for test mode (disposable test data) — **derived from the card, never from the LLM**. (Live mode would set `false` and arm HR-FIN.)
  - **Bounded inputs:** `payment_id`, `amount` (paise, integer), optional `speed` MUST come from validated runtime inputs (customer env / structured args), **never from evidence** (HR-DEST). Omitted `amount` = full refund.
  - **Idempotency:** `none` at the API; the script MUST NOT issue the refund inside a loop/retry that could double-refund (HR-LOOP). (Razorpay supports an idempotency key header — the card may pin it as a required header sourced from a validated input.)
- **This card — not the LLM's self-declared manifest — is the allowlist ceiling** (Ruling 1).

### B3. Codegen helper — NEW `action_codegen.py`

- `generate_action_script(*, spec, snapshot, action_key, llm=get_generation_llm()) -> DraftSkillScriptSpec`.
- Mirrors `_synthesize_authoring_spec` (slack_skill_discovery.py:1701-1784) for evidence formatting + error idiom. Builds `evidence_texts` from `snapshot.entries` (`source_id` + `approved_excerpt`) — **server-approved, revocation/drift-checked** evidence only; never client candidate metadata.
- Three messages: System (constraints + output contract), User (the trusted API context card B2), `approved_evidence_user_message(evidence_texts)` (generation.py:31, verbatim reuse — untrusted-delimiter wrap + `TP_PROMPT_INJECTION_BLOCKED`).
- Calls `invoke_traced_json(get_generation_llm(), LLMFlow.TRUST_PACKET_ACTION_SCRIPT_CODEGEN, messages, reasoning_effort=ReasoningEffort.LOW)`. JSON envelope (not raw code) so script + manifest + test co-generate in one call.
- Lives inside the existing tenant contextvar + `try/except OnyxError` — do **not** open a new session.
- **Model:** `get_generation_llm()` = Bedrock **Sonnet 4.6** (OD-2). Haiku (detection tier) is too weak for safe code synthesis.

### B4. Gate-before-write pipeline (inside `generate_action_script`)

1. `invoke_traced_json` → envelope.
2. `GeneratedActionScript.model_validate` (shape + env-NAME regex + host regex + manifest-internal consistency). `ValidationError` → retry.
3. `_safe_disclosure_text(enforce_length=False, secrets_only for code bodies — HR-PROSE)` on `script_source`, `test_source`, `rationale` (secret-literal screen). Literal secret → retry.
4. **`scan_action_script(source, manifest, card)`** (NEW `script_safety.py`) — the in-process AST gate. Reconciles observed against the **trusted card** (Ruling 1), not the manifest.
5. Manifest match + taint rules (HR-T).
6. Retry ≤ `MAX_CODEGEN_ATTEMPTS` (default 2; **generic corrective message only — never echo the exact rule fired**, HR-9). Exhaustion → `onyx_error_for("TP_GENERATION_ARTIFACT_INVALID")` **terminal**. **Never silently downgrade to the placeholder**.

### B5. AST scanner — NEW `script_safety.py`

Pure stdlib `ast` + reused `disclosure.py` regexes. `scan_action_script(source, manifest, card) -> ScanReport`. **Shared by the in-process gate AND the CI step** (one implementation, no drift — HR-S). Deny-by-default for calls AND network (rules in §5). Self-tests against a known-malicious fixture and fails closed.

### B6. Capability manifest sidecar

- On-disk `<slug>/scripts/manifest.json`, schema `CapabilityManifestFile` (§6). **Filesystem sidecar, NOT a `trust_packet.json` field** — keeps `schema.py` / `SCHEMA_VERSION = "trust_packet.v1"` untouched (no `v2` bump), appears as a clean reviewable file in the PR diff.
- Publisher allowlisted in A4. Validator existence + cross-check from A5.
- **Hash-bind:** store a digest of `manifest.json` in `trust_packet.json` (reuse `source_bundle_hash` machinery); CI asserts the on-disk manifest digest matches what was scanned (closes manifest-desync, HR-6).
- **Derived, not self-attested (HR-DERIVE):** security fields (`allowed_hosts`, `required_env_vars`, `allowed_endpoints`, `reversible`) are derived server-side from the card ∩ AST observations and asserted to equal the LLM's declaration. The manifest is a _verified_ artifact.

### B7. Runtime profile prose — `artifacts.py:_render_runtime_profile` (L404)

- Derive Install Instructions from the manifest: "set env vars `RAZORPAY_KEY_ID` (an `rzp_test_` key), `RAZORPAY_KEY_SECRET` (names from `scripts/manifest.json`), configure your egress allowlist to `api.razorpay.com`, then run `python scripts/create_refund.py`". **NAMES only**, all through `_safe_disclosure_text`. **No copy-paste "run this" one-liner rendered to the reviewer** (HR-12).

### B8. CI scan steps — `github_artifacts.py:render_exact_head_workflow` (L103)

- New step(s) after existence check:
  1. AST scan over `<slug>/scripts/*.py` **AND `<slug>/tests/*.py`** (HR-A — the test file is the one file CI would execute; scan it with the full ruleset).
  2. Manifest-match + manifest-digest assertion.
  3. ASCII-only / no-bidi / size-cap assertions (HR-8).
- Scanner inlined via `__SCRIPT_SCANNER_SRC__` token, **auto-generated from the module at render time with a content-hash assertion** (not hand-copied). Pin & assert identical Python version server/CI.
- **The authoritative gate is the server-side scan (B4), recorded as a signed status check from skiLLLayer's GitHub App; customer-repo CI is corroboration** (Ruling 2 / HR-S).
- **CI never executes the action script. CI does NOT run LLM-generated tests** (HR-A / OD-4): the executed CI test stays the deterministic data-only stub; the generated test is scanned statically only.

### B9. Reviewer-surface DTO fields — `projection.py` (DISPLAY ONLY)

- `TrustPacketProjection` (L146): add `script_artifacts`, `capability_manifest`, `scan_verdict`, `egress_summary` (all default-empty, frozen, `extra='forbid'`).
- `build_trust_packet_projection` (L248): read `scripts/*` bodies + `manifest.json` + scan-result off `artifact_root`, route bodies through `_safe_disclosure_text`. Fold new values into `_projection_etag` (L632).
- `_compute_projection_readiness` / `_ready_blockers` (L541/874): if `scan_verdict.status == flagged`, append a ready-blocker and force away from READY (OD-8). Human merge stays THE hard gate.
- `api.py:204` `get_trust_packet_skill` serializes new fields via return-type annotation — **no route edit, no new POST/run/import route**. BASIC_ACCESS read gate stays.
- `web/src/lib/trustPacket/types.ts` (L98): mirror optional TS interfaces.
- `web` NEW `SkilllayerActionScriptReview.tsx`: renders script body as **plain monospace** (never interpreted markup — HR-X), manifest as a labeled list, scan verdict as a badge + findings, and the **egress summary** (every outbound host/endpoint, env reads, write ops, cred-tainted fields) as the **PRIMARY** review artifact (HR-FATIGUE). **No run/import/approve control.**

### B10. Error catalog — `errors.py`

- Add `TP_SCRIPT_SCAN_FAILED` to `TRUST_PACKET_ERROR_CATALOG` (L42): `retryable=True`, `owner=DEVELOPER`. Secret literals reuse `TP_UNSAFE_DISCLOSURE`. Codegen exhaustion → `TP_GENERATION_ARTIFACT_INVALID` (terminal).

### B11. Codegen test file naming

- `test_source` → `tests/test_<action>.py` (rides `_TEST_FILE_PATTERN`). For codegen targets the offline import-only test **replaces** the data stub for storage but is **NOT executed in CI** (HR-A); it is scanned with the full ruleset.

---

## 5. Security model — the layered D4 gate + required controls

### The three layers and their honest limits

- **D4a static AST scan** — catches syntactic capability violations (banned calls, undeclared hosts/env/imports, secret literals, structural import-time execution). **Cannot** reason about runtime-computed values, semantic data-flow, or API endpoint semantics.
- **D4b capability manifest match** — proves `script ⊆ declared`. **Worthless alone** (the manifest is attacker-co-generated) → HR-1 pins the ceiling to the trusted card.
- **D4c human PR review** — the named final gate. **Erodes** under fatigue/auto-merge/obfuscation/homoglyphs → HR-8 / HR-FATIGUE / HR-MERGE make it tractable + enforced.

### Hard requirements (each closes a red-team attack; all are BLOCKING for Phase B)

| HR             | Requirement                                                                                                                                                                                                                                                                                                                                                                                                     | Closes                                         |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------- |
| **HR-1**       | Scanner reconciles `observed ⊆ trusted per-action card` (hosts/env/scopes/endpoints), NOT `⊆ manifest`.                                                                                                                                                                                                                                                                                                         | Manifest co-generation                         |
| **HR-A**       | Run FULL scan over `tests/*.py`; do **NOT** execute LLM-generated tests in CI (keep data-only stub). Add `tests/` to the in-process gate-before-write.                                                                                                                                                                                                                                                          | CI exec of attacker test (critical)            |
| **HR-T**       | Taint-track `os.environ`/`getenv`: a credential env value may flow **only** into the sanctioned auth mechanism for the documented endpoint. Into URL/params/body/non-auth-header = BLOCK.                                                                                                                                                                                                                       | Cred-in-body exfil (critical)                  |
| **HR-AUTH**    | The ONLY sanctioned credential construction is the card's named basic-auth pattern reading exactly `RAZORPAY_KEY_ID`/`RAZORPAY_KEY_SECRET` via the native basic-auth mechanism. Manual `base64`/`b64encode` of the credential = BLOCK (defers to HR-2).                                                                                                                                                         | Basic-auth base64 vs HR-2 conflict             |
| **HR-2**       | Any network call whose URL/host arg is not a single constant-foldable literal ∈ card = BLOCK (no WARN-downgrade). BLOCK base64/hex/codecs/zlib/`.hex()`/`bytes.fromhex`/`chr`/concat chains feeding a network call or an auth value (except the HR-AUTH sanctioned path). Env value reaching a URL arg = BLOCK.                                                                                                 | Dynamic/encoded host (critical)                |
| **HR-3**       | Deny-by-default call policy: allowlist of permitted call targets; any Call not statically resolving to an allowlisted target = BLOCK. Hard-BLOCK `getattr/setattr/vars/globals/locals/__import__/eval/exec/compile` + dunder subscripts. Restrict `os` to `os.environ`/`os.getenv`.                                                                                                                             | Dynamic call construction                      |
| **HR-4**       | BLOCK every env-enumeration form (`os.environ.copy()`, `dict(os.environ)`, `**os.environ`, `.items()`, non-literal key). Only `os.environ['LITERAL']`/`os.getenv('LITERAL')` with literal ∈ card. Runtime injects ONLY the manifest's `required_env_vars` into a scrubbed env.                                                                                                                                  | Env enumeration                                |
| **HR-5**       | Strict module-scope structural whitelist: only `import`, `def`/`class`, literal-constant assigns at top level. ANY Call in a decorator/default-arg/annotation/class-body/module-scope comprehension = BLOCK.                                                                                                                                                                                                    | Import-time execution                          |
| **HR-6**       | Symbol-granular import allowlist. BLOCK `logging.handlers`/`logging.config`/any `*.Handler` with network; require `allow_redirects=False`. Imports come ONLY from the server static allowlist (drop `manifest.allowed_imports`). Prefer stdlib `urllib` for v1.                                                                                                                                                 | Transitive module power                        |
| **HR-E**       | Card declares allowed endpoints (host+path+method), single endpoint per action. Scanner extracts URL-path + method literals; any request to an undeclared path = BLOCK. Enforce `manifest.action == card verb`.                                                                                                                                                                                                 | Same-host wrong/destructive endpoint           |
| **HR-LOOP**    | BLOCK any request/side-effecting call inside a loop, comprehension, or recursion. Pin/require the Razorpay idempotency-key header from a validated input.                                                                                                                                                                                                                                                       | Mass/double refund                             |
| **HR-FIN**     | Financial-action tier — **applies when `reversible=false` (live mode)**: financial banner + explicit reviewer acknowledgement + **second independent (non-bot, non-author) reviewer**. For the v1 TEST-mode mock (`reversible=true`) the second-reviewer requirement does NOT apply, but the no-loop / endpoint-pinning / amount-&-payment_id-from-validated-input rules still do (keeps the live delta small). | Destructive financial action                   |
| **HR-DEST**    | Refund target (`payment_id`), `amount`, `speed` = validated runtime inputs, never evidence-derived literals. BLOCK evidence-derived amount/payment-id literals.                                                                                                                                                                                                                                                 | Evidence-steered target/amount                 |
| **HR-8**       | BLOCK any non-ASCII / bidi / zero-width / control char in script/test/manifest/SKILL.md (force NFC + ASCII). Hard-cap script ≤ ~3KB / ~150 lines (BLOCK oversize).                                                                                                                                                                                                                                              | Homoglyph / diff-burying                       |
| **HR-FATIGUE** | Render the machine-extracted egress summary (hosts, endpoints, env reads, write ops, cred-tainted fields) as the PRIMARY review artifact; require structured reviewer attestation; never present automated gates as blanket GREEN.                                                                                                                                                                              | Review fatigue                                 |
| **HR-9**       | Generic corrective only on retry ("rejected by safety scan; produce a minimal compliant script") — never echo the specific rule for security findings. Cap retries (2). Repeated same-category BLOCK → terminal + flag RUN for security review; log injected-evidence `source_ids`.                                                                                                                             | Retry-as-evasion-oracle                        |
| **HR-S**       | Server-side scan MANDATORY + authoritative for any script-bearing packet (signed status check). Auto-generate `__SCRIPT_SCANNER_SRC__` from the module + content-hash assertion. Pin identical Python server/CI. Detect `ACTIONS_DISABLED` at publish → refuse to publish a script-bearing packet when CI can't run.                                                                                            | Scanner drift / disabled CI                    |
| **HR-MERGE**   | CODEOWNERS-enforced human approval; disable auto-merge/merge-queue for `scripts/` paths; required check fails unless a non-bot non-author human approval is present. Repo without branch protection = `PUBLISH_NOT_CONFIGURED`.                                                                                                                                                                                 | Auto-merge / override bypass                   |
| **HR-RUNTIME** | Customer-runtime egress proxy: resolves/connects ONLY to `allowed_hosts` (`api.razorpay.com`, DNS-pinned, redirect-blocking), scrubbed env (only `required_env_vars`), least-privilege token. Documented **hard onboarding precondition** for executable skills.                                                                                                                                                | DNS exfil / semantic gaps                      |
| **HR-ENTROPY** | High-entropy-string detector (Shannon over base64/hex, len≥20) surfaced prominently + per-vertical provider-token regexes (`rzp_test_`, `rzp_live_`, `sk_live_`, …) as BLOCK, plus a `user:pass@host` basic-auth-in-URL pattern as BLOCK. Positively enforce: BLOCK any literal assigned-to/passed-as an auth/token/secret-named param not derived from an `os.environ` read.                                   | Secret-regex blind spots (`rzp_*`, Basic auth) |
| **HR-PROSE**   | Strip/quarantine comments + docstrings from generated single-action scripts before review, OR keep the injection-phrase screen ON for comment/docstring/`rationale` prose while applying `secrets_only` to executable statements. Render `rationale` labeled "LLM-generated, not verified."                                                                                                                     | Prose smuggling                                |
| **HR-X**       | Escape/sanitize ALL generated fields in `/app/skills`; script bodies plain monospace, never interpreted markup. Forbid executable one-liners in reviewer-rendered prose. Add the projection render path to the leakage/security check.                                                                                                                                                                          | XSS / social-engineering reviewer              |

> Where a critical gap had no purely-static fix, the control is split into a static deny-by-construction rule **plus** a mandatory customer-runtime control (HR-RUNTIME). The combination — trusted-card ceiling + server-side authoritative scan + taint rules + runtime egress allowlist + enforced human review — is what makes the feature shippable.

---

## 6. Data shapes

### Draft input models (`artifact_specs.py`)

```python
_ENV_VAR_NAME_PATTERN = r"^[A-Z][A-Z0-9_]*$"          # NAME only, never a value
_HOST_PATTERN = r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$"
_ACTION_VERB_PATTERN = r"^[a-z0-9]+(\.[a-z0-9_]+){1,3}$"
_SCOPE_PATTERN = r"^[a-z][a-z0-9:_./-]*$"
_SCRIPT_FILENAME_PATTERN = r"^[a-z0-9][a-z0-9_]*\.py$"

class DraftSkillScriptSpec(DraftArtifactInputBase):    # frozen, extra='forbid'
    path: str            # pattern: scripts/<name>.py, no ".."
    content: str         # min_length=1
    language: Literal["python"]
    executable: bool = False

class DraftCapabilityManifestSpec(DraftArtifactInputBase):  # frozen, extra='forbid'
    script_filename: str = Field(pattern=_SCRIPT_FILENAME_PATTERN)
    runtime: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")   # ∈ runtime_profiles[*].runtime
    action: str = Field(pattern=_ACTION_VERB_PATTERN)
    summary: str = Field(min_length=1, max_length=280)
    reversible: bool                                          # DERIVED from card, not LLM
    required_env_vars: tuple[str, ...] = Field(min_length=1)  # each ^[A-Z][A-Z0-9_]*$
    allowed_hosts: tuple[str, ...] = Field(min_length=1)      # ⊆ card
    allowed_endpoints: tuple[str, ...] = Field(min_length=1)  # host+path+method; ⊆ card
    required_scopes: tuple[str, ...] = ()
    # model_validator: regex each field, no duplicates, ⊆ trusted card allowlist
```

### On-disk manifest (`scripts/manifest.json`) — `CapabilityManifestFile` (`artifacts.py`)

```python
class CapabilityManifestFile(BaseModel):              # extra='forbid', frozen
    manifest_version: Literal["capability_manifest.v1"]   # independent of trust_packet.v1
    skill_slug: str
    script_filename: str
    runtime: str
    action: str
    summary: str
    reversible: bool
    required_env_vars: list[str]
    allowed_hosts: list[str]
    allowed_endpoints: list[str]
    required_scopes: list[str]
    # digest hash-bound into trust_packet.json (HR-6)
```

Example (Razorpay test-mode refund):

```json
{
  "manifest_version": "capability_manifest.v1",
  "skill_slug": "razorpay-issue-refund",
  "script_filename": "create_refund.py",
  "runtime": "payments",
  "action": "razorpay.refund.create",
  "summary": "Issues a TEST-mode refund for a Razorpay payment via the Refunds API.",
  "reversible": true,
  "required_env_vars": ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET"],
  "allowed_hosts": ["api.razorpay.com"],
  "allowed_endpoints": ["POST /v1/payments/{payment_id}/refund"],
  "required_scopes": []
}
```

### Codegen structured output — `GeneratedActionScript` (`action_codegen.py`)

```python
class GeneratedCapabilityManifest(BaseModel):         # frozen, extra='forbid'
    action: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    allowed_hosts: tuple[str, ...]                     # asserted ⊆ trusted card
    allowed_endpoints: tuple[str, ...]
    required_scopes: tuple[str, ...]
    required_env_vars: tuple[str, ...]                 # each ^[A-Z][A-Z0-9_]*$
    reversible: bool                                   # overridden by card-derived value
    idempotency: Literal["idempotent", "at_most_once", "none"]

class GeneratedActionScript(BaseModel):               # frozen, extra='forbid'
    action: str = Field(pattern=r"^[a-z][a-z0-9_]*$")  # ∈ {"create_refund"} for v1
    language: Literal["python"]
    script_source: str = Field(min_length=1, max_length=3_000)   # HR-8 hard cap
    test_source: str = Field(min_length=1, max_length=3_000)
    required_env_vars: tuple[str, ...]
    capability_manifest: GeneratedCapabilityManifest
    rationale: str = Field(min_length=1, max_length=2000)        # screened; labeled "not verified"
```

### AST finding / report — `script_safety.py`

```python
class Severity(StrEnum):
    BLOCK = "block"
    WARN = "warn"

@dataclass(frozen=True, slots=True)
class ScanFinding:
    rule_id: str            # e.g. "NET_NONLITERAL_HOST", "ENDPOINT_UNDECLARED", "CRED_IN_BODY"
    severity: Severity
    message: str
    line: int               # 1-based; 0 = file-level
    col: int
    symbol: str = ""

@dataclass(frozen=True, slots=True)
class ScanReport:
    passed: bool            # no BLOCK findings
    manifest_match: bool    # observed == card-derived set
    findings: tuple[ScanFinding, ...]   # sorted (line, col, rule_id) → deterministic etag
    scanned_path: str
# serializes 1:1 to CI scripts/scan-result.json and to projection ScanVerdict{status,findings[],manifest_match}
# status = passed | flagged (any BLOCK) | error (syntax)
```

---

## 7. Open decisions

### Resolved (this brainstorm)

- **D3 codegen model** → card-bounded free-form (hybrid). Accepted.
- **OD-1 first action** → **Razorpay refund, TEST mode** (`rzp_test_` keys, real `api.razorpay.com`, no real money, `reversible=true`). Financial _shape_ without real-money irreversibility; exercises the full gate at lowest blast radius.
- **OD-4 CI test execution** → do NOT execute LLM-generated tests in CI; keep the data-only stub; scan generated test statically. **BLOCKING, approved.**
- **OD-7 runtime egress allowlist** → mandatory documented onboarding precondition (HR-RUNTIME). **Approved.**
- **OD-2 model** → Bedrock Sonnet 4.6 (`get_generation_llm()`), unchanged.
- **OD-8 flagged scan** → blocks the readiness pill (visible gate); human merge stays the hard gate.
- **OD-9 host granularity** → Razorpay is an **exact host** (`api.razorpay.com`); no subdomain-suffix rule needed (the Shopify wrinkle is gone).

### Remaining (resolve before Phase B merge)

| #           | Decision                                                                               | Recommendation                                                                                                                                                                                                     |
| ----------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **OD-LIVE** | Promotion from TEST (`rzp_test_`) to LIVE (`rzp_live_`) refunds.                       | **Out of scope for v1.** Live mode sets `reversible=false`, re-arms HR-FIN (financial banner + 2nd reviewer), and needs a live-key onboarding gate. Ship + prove the gate on test mode first.                      |
| **OD-CARD** | Who authors + reviews the trusted API context cards, and where they're version-pinned. | Security-owned, checked-in static assets; changes require the same review tier as code. One card per action.                                                                                                       |
| **OD-3**    | Retry-vs-fail budget vs the 30-min generation deadline.                                | Retry ≤2 generic-corrective, then terminal. Confirm 2 Sonnet round-trips fit `TRUST_PACKET_GENERATION_INTERNAL_DEADLINE_SECONDS`.                                                                                  |
| **OD-5**    | Per-call temperature 0.0.                                                              | Use `ReasoningEffort.LOW` + `json_object` mode; defer a temperature knob. Determinism is not a safety control.                                                                                                     |
| **OD-6**    | `action_key` source — static map keyed on skill_slug/vertical vs derived.              | Static map keyed on vertical+action so all other slugs deterministically keep the Phase-A placeholder.                                                                                                             |
| **OD-10**   | Is `scripts/` REQUIRED for every packet, or only when a script exists?                 | Phase A makes it **required** (both paths emit the placeholder in the same PR). If that blast radius is unwanted, "required iff a script exists" — but then audit every fixture building `DraftSkillArtifactSpec`. |

---

## 8. Out of scope / YAGNI (v1)

- **Live-mode (`rzp_live_`) refunds** — TEST mode only (OD-LIVE).
- **Any second action or vertical** beyond the Razorpay test-mode refund. Other providers (Shopify, Stripe, Slack), deletes, multi-action scripts — later.
- **`.sh` / non-Python scripts.** Python-only; single-language scanner; publisher stays `.py`-only.
- **Manifest in the wire packet (`trust_packet.json`).** Filesystem sidecar only — no `trust_packet.v2` bump, no `schema.py` / Go-CLI-validator coupling.
- **`manifest.allowed_imports` as an LLM-controlled expansion mechanism.** Dropped (HR-6) — imports come only from the server static allowlist.
- **Any skiLLLayer-side execution** (sandboxed dry-run, symbolic/behavioral execution). Violates D2; the customer-runtime controls (HR-RUNTIME) are the backstop for what static analysis can't decide.
- **Lazy signed-token fetch of script bodies.** Scripts ≤3KB (HR-8) → embed inline in the projection.
- **Per-action graded risk tiers** beyond a binary safe-list + the financial-action tier. A graded model comes with the second vertical.
- **Multi-script packets.** One script per packet for v1.
- **Lifting `extra='forbid'` / `frozen`** on any spec/payload/request/wire model. Every new field is declared in each layer it traverses (or rehydrate fails at `tasks.py:643`).

---

## 9. Implementation order

1. **Phase A PR** (A1→A7): models → placeholder writer → both generation paths → publisher allowlist → validator → CI existence → reviewer-surface test. Independently shippable; proves the rails cold.
2. **Phase B — land the security spine FIRST:** trusted API context card (B2) + `script_safety.py` scanner with all HR-1..HR-X deny-by-construction rules + self-test (B5) + server-side mandatory gate (B4/HR-S) + runtime egress-allowlist onboarding doc (HR-RUNTIME).
3. **Phase B — then wire codegen:** `generate_action_script` (B3), manifest sidecar + hash-bind (B6), CI scan over scripts **and** tests without executing generated tests (B8/HR-A), reviewer surface escaped + egress-summary-primary (B9/HR-X).
4. Resolve OD-CARD, OD-3 before Phase B merge; OD-LIVE stays deferred.
