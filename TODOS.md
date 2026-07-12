# TODOS

## Product

### Configure production connector and skill-creation prerequisites

**What:** Enable the production prerequisites needed to complete connector and skill-creation QA on `app.skilllayer.tech`: vector database-backed connector creation, working default model credentials, and scoped Slack plus Notion connector credentials.

**Why:** Authenticated QA can enter the hosted app with `nirmitgoyal.goyal@gmail.com`, but the Web connector returns `501 This feature requires a vector database (DISABLE_VECTOR_DB is set)`, Slack requires a real bot token, and Trust Packet Authoring fails with `Authentication failed: Please check your API key and credentials` for `gpt-4o (openai)`.

**Pros:** Lets QA verify the real hosted connector setup and trust-packet skill-creation flows end to end instead of stopping at environment/configuration boundaries.

**Cons:** Requires production environment changes and a controlled test credential strategy so QA data does not become unmanaged customer data.

**Context:** `/qa` on 2026-05-31 first hit the signup allowlist, then retried with the provided account and reached the authenticated app. Evidence lives in `.gstack/qa-reports/qa-report-app-skilllayer-tech-2026-05-31.md`.

**Effort:** M
**Priority:** P1
**Depends on:** Production vector DB configuration, valid model-provider credentials, and a scoped QA connector credential.

### Create external SkillLayer brand assets after in-app demo kit

**What:** Create external website and slide/deck SkillLayer brand assets after the in-app demo kit lands.

**Why:** The current SkillLayer brand-system design defers external assets, but repeat demos will likely need reusable non-app material once the in-app identity is stable.

**Pros:** Keeps the first implementation focused while preserving the next brand surface.

**Cons:** Adds design/documentation work that is not needed to fix the immediate "looks like Onyx" app-demo problem.

**Context:** The accepted /plan-eng-review scope is the in-app product identity: favicon, auth, app shell, `/app/skills`, skill detail, theme, and demo screenshots. Start from the finished in-app demo kit before extending the brand to website, slide, or deck artifacts.

**Effort:** M
**Priority:** P3
**Depends on:** Completed and validated in-app SkillLayer brand system.

### Explore automatic workflow detection after pilot proof

**What:** Research and design automatic detection of repeated workflows across approved company sources after the first trust-packet pilots succeed.

**Why:** Workflow detection is the long-term product thesis, but it must not leak into the first Swish `refund_eligibility` implementation.

**Pros:** Preserves the north star without expanding V1 scope.

**Cons:** Broad, high-risk product work that needs multiple pilot learnings before implementation.

**Context:** The current plan explicitly treats automatic workflow detection as post-V1. Future work should start from concrete repeated workflows observed in paid pilots, not from broad Slack/email/document mining.

**Effort:** XL
**Priority:** P4
**Depends on:** At least one merged customer trust-packet PR and evidence that reviewers want more skills discovered automatically.

### Add tenant/workspace context cue to the skiLLLayer reviewer surface

**What:** Add a tenant/workspace context indicator to the `/app/skills` index and candidate-review surface so a reviewer always knows which workspace's candidates they are looking at.

**Why:** The candidate-review design (Variant C) implies a multi-tenant product but shows no workspace identity. A reviewer with access to more than one tenant cannot tell whose policy they are about to merge — a trust risk on a trust surface.

**Pros:** Closes the one open design gap from the V2 design review; makes multi-tenant reviewing unambiguous.

**Cons:** Cannot be built meaningfully today — the trust-packet backend is hardcoded to one skill/repo and a single global GitHub PAT, so there is no real multi-tenant context to render.

**Context:** Surfaced by `/plan-design-review` on 2026-06-09 (Pass 1) and the prior learning `trust-packet-single-skill-locks` (`reviewed_import.py`, `github_auth.py`). Deferred from V2 in the CEO plan's NOT-in-scope; tracked as design-review task T9.

**Effort:** S (UI) — gated on L backend generalization
**Priority:** P3
**Depends on:** Backend multi-skill / multi-tenant generalization (single-skill-lock removed).

## Engineering

### Evaluate non-Heroku production host if Private Space fails smoke

**What:** Compare non-Heroku production hosting options only if the Heroku Private Space full-stack rollout cannot pass process formation, internal DNS, OpenSearch, S3, Redis, model, Slack, and Notion smoke checks.

**Why:** The selected path is Heroku Private Space. Keep a clear escape hatch if Private Space cannot safely support the full production workflow without falling back to no-vector mode.

**Pros:** Keeps the first rollout focused while preserving a clear escape path if Heroku Private Space cannot support the required topology.

**Cons:** Platform migration is larger than the immediate hosted workflow and should not preempt the first proof unless Private Space fails.

**Context:** Nirmit clarified on 2026-06-01 that switching is allowed, OpenSearch and S3 are selected, and no-vector rollback is not acceptable. The plan now selects Heroku Private Space full stack.

**Effort:** L
**Priority:** P2
**Depends on:** Results from the Heroku Private Space full-production staging smoke.

### Re-enable heavy PR CI checks

**What:** Restore the `pull_request` trigger and re-enable the heavy CI workflows that no longer run on PRs:

- `Connector Tests` (`pr-python-connector-tests.yml`) — `connectors-check`
- `Run Integration Tests v2` (`pr-integration-tests.yml`) — `build-backend-image`, `build-integration-image`, `build-model-server-image`, `integration-tests`, `onyx-lite-tests`, `multitenant-tests`, `required`
- `Run Playwright Tests` (`pr-playwright-tests.yml`) — `build-backend-image`, `build-model-server-image`, `build-web-image`, `playwright-tests`, `playwright-tests-lite`, `visual-regression-comment`, `playwright-required`

**Why:** These PR checks were queuing on external runners instead of making progress, so they are disabled on `pull_request` until the CI runner/capacity path is fixed.

**Pros:** Keeps PRs moving while preserving tag, merge-group, and scheduled coverage paths.

**Cons:** Reduces PR-time signal for connector, integration, and Playwright regressions until restored.

**Context:** Initially gated per-job with `if: github.event_name != 'pull_request'` on 2026-06-01, which caused noisy "skipping" entries on every PR. On 2026-06-07 the `pull_request` triggers were removed from all three workflow files so the workflows no longer fire on PRs at all; restoring PR coverage means adding the `pull_request:` block back (with the previous `paths:` filters) and reintroducing the per-job pull_request gates only if needed for staged rollout.

**Effort:** M
**Priority:** P1
**Depends on:** Working heavy CI runner capacity or a cheaper GitHub-hosted replacement path.

### Restore Python and database PR checks

**What:** Re-enable these deleted `pull_request` checks:

- `Database Tests / database-tests`
- `Python Checks / mypy-check`
- `Python Unit Tests / backend-check`

**Why:** These PR checks were removed on 2026-06-01 to reduce the active PR check set while CI requirements are being narrowed.

**Pros:** Keeps the PR check list smaller while preserving merge-group and tag coverage.

**Cons:** Reduces PR-time signal for database migrations, Python typing, and Python unit regressions until restored.

**Context:** The `pull_request` triggers were removed from `.github/workflows/pr-database-tests.yml`, `.github/workflows/pr-python-checks.yml`, and `.github/workflows/pr-python-tests.yml`. The workflows still run on `merge_group` and version-tag pushes.

**Effort:** S
**Priority:** P1
**Depends on:** Updated branch-protection strategy or restored PR-time CI capacity.

### Restore path-ignore PR skip checks

**What:** Recreate the deleted path-ignore success workflows for these PR checks:

- `Run Integration Tests v2 (Skip) / required`
- `Run Playwright Tests (Skip) / playwright-required`

**Why:** These placeholder checks were deleted on 2026-06-01 to remove PR check noise while heavy PR CI is temporarily disabled.

**Pros:** Keeps the current PR check list cleaner while preserving the exact checks to restore later.

**Cons:** Branch protection cannot rely on these path-ignore placeholder checks until they are restored.

**Context:** The deleted workflows were `.github/workflows/pr-integration-tests-skip.yml` and `.github/workflows/pr-playwright-tests-skip.yml`.

**Effort:** S
**Priority:** P2
**Depends on:** Re-enabled heavy PR CI checks or an updated branch-protection strategy that needs path-ignore placeholders.

### Tune candidate-detail SWR polling interval (SkiLLLayer V2 candidate-review)

**What:** Give the candidate-review detail a candidate-specific SWR `refreshInterval` (e.g. 60s or `revalidateOnFocus`) instead of inheriting the shared 15s poll.

**Why:** The reused `useTrustPacketSkill` hook polls every 15s (`web/src/lib/trustPacket/svc.ts` `refreshInterval: 15000`) because the skill-detail page waits on live GitHub CI/exact-head validation. A pre-PR candidate changes at reviewer-action speed, so 15s polling per open detail × N reviewers is needless backend/projection load.

**Pros:** Lower steady-state cost and DB/projection load with no UX loss on a near-static surface.

**Cons:** Slightly staler view if a candidate's projection updates between reviewer actions (acceptable for a pre-PR candidate).

**Context:** Surfaced by /plan-eng-review (2026-06-09) Performance review for the candidate-review slice. Confidence 6/10 — verify against real usage before tuning. Fix lives wherever the candidate detail wires its SWR fetch (a candidate-specific config, not a change to the shared skill-detail hook).

**Effort:** S
**Priority:** P3
**Depends on:** Candidate-review detail surface built (this slice).

### Cache source-preview responses client-side (SkiLLLayer V2 candidate-review)

**What:** Cache resolved source-preview bodies for the session (e.g. SWR keyed by `evidence_ref` with a long dedupe/cache window) instead of re-fetching on every hover.

**Why:** Source-preview bodies are immutable indexed evidence valid for the 24h signed-token TTL; repeated hovers / popover reopens re-hit the authenticated signed-token endpoint each time.

**Pros:** Fewer redundant authenticated (cross-tenant-checked) fetches of immutable evidence; snappier repeat-hovers.

**Cons:** Must invalidate on token expiry (24h) so an expired preview doesn't render from cache.

**Context:** Surfaced by /plan-eng-review (2026-06-09) Performance review. Confidence 6/10. SWR already de-dupes in-flight requests; this is about caching the resolved body for the session.

**Effort:** S
**Priority:** P3
**Depends on:** Source-preview signed-token endpoint (Issue 2 of the candidate-review eng review).

## GitHub App (multi-tenant authoring)

### Generalize reviewed-import beyond the single demo skill/runtime/repo

**What:** Generalize the three hardcoded locks in `reviewed_import.py` — skill slug (`:169` `send_discount_offer`), runtime (`:208` `whatsapp`), and target repo (`:265`/`:276` `V2_AUTHORING_GITHUB_TARGET`) — so reviewed-import works for any tenant's skill/runtime/private repo.

**Why:** The GitHub App V1 lets PRs land in a customer repo, but the reviewed-import path still hard-rejects any non-vendor target and any non-Phase-6 skill. Customer skills cannot be imported until these locks are generalized.

**Pros:** Completes the multi-tenant authoring story end to end (publish AND import); removes the last single-skill demo coupling.

**Cons:** Touches the import-evidence security gate; must stay security-tests-first to avoid weakening exact-head validation.

**Context:** Surfaced by /plan-eng-review of the GitHub App design (finding A3 + outside voice #2) and prior learning `trust-packet-single-skill-locks`. V1 ships a loud "external-repo import unsupported" guard (task T9); this TODO removes the guard by doing the real generalization.

**Effort:** M
**Priority:** P2
**Depends on:** GitHub App per-tenant install storage + per-tenant target resolution (V1).

### Add GitHub App webhooks (replace lazy reconcile-on-use)

**What:** Ingest GitHub App webhooks (installation + repository events, HMAC-verified) to detect revoke/repo-change instantly instead of lazily on the next PR attempt.

**Why:** V1 detects a revoked install or un-granted repo only on the next publish/reconcile, so a backlog of candidates can sit in PENDING_PR until then.

**Pros:** Instant reconnect surfacing; removes the negative-cache mint-storm mitigation as the only guard.

**Cons:** New inbound webhook endpoint + HMAC verification + event handling; this is Approach B scope.

**Context:** Deferred from the GitHub App design (Approach B). V1 uses reconcile-on-use + a negative cache (task T8) instead.

**Effort:** M
**Priority:** P3
**Depends on:** GitHub App V1 install flow.

### Per-skill repo targeting

**What:** Allow a tenant to target different repos per skill, instead of one repo per tenant.

**Why:** V1 is one-repo-per-tenant; larger orgs may want skills split across repos.

**Pros:** Flexible repo routing; the projection read path is already per-row (`github_target_owner/repo`), so storage already supports it.

**Cons:** Adds repo-selection UX per skill and more install-scope management; not needed for the first client.

**Context:** Deferred from the GitHub App design Open Questions.

**Effort:** S
**Priority:** P3
**Depends on:** GitHub App V1.

### Enterprise Server (self-hosted) token-provider seam

**What:** Implement the self-hosted Enterprise Server path for GitHub App auth (base_url, per-instance App registration) behind the lean V1 mint function.

**Why:** V1 is Cloud + personal only; a self-hosted enterprise deal would require minting tokens against a GitHub Enterprise Server instance.

**Pros:** Unblocks self-hosted enterprise buyers; the lean V1 mint is a clean place to add a base_url branch.

**Cons:** New deploy/config surface; only worth building when a Server deal is real.

**Context:** Deferred from the GitHub App design (D2 Cloud + personal only). Option A kept the mint in one function so Server support is an additive branch, not a rewrite.

**Effort:** M
**Priority:** P3
**Depends on:** A committed Enterprise Server deal.

## Completed

### Define hosted or customer-owned Onyx deployment path

**What:** Decide how skiLLLayer should run Onyx after the Swish pilot: founder-operated local setup, hosted skiLLLayer environment, or customer-owned deployment.

**Why:** The current plan uses local/self-hosted Onyx for the pilot, but future customers may not accept a founder-operated runtime for their internal knowledge.

**Pros:** Clarifies runtime ownership, security responsibilities, and customer setup before the second pilot.

**Cons:** Premature to build before Swish proves the trust-packet workflow and source access model.

**Context:** /plan-eng-review accepted this as a TODO, not current scope. Start from the current design doc's local/self-hosted Onyx assumption and compare it against customer security, connector credentials, data residency, and operational ownership requirements.

**Effort:** M
**Priority:** P3
**Depends on:** First Swish pilot feedback about who should own the Onyx runtime.
**Completed:** v0.7.1.0 (2026-05-31)
