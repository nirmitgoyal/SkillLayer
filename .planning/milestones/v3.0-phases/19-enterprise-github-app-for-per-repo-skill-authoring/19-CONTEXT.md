# Phase 19: Enterprise GitHub App for Per-Repo Skill Authoring - Context

**Gathered:** 2026-06-14
**Status:** Ready for planning
**Source:** APPROVED `/autoplan` design doc (CEO→Design→Eng→DX, all findings code-verified; survived 1 adversarial review round). This file transcribes the locked decisions — it is NOT a fresh discuss-phase. Do NOT re-litigate.

> **Authoritative source of truth (read before planning/implementing):**
> `~/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-claude-nostalgic-shirley-783534-design-20260613-210319.md`
> — the **"# AUTOPLAN REVIEW"** section (consensus tables, leverage map, architecture dependency map, test diagram, failure-modes registry, the 11 P1 tasks T1–T11, the Decision Audit Trail, and the FINAL GATE result). It lives outside the repo worktree; READ is fine, mutate gstack artifacts via Bash only.

<domain>
## Phase Boundary

**This phase delivers** the auth + distribution layer that lets a named enterprise client install a single SkiLLLayer GitHub App, pick their own private repo, and receive SkiLLLayer-authored skill PRs that land in — and after merge activate from — THAT repo, via a short-lived, scoped, revocable per-installation token. The global PAT (`github_auth.py`) and the hardcoded vendor repo (`parthgupta812/Skills`) are removed from the App write path.

**Approach:** A (Token-Provider Swap), App self-serve V1, **cloud / enterprise-org only**. Per the Final Gate, the eng-review reduced scope to "Option A lean" — PyGithub (already pinned) does App-JWT signing + token exchange; the formal `GitHubTokenProvider` interface + dev-only `PatTokenProvider` were dropped. Mint at the existing tenant-scoped builder.

**The trust/review model is unchanged in spirit but the trust-enforcement CODE is in blast radius:** even with App auth working, merge → reviewed-import → runtime activation is BLOCKED for any non-vendor target by four vendor-target hard-pins. Making those tenant-aware (assert the tenant's own server-configured target) is IN scope and is the single most security-sensitive work (CEO-1 / E-F3 / E-F6). `/app/skills` stays reviewer-only throughout — never an approval / import / runtime-activation / sandbox-push / execution surface.

**Definition of done:** the 7 acceptance criteria in the ROADMAP Phase 19 entry (named client installs → PR in their repo → merge activates from their repo → global PAT gone → security tests green → revoke surfaces clean reconnect → admin-gated + leakage-clean → key env-only in web AND PRIMARY worker).
</domain>

<decisions>
## Implementation Decisions

Each `D-NN` is a locked decision that MUST be honored and SHOULD be referenced by at least one plan's `must_haves` / `truths`. The `(→Tn)` tag maps to the design doc's P1 task list.

### Storage & data model

- **D-01** Install storage is **schema-per-tenant** — a new `backend/onyx/db/github_install.py` + ORM model with **NO `tenant_id` column** (isolation is the Postgres search-path, modelled on `candidate_skills` at `models.py:911`), `unique(account_login)` [+ repo], accessed ONLY via `get_session_with_current_tenant()` and `backend/onyx/db/` helpers (never inline `session.query`). The Alembic migration lands in the **DEFAULT tree `backend/alembic/versions/`** — NOT `alembic_tenants/` (single-tenant prod runs only the default tree; this bug already bit, #197). Use the `/db-migration` skill. (→T1)

### Token source

- **D-02** Installation-token source lives in `github_auth.py`: sign an App JWT (**pyjwt RS256** from App ID + `.pem` env; `iat` backdated ~60s, `exp` ≤10min per GitHub clock-skew) → exchange `installation_id` → installation access token via **PyGithub**. Expose a **FRESH-token callable** (NOT a once-captured string — App tokens expire ~1h), **mint-on-demand, NO persisted cache**. (→T2)
- **D-13** The App private key is held only inside the auth object, is **env-only, never logged**, and must be present in **BOTH the web process AND the PRIMARY Celery worker** (Heroku frontend/backend split; mint runs on the PRIMARY queue). (→T2, T11)
- **D-14** **Drop the in-memory token cache for V1** — mint-on-demand only; the only stored long-lived secret is the App `.pem`. (mechanical SIMPLIFY; one customer, low volume; long-lived Celery cache risks stale/wrong-tenant token.) (→T2)

### Publisher generalization & trust boundary

- **D-03** Generalize the publisher: thread a resolved tenant `GitHubRepoTarget` through `_configured_github_publish_dependencies` + `_PyGitHubTrustPacketClient`; **remove the vendor default-arg at `tasks.py:110`** so a missing target is a **hard error**, not a silent vendor fallback. Route the projection-refresh read site (`api.py:925`) and the publisher read site (`tasks.py:390`) through the seam too. (→T3)
- **D-04** **Tenant-aware trust assertions (THE security boundary):** in `reviewed_import.py:265` & `:276`, `authoring_lifecycle.py:50`, and `auto_pr.py:_target_status_from_run` (+ the `auto_pr.py:152` OPENED-state gate), assert `target == the tenant's SERVER install-row target` — resolved **server-side from the install row**, NEVER a client- or projection-supplied value (else tenant A targets tenant B's repo). Preserve the server-verified-evidence guarantee. (→T4)

### Failure handling & reconcile

- **D-06** **Kill the `(None,None)` silent swallow** at `tasks.py:389`: narrow the except to genuine missing-env only; mint/lookup failure raises a **typed `OnyxError` → reconnect state** (a revoked App / malformed `.pem` must NOT look "unconfigured"). (→T6)
- **D-07** **Reconcile re-mint:** the reconcile cycle detects `PENDING_PR` with a retryable publish state → `enqueue_trust_packet_republish` with backoff + a **WARNING/metric** (a revoked App alerts, never wedges the backlog; the orphan sweep needs a NULL run and never fires here). (→T7)

### CSRF & routes

- **D-08** **CSRF state hardening:** signed `state = {tenant, user_id, jti, iat, exp}` with short exp; **burn `jti` in Redis with TTL** (replay defense); validate tenant via `is_valid_schema_name`; raise `CSRF_FAILURE`. The GitHub setup redirect carries NO Onyx auth context, so the signed state is the tenant+user binding. (→T8)
- **D-09** **Install routes + error codes:** freeze `GET /trust-packet/github/install` + `/callback`; add `TP_GITHUB_INSTALL_WRONG_ORG`, `_NO_ADMIN_RIGHTS`, `_NO_REPOS_GRANTED`, `_OAUTH_STATE_MISMATCH`; state-mismatch maps to `CSRF_FAILURE`, **never a bare 500**. Raise `OnyxError`, never `HTTPException`. (→T9)

### UI & RBAC (taste decisions resolved at Final Gate)

- **D-10 (= design D-A)** The Connect UI lives on a **NEW admin route `/admin/skills/github`**; `/app/skills` shows **read-only "Connected to org/repo" status only** + a "Manage in admin" link (it is a reviewer surface, never an action/approval surface). See UI-SPEC.md for the full contract. (→T10)
- **D-11 (= design D-B)** Gate the Connect + repo-picker routes with `require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)` — **deliberately stricter** than the module's curator-gated review routes (`current_curator_or_admin_user`, used at `api.py:559/599/714/736`); **document why** (Connect/repo-config is org-infrastructure). (→T9, T10)

### Ops & docs

- **D-12** **Ops + dev runbook** `deployment/heroku/github-app-runbook.md` (3 perms, callback URL, `.pem` newline-escaping, `heroku config:set … -a <frontend>` AND `-a <worker>` two-process gotcha, local `.env`). Update the `TP_GITHUB_PUBLISH_NOT_CONFIGURED` fix-text (`errors.py:487`) to name `GITHUB_APP_ID` / `GITHUB_APP_PRIVATE_KEY` "on the worker, not just web" (it currently names the RETIRED `TRUST_PACKET_GITHUB_TOKEN`); add `TP_GITHUB_APP_KEY_INVALID` for an unparseable `.pem` (log the var NAME, never the value); local App-loopback section; repoint `DOCS_URL`; add secrets to deploy artifacts + `.env.example`. (→T11)

### Security-tests-first (the mandate)

- **D-05** **Security tests are written FIRST (T5 before T1–T4 land).** Coverage: tenant A cannot mint/use tenant B's installation; `reviewed_import` **REJECT(tenant B target)** + **ACCEPT(own target, rewrite)**; no-secret-in-logs caplog asserts no `-----BEGIN` / `ghs_` / `eyJ` across mint + publish-error paths; scope minimization (`contents:write`, `pull_requests:write`, `metadata:read`); CSRF forged / expired / replay. Use the `/scoped-tests` skill (run the unit dir matching what changed). (→T5)

### Pre-code gates (BLOCK build — represent as a Wave-0 BLOCKING gate, `autonomous: false`)

- **D-15 (Gate G1)** Before any T2 token code: secure IN WRITING (1) the exact private repo (owner/name), (2) who has admin rights to click Install AND approve the scope, (3) the security team's reaction to the exact `contents:write` + `pull_requests:write` scope. The #1 way these deals die is a last-mile scope refusal — surface it now. This is a human/customer action, not code.
- **D-16 (Gate G2)** Before T2: engineering first-proof (~one afternoon, zero product code) — register a dev App, run App-JWT → installation-token → open a draft PR against a throwaway private repo (~30-line script). Proves the riskiest unknown (the `contents:write` token dance opens a PR in a repo you don't own).

### Claude's Discretion

- Branch/path convention inside the customer repo (publisher already derives branch keys) — confirm whether clients want a dedicated `skills/` path; default to the existing publisher convention. [informational]
- Exact ORM column types / index names for `github_install` (follow `candidate_skills` conventions). [informational]
- Internal module/function names within `github_auth.py` for the mint path. [informational]
  </decisions>

<canonical_refs>

## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Design (authoritative)

- `~/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-claude-nostalgic-shirley-783534-design-20260613-210319.md` — the full design + "# AUTOPLAN REVIEW" (leverage map, architecture dependency map, test diagram, failure-modes registry, 11 P1 tasks, Decision Audit Trail, FINAL GATE). **The single source of truth.**
- `.planning/ROADMAP.md` (Phase 19 entry) — outcome, G1/G2 gates, T1–T11 deliverables, D-A/D-B, 7 acceptance criteria.
- `.planning/REQUIREMENTS.md` (GHAPP-01…GHAPP-07) — phase requirement IDs every plan must cover.
- `.planning/phases/19-…/19-UI-SPEC.md` — the Connect/Reconnect UI design contract (T10).

### Backend integration points (current code — verify line refs may have drifted)

- `backend/onyx/skills/trust_packet/github_auth.py` — today an env reader for the global PAT; becomes the App-JWT → installation-token source (T2).
- `backend/onyx/skills/trust_packet/github_publisher.py` — draft-PR create/update, branch keys, safe-URL, stale/permission/rate states (reuse; T3).
- `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py` — mint site ~`:385`; default-arg vendor target `:110`; deps assembly `:394`; `(None,None)` swallow ~`:389`; publish path `:110`/`:696`; PRIMARY queue `:409`; exc_info log sites `:357`/`:397` (T2, T3, T6, T9-logging).
- `backend/onyx/skills/trust_packet/reviewed_import.py` — target assertions at `:265` & `:276` (`TP_REVIEWED_IMPORT_BLOCKED`) (T4).
- `backend/onyx/skills/trust_packet/authoring_lifecycle.py` — `AUTHORING_GITHUB_TARGET = V2_AUTHORING_GITHUB_TARGET` at `:50` (T4).
- `backend/onyx/skills/trust_packet/auto_pr.py` — `_target_status_from_run` + OPENED-state gate `:152`; reconcile loop reads projection only, never re-mints (T4, T7).
- projection-refresh read site `api.py:925`; curator-gated review routes `api.py:559/599/714/736` (RBAC contrast for D-11).
- `backend/onyx/db/models.py:911` (`candidate_skills`) — the schema-per-tenant model to mirror (T1).
- `backend/onyx/error_handling/error_codes.py` + `errors.py:487` (`TP_GITHUB_PUBLISH_NOT_CONFIGURED` retired-var fix-text) — add `TP_GITHUB_*` codes (T9, T11). Raise `OnyxError`, never `HTTPException`.
- `get_session_with_current_tenant()` (multi-tenant session helper); `is_valid_schema_name` (tenant validation for CSRF).

### Frontend integration points

- `/app/skills` shell (`AppSidebar.tsx`; in PROTECTED_PATH_GLOBS) — status-only here (D-10).
- New admin route `/admin/skills/github` (D-10, D-11).
- Opal icon set `web/lib/opal/src/icons` — add `SvgGithub` (legacy `web/src/components/icons/icons.tsx` is forbidden by `web/CLAUDE.md`).
- `CandidateBanner.tsx` — role/live-region pattern to mirror for the Reconnect banner + a11y.
- Leakage guard `web/scripts/check-skilllayer-leakage.mjs` → `cd web && npm run brand:leakage:check` (acceptance gate for any chrome/sidebar/`/app/skills` touch).

### Project guardrails

- `CLAUDE.md` (root) + `backend/CLAUDE.md` (SkiLLLayer/Trust-Packet guardrails) + `backend/onyx/db/CLAUDE.md` + `backend/onyx/connectors/CLAUDE.md` (encrypted creds, never log).
  </canonical_refs>

<specifics>
## Specific Ideas

### Deps (already pinned — design body lines 154/224 are WRONG)

`pyjwt`, `cryptography`, `pygithub` are ALREADY pinned. NOT new dependencies. All four review phases corrected this.

### App registration (one-time ops artifact)

One GitHub App (Cloud), permissions `contents: write`, `pull_requests: write`, `metadata: read`; setup/callback redirect → the Onyx `/callback` route. Marketplace listing optional, not required for V1.

### Test diagram (new codepaths → coverage; all MISSING unless noted)

mint success / mint fail→typed OnyxError / **tenant A mint-or-use of tenant B install (TOP GAP)** / no-secret-in-logs (token/JWT/PEM) / scope-minimization / CSRF valid / forged / expired / replay(needs jti) / callback wrong-tenant / repo un-granted / revoked-install reconcile recovery / `reviewed_import` tenant-target ACCEPT(own, rewrite) / **`reviewed_import` tenant-target REJECT(tenant B repo) — CRITICAL, build**.

### Architecture dependency map (verified)

```
secret env (GITHUB_APP_ID, GITHUB_APP_PRIVATE_KEY) — web AND PRIMARY Celery worker
  → token source (github_auth.py): App JWT (pyjwt RS256) → installation token (PyGithub), mint-on-demand NO cache  [T2,D-02]
  → install storage db/github_install.py: schema-per-tenant, NO tenant_id col                                       [T1,D-01]
  → _PyGitHubTrustPacketClient (tasks.py:110, default target=VENDOR → remove)                                        [T3,D-03]
  → reviewed_import.py:265/276 + authoring_lifecycle.py:50 + auto_pr._target_status_from_run: assert SERVER target   [T4,D-04]
  → reconcile_candidate (auto_pr.py): reads projection only, never re-mints → re-mint on retryable PENDING_PR        [T7,D-07]
```

</specifics>

<scope_fence>

## Scope Fence (V2 / out of scope — do NOT build)

- Webhooks (instant revoke / repo-change detection) — V1 uses reconcile-on-use.
- Installs admin surface on `/app/skills` (list / revoke / re-scope) — one install needs no management UI.
- Per-skill repo targeting — one-repo-per-tenant for V1 (read path already supports per-row; lock re-selection out of V1).
- **Personal-account installs — CUT from V1** (enterprise/org demand only; generalizes free later).
- Self-hosted Enterprise Server token-source provider — leave the seam declared, not built.
- Persisted token cache — mint-on-demand only.
- The formal `GitHubTokenProvider` interface + dev-only `PatTokenProvider` — dropped at the Option-A scope reduction.
- Broader `reviewed_import` single-skill/single-runtime generalization beyond the tenant-target assertion.
- Any change to the review model — GitHub PR review remains the source of truth; `/app/skills` reviewer-only.
  </scope_fence>

<deferred>
## Deferred Ideas / Rejected Alternatives (informational — not gate-tracked)

- **PAT-first** (customer fine-grained PAT) and **Concierge install** — proposed at the CEO premise gate as faster N=1 paths; **user REJECTED at the premise gate (D2)** and held "Approach A as written" (App self-serve V1) with customer context the models lack. Do not revisit.
- Approach B (full install platform: webhooks + admin UI + per-skill targeting) and Approach C (auth-broker service) — additive behind the seam; deferred.
- Repo `skills/` path convention — confirm with client later.
  </deferred>

---

_Phase: 19-enterprise-github-app-for-per-repo-skill-authoring_
_Context transcribed 2026-06-14 from the APPROVED /autoplan design doc (not a fresh discuss-phase)._
