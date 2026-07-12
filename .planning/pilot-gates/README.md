# Phase 1 Pilot Gate Artifacts

Status: BLOCKED
Updated: 2026-05-22

## Purpose

These artifacts are the source of truth for Phase 1 build-readiness. They prevent later implementation phases from treating the approved GStack SPEC as build-ready while Swish pilot evidence is still absent.

## Artifacts

| Artifact | Purpose |
| --- | --- |
| `/Users/nirmit/Codebases/skiLLLayer_onyx/.planning/pilot-gates/phase-1-build-readiness.md` | Canonical `GATE-01` through `GATE-04` status and Phase 1 exit rule. |
| `/Users/nirmit/Codebases/skiLLLayer_onyx/.planning/pilot-gates/pilot-package-boundary.md` | Written package-boundary rule for the `$1000` pilot. |
| `/Users/nirmit/Codebases/skiLLLayer_onyx/.planning/pilot-gates/source-eval-runtime-record.md` | Source bundle, eval bar, GitHub target, reviewer, and ElevenLabs runtime ownership state. |
| `/Users/nirmit/Codebases/skiLLLayer_onyx/.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md` | T0 gate answers for the approved `send_discount_offer` chat-to-PR authoring plan. |

## Exit Review Commands

Run these commands from `/Users/nirmit/Codebases/skiLLLayer_onyx` before marking Phase 1 complete:

```bash
rg -n "Status: BLOCKED|BLOCKED:" .planning/pilot-gates
rg -n "review complete, not build-ready|blocked on external Swish|not implementation-ready|no V2 implementation is build-ready" .planning/STATE.md .planning/PROJECT.md
rg -n "runtime-specific Skill Folder semantics|skiLLLayer-owned ElevenLabs runtime proof|automatic workflow detection" .planning/pilot-gates
rg -n "T0 RECORDED|IMPLEMENTATION BLOCKED ON ENG GATES|parthgupta812/Skills|forced_tool_id" .planning/pilot-gates/chat-to-pr-t0-authoring-gates.md
```

Expected result while gates are open:

- The first command prints blocked gate states.
- The second command proves project state is not build-ready.
- The third command proves the V1 scope boundaries are recorded.
- The fourth command proves the approved chat-to-PR T0 gates are recorded and still implementation-blocked on engineering gates.

Expected result when Phase 1 is ready to exit:

- The first command prints no blocked gate states.
- The second command prints the updated Phase 2 planning-ready state.
- The third command still prints the V1 scope boundaries.

## Review Rule

If Swish written evidence is not available, stop after committing the blocked records. Do not advance to platform implementation, backend APIs, DB work, Celery work, LLM generation, GitHub publisher work, or reviewer UI work.

For the May 22 `send_discount_offer` chat-to-PR plan, do not advance beyond the T0 record until the follow-on engineering gates prove source intake (`CTP-SRC-01`, `CTP-SRC-02`, `CTP-SRC-03`), authoring permission (`CTP-TOOL-03`, `CTP-TOOL-04`), artifact/runtime spec (`CTP-ART-01`, `CTP-ART-02`, `CTP-ART-06`), publish/projection state (`CTP-FLOW-04`, `CTP-FLOW-05`, `CTP-FLOW-06`), duplicate PR behavior (`CTP-GATE-03`, `CTP-SRC-04`, `CTP-FLOW-04`, `CTP-FLOW-05`), disclosure (`CTP-SRC-05`, `CTP-ART-05`), and reviewed/import verification (`CTP-RUN-01`, `CTP-RUN-02`, `CTP-RUN-03`).
