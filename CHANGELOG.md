# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Changed

- Re-skinned the app to the editorial brand (paper/ink palette, square corners, Fraunces/Inter Tight/JetBrains Mono) and locked it to light mode.
- Slice B editorial re-skin: Fraunces display headlines and a squared card across the login and auth surfaces.
- Slice B-rest editorial re-skin: Fraunces display headlines and squared cards on onboarding, the /app/skills hero, and the empty/error states.
- Slice C editorial re-skin (cheap subset): repointed the `--highlight-*` tokens from off-brand Opal neon to the editorial palette (mustard / Persian blue / plum), and removed dead `dark:` modifiers from the craft surfaces.

## [0.7.26.3] - 2026-06-21

### Fixed

- **Suggest Skills floor DX (P1s from the 2026-06-21 DX review)**: closed the
  gaps left after the floor-hardening pass. A generated skill's GitHub link in
  `SkilllayerFloorRow` was gated on `READY`, so a not-yet-READY draft had no way
  out of the floor — it now renders whenever `generated_skill_url` is set,
  regardless of readiness, reaching the open draft PR. The save-error alert in
  `SkilllayerBusinessTypePicker` now carries an actionable retry hint inside the
  `role="alert"` region so the error isn't a dead-end. Dropped the now-unused
  `ReadinessStatus` import and let `Interactive.Stateless` apply the canonical
  `rel="noopener noreferrer"` on the `target="_blank"` link instead of a weaker
  override. Frontend-only.

## [0.7.26.2] - 2026-06-21

### Fixed

- **Trust-packet projection unit tests**: `_build_projection_from_cache_row`
  now resolves the tenant GitHub install (`get_github_install`) and emits a
  `publish_state`, but the candidate-review, candidates-list, session-dependency,
  and projection-index tests still ran against bare `Mock` sessions and the old
  projection shape, so they raised `OnyxError: Trust packet projection could not
be built`. Stub `get_github_install → None` (no install row) in those tests and
  add the `publish_state` field to the expected projection dict. Test-only.

## [0.7.26.1] - 2026-06-21

### Added

- **Suggest Skills sends the selected vertical(s)**: the `/app/skills` reviewer
  surface now renders the business-type picker and includes the chosen catalog
  vertical(s) in the `POST /api/trust-packet/detection/run` body
  (`business_types`), so catalog-fill actually fires from the UI instead of
  staying dormant on the trigger path. The "Suggest Skills" button is gated
  until a vertical is chosen; an empty selection still keeps the legacy
  open-ended sweep. Selection is session-local for now (no per-tenant
  business-type store yet).

## [0.7.26.0] - 2026-06-21

### Added

- **Catalog-constrained skill detection**: The Slack skill-discovery miner
  can now be constrained by the vertical catalog — it drops candidates whose slug isn't
  in the catalog, keys clustering by skill + evidence so two catalog skills grounded from
  the same source document no longer collapse into one, and holds the detection watermark
  when any channel fails so its evidence is retried instead of silently skipped. Detection
  window caps are relaxed in catalog mode. Catalog-fill is activated per run by passing the
  selected vertical(s) to `/api/trust-packet/detection/run` (the "Suggest Skills" trigger);
  an empty selection keeps the legacy open-ended sweep. The hourly detection beat stays
  legacy until a per-tenant business-type store is added.
- **Quarantine livelock bound**: a channel whose evidence window fails to process pins the
  detection watermark so it is retried, but a permanently failing channel no longer pins it
  forever — after a configurable number of consecutive failed runs the channel is given up
  (logged at ERROR) and the watermark advances, capping the loss to one window per N runs.

## [0.7.25.0] - 2026-06-21

### Added

- **Suggest Skills vertical catalog (foundation)**: A versioned, per-business-type
  catalog of suggestable skills now backs the "Suggest Skills" floor — e-commerce
  decision and action skills, with SaaS and fintech sketches. Decision skills are
  generatable only when their artifact structure is supported (today: refund
  eligibility); action skills are spec-only. This is an internal building block and
  is not yet wired into the Skills page.

## [0.7.24.0] - 2026-06-20

### Added

- **Effort-level selector in Chat**: Anthropic model picker now shows Low / Medium / High
  reasoning-effort buttons. The chosen effort is forwarded to the backend via `LLMOverride`
  and applied to every LLM call in the chat session.
- **Model + effort picker on the Skills page**: A new `SkilllayerModelPicker` appears below
  the "Suggest Skills" button, letting reviewers choose between Haiku and Sonnet (effort
  selector hidden for Haiku, which does not support extended thinking) before triggering
  trust-packet detection.
- **API-level model and effort overrides for trust-packet detection**: `/api/trust-packet/
detection/run` now accepts optional `model_name` and `reasoning_effort` fields. Both are
  server-validated — `model_name` is constrained to the known allowlist and a cross-field
  validator rejects Haiku + effort combinations.
- `get_default_llm_for_model_name()` factory helper: builds an LLM using the tenant's
  default provider credentials while substituting a caller-specified model name.

### Changed

- Default Anthropic model for trust-packet detection and onboarding switched from
  `claude-haiku-4-5` to `claude-sonnet-4-6` with `reasoning_effort = MEDIUM`.
- `LLMOverride` now carries a `reasoning_effort` field, wired through `get_llm_for_persona`
  and the chat message handler, so per-session effort choices take effect.

### Fixed

- `model_name` in the detection API is now a `Literal` type (prevents callers from
  requesting arbitrary or expensive models via direct API calls).
- `isSonnet` variable in `SkilllayerModelPicker` renamed to `supportsEffort` with a
  positive equality check, preventing silent effort-UI regression when a third model is added.
- `LLMPopover` `Text` import migrated from the deprecated boolean-prop API to the Opal
  string-enum API (`font`/`color` props).

## [0.7.23.1] - 2026-06-14

### Added

- Phase 19 (Enterprise GitHub App) Wave-0 foundations: security-tests-first
  suite for the per-repo skill-authoring seams. `test_github_app_security.py`
  and `test_reviewed_import_tenant.py` (with shared `conftest_github_app.py`)
  land RED via `xfail`/`skip` against the not-yet-built mint, cross-tenant,
  no-secret-in-logs, scope-minimization, CSRF, and reviewed-import
  REJECT/ACCEPT behaviors — ready for plans 03/04 to flip green.
- `SvgGithub` icon in Opal (`web/lib/opal/src/icons/github.tsx` +
  `index.ts` re-export), mirroring the `settings.tsx` `IconProps`/16×16
  `currentColor` shape, so plan 06's admin Connect UI can import it without
  touching the forbidden legacy icons file.
- Recorded G1 (customer security sign-off) + G2 (engineering first-proof)
  gate verification and a Wave-0 summary under the phase planning dir.

### Changed

- Normalized trailing commas in `web/src/lib/trustPacket/svc.ts` (prettier).

## [0.7.23.0] - 2026-06-13

### Added

- Suggestions section on `/app/skills`: reviewer surface now lists every mined
  candidate (including below-threshold and failed ones) with title, summary,
  confidence, status pill, evidence count, and channel, each linking to the
  candidate detail page. Fed by `GET /api/trust-packet/candidates` via SWR
  with the shared 15s refresh config.
- Per-row candidate actions: **Generate** on `detected`/`drift_detected` rows,
  **Retry** on `failed` rows, and **Dismiss** using the existing dismissal
  reason taxonomy. Actions optimistically revalidate the candidate and skills
  SWR caches.
- "Suggest Skills" button now requests a full detection sweep
  (`{"mode":"full"}` to `POST /api/trust-packet/detection/run`), revalidates
  the candidates + skills keys, and surfaces a scanning toast. `/app/skills`
  remains a reviewer-only surface with no approval/import/activation/execution
  affordances.

## [0.7.22.0] - 2026-06-13

### Added

- Candidates list + manual generate API — the reviewer surface can now see and
  act on every mined candidate, not just generation-run-stage skills.
  - `GET /trust-packet/candidates` returns all candidate rows (every status,
    including below-threshold and failed) as a Pydantic list-item model (id,
    title, skill_slug/summary, confidence, status, readiness via the existing
    projection mapping, evidence count, channel_name, detected_at, pr_url,
    dismissed). Dismissed rows excluded unless `include_dismissed=true`;
    ordered `detected_at DESC`; gated by `current_curator_or_admin_user`.
    Backed by the new `list_all_candidate_skills` db helper.
  - `POST /trust-packet/candidates/{id}/generate` manually promotes any
    candidate regardless of the auto-PR confidence threshold:
    `DETECTED`/`DRIFT_DETECTED` bridge straight to `PENDING_GENERATION`;
    `FAILED` resets to `DETECTED` then bridges in the same request; terminal
    states (`PENDING_GENERATION`/`PENDING_PR`/`OPENED`/dismissed) raise the new
    `TP_CANDIDATE_NOT_GENERATABLE` error. Server always re-resolves indexed
    evidence — never trusts client-supplied candidate metadata.

### Fixed

- FAILED-candidate retry re-resolves unchanged evidence into an identical
  idempotency key, so `create_generation_run` returned the prior terminal run
  untouched and the re-enqueued Celery task no-opped — the retry silently never
  regenerated. `requeue_terminal_generation_run` now resets that run to
  `QUEUED` and re-enqueues. Bridge `ValueError`/`ValidationError` map to the
  canonical `TP_CANDIDATE_EVIDENCE_UNRESOLVED` error instead of a raw 500.

## [0.7.21.0] - 2026-06-13

### Added

- Deep detection sweep for "Suggest Skills". Detection now mines the entire
  indexed corpus instead of the 40 most-recent documents per channel:
  - `full` / `incremental` modes plumbed through the detection task, enqueue
    helper, `POST /detection/run` route (Pydantic-validated body, defaults to
    `full`), and the hourly beat (defaults to `incremental`).
  - Full mode paginates all accessible channel documents into windows of
    `TRUST_PACKET_DETECTION_WINDOW_DOCS` (default 40), one LLM extraction per
    window, capped at `TRUST_PACKET_DETECTION_MAX_WINDOWS_PER_CHANNEL`
    (default 12) with a WARNING naming the channel and skipped-document count
    on truncation. Per-channel error isolation and the 30-min deadline hold.
  - Incremental mode filters documents to `[watermark − 1h, now]`; the
    per-tenant watermark (KV key `trust_packet_detection_watermark`) is
    written only after a successful run. First run without a watermark
    behaves like the prior single-window pass.
  - Richer prompt: 1200-char excerpts, candidate limit 5 per window, and an
    "already tracked — do not re-propose" block of existing non-dismissed
    candidate titles+slugs, wrapped in the untrusted-evidence delimiters and
    guarded against delimiter injection.
  - Cross-window merge: same-channel candidates sharing `skill_slug` are
    merged (evidence refs unioned, max confidence) before clustering/upsert.

## [0.7.20.0] - 2026-06-12

### Added

- Trust-packet candidate lifecycle self-healing. Candidates can now recover
  from stuck states instead of being stranded:
  - Explicit `RESET` transition in `candidate_state.py` allowing
    `{FAILED, PENDING_GENERATION, PENDING_PR, OPENED} → DETECTED`; the linear
    `next_candidate_status` ladder is unchanged and invalid resets still raise
    the existing invalid-transition `OnyxError`.
  - Auto-PR cycle orphan sweep: candidates in `PENDING_GENERATION`,
    `PENDING_PR`, or `FAILED` whose `generation_run_id` is NULL or resolves to
    no run are reset to `DETECTED` (clearing `generation_run_id`,
    `source_bundle_hash`, `pr_url`). `FAILED` with an intact failed run is not
    auto-reset; dismissed candidates are never touched.
  - Skill delete resurfaces linked candidates: `delete_trust_packet_skill`
    resets non-dismissed candidates matching the deleted `skill_slug` to
    `DETECTED` in the same transaction.

### Fixed

- `delete_trust_packet_skill_route` now uses
  `get_session_with_current_tenant` so the skill-delete route is correctly
  tenant-scoped.

## [0.7.19.0] - 2026-06-12

### Added

- Trust-packet drift detection — a daily per-tenant scoped re-detection run over merged ("opened") skills that opens a new draft PR when a merged skill's underlying evidence has materially changed (Jaccard < 0.7 vs the published evidence)
- `DRIFT_DETECTED` candidate state machine entry feeding the existing `PENDING_GENERATION → PENDING_PR → OPENED` transitions; auto-PR cycle advances drift candidates
- Pure Jaccard evidence-overlap module (`evidence_jaccard.py`) with `is_material_drift` classification and open-drift dedup
- Drift dedup suppression — new evidence with Jaccard >= 0.7 vs an already-open drift PR is suppressed and logged to the existing candidate's history (cross-run and intra-run)
- Daily drift-check Celery task with per-tenant context, `expires=` on enqueue, internal-deadline abort, and per-run LLM cost + evidence-size logging
- DB helpers: drift-base / open-drift / insert / suppression for `candidate_skills`; `drift_history` and `last_drift_checked_at` columns
- Drift config knobs — Jaccard threshold, cadence, and per-run skill cap

### Changed

- `DRIFT_DETECTED` mirrors `DETECTED` as a rank-0 entry state in the review projection, so lingering drift candidates age into staleness rather than reading as perpetually fresh
- Drift-due skill ordering uses `last_drift_checked_at asc nulls first` (then `detected_at`) so never-checked / stalest skills win when the per-run cap truncates, preventing starvation of newer skills

## [0.7.18.0] - 2026-06-12

### Added

- Dismiss-reason LLM feedback loop — reviewers' candidate dismissals (reason + claim excerpt) are fed back into the trust-packet extraction prompt so the model avoids re-surfacing already-rejected claims
- Feedback-tagged extraction `LLMFlow` for dashboard attribution of feedback-injected runs
- Per-tenant activation/cadence knob gating when dismissal feedback is injected, with A/B flow + logging
- DB helpers for feedback-eligible dismissals and dismissal stats; tz-aware eligibility guard
- Dismissal feedback rendered inside the untrusted-evidence wrapper, with a 2k-token budget cap and excerpt truncation

### Security

- `_truncate` strips untrusted-wrapper open/close sentinels from dismissal excerpts before interpolation, preventing a poisoned `skill_summary` from terminating the wrapper early and injecting instructions (DoS-safe: strips rather than raising on this untrusted-by-nature path)

## [0.7.17.0] - 2026-06-11

### Added

- Candidate playground `/app/skills/candidates/[id]/play` — read-only sandbox where reviewers can test a candidate skill against sample JSON inputs and see grounded verdict + reasoning
- Four playground output states: ready, running (skeleton), result (verdict + cited sources), error (aria-live announced)
- Preset input chips and labeled JSON editor (keyboard-operable, aria-describedby error region)
- "Open playground" nav link from candidate detail header; "Back to review" from playground
- `POST /trust-packet/candidates/{id}/play` endpoint — tenant-isolated, no mutation, no PR dispatch, no runtime credentials
- `run_candidate_playground` service using indexed evidence and `TRUST_PACKET_PLAYGROUND_RUN` LLM span

### Fixed

- `_evidence_texts_for_run`: use explicit `is not None` guard so evidence items with empty `.content` correctly fall through to `.text` instead of silently dropping

## [0.7.16.0] - 2026-06-11

### Added

- Hovering or focusing a source-cite chip on the candidate review screen now opens a preview of the original evidence (author, channel, date, and the quoted message). The preview body is rendered only from server-approved indexed evidence and fetched through a signed token: HMAC-SHA256, 24-hour TTL, scoped to the exact tenant + candidate + evidence reference, and gated behind the reviewer's authenticated session. No client-supplied Slack or Notion metadata is ever rendered.
- The preview degrades safely: an expired link shows a "Refresh link" action that re-mints the token, a fetch failure shows "Try again", and neither state crashes the screen or shows stale data. The popover stays open while the pointer crosses from the chip to the preview content.
- Reviewers can dismiss a candidate with a required structured reason (Irrelevant, Duplicate, Wrong policy, Conflicting evidence, Good but deferred, Off-domain) plus optional free-text notes. The dismiss dialog is focus-trapped, keeps the notes field always visible, and disables the destructive confirm until a reason is selected.
- Dismissal is optimistic with a 5-second undo toast (`role="status"` with a real Undo button); after 5 seconds the dismissal is persisted and final. If the save fails the toast switches to an alert with a "Try again" retry.

### Changed

- A dismissed candidate is removed from the auto-PR cycle: the reconcile step refuses to advance a dismissed candidate even when its generation run succeeded with an open-able PR, so a reviewer's dismissal can no longer be silently overridden by the next cycle opening its GitHub PR.

### Security

- Reviewer-only dismissal notes are stored in the database but are never included in any LLM prompt, generation call, or client-facing API response. The signed-token preview endpoint rejects wrong-tenant, wrong-candidate, and expired tokens with `OnyxError` before any evidence is served, and a valid token alone is not treated as authentication.

## [0.7.15.0] - 2026-06-11

### Added

- Reviewers can now open a candidate's full detail at `/app/skills/candidates/[id]` inside the existing `/app/skills` shell: skill summary, the behavior block with inline source-cite chips, generated-test results, runtime overlap, cost, and live status. The screen is backed by a read-only, reviewer-safe `CandidateProjection` GET API and performs no approval, import, runtime activation, or execution — review still happens in GitHub.
- All ten candidate statuses render distinctly, and the five key states (READY, BLOCKED, STALE, DRAFT, VALIDATION_FAILED) are distinguishable at a glance. A stale candidate shows a neutral banner with a "Re-run detection" recovery action instead of a blocking dialog.
- A "View draft PR" link opens the GitHub draft in a new tab only when the candidate is `OPENED` (validated against the expected target repo); it is absent for every other status, so there are no dead links. Runtime comparison shows an informational "View existing skill" GitHub link only.
- First-run trust scaffolding: each signal cluster shows a dismissible one-line explainer on first visit, with hover definitions thereafter.

### Changed

- The candidate-review projection no longer embeds source preview bodies. Each cited source carries only its server-approved evidence handle (`document_id`), channel, and timestamp; the preview body is fetched on demand via a signed token (Phase 15). The reviewer screen never renders client-supplied Slack or Notion metadata.

## [0.7.14.0] - 2026-06-11

### Added

- High-confidence skill candidates now open a draft GitHub PR automatically. Once an hour, the detection cycle advances any candidate whose confidence meets the configured threshold from `DETECTED` through `PENDING_GENERATION` and `PENDING_PR` to `OPENED`, producing a draft PR with a generated `SKILL.md`. A reviewer opening their GitHub inbox finds a ready draft for every high-confidence cluster — no manual trigger.
- A confidence gate keeps low-confidence candidates out of GitHub. Candidates below the `TRUST_PACKET_AUTO_PR_CONFIDENCE_THRESHOLD` (default `0.7`, inclusive boundary) stay at `DETECTED` and surface for review only — no generation run and no GitHub API call is made for them.
- Candidate review state is now persisted and projected for the upcoming reviewer UI: each candidate carries a `status`, `status_updated_at`, linked `generation_run_id`, `source_bundle_hash`, and `pr_url`, exposed through a read-only, reviewer-safe projection.

### Changed

- The auto-PR cycle re-resolves each candidate's evidence server-side before synthesis and reuses the existing generation/publish pipeline, so a draft PR only reaches `OPENED` when a safe PR URL on the expected target repo is confirmed (exact-head and wrong-repo protection preserved). Re-running generation for the same candidate and source snapshot updates the existing draft instead of opening a duplicate.
- Each candidate is committed independently within a cycle, and a generation run that terminally fails parks its candidate at a `FAILED` state (logged as a warning) instead of looping forever. The hourly detection task runs the auto-PR cycle in an isolated session so a failure there cannot lose that cycle's detection output.

## [0.7.13.0] - 2026-06-10

### Added

- Trust-packet skill detection now runs automatically once an hour for every active tenant via Celery beat, with no manual trigger. Each run is scoped to a single tenant's session, so a run for one tenant can never read, write, or leak another tenant's indexed evidence or candidate clusters.
- The per-tenant run is driven by a human detection actor (the earliest active admin, else the earliest active global curator), explicitly excluding API-key dummy accounts and anonymous/placeholder system users so detection always reflects a real reviewer's evidence access.

### Changed

- Candidate clusters now persist idempotently across hourly cycles with an atomic `INSERT ... ON CONFLICT` on `cluster_hash`: overlapping runs for the same tenant no longer race, the first-seen `detected_at` is preserved when a cluster is re-detected, and `updated_at` tracks refreshes.
- Each detection enqueue carries an expiry, and a run that exceeds its 30-minute internal deadline aborts cleanly and logs the timeout instead of running unbounded.
- A detection or write failure on one channel is now isolated — it rolls back and the remaining channels still run — and the channel cap surfaces the full accessible channel count, logging a warning when coverage is truncated rather than silently dropping channels.

## [0.7.12.0] - 2026-06-10

### Added

- Trust-packet skill discovery can now mine candidate policy claims across a tenant's server-approved indexed Slack evidence and group them into stable, deduplicated candidate clusters. Each cluster carries a reproducible `cluster_hash`, so re-running detection over the same evidence yields the same clusters.
- Detection rejects any evidence that is not present in server-approved indexed storage — including references outside the approved channel, outside the discovery time window, or exceeding the per-detection document bound — before any extraction runs, so candidates are only ever mined from approved indexed evidence and never from client-supplied metadata.
- Every detection extraction call is traced under a dedicated `trust_packet_multi_source_detection` flow tag for observability.

## [0.7.11.0] - 2026-06-04

### Fixed

- Reduced repeated production login latency by caching the positive user-exists auth metadata path while keeping first-user setup checks fresh.

## [0.7.10.1] - 2026-06-04

### Added

- Added Heroku documentation-contract coverage for OpenSearch-only deployment guidance, Private Space migration steps, legacy app retirement, and secret-safe operator runbooks.

### Changed

- Updated the Heroku Private Space deployment guide and operations runbook for OpenSearch-only production, Private Space state migration, legacy Common Runtime app retirement, and explicit rollback guardrails.
- Restored Ralph Loop phase records for the merged Heroku production-readiness phases so operators can see the completed Phase 11-15 handoff trail.

### Removed

- Removed the root `heroku.yml` source-build manifest so production deployment uses explicit process images rather than the retired Common Runtime backend source-build path.

## [0.7.10.0] - 2026-06-04

### Changed

- Allowed hosted Heroku production readiness to pass with OpenSearch-only vector search when `ONYX_DISABLE_VESPA=true`, Redis is configured, and managed OpenSearch credentials are present.
- Made managed OpenSearch startup compatible with providers that do not allow cluster settings or search pipeline creation, while keeping those controls enabled by default for compatible clusters.

### Fixed

- Fixed Heroku vector-mode readiness drift so OpenSearch HTTPS ports other than `9200` are accepted and Vespa credentials are no longer required for the OpenSearch-only path.
- Added focused regression coverage for OpenSearch-only readiness, Redis/OpenSearch requirements, managed OpenSearch startup gates, and hybrid retrieval pipeline selection.

## [0.7.9.0] - 2026-06-03

### Added

- Added `deployment/heroku/operations-runbook.md` so operators have the Heroku Private Space release order, smoke checks, alert expectations, performance gates, DNS cutover, incident triage, and rollback/recovery owners in one runbook.

### Changed

- Linked the operations packet from the selected Heroku Private Space deployment guide and kept the Common Runtime/no-vector path clearly separated as historical fallback documentation.
- Extended Heroku deployment docs-contract tests to prove runbook sections, endpoint anchors, performance thresholds, rollback guardrails, and secret-safety coverage.

## [0.7.8.0] - 2026-06-02

### Changed

- Hardened Heroku Private Space API and model entrypoints so internal service discovery uses fixed API, model, and indexing-model ports instead of Heroku `$PORT`.
- Updated full-production readiness checks and operator docs to validate `API_PORT=8080` while allowing Heroku's injected `PORT` to differ for private API processes.

### Fixed

- Fixed indexing-model startup so it uses `INDEXING_MODEL_SERVER_PORT`, defaults to `9000`, and fails clearly for unsupported model process types.

## [0.7.7.0] - 2026-06-02

### Added

- Added a secret-safe production readiness command for Heroku Private Space operators, with text and JSON output that reports env var names without printing credential values.
- Included the readiness command in the backend Heroku image and documented local and Heroku dyno invocation paths.

### Changed

- Added an operator-command mode for full-production readiness checks so the command fails when `SKILLLAYER_FULL_PRODUCTION=true` is not selected.

## [0.7.6.0] - 2026-06-02

### Added

- Added a full-production readiness validator for the selected Heroku Private Space path, covering production mode, auth, Postgres, Redis, OpenSearch/Vespa, S3 file storage, model credentials, Slack/Notion prerequisites, hosted domain settings, and Private Space service discovery.
- Added startup guardrails for the FastAPI lifespan and Heroku API/background entrypoints so full-production misconfiguration fails before the app reports ready.

### Changed

- Documented the required full-production Heroku config, S3-compatible endpoint SSL rules, and API port conflict behavior for the selected Private Space workflow.

### Fixed

- Fixed readiness gaps so malformed full-production selectors, placeholder tokens, local or link-local dependency hosts, conflicting API `PORT`, unsafe S3-compatible endpoints, and drift from the selected Private Space DNS names fail closed.

## [0.7.5.0] - 2026-06-01

### Fixed

- Fixed chat provider credential failures so users see safe application errors instead of raw LiteLLM tracebacks or stack traces.
- Fixed automatic chat naming failures so provider credential errors leave the chat usable without surfacing a raw 500.

## [0.7.4.0] - 2026-06-01

### Changed

- Simplified generated-skill detail pages so reviewers see only the skill status, the merged GitHub skill directory link, and a directory overview of the generated skill contents.
- Updated skill detail headers to use the generated skill description instead of generic trust-packet source-of-truth copy.
- Removed the default app chrome footer from `/app` so the chat surface no longer shows the SkillLayer version and open-source platform tagline.

### Fixed

- Fixed ready generated-skill actions so they link to the merged skill directory on GitHub instead of reopening the already-merged PR.
- Fixed runtime import lock copy so runtime-specific locks such as ElevenLabs are not mislabeled as WhatsApp errors.

## [0.7.3.1] - 2026-06-01

### Changed

- Updated the production QA blocker to show the current post-login prerequisites for connector and trust-packet skill creation.

### Fixed

- Fixed connector creation error handling so completed create requests preserve their original success or error handling instead of crashing while checking timeout state.

## [0.7.3.0] - 2026-05-31

### Added

- Added regression coverage for the updated onboarding behavior so admin-only onboarding and non-admin entry states stay explicit.

### Changed

- Simplified the app chat entry experience by removing the standalone non-admin name prompt and keeping the full onboarding flow scoped to admins.
- Removed the Deep Research control from the shared app input bar while preserving the existing chat submission, forced-tool, attachment, microphone, and tab-reading controls.
- Limited the app model selector to active chat contexts instead of showing it in the first-session welcome row.

### Fixed

- Recorded the production QA access blocker so connector and skill-creation testing can resume once an allowed QA account exists.

## [0.7.2.0] - 2026-05-31

### Added

- Added `GEMINI_DEFAULT_API_KEY` provisioning so hosted tenants can auto-create Gemini first and use Gemini 3.1 Pro as the default LLM when Gemini credentials are present.
- Added bundled Gemini recommended models so Gemini 3.1 Pro and Gemini 3 Flash are visible during default provider setup.
- Added Compose environment template wiring for `GEMINI_DEFAULT_API_KEY` without committing any secret value.

### Fixed

- Fixed Gemini default provisioning to keep the fallback default model visible even if external recommendations are missing Gemini metadata.

## [0.7.1.0] - 2026-05-31

### Added

- Added a Heroku deployment path for SkillLayer with backend, release, background, model, and indexing-model process entrypoints plus Common Runtime and Private Space runbook notes.
- Added managed `DATABASE_URL`, `REDIS_URL`, and `REDIS_TLS_URL` parsing so Heroku-provided Postgres and Redis services can configure the backend without hand-copying every connection field.
- Added exact-email auth allowlisting for hosted basic-auth deployments.

### Changed

- Updated Postgres connection building to preserve Heroku/libpq query parameters for sync connections while keeping asyncpg connection URLs limited to SSL intent.
- Made startup connection warmup counts configurable so constrained hosted dynos can avoid opening the default number of sync and async database connections.
- Updated Slack channel trust-packet authoring so explicit skill requests can draft directly from the best matching indexed evidence while vague multi-candidate requests still ask for selection.

### Fixed

- Fixed trust-packet detail views so stale projection rows refresh before rendering and run-scoped details can recover the safe PR link from matching source-bundle projection cache rows.
- Fixed the Phase 10 Ralph task state to record the merged demo QA readiness PR.

## [0.7.0.1] - 2026-05-29

### Added

- Added the Phase 10 SkillLayer demo QA evidence package with source-backed browser proof, before/after screenshots, screenshot index, demo kit, and confused-user gate record.
- Added a Playwright visual matrix for SkillLayer login/auth, app shell, generated-skill reviewer states, admin theme preview, admin add-connector, and empty/error states across light and dark modes.

### Changed

- Recorded Ralph loop readiness notes for the merged Phase 09 branch and the unblocked Phase 10 demo QA handoff.

## [0.7.0.0] - 2026-05-29

### Added

- Added the SkillLayer theme token layer for the app shell, neutral surfaces, brand accents, links, and light/dark/system theme modes.
- Added `npm run brand:leakage:check` so demo-visible chrome, auth, onboarding, layout, error, and reviewer surfaces fail fast on forbidden Onyx/Danswer primary-brand leakage.
- Added Playwright coverage for login identity, expanded and collapsed app chrome, first-session onboarding, SkillLayer reviewer pages, and light/dark/system theme tokens.
- Added focused regression coverage for auth chrome, restricted-access enterprise naming, logo identity branches, and trust-packet readiness token families.

### Changed

- Updated primary app chrome, auth/login, onboarding, app popup, footer, loader, admin theme preview, and error states to default to SkillLayer while preserving enterprise application-name and logo overrides.
- Updated the default logo behavior to remove `Powered by Onyx` primary chrome without changing custom enterprise logo display modes.
- Kept trust-packet reviewer readiness statuses on their semantic token families instead of collapsing review state into the new SkillLayer brand colors.

### Fixed

- Fixed the first-session `/app` name prompt and footer so the live app no longer exposes Onyx as the default product identity.
- Fixed secondary auth and error-page fallbacks that could still show Onyx copy on demo-visible paths.

## [0.6.2.0] - 2026-05-28

### Added

- Added the SkillLayer brand foundation with shared product-name, favicon, logo, logotype, and enterprise override helpers.
- Added canonical SkillLayer web assets plus an asset generator and drift check for reproducible brand derivatives.
- Added focused metadata, logo, brand-helper, and asset-generator tests for SkillLayer defaults, enterprise overrides, cache-busted uploaded logos, and source validation.
- Added the imported SkillLayer brand, theme, and demo-readiness phase plans with Ralph loop task files for the brand rollout lane.

### Changed

- Updated server and runtime metadata defaults to use SkillLayer title and favicon values from the shared brand contract.
- Updated default logo rendering to use SkillLayer assets with fixed geometry while preserving enterprise logo display modes.
- Extended the project roadmap and brand TODOs with the Phase 08-10 SkillLayer rollout path.

## [0.6.1.0] - 2026-05-26

### Added

- Added focused admin sidebar coverage that verifies the six visible admin tabs, preserved section placement, hidden-route absence, and direct hidden-route access.
- Added Phase 7 planning, requirements, validation notes, and weekly retro snapshots for the admin panel UI restriction work.

### Changed

- Restricted the default admin sidebar to Language Models, Chat Preferences, Existing Connectors, Add Connector, Index Settings, and Users & Requests while keeping route authorization unchanged.
- Removed the main app Agents sidebar section and updated agent E2E flows to enter agent pages directly.

### Fixed

- Stabilized MCP E2E setup around expanded tool lists, exact asserted-tool toggles, and local API servers that are not running with integration-test mock LLM mode enabled.

## [0.6.0.0] - 2026-05-26

### Added

- Added Slack channel skill discovery so trust-packet authoring can derive candidate skills from indexed channel evidence and build approved source snapshots without requiring manual permalink intake.
- Added generated skill records, list/detail APIs, and SkillLayer frontend views for multiple generated skills with PR, projection, reviewed/import, and deletion status.
- Added GitHub App authentication support and expanded trust-packet refresh coverage for generated skill publishing, projection, and reviewed/import states.

### Changed

- Updated trust-packet authoring and tool policy flows to accept minimal Slack channel/candidate intake while deriving source metadata, runtime profile, and decisive evidence server-side.
- Extended generated skill status rendering, sidebar accessibility coverage, and LLM/tool-output handling for the Slack channel skill workflow.

### Fixed

- Fixed Slack candidate authoring to re-resolve selected candidates from server-approved evidence before synthesis, preventing client-supplied candidate metadata from shaping generated trust packets.
- Fixed projection refresh to include closed and merged GitHub pull requests, and clarified disabled delete controls while a generated skill is being removed.

## [0.5.0.0] - 2026-05-24

### Added

- Added server-derived reviewed/import verification for `send_discount_offer`, including trusted source snapshot, generation run, projection, exact-head, runtime profile, and runtime owner checks before recording runtime import eligibility.
- Added runtime-gate projection fields and reviewer UI copy so `/app/skills/send_discount_offer` can show whether WhatsApp runtime use is still locked or reviewed/import eligible without adding import, activation, sandbox, or execution controls.
- Added focused backend, database, frontend, and Playwright coverage for the reviewed/import gate, forged-request rejection, runtime-lock projection, and no-runtime-side-effect behavior.

### Changed

- Generalized pilot outcome runtime policy so `refund_eligibility` keeps its ElevenLabs owner contract while `send_discount_offer` can use a WhatsApp runtime owner from trusted authoring metadata.
- Updated the reviewed/import gate API to accept only candidate identity and derive decisive review, merge, head, check, blocker, and runtime facts server-side.
- Updated Phase 6 planning and fixture docs with the reviewed/import request contract, blocked response, eligibility response, and success-metric timestamp sources.

### Fixed

- Fixed runtime eligibility projection so a reviewed/import gate is only surfaced when the stored gate evidence matches the current projection PR URL, PR head, validated head, and check state.
- Fixed projection ETags to change when reviewed/import runtime eligibility changes.

## [0.4.0.0] - 2026-05-23

### Added

- Added run-aware trust-packet projection identity (`generation_run_id`) across persistence, API lookup, and frontend projection routing.
- Added lifecycle projection DTO support for queued/generating/no-artifact status responses while keeping runtime usage explicitly locked.
- Added an Alembic migration to persist projection run identity with source+run uniqueness and indexed run lookup.

### Changed

- Updated the generation worker path to publish authoring artifacts and persist projection cache state using the same run identity while keeping publish state separate from generation status.
- Updated `GET /trust-packet/skills/{skill_slug}` and `/app/skills` consumers to support `source_bundle_hash` + `run_id` status links and runtime-lock copy rendering.
- Updated planning/requirements/state docs to mark Phase 5 flow requirements verified and record the Phase 6 handoff state.

### Fixed

- Fixed projection cache read-back after upsert by forcing populate-existing reloads for deterministic returned state.
- Fixed DB test seeding for projection run FK coverage by creating matching generation runs in external-dependency and integration test helpers.
- Fixed integration projection fixture path handling by using absolute fixture paths derived from test file location.

## [0.3.0.0] - 2026-05-23

### Added

- Added a built-in `trust_packet_authoring` tool and constructor wiring so chat can return structured trust-packet authoring status through the existing tool runtime.
- Added strict Phase 4 trust-packet authoring request/result schemas and a dedicated authoring service with role-gated permission checks and durable state mapping.
- Added a migration that seeds `TrustPacketAuthoringTool`, keeps the seeded tool metadata idempotent, and attaches the tool to the default assistant persona.
- Added focused unit and integration coverage for trust-packet authoring request validation, permission boundaries, status mapping, and migration seeding expectations.

### Changed

- Extended trust-packet projection DB helpers with a direct skill+source lookup used by authoring status resolution.
- Updated migration and workflow integration tests to expect the new built-in trust-packet authoring tool in default assistant and tool-seeding surfaces.

### Fixed

- Hardened authoring projection result handling so unknown persisted publish states return a safe structured `projection_failed` response instead of throwing.

## [0.2.0.0] - 2026-05-23

### Added

- Added explicit Slack source intake models and validation for trust packets, including strict permalink or identity parsing, metadata handling, and approved-source snapshot creation.
- Added persistence for trust packet source metadata and approved Slack source snapshots, including a migration and DB model updates.
- Added broad unit and external-dependency test coverage for Slack source intake behavior and source snapshot hashing and persistence contracts.
- Added a trust-packet fixture quickstart document for source metadata and source-bundle flows.

### Changed

- Strengthened trust packet source snapshot hashing to include stable source identity semantics while preserving approval and ACL metadata normalization behavior.

### Fixed

- Finalized Slack source bundle intake checks to harden channel and workspace identity validation and prevent malformed or substituted source identities from being accepted.

## [0.1.0.0] - 2026-05-23

### Added

- Added generalized trust-packet draft artifact spec models and runtime profile/review-copy surfaces so draft skill artifacts can be generated for multiple skill shapes while preserving strict schema validation.
- Added focused trust-packet unit coverage for generalized artifact writing, injection-block behavior, rollback-on-failure behavior, package exports, and draft-lifecycle runtime guardrails.

### Changed

- Refactored draft artifact generation to route through `write_draft_skill_artifacts` and a reusable draft spec builder, while keeping `write_draft_trust_packet_artifacts` as the compatibility entry point for existing callers.

### Fixed

- Restored trust-packet runtime compatibility for existing import surfaces and lifecycle expectations after the generalized writer transition.

## [0.0.1.0] - 2026-05-23

### Added

- Added root release metadata so ship workflows can track four-part project versions and release notes.
- Added a decision-recording template for future product and architecture changes.
- Added acceptance-test expectations for the chat-to-PR T0 gates, source-bundle intake, reviewed/import runtime lock, and LLMFlow tracing coverage.

### Changed

- Clarified the `send_discount_offer` chat-to-PR planning gates around approved source-bundle IDs, revocation or expiration, duplicate PR behavior, disclosure checks, and runtime owner responsibilities.
- Tightened Phase 4 through Phase 6 context around durable run identity, source-bundle-aware projection lookups, and server-side reviewed/import verification.
