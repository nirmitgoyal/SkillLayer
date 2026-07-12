---
status: done
title: Playground Backend Spike and Read-Only Sandbox Route
phase: 16
---

## Objective

*(post-ship)* Spike `local_sandbox_manager` for read-only skill-run; if
feasible, build `/app/skills/candidates/[id]/play` so a reviewer can run the
candidate skill against sample inputs in a read-only, tenant-isolated sandbox.
The playground cannot mutate state, open a PR, or dispatch runtime
credentials.

## Non-goals

- The playground cannot mutate state, open a PR, or dispatch runtime credentials (enforced by sandbox scope).
- Do not add an adopt / side-by-side runtime flow — that is a V2.x / customer-runtime concern.
- Do not proceed past the spike until it confirms `local_sandbox_manager` feasibility for read-only skill-run (not just CLI-agent workspace provisioning). If infeasible, deliver the spike report documenting the minimal backend change needed and stop there.

## Inputs

- `.planning/ROADMAP.md` — "Phase 16: Playground Backend Spike and Read-Only Sandbox Route" section.
- Phase 14/15 candidate review screen (queue tasks 14–15; must be merged first).
- `backend/onyx/server/features/build/sandbox/local/local_sandbox_manager.py` (existing tenant-aware sandbox — spike needed).
- `HANDOFF-candidate-review.md` §12 (playground spec), `playground.png` mockup.
- SPEC D4.3 accepted scope and the rewritten CLAUDE.md reviewer-surface principle.
- Requirements: REVIEW-04 in `.planning/REQUIREMENTS.md`.

## Done

1. A spike report exists confirming or denying `local_sandbox_manager`
   feasibility for read-only skill-run; if not feasible, it documents the
   minimal backend change needed (and the remaining items below are descoped
   to a follow-up task).
2. A reviewer can navigate to `/app/skills/candidates/[id]/play`, enter a JSON
   input, and see the candidate's grounded output with cited evidence
   reasoning (backend run endpoint scoped to `tenant_id + candidate_id`).
3. The playground renders all four output states: empty/ready, running
   (spinner + skeleton), result (verdict + cited reasoning), and error
   (schema/sandbox error naming the cause). "Open playground" / "Back to
   review" navigation is wired from the candidate detail screen.
4. The sandbox run cannot mutate any persistent state, open or update a PR, or
   dispatch any runtime credential — confirmed by a test that attempts each.
5. The sandbox runs under the candidate's tenant context; a reviewer for
   Tenant A cannot trigger a sandbox run scoped to Tenant B.
6. A11y: JSON editor labeled and keyboard-operable; errors announced via
   `aria-live`; preset chips are real buttons.
