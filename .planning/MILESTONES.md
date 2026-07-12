# Milestones

Shipped milestones for the skiLLLayer Trust Packet Platform. Newest first.

---

## v3.0 — Auto Skill Suggestions

**Shipped:** 2026-06-22 (merged to `main`; 167 commits, 631 files, 51,421 insertions)
**Phases:** 11–19 | **Archived:** 2026-06-22
**Archive:** [milestones/v3.0-ROADMAP.md](milestones/v3.0-ROADMAP.md) · [milestones/v3.0-REQUIREMENTS.md](milestones/v3.0-REQUIREMENTS.md)

**Delivered:** The system mines server-approved indexed evidence per tenant on an hourly schedule, clusters it into candidate skills, opens draft GitHub PRs via the Anthropic skill-creator pattern, and surfaces them on a read-only reviewer screen in `/app/skills` — approval stays in GitHub, runtime activation stays locked. Phase 19 adds the Enterprise GitHub App so skill PRs land in each tenant's own private repo via a scoped, revocable per-installation token.

**Key accomplishments:**

1. **Multi-source detection + clustering** — extended `slack_skill_discovery` to mine server-approved indexed evidence only; stable `cluster_hash` per cluster (Phases 11–12, PRs #176–#177).
2. **Auto-PR state machine + confidence gate** — `DETECTED → PENDING_GENERATION → PENDING_PR → OPENED`; deterministic `evidence_strength` gate; same-slug candidate retention prune (Phase 13, PRs #179, #258).
3. **Candidate reviewer screen** — `/app/skills/candidates/[id]` with all 10 status states, "View draft PR" (OPENED only), STALE banner, first-run trust scaffolding; catalog compose read-path + version reconcile (Phases 14–15, PRs #180–#181, #248).
4. **Source-cite popover + dismiss taxonomy** — HMAC signed-token preview (24h TTL, scoped); 6-reason structured dismiss enum; 5-second undo; DB persistence (Phase 15, PR #181).
5. **Drift detection + dedup PR** — daily scoped re-detection per merged skill; Jaccard >= 0.7 suppression; `DRIFT_DETECTED` state entry (Phase 18, PR #186).
6. **Enterprise GitHub App** — per-tenant `GitHubInstall` ORM (schema-per-tenant); App-JWT RS256 mint → scoped installation token; global PAT + vendor repo removed; tenant-aware trust assertions server-side; CSRF state token (Redis jti burn); admin Connect UI at `/admin/skills/github` (FULL_ADMIN); dual-process ops runbook (Phase 19, 7 plans).

**Known at close:**

- Phases 11–18 executed without formal GSD planning dirs — accomplishments reconstructed from git/PR history.
- Requirements left "Pending" in REQUIREMENTS.md despite shipping — acknowledged at close.
- Known deferred items: 3 (REVIEW-04 playground, FEEDBACK-03 LLM loop, Phase 16 full impl).

**Deferred to v4.0:** Phase 16 playground, FEEDBACK-03 LLM feedback loop, D4.1 agent-code mining, D4.6 Slack-DM cite loop.

---

## v2.0 — V2 Chat-to-PR + Brand

**Shipped:** 2026-06 (merged to `main` via PRs #94, #95, #97, #107, #109)
**Phases:** 1–10 | **Archived:** 2026-06-09 (scoped close — no git tag, no branch merge)
**Archive:** [milestones/v2.0-ROADMAP.md](milestones/v2.0-ROADMAP.md) · [milestones/v2.0-REQUIREMENTS.md](milestones/v2.0-REQUIREMENTS.md)

**Delivered:** Authorized operators can turn approved Slack campaign evidence into GitHub-reviewed draft Skill-Folder PRs from the existing Onyx home chat, with runtime use locked until server-verified review/import evidence exists — wrapped in first-party SkillLayer branding.

**Key accomplishments** (reconstructed from merged PRs; phase `SUMMARY.md` files were never written):

1. **Chat-to-PR authoring path** — home chat routes skill-authoring intent through a narrow, permission-gated `TrustPacketAuthoringTool` instead of widening central chat models (Phases 1–4).
2. **Typed state + run-aware generation** — reuses trust-packet source-snapshot / generation-run / publisher / projection state to enqueue generation and publish/update draft PRs; `/app/skills` projects read-only status (Phase 5, #94).
3. **Reviewed/import runtime lock** — server verifies review/import evidence before any runtime use; cross-service contract tests + Playwright runtime-lock coverage for `send_discount_offer` (Phase 6, #95).
4. **Explicit Slack source-bundle intake** — accepts only approved `#marketing` message IDs/permalinks or approved bundle IDs; fails closed on unbounded input (Phase 3).
5. **Admin panel UI restriction** — sidebar reduced to the SkillLayer-relevant tabs (Phase 7, #97).
6. **SkillLayer brand foundation + theme + demo QA** — centralized brand defaults/assets/override precedence and logo derivatives, theme & primary chrome, asset-drift + leakage checks, Playwright smoke/visual evidence, confused-user demo gate (Phases 8–10, #107, #109).

**Known at close:**

- Phase-6 _live_ backend-integration verification was last noted pending a worktree-backed API server (2026-05-24 STATE). Code shipped via #95; treat as a verification loose end to confirm, not a code gap.
- Phase `SUMMARY.md` files were never produced (phases 1–6 have only `CONTEXT.md`; 7–10 add `PLAN`). Accomplishments above are reconstructed from git/PR history.

**Deferred (carried forward):** broad Slack/workflow mining, multi-skill catalog, new `/app/skills` authoring surface — see PROJECT.md / STATE.md Deferred Items. (The Auto Skill Suggestions milestone revisits the `/app/skills` surface deliberately.)

---
