# Ponytail Audit — SkiLLLayer custom surface cleanup spec

**Scope:** over-engineering / dead code in SkiLLLayer-custom code only (trust-packet,
`/app/skills` floor, operator dashboard, tenant provisioning). Upstream Onyx left
alone except where a custom call path made it dead. **Out of scope:** correctness
bugs, security, performance — those go to a normal review.

**Method:** an initial repo-wide hunt produced 18 findings; each was then
re-verified against live code by a dedicated checker (exact line numbers re-read,
callers grepped, deadness proven). 3 findings were **rejected** on verification and
6 were **scoped down**. Only the verified residue is below — nothing here is applied.

**Net if all GREEN + YELLOW items land: ~1,200 lines removed, 0 dependencies** (no
dep is removable project-wide; upstream still uses aiohttp/requests/PyGithub).

---

## Summary

| ID       | Surface                 | Tag    | What                                          | Lines | Risk | Status                   |
| -------- | ----------------------- | ------ | --------------------------------------------- | ----: | ---- | ------------------------ |
| F1       | /app/skills floor       | delete | Retire pre-T16 Suggestion components + test   |   354 | low  | 🟢 GREEN                 |
| F2       | trust-packet API        | delete | pilot-outcome endpoints + DTOs (module stays) |   287 | low  | 🟡 scoped                |
| F3       | trust-packet API        | delete | reviewed-import-gate endpoint + verifier stub |   180 | low  | 🟢 GREEN                 |
| F4       | GitHub publish          | native | Unwrap `_PyGitHubTrustPacketClient`           |   166 | med  | 🔴 REJECT — keep         |
| F14      | reviewed-import         | yagni  | Drop one-impl Protocol stubs                  |    48 | med  | 🟡 scoped                |
| F10      | web trustPacket lib     | delete | 2 dead `status.ts` exports + tests            |    42 | low  | 🟡 scoped                |
| F5       | tenant provisioning     | shrink | Dedup `rollback_tenant_provisioning` blocks   |    40 | low  | 🟡 scoped                |
| F7       | trust-packet schemas    | delete | Marker base classes + redundant `model_copy`  |    29 | low  | 🟢 GREEN                 |
| F11      | trust-packet schemas    | shrink | Collapse `_validate_relationships` back-loops |    22 | low  | 🟢 GREEN                 |
| F17      | web lib + floor         | shrink | Toast dedup + flatten `errors.ts`             |    15 | med  | 🟡 scoped                |
| F8       | trust-packet artifacts  | stdlib | `tarfile(filter="data")` (needs py bump)      |    14 | med  | 🟡 scoped                |
| F13      | trust-packet API        | yagni  | Inline `_GitHubProjectionRefreshState` only   |    12 | low  | 🟡 scoped                |
| F12      | trust-packet internals  | delete | Hoist duplicate `_RUNTIME_DISPLAY_NAMES`      |     8 | low  | 🟡 scoped                |
| F16      | /app/skills floor       | native | textarea → `InputTextArea` (radio: keep)      |     6 | med  | 🟡 scoped                |
| F9       | tenant provisioning     | native | Thin file's HTTP imports to httpx             |     2 | med  | 🟡 scoped                |
| F6       | trust-packet drift      | native | `evidence_jaccard`                            |    ~6 | med  | 🔴 REJECT — keep         |
| F13b/F15 | trust-packet            | delete | api.py guards / markdown fencing helpers      |     0 | —    | 🔴 REJECT — keep         |
| F18      | provisioning (UPSTREAM) | yagni  | control-plane fns                             |     0 | med  | ⚪ OUT — gate, don't cut |

🟢 cut as-is · 🟡 cut the scoped-down version below · 🔴 do **not** cut (verifier disproved it) · ⚪ out of ponytail scope

---

## Surface 1 — web `/app/skills` floor

### F1 🟢 delete — retire pre-T16 Suggestion components

Legacy floor, fully replaced by `SkilllayerFloorRow`. Active page renders
`SkilllayerFloor → SkilllayerFloorGroup → SkilllayerFloorRow`; the old components
reference only each other + their test. `SkilllayerFloorRow.tsx:6` literally
comments "retires the old one."

| File                                                                | Change             |
| ------------------------------------------------------------------- | ------------------ |
| `web/src/sections/skilllayer/SkilllayerSuggestionsSection.tsx`      | delete (98 lines)  |
| `web/src/sections/skilllayer/SkilllayerSuggestionRow.tsx`           | delete (102 lines) |
| `web/src/sections/skilllayer/SkilllayerSuggestionsSection.test.tsx` | delete (154 lines) |

**Replacement:** nothing. **Lines:** 354. **Risk:** low (zero real importers).

### F16 🟡 native — textarea primitive (radio stays)

`DismissDialog.tsx:86-92` raw `<textarea>` → `InputTextArea` from
`@/refresh-components/inputs/InputTextArea` (props map 1:1: value/maxLength/onChange).
**Correction:** the `<input type=radio>` at `:68` has **no** primitive — Opal ships
`Checkbox` only, no Radio. Leave the radio.

| File                                                 | Change                                    |
| ---------------------------------------------------- | ----------------------------------------- |
| `web/src/sections/skilllayer/DismissDialog.tsx`      | textarea→`InputTextArea`; radio unchanged |
| `web/src/sections/skilllayer/DismissDialog.test.tsx` | update selector if className shifts       |

**Lines:** ~6. **Risk:** med (user-facing form).

### F17 🟡 shrink — toast dedup + flatten error drill

- `SkilllayerFloor.tsx:266-284` hardcodes an undo-toast whose markup mirrors
  `CandidateDismissToast.tsx`. Extract `UndoToast(message, actionLabel, onAction)`.
  Overstated: the two serve different jobs (catalog-hide vs skill-dismiss) — unify
  only the shell, keep distinct copy.
- `web/src/lib/trustPacket/errors.ts:8-18` nested type-guard chain → optional
  chaining: `const detail = (error as any)?.info?.detail ?? null`.
- **Correction:** the `floorViewModel.ts:32-45` claim is **false** — already
  early-return, not nested. No change.

| File                                              | Change                                   |
| ------------------------------------------------- | ---------------------------------------- |
| `web/src/sections/skilllayer/SkilllayerFloor.tsx` | extract shared `UndoToast`               |
| `web/src/lib/trustPacket/errors.ts`               | flatten guard chain to optional chaining |

**Lines:** ~15. **Risk:** med.

---

## Surface 2 — trust-packet API (`backend/onyx/server/features/trust_packet/api.py`)

### F2 🟡 delete — pilot-outcome endpoints (module stays live)

`POST/GET /skills/{slug}/pilot-outcome` have **zero** web callers
(`pilot-outcome`/`pilotOutcome` absent from `web/src`). Delete the endpoints, their
two DTOs, and the two helpers — **but not** `skills/trust_packet/pilot_outcome.py`:
it exports `validate_pilot_outcome` + `assert_reviewed_import_allowed`, both live via
`db/trust_packet_pilot_outcome.py`.

| File                                                                             | Change                                                                                                                                                                                                                                                              |
| -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `…/trust_packet/api.py`                                                          | del `TrustPacketPilotOutcomeRequest` (162-180), `…Response` (182-202), `record_…` endpoint (948-962), `get_…` endpoint (965-974), `_pilot_outcome_request_to_domain` (1628-1652), `_pilot_outcome_response` (1655-1676); prune now-unused imports (103-107, 53, 55) |
| `backend/tests/unit/onyx/server/features/trust_packet/test_pilot_outcome_api.py` | delete (endpoint-only tests)                                                                                                                                                                                                                                        |
| `backend/tests/integration/tests/skills/test_trust_packet_pilot_outcome_api.py`  | delete                                                                                                                                                                                                                                                              |

**Replacement:** nothing. **Lines:** 287. **Risk:** low.

### F3 🟢 delete — reviewed-import-gate endpoint + fail-closed stub

Phase-6 placeholder. `_FailClosedReviewedImportGitHubVerifier` unconditionally raises
`TP_REVIEWED_IMPORT_BLOCKED` → whole flow is a no-op. No web caller of
`reviewed-import-gate`. The DB model `TrustPacketReviewedImportGate` + its db
functions stay (used by projection overlay) — only the API surface dies.

| File                          | Change                                                                                                                                                                                                                                                        |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `…/trust_packet/api.py`       | del DTOs (204-222), endpoint (977-1001), `_build_verified_reviewed_import_outcome` (1483-1527), `_FailClosedReviewedImportGitHubVerifier` (1530-1542), `_reviewed_import_github_verifier` (1544-1546), `_reviewed_import_gate_response` (1679-1690) + imports |
| `…/test_pilot_outcome_api.py` | drop reviewed-import-gate cases (76, 80-90, 93-141) + import (18)                                                                                                                                                                                             |
| `…/test_trust_packet_api.py`  | drop fail-closed tests + imports (28-35)                                                                                                                                                                                                                      |

**Replacement:** nothing. **Lines:** 180. **Risk:** low.

### F13 🟡 yagni — inline ONE single-use wrapper

**Heavily scoped down.** Only `_GitHubProjectionRefreshState` (153-159) is a true
single-use type wrapper → return a dict at its 4 sites
(1164/1183/1227/1239). **Rejected the rest:** `_candidate_or_404` has 5 call sites
(justified guard), `_load_indexed_evidence` is a documented test seam,
`_enqueue_generation` is a semantic retry closure called twice. Leave them.

| File                    | Change                                                                   |
| ----------------------- | ------------------------------------------------------------------------ |
| `…/trust_packet/api.py` | del `_GitHubProjectionRefreshState`; return literal dicts at the 4 sites |

**Lines:** ~12. **Risk:** low.

---

## Surface 3 — trust-packet GitHub publish

### F4 🔴 REJECT — keep `_PyGitHubTrustPacketClient` + the Protocol seam

**Disproved on execution (2026-06-25).** The wrapper at
`backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py:107-270`
is not over-engineering — it is the **PyGithub→`TrustPacketGitHubClient` adapter
behind a deliberately-tested seam**, plus the only place the lazy installation-token
mint is deferred under `process_`'s OnyxError envelope (D-06).

Why the −166 claim is false:

1. **Net production lines ≈ flat, not −166.** The 5 method bodies _and_ the ~80 lines
   of PyGithub-specific error translation (`_github_publish_error`,
   `_unknown_object_error_name`, `_log_unknown_github_publish_error`,
   `_github_exception_message`) don't vanish on unwrap — they relocate into
   `github_publisher.py`.
2. **The Protocol is the publisher's test seam — the spec missed it.**
   `publish_trust_packet` is a real state machine (lock → actions-enabled →
   open/closed/merged PR → stale-head → create/update → error classification).
   `backend/tests/unit/onyx/skills/trust_packet/test_github_publisher.py` (762 lines,
   **21 `publish_trust_packet(client=…)` call sites**) drives that whole machine through
   a `_FakeGitHubClient` implementing the 5 Protocol methods, injecting
   `GitHubPublishClientError` **at the Protocol boundary** to exercise every error path.
   Making `publish_trust_packet` take a `github.Repository` breaks all 21; restoring them
   means faking PyGithub's `Repository` surface and re-authoring every test to inject
   **raw PyGithub exceptions** — coupling ~700 lines of critical-path tests to PyGithub
   internals, exactly what the Protocol exists to prevent. The task budgeted only the 3
   tests in `test_trust_packet_generation.py`.
3. **Risk up, payoff ≈ 0** on the publish critical path. Same class of finding as
   F6/F15: looks trivial until you read the tests it didn't.

**No change.** (`test_github_app_security.py` is unaffected — it patches
`publish_trust_packet` wholesale, 0 client sites.)

### F15 🔴 REJECT — keep the markdown fencing helpers

`_escape_inline_markdown` / `_safe_code_span` / `_markdown_literal_block`
(`github_artifacts.py:480-508`) are **not** trivial. They compute backtick-run fences
(`max(3, run+1)`) to prevent fence breakout in generated PR bodies — a review-clarity
boundary, with explicit edge-case tests (`test_github_artifacts.py:95-174`). 6/9/2
call sites. **No change.**

---

## Surface 4 — trust-packet schemas & internals

### F7 🟢 delete — marker base classes + redundant `model_copy`

Three marker bases declare only a `ConfigDict` and no fields/validators; two
`model_copy` overrides re-validate work pydantic v2 already does (the
"pydantic skips validation in model_copy" comment is wrong — it doesn't skip).

| File                                         | Change                                                                                   |
| -------------------------------------------- | ---------------------------------------------------------------------------------------- |
| `skills/trust_packet/schema.py`              | del `TrustPacketBase` (22-23); subclasses take `ConfigDict(extra='forbid')` directly     |
| `skills/trust_packet/projection.py`          | del `_ProjectionBase` (82-83); subclasses take `ConfigDict(frozen=True, extra='forbid')` |
| `skills/trust_packet/authoring_lifecycle.py` | del `TrustPacketAuthoringLifecycleBase` (57-58)                                          |
| `skills/trust_packet/artifact_specs.py`      | del `DraftArtifactInputBase.model_copy` override (22-29)                                 |
| `skills/trust_packet/authoring_schema.py`    | del `TrustPacketAuthoringBase.model_copy` override (37-43)                               |

**Lines:** 29. **Risk:** low. (Note: `model_copy` callers are live; removal relies on
native pydantic re-validation — behavior-equivalent.)

### F11 🟢 shrink — collapse `_validate_relationships` back-loops

`schema.py:116-202` runs six edge-walk loops; loops 5-6 (186-200) re-iterate
evidence/claims that loops 1-2 (142-165) already touched. Build bidirectional refs in
the forward pass, validate inline. Both directions already covered by tests.

| File                            | Change                     |
| ------------------------------- | -------------------------- |
| `skills/trust_packet/schema.py` | merge 186-200 into 142-165 |

**Lines:** 22. **Risk:** low.

### F14 🟡 yagni — drop one-impl Protocol stubs

`reviewed_import.py:78-125`. `ReviewedImportGenerationRun` has **zero** implementors;
`ReviewedImportProjectionRow` has one (a test mock). Code accesses both via `getattr`
throughout → the Protocols buy no polymorphism. Replace with concrete/`TypedDict`
types; no external callers.

| File                                     | Change                                                                                                                       |
| ---------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `skills/trust_packet/reviewed_import.py` | del `ReviewedImportGenerationRun`; replace `ReviewedImportProjectionRow` with a concrete type/`TypedDict`; update signatures |

**Lines:** 48. **Risk:** med (signatures thread the module; getattr access stays).

### F12 🟡 delete — hoist duplicate `_RUNTIME_DISPLAY_NAMES`

Identical dict in `artifacts.py:47-50` and `projection.py:69-72`. Define once, import
both. **Correction:** the `_coerce` "duplicate" is **not** one — `business_type_store`
returns an ordered tuple, `floor_suppression` returns a frozenset. Leave them.

| File                                              | Change                                   |
| ------------------------------------------------- | ---------------------------------------- |
| `skills/trust_packet/constants.py` (new/existing) | hold the single `_RUNTIME_DISPLAY_NAMES` |
| `skills/trust_packet/artifacts.py`                | import it; del local (47-50)             |
| `skills/trust_packet/projection.py`               | import it; del local (69-72)             |

**Lines:** 8. **Risk:** low.

### F8 🟡 stdlib — `tarfile.extractall(filter="data")`

`artifact_store.py:107-120` already tries `filter="data"` first, then a manual
fallback for py 3.11.0-3.11.3. Dropping the fallback requires bumping
`requires-python` `>=3.11` → `>=3.11.4`. **Trade, not free** — only take it if dropping
those point releases is acceptable.

| File                                    | Change                                                         |
| --------------------------------------- | -------------------------------------------------------------- |
| `skills/trust_packet/artifact_store.py` | replace 107-120 with one `tar.extractall(dest, filter="data")` |
| `pyproject.toml`                        | `requires-python = ">=3.11.4"`                                 |

**Lines:** 14. **Risk:** med (version floor). Same pattern duplicated in
`snapshot_manager.py:166-180` — fix both or neither.

### F6 🔴 REJECT — keep `evidence_jaccard.py`

Only `jaccard_overlap` (6 lines) is pure set math; `evidence_content_hashes`
validates/normalizes JSONB evidence refs and `is_material_drift` is threshold
orchestration. Inlining just the 6-liner splits a clean extract/compare/orchestrate
module for marginal gain. **No change.**

---

## Surface 5 — web trustPacket lib

### F10 🟡 delete — dead `status.ts` exports

`lifecycleProjectionRuntimeCopy` (173-175) and `runtimeGateLabel` (177-188) are
imported only by `status.test.ts`. **Correction:** `isNonTerminalReadiness` is **not**
dead — it backs `hasNonTerminalSkill()` (live in `SkilllayerSkillsPage.tsx`); leave it
(optionally drop the `export`).

| File                                     | Change                             |
| ---------------------------------------- | ---------------------------------- |
| `web/src/lib/trustPacket/status.ts`      | del the two functions (173-188)    |
| `web/src/lib/trustPacket/status.test.ts` | del their tests (241-257, 323-327) |

**Lines:** 42. **Risk:** low.

> Earlier candidate `suggestionFloor.interfaces.ts` ("collapse one-impl interface")
> was **dropped before this spec** — grep shows 8+ importers; it's a shared types
> module, not over-abstraction.

---

## Surface 6 — operator / tenant provisioning (`backend/ee/onyx/server/tenants/provisioning.py`)

### F5 🟡 shrink — dedup `rollback_tenant_provisioning`

`220-289`. **Overstated as "3 identical blocks":** 2 db-transaction blocks (user
mappings + available-tenant removal) are near-identical; the schema-drop block
differs. Extract `_safe_db_operation(tenant_id, op, ctx)` for the two, land ~25-30
lines (not ~20). 4 callers all wrap in try/except; function never raises →
behavior-neutral.

| File                        | Change                         |
| --------------------------- | ------------------------------ |
| `…/tenants/provisioning.py` | extract helper; 70 → ~28 lines |

**Lines:** ~40. **Risk:** low.

### F9 🟡 native — thin this file's HTTP imports

File imports aiohttp + httpx + requests. Move the aiohttp calls (206, 344) and
`requests.get` (378) to `httpx`. **Deps stay** (aiohttp 7 uses, requests 161,
httpx 56 project-wide). **Correction:** httpx isn't control-plane-only — it also does
HubSpot (329). All-async file, so sync→async is safe.

| File                        | Change                                                        |
| --------------------------- | ------------------------------------------------------------- |
| `…/tenants/provisioning.py` | drop aiohttp (4) + requests (6) imports; 3 call sites → httpx |

**Lines:** 2. **Risk:** med (rewrites live HTTP calls; low payoff — optional).

### F18 ⚪ OUT OF SCOPE — control-plane fns (gate, don't delete)

These are **upstream Onyx EE** functions, not SkiLLLayer-added — deletion is wrong.
This is a correctness/safety note (out of ponytail's remit), surfaced for routing:
`notify_control_plane` is gated; `delete_user_from_control_plane`
(`team_membership_api.py:53`) and `get_tenant_by_domain_from_control_plane`
(`tenant_management_api.py:38`) are called **ungated** → would hit a control plane
that's off by default. Recommend a `CONTROL_PLANE_ENABLED` guard.
Separately, `app_configs.py:297` hardcodes `REQUEST_ACCESS_ADMIN_EMAIL =
"nirmitgoyal.goyal@gmail.com"` (personal email in prod config) — make it env-required.
**Route to a normal review, not this cleanup.**

---

## Recommended execution order

Each lands as its own PR-sized change; run scoped tests after each.

1. **F1** (354) — pure file deletes, zero risk, biggest cut. `cd web && npm test`.
2. **F3** (180) — dead endpoint chain, self-contained.
3. **F2** (287) — dead endpoints; keep the module. Scoped backend tests.
4. ~~**F4** (166) — unwrap PyGithub.~~ **REJECTED on execution** — the wrapper is the PyGithub adapter behind a tested Protocol seam (21 publisher-state tests); unwrap is net-flat lines + couples ~700 test lines to PyGithub. See F4 above.
5. **F7 + F11 + F12** (59) — schema housekeeping, one PR.
6. **F10 + F17 + F16** (63) — web lib/floor tidy, one PR.
7. **F14** (48) — protocol removal; watch the getattr sites.
8. **F5** (40) — provisioning rollback dedup.
9. **F8** (14) — only if py `>=3.11.4` floor is acceptable.
10. **F13, F9** (14) — marginal; bundle or skip.

**Skip:** F6, F15, **F4** (disproved on execution — Protocol test seam). **Route elsewhere:** F18 (security/correctness).

**Realistic total: ~1,030 lines, 0 deps** (was ~1,200 before F4 fell out). Headline
three (F1/F2/F3) = ~820 of it.
