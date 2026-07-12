# skiLLLayer Trust Packet Platform

## What This Is

skiLLLayer is a trust-packet platform built on top of Onyx. It lets authorized operators compile approved evidence into GitHub-reviewed Skill Folder PRs — and now automatically mines per-tenant indexed evidence on a schedule, clusters it into candidate skills, and surfaces them for reviewer approval via the Anthropic skill-creator pattern. Runtime import is locked until server-verified review/import evidence exists. Each tenant's skills live in their own GitHub repo via a scoped, revocable per-installation token from the Enterprise GitHub App.

## Core Value

Authorized operators compile approved evidence into GitHub-reviewed trust-packet skill PRs, with runtime use locked until server-verified review/import evidence exists.

## Current State

**v3.0 — Auto Skill Suggestions: ✅ SHIPPED 2026-06-22** (Phases 11–19, 167 commits, archived 2026-06-22). End-to-end automated skill discovery pipeline is live: per-tenant hourly detection → clustering → confidence gate → draft GitHub PR → reviewer screen in `/app/skills`. Enterprise GitHub App (Phase 19) routes skill PRs to each tenant's own private repo via App-JWT scoped tokens. Global PAT and vendor repo removed.

**Next milestone — v4.0 (planning not started):** carry-forward from v3.0 deferred items (playground full impl, LLM feedback loop activation) + new scope TBD.

## Requirements

### Validated

- ✓ GitHub PR review remains the approval source of truth for generated Skill Folders — v2.0
- ✓ `/app/skills` remains a read-only surface (extended in v3.0 to host read-only candidate-review; approval still stays in GitHub) — v2.0 / v3.0
- ✓ Existing trust-packet source snapshots, generation runs, artifact writing, GitHub publishing, and projection surfaces are the preferred implementation leverage — v2.0
- ✓ Runtime `SKILL.md` must remain citation-free and agent-agnostic — v2.0
- ✓ T0/source-bundle gates finalized before generation can create snapshots, runs, branches, PRs, or runtime artifacts — v2.0
- ✓ Draft artifact writer generalized behind a typed skill/runtime artifact spec — v2.0
- ✓ Slack source intake accepts only explicit approved message IDs/permalinks or approved bundle IDs — v2.0
- ✓ Home chat routes skill-authoring requests through a narrow, permission-gated `TrustPacketAuthoringTool` — v2.0
- ✓ Typed authoring state reuses existing source snapshot, generation run, GitHub publisher, and projection paths — v2.0
- ✓ Runtime import, install, activation, sandbox push locked until server-verified review/import evidence exists — v2.0
- ✓ Contract tests cover cross-service path from chat intent through source intake, artifact writing, publish/projection, and runtime lock — v2.0
- ✓ Multi-source detection + clustering on server-approved indexed evidence (extends `slack_skill_discovery`) — v3.0
- ✓ Hourly per-tenant Celery beat scheduling + multi-tenancy isolation end-to-end — v3.0
- ✓ Auto-PR state machine `DETECTED → PENDING_GENERATION → PENDING_PR → OPENED` + confidence gate — v3.0
- ✓ D4.3 reviewer UX: candidate-review screen + source-cite popover (signed-token, HMAC 24h TTL) — v3.0
- ✓ D4.5 structured dismiss-reason taxonomy (6-reason enum, 5s undo, DB persistence) — v3.0
- ✓ D4.4 drift detection on merged skills → new draft PR (Jaccard dedup guard) — v3.0
- ✓ Enterprise GitHub App: per-tenant install, App-JWT scoped tokens, tenant-aware trust assertions, CSRF protection, admin Connect UI, dual-process ops runbook — v3.0

### Active (v4.0 — planning not started)

- [ ] REVIEW-04: Read-only playground at `/app/skills/candidates/[id]/play` (pending `local_sandbox_manager` spike)
- [ ] FEEDBACK-03: LLM feedback loop activation — extraction prompt fed prior dismissals (pending prod dismissal data)
- [ ] D4.1: Agent-code-source mining (P3 — revisit after 7-day 3-customer test)
- [ ] D4.6: Slack-DM cite loop (after first 3 customers live + Slack bot permissions)

### Out of Scope

- Broad Slack search, full-channel mining, workflow detection, or automatic skill discovery across unbounded time ranges.
- A new skiLLLayer authoring or approval UI (read-only candidate-review is permitted; approval stays in GitHub).
- Product-specific fields on `SendMessageRequest` or the central chat endpoint.
- Runtime import, install, activation, sandbox push, or agent execution before GitHub review/import verification.
- Treating GitHub reviewer approval as source approval, business approval, or runtime-owner approval.
- D4.2 — Runtime telemetry feedback loop (cut for v3.0).
- Mobile / tablet / full keyboard + SR audit (deferred until after Swish pilot).
- Tenant / workspace context cue (multi-tenant V3.x concern).
- GitHub App webhooks, installs admin surface, per-skill targeting, personal-account installs (Phase 19 V2).

## Context

- Repo: `/Users/nirmit/Codebases/skiLLLayer_onyx`, a downstream Onyx checkout.
- V2 design: `~/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-design-20260522-134624.md`.
- V3 design (Auto Skill Suggestions): `~/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-design-20260609-200044.md` + `HANDOFF-candidate-review.md`.
- V3 Enterprise GitHub App design: `~/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-claude-nostalgic-shirley-783534-design-20260613-210319.md`.
- T0 gate record: `.planning/pilot-gates/chat-to-pr-t0-authoring-gates.md`.

## Constraints

- **Build gate**: Do not start implementation until Phase 1 records a bounded approved Slack source bundle and current role/repo/runtime answers.
- **Approval surface**: GitHub PRs and exact-head checks remain the approval source of truth; chat is only the authoring front door.
- **Source boundary**: Full-channel Slack history, free-form source descriptions, search terms, and unbounded time ranges are not approved source bundles.
- **Permission boundary**: Tool attachment, `allowed_tool_ids`, and `forced_tool_id` are routing controls, not authorization. The authoring service must enforce admin, curator, or dedicated skill-authoring permission before any side effect.
- **State boundary**: Reuse typed trust-packet source snapshot, generation run, publisher, and projection state unless implementation proves a gap.
- **Runtime boundary**: WhatsApp runtime output is review evidence only until reviewed/import verification passes.
- **Onyx backend**: New DB operations belong under `backend/onyx/db` or `backend/ee/onyx/db`; new APIs must not use FastAPI `response_model`; errors must use `OnyxError`.
- **Celery**: Use `@shared_task`; every enqueue needs `expires=`; implement internal deadlines because thread-pool time limits do not work.
- **LLM tracing**: Every extraction, generation, eval, or intent-classification LLM call needs an explicit `LLMFlow` enum value.
- **Frontend**: `/app/skills` stays read-only and follows `web/AGENTS.md`, `DESIGN.md`, and Opal/refresh UI rules.
- **GitHub App**: Install storage schema-per-tenant (NO `tenant_id` col); trust target asserted server-side from install row; App `.pem` env-only in BOTH web process and PRIMARY Celery worker.

## Key Decisions

| Decision                                                                                       | Rationale                                                                                                        | Outcome                    |
| ---------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- | -------------------------- |
| Use existing home chat as the authoring entry point                                            | The GStack design explicitly rejected a new authoring surface for V2                                             | ✓ Accepted                 |
| Add a narrow `TrustPacketAuthoringTool`                                                        | Keeps product-specific fields out of central chat request models                                                 | ✓ Accepted                 |
| Require explicit Slack source bundle input                                                     | Full `#marketing` history is only a corpus, not approved evidence                                                | ✓ Accepted                 |
| Generalize artifact writing through typed specs                                                | `artifacts.py` is currently refund/ElevenLabs-specific; `send_discount_offer` needs WhatsApp without regressions | ✓ Accepted                 |
| Reuse source snapshot, generation, publisher, and projection state                             | Avoids parallel authoring storage and preserves existing trust-packet contracts                                  | ✓ Accepted                 |
| Keep GitHub PR review mandatory                                                                | Chat-created skills must still pass human review before import/runtime use                                       | ✓ Accepted                 |
| Treat WhatsApp runtime as locked until reviewed/import verification                            | Prevents premature agent use or runtime-readiness claims                                                         | ✓ Accepted                 |
| Allow a read-only `/app/skills` candidate-review surface (v3.0)                                | Auto-suggestion needs a reviewer surface; approval still stays in GitHub                                         | ✓ Accepted (v3.0)          |
| Detection inputs are server-approved indexed evidence only                                     | No client-supplied Slack/Notion metadata path — fails closed                                                     | ✓ Accepted (v3.0)          |
| Vertical catalog constrain-the-miner (Approach C)                                              | Deterministic catalog selection + LLM fill + post-parse filter for v1 Suggest Skills                             | ✓ Accepted (v3.0)          |
| Phase 19 D-A: Connect UI on `/admin/skills/github`, `/app/skills` read-only status only        | `/app/skills` is a reviewer surface, never an action/approval surface                                            | ✓ Accepted (v3.0 Phase 19) |
| Phase 19 D-B: Connect/repo-picker gated by `FULL_ADMIN_PANEL_ACCESS`                           | Connect/repo-config is org-infrastructure, stricter than curator-gated review routes                             | ✓ Accepted (v3.0 Phase 19) |
| Enterprise GitHub App V1: cloud/enterprise-org only, no webhooks, no personal-account installs | Scope V1 to proven enterprise demand; generalize to personal later for free                                      | ✓ Accepted (v3.0 Phase 19) |

## Evolution

After each phase:

1. Move completed requirements in `.planning/REQUIREMENTS.md` (or archive) to complete or update status.
2. Update `.planning/STATE.md` with current phase, blockers, and next verification target.
3. Record new product or architecture decisions in this file using the Decision Recording template.
4. Keep implementation readiness honest.

---

_Last updated: 2026-06-22 — v3.0 Auto Skill Suggestions milestone complete and archived._
