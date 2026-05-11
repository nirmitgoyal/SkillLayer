# Phase 3 Role-Gated Impact Review App Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** Scope split accepted during `/plan-eng-review` on 2026-05-11. Milestone 1 is C1-C2: product skeleton plus Dev review workspace. Hosted auth/database, Manager approval/export, full CI/CD, and deployment are gated later.

**Goal:** Build the first real Phase 3 SkillLayer frontend product slice for University Living-style lead-qualification changes: Dev opens an automatically updated `Lead_Qualification_Skill` package, reviews file changes, edits supported files, sees validation and coverage blockers, and submits a saved draft for Manager review. The later C3-C4 milestone adds Manager approve/reject and approved artifact export.

**Architecture:** Vite React frontend + local Fastify TypeScript API + shared TypeScript contracts + repo-owned local demo persistence for seeded users, review packages, draft versions, validation snapshots, diffs, and submit records. Runtime state must live under an ignored resettable path such as `tmp/impact-review-app/`; committed seed data stays synthetic. Reuse the existing `src/impact-review` safety, cross-reference, validation-summary, and rendering foundation as domain code, but introduce app-facing `skill_folder_update.v0` input now. Add `skill_approval_artifact.v0` in the later Manager approval/export milestone.

**Core product language:** The UI must not render specific downstream tool names. Use `chat surface`, `voice surface`, `downstream surface`, `implementation owner`, and `approved artifact`. Internal target IDs may remain private implementation details.

---

## Scope Boundary

This plan replaces the previous fixture-first prototype plan for the current branch, but it does not attempt the whole approval product in one implementation pass.

Milestone 1 includes:

- Vite React frontend app with Dev, Manager, and Admin surfaces.
- Fastify TypeScript API with seeded local auth, authorization, workflow commands, and read models.
- Repo-owned local demo persistence for synthetic users, roles, review packages, draft versions, validation snapshots, diffs, comments, and submit records.
- Shared contracts for roles, states, blocker codes, input packages, and UI-safe downstream labels.
- Package-backed inline editor for approved editable files only.
- Draft snapshot versions, validation reruns after save, stored diffs, stale-hash detection, and submit-for-Manager-review command.
- Vitest unit/API tests and Playwright E2E tests for the Dev review slice.
- Local build/test commands for the web and API apps.

Milestone 1 does not include:

- Raw CRM ingestion or raw CRM payload display.
- Direct mutation of downstream tools from SkillLayer.
- Generic enterprise workflow automation.
- Supabase Auth/Postgres, database migrations, row-level security policies, hosted deployment, or production CI/CD gates.
- Manager approve/reject, locked approved artifact export, PDF export, full audit timeline, SSO, billing, invitations, or line-level threaded comments.
- Real customer folders committed to this repo.

## What Already Exists

- `src/lead-qualification/*`: five-file folder contract, validator, content-lock hashing, PII scanning, path-boundary checks, report shape, and synthetic fixtures.
- `src/impact-review/schema.ts`: tested `skilllayer_impact_review.v0.1` read-model schema and closed registries.
- `src/impact-review/cross-reference.ts`: reference checks, fixture-safety checks, validation-summary mapping, and approval-helper logic.
- `src/impact-review/prototype.ts`: static HTML renderer that can remain useful for fixture previews, but is not the Phase 3 app.
- `tests/impact-review/*`: strong fixture/prototype coverage to preserve while adding the app layer.
- `.github/workflows/ci.yml`: existing Node 24 CI baseline for typecheck, tests, customer-artifact guard, scan, and validator fixture validation.
- `docs/impact-review-design.md`: useful fixture-prototype design contract, but it is not sufficient for the new role-gated app because it still references tool-specific handoff names.
- `/Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/lead-qualification-approval-workspace-20260509/variant-C-editor-connectors.png`: approved C.B shell for the SkillLayer operator workspace.
- `/Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/impact-review-handoff-workspace-20260510/variant-C.png`: approved impact-review content direction to embed inside the C.B shell, not replace it.

## Approved Design Direction

Classifier: app UI. This is a dense review workspace, not a marketing page.

The app must inherit the approved C.B operator shell:

```text
SkillLayer app shell
  left rail
    Connectors
    Workflows
    Suggested Skills
    Skills (active for this workflow)
  main workspace
    top review identity and state strip
    left/center file list, editor, diff, validation, coverage
    right readiness context, blockers, comments, and submit record
```

The first screen for a logged-in reviewer must be useful without explanation. If there is an active review, open the review workspace directly. If there is no active review, show the role-appropriate queue with one primary action or next step.

Approved visual references:

| Screen/Section | Mockup Path | Direction | Constraints |
| --- | --- | --- | --- |
| Operator shell | `/Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/lead-qualification-approval-workspace-20260509/variant-C-editor-connectors.png` | Dark SkillLayer workspace with left product rail, active Skills area, file rows, and inline editor. | Fix placeholder-like copy, avoid nested cards, and keep approval blockers more prominent than handoff context. |
| Impact review content | `/Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/impact-review-handoff-workspace-20260510/variant-C.png` | Impact/blocker content direction for affected rules, affected scenarios, validation state, and approval state. | Embed this content inside the C.B shell and replace tool names with product language. |

## Design Review Decisions

### Information Architecture

The review workspace must prioritize approval readiness, then the changed artifact, then secondary context.

```text
1. Review status
   "Approval blocked" or "Ready for Manager review"
   Review ID, folder name, current role, last saved version

2. Work surface
   File list -> selected file editor -> diff against previous approved version

3. Decision context
   Validation status, mapping status, chat coverage, voice coverage, active blockers

4. Human workflow
   Artifact-level comments, submit control, submitted-for-review record
```

If only three things can remain above the fold, keep: current approval readiness, changed file/diff, and the specific blocker or next action.

Navigation flow:

```text
Login
  -> role-aware redirect
      Dev -> review queue -> review workspace -> submit
      Manager -> pending approvals -> review workspace read-only context
      Admin -> users/roles -> review queue
```

### Interaction State Coverage

Every visible feature needs a user-facing state, not just a backend branch.

| Feature | Loading | Empty | Error | Success | Partial |
| --- | --- | --- | --- | --- | --- |
| Login | Submit button shows "Signing in" and disables duplicate submit. | No empty state. | Show user-safe auth error and keep email field populated. | Redirect to role-aware queue or active review. | Expired session banner explains that work is saved before re-auth. |
| Review queue | Skeleton rows preserve table shape. | "No reviews need your action" plus role-specific next step. | Retry action with safe error code. | Rows show review state, blocker summary, folder, timestamp, role action. | Some rows failed to load: show loaded rows plus retry. |
| Review workspace | Top state strip and editor skeleton load first. | If package has no changed files, show "No file changes in this package" and disable submit until validation explains why. | Keep last loaded snapshot visible if available and show retry. | Workspace shows saved draft version and allowed next action. | Missing diff/validation/comments panels show panel-specific fallback without hiding approval blockers. |
| Inline editor | Save button shows "Saving draft". | Empty file is explicit and still editable if file is whitelisted. | Show save error next to editor, preserve unsaved text, do not advance version. | Show saved draft version, timestamp, and validation rerun state. | Validation pending for latest save: show draft saved but approval not ready yet. |
| Diff viewer | Skeleton with previous/current column labels. | "No differences from previous approved version" with explanation. | Show safe diff failure and block submit until recomputed. | Show added/removed/changed sections tied to draft version. | Large diff truncates with expandable sections and exact hidden-line count. |
| Validation and coverage | Status chips show "Checking" with text, not color alone. | No coverage data means approval blocked with a named reason. | Failed validator shows stable blocker codes and safe fixes. | Passed state names mapping, chat, voice, validation, and fresh hash. | Some checks pass and some block: show grouped blockers first. |
| Comments | Existing comments skeleton. | "No comments yet" plus the one allowed artifact-level comment field. | Comment save failure preserves typed comment. | Saved comment shows author, role, and timestamp. | Draft comment survives navigation within the review. |
| Submit-for-review | Button reserves stable layout space. | Submit disabled until a valid draft exists. | API rejection displays server reason beside the control. | Submitted state records exact draft version for later Manager review. | Submit disabled while blockers remain and shows the blocking reason. |

### User Journey And Emotional Arc

| Step | User does | User feels | Plan must support |
| --- | --- | --- | --- |
| 1 | Dev opens an updated skill folder. | "What changed, and can I trust it?" | Status strip, changed files, diff, and blockers visible immediately. |
| 2 | Dev inspects diff and validation. | "Can I safely send this to a Manager?" | Validation and coverage are adjacent to the editor and tied to the current draft version. |
| 3 | Dev edits a supported file. | "Do my changes create new risk?" | Save creates a draft version, reruns validation, and keeps unsaved text recoverable. |
| 4 | Dev submits for Manager review. | "I need a clear handoff." | Submit confirmation names the version, blockers cleared, and Manager-visible summary. |
| 5 | Manager reviews the submitted artifact. | "What am I approving?" | Manager view opens on blocker/diff/approval summary, not the editor chrome. |
| 6 | Manager opens the submitted record. | "What would I be approving later?" | Milestone 1 shows submitted context without approve/reject actions. |
| 7 | Implementation owner handoff waits for the later milestone. | "Which source do I implement from?" | C3-C4 will add approved JSON/Markdown export from the locked artifact. |

Five-second test: the reviewer can identify folder, state, blocker, and next action without reading instructions.

Five-minute test: the reviewer can complete one save, validation rerun, submit, and Manager read-only review handoff without discovering hidden workflow rules.

Five-year test: the approved artifact is understandable later without private CRM payloads, tool-specific labels, or fragile UI state.

### AI Slop And Copy Guardrails

Reject generic SaaS dashboard patterns. The UI must not use a decorative KPI card grid, hero section, generic "AI workflow" copy, icon-in-circle feature cards, gradient blobs, or centered marketing composition.

Use utility copy:

- "Approval blocked"
- "Ready for Manager review"
- "Missing scenario coverage"
- "Chat surface coverage"
- "Voice surface coverage"
- "Approved artifact"
- "Downstream implementation owner"

Do not render:

- `n8n`
- `ElevenLabs`
- raw CRM record IDs
- raw before/after values
- "sync to tool"
- "write to workflow"
- "verified live"
- owner assignment or due-date language

Cards are allowed only for repeated entities such as files, blockers, changed scenarios, comments, and queue rows. The page structure itself should be layout, not cards inside cards.

### Design System Alignment

There is no root `DESIGN.md` yet. Until one exists, implement from this plan plus `docs/impact-review-design.md`, with these overrides for the full app:

- Keep the dark operator workspace and approved C.B shell.
- Replace tool-specific handoff target labels with display-facing downstream-surface language.
- Use restrained amber only for blockers and review-required states.
- Use green only for verified pass, ready, and approved states.
- Use red only for destructive failure or rejection, not routine warnings.
- Use visible labels beside status color for every state.
- Use stable component dimensions for left rail, file list, editor, status strip, and action bar to avoid layout shift.
- Treat `approval.md` as read-only in the UI with a visible lock reason.

Root design contract follow-up: promote these app-level rules into `DESIGN.md` before implementation reaches visual QA.

### Responsive And Accessibility

Viewport behavior:

| Viewport | Layout |
| --- | --- |
| Desktop >= 1200px | Left rail + main workspace + right approval context visible. Editor and diff can sit in tabs or split panes. |
| Tablet 768-1199px | Left rail collapses to icons with labels available on focus/hover. Approval context moves below the status strip, above secondary comments/export panels. |
| Mobile <= 767px | Bottom or top tab switcher for Files, Diff, Blockers, Comments, and Handoff. Approval readiness stays pinned above tabs. Primary action stays visible but never covers content. |

Accessibility requirements:

- Minimum touch target: 44px.
- Body text minimum: 16px.
- Contrast: 4.5:1 minimum for body text and controls.
- Keyboard order: left rail, review identity, blocker summary, file list, editor, diff, comments, actions, later-gate export placeholder.
- Focus state must be visible on every interactive control.
- Status changes from save, validation, submit, and stale update must be announced through an ARIA live region. Later C3-C4 must add reject and approve announcements.
- Form fields must have visible labels, not placeholder-only labels.
- Buttons must remain stable in width when labels change from idle to loading.

### Unresolved Design Decisions

| Decision needed | Default in this plan | If deferred, what happens |
| --- | --- | --- |
| Root design-system location | Add root `DESIGN.md` before visual QA. | Implementers rely on scattered plan prose and old fixture docs. |
| Mobile review navigation | Use tabs for Files, Diff, Blockers, Comments, and Handoff with pinned readiness summary. | The desktop sidebar may collapse into an unusable hidden menu. |
| Manager editor access | Managers can inspect files and diffs but cannot edit in Phase 3. | Approval authority and draft ownership become confusing. |
| Empty queue behavior | Role-specific "No reviews need your action" state with one next step. | Users see a dead dashboard or generic empty table. |

## NOT In Scope

- Rewriting the lead-qualification validator: reuse it through app services.
- Letting the browser edit arbitrary files or local filesystem paths: the app edits stored package snapshots only.
- Calling CRM, chat, or voice platforms directly: the app receives an already-produced update package and emits a submitted review record in Milestone 1.
- Hiding approval gates in frontend-only state: all approval decisions are API-enforced.
- Shipping a static gstack HTML artifact as the product: static HTML remains a reference/prototype path only.

## Data Flow

```text
CRM/update processor (outside Phase 3 app)
  -> skill_folder_update.v0 package
      -> local Fastify API validates package + stores package snapshot
          -> Dev queue read model
              -> Dev edits whitelisted files
                  -> draft artifact version + validation report + diff
                      -> Dev submit command
                          -> submitted review record for later Manager milestone
```

## State Machine

```text
updated
  -> dev_draft
      -> submitted
          -> later C3-C4 milestone: rejected -> dev_draft
          -> later C3-C4 milestone: approved -> exportable approved artifact
          -> stale_after_update -> dev_draft
```

Transition guards:

- `updated -> dev_draft`: valid `skill_folder_update.v0` package only.
- `dev_draft -> submitted`: Dev role, saved draft snapshot, validation completed, package loaded.
- `submitted -> stale_after_update`: source package hash or folder hash changes after submission.
- Later C3-C4 milestone only: `submitted -> rejected`: Manager role, rejection reason required.
- Later C3-C4 milestone only: `submitted -> approved`: Manager role, not submitting Dev, no blockers, validation passed, fresh hash, all required surfaces complete.

## Accepted Review Decisions

- D1: Split scope. Implement C1-C2 first, then gate Supabase Auth/Postgres, production CI/CD, hosted deployment, Manager approve/reject, and artifact export after the Dev review workflow proves useful.
- D2: Add `skill_folder_update.v0` now; keep `skilllayer_impact_review.v0.1` as a derived read model. Add `skill_approval_artifact.v0` in the later Manager approval/export milestone.
- D3: Keep internal target IDs private, add display-facing downstream-surface labels, and test that UI never renders tool names.
- D4: Use seeded local auth and repo-owned demo persistence in Milestone 1, behind interfaces that can later swap to Supabase Auth/Postgres.
- D5: Use Vite React app + separate local Fastify API now; hosted Postgres/auth provider is a later gate.
- D6: Add shared domain/contracts module consumed by frontend, API, fixtures, local demo store, and tests.
- D7: Encode Milestone 1 workflow transitions as explicit command functions with guard/result types and audit-event output.
- D8: Use package-backed editor model with editable file whitelist, draft snapshots, save-time validation, and stored diffs.
- D9: Add contract, command, API, and Playwright tests for the Dev review slice before expanding to Manager approval/export.
- D10: Add explicit queue-summary and review-detail read models.
- D11: Run validation/diff synchronously per saved draft version with size caps, version IDs, and stale-result rejection.

---

## Task 1: Restructure Project For Milestone 1 App

**Files:**

- Create `apps/web/` for Vite React frontend.
- Create `apps/api/` for Fastify API.
- Create `packages/contracts/` for shared schemas, states, roles, blockers, downstream display labels, and DTOs.
- Move or re-export reusable impact-review domain code without breaking current imports.
- Update root `package.json` and `tsconfig.json`. Keep CI changes limited to preserving the current baseline until Milestone 1 proves the workflow.

- [ ] Add workspace-aware scripts:
  - `dev:web`
  - `dev:api`
  - `build:web`
  - `build:api`
  - `test:unit`
  - `test:e2e`
  - `test:api`
- [ ] Keep existing validator commands working:
  - `validate:lead-qualification`
  - `assert:no-customer-artifacts`
  - `scan:customer-artifacts`
- [ ] Add TypeScript project references or equivalent build boundaries so browser code cannot import server-only modules.
- [ ] Preserve existing `npm run typecheck` and `npm test` behavior during the transition.
- [ ] Do not add Supabase, database migrations, production deployment config, or hosted auth setup in Milestone 1.

Verification:

```bash
npm run typecheck
npm test
npm run assert:no-customer-artifacts
```

## Task 2: Add Shared Contracts

**Files:**

- Create `packages/contracts/src/skill-folder-update.ts`.
- Create `packages/contracts/src/review-state.ts`.
- Create `packages/contracts/src/roles.ts`.
- Create `packages/contracts/src/downstream-surfaces.ts`.
- Create `packages/contracts/src/impact-read-model.ts`.
- Create `tests/contracts/*.test.ts`.

- [ ] Define `skill_folder_update.v0` with org, review, folder files, previous/updated version hashes, sanitized source summary, mapping/coverage, and validation summary.
- [ ] Add adapter from `skill_folder_update.v0` to `skilllayer_impact_review.v0.1` read model.
- [ ] Add UI-safe downstream labels for `chat_surface` and `voice_surface`.
- [ ] Keep private implementation target IDs out of frontend display DTOs.

Tests:

- [ ] Valid update package parses.
- [ ] Invalid schema versions reject.
- [ ] Raw CRM fields reject.
- [ ] Missing required folder files reject.
- [ ] Adapter preserves existing impact-review behavior.
- [ ] UI display DTOs never contain `n8n`, `ElevenLabs`, or other tool-specific copy.

## Task 3: Add Local Demo Persistence

**Files:**

- Create `apps/api/src/store/*`.
- Create `apps/api/src/seed/*`.
- Create `tests/api/store/*.test.ts`.

Milestone 1 local entities:

- `seeded_users`
- `role_memberships`
- `review_packages`
- `review_versions`
- `review_comments`
- `review_audit_events`

Recommended shape:

```text
review_packages
  id, org_id, review_id, state, package_hash, package_snapshot,
  current_version_id, submitted_version_id, submitted_by, submitted_at

review_versions
  id, review_package_id, version_number, created_by,
  folder_snapshot, validation_snapshot, diff_snapshot,
  content_hash, created_at
```

- [ ] Store exact package and draft snapshots in repo-owned local demo persistence.
- [ ] Keep runtime state under an ignored resettable path such as `tmp/impact-review-app/`.
- [ ] Commit synthetic seed fixtures only; never commit runtime state or real customer folders.
- [ ] Keep a deterministic reset seed for Dev, Manager, and Admin personas.
- [ ] Keep the persistence interface narrow enough to swap to Supabase later.
- [ ] Add uniqueness checks for review IDs inside the seeded org.
- [ ] Keep PII/raw CRM safety checks before insert.

Tests:

- [ ] Local store resets from seed deterministically.
- [ ] Reset deletes runtime state without touching committed synthetic fixtures.
- [ ] Duplicate review IDs reject inside an org.
- [ ] Role membership lookup is scoped by org and seeded user.
- [ ] Audit events persist for every command.
- [ ] Draft snapshots are immutable once a newer draft version is created.

## Later Gate: Add Hosted Database And Persistence Model

Do not execute this in Milestone 1. Reopen after the Dev review slice proves useful and the team confirms customer-demo deployment needs.

- Add Supabase migrations for `orgs`, `profiles`, `org_memberships`, `review_packages`, `review_versions`, `review_comments`, `review_audit_events`, and `approval_artifacts`.
- Add row-level security or a documented API-only service-role containment model with tests.
- Add migration checks, hosted seed data, and production rollback docs.

## Task 4: Add Fastify API Foundation

**Files:**

- Create `apps/api/src/server.ts`.
- Create `apps/api/src/routes/*`.
- Create `apps/api/src/auth/*`.
- Create `apps/api/src/repositories/*`.
- Create `apps/api/src/read-models/*`.
- Create `apps/api/src/workflow/*`.
- Create `tests/api/*.test.ts`.

- [ ] Create Fastify app with typed route schemas.
- [ ] Add seeded local session verification behind an auth interface that can later swap to Supabase JWT verification.
- [ ] Add auth context with user ID, org ID, and roles.
- [ ] Add error envelope with stable codes and user-safe messages.
- [ ] Add request/response validation for every route.
- [ ] Add CORS policy for the frontend origin only.
- [ ] Add health/readiness route that does not expose secrets.

Required routes:

- `GET /healthz`
- `GET /api/me`
- `GET /api/reviews`
- `GET /api/reviews/:reviewId`
- `POST /api/reviews/import`
- `POST /api/reviews/:reviewId/draft`
- `POST /api/reviews/:reviewId/submit`
- `GET /api/admin/users`
- `POST /api/admin/users/:userId/roles`

Tests:

- [ ] Missing token returns 401.
- [ ] Expired/invalid local session returns 401.
- [ ] Wrong org returns 403.
- [ ] Wrong role returns 403.
- [ ] Invalid request body returns 400 with stable error code.
- [ ] Server errors never echo raw source package text.

## Task 5: Add Workflow Commands

**Files:**

- Create `apps/api/src/workflow/commands.ts`.
- Create `apps/api/src/workflow/evaluate-submit-readiness.ts`.
- Create `apps/api/src/workflow/diff.ts`.
- Create `apps/api/src/workflow/validation.ts`.
- Create `tests/workflow/*.test.ts`.

Commands:

- `importUpdatePackage`
- `saveDraft`
- `submitForManagerReview`
- `markReviewStale`

Each command must:

- [ ] Accept typed input and auth context.
- [ ] Load current review and version under the right org.
- [ ] Check role and state transition.
- [ ] Return typed success or typed failure.
- [ ] Write an audit event.
- [ ] Avoid raw CRM echo in errors.

Submit gate:

- [ ] Add `evaluateSubmitReadiness()` that computes all issues internally for Dev submission.
- [ ] Include Dev role, state, saved draft, mapping, coverage, validation, stale hash, scenario coverage, and unsafe-source checks.
- [ ] Make API submit route call this gate only.
- [ ] Keep Manager approval predicates out of Milestone 1 except as documented later-gate requirements.

Tests:

- [ ] Every Milestone 1 allowed transition succeeds.
- [ ] Every Milestone 1 forbidden transition fails with a stable code.
- [ ] Non-Dev submit fails.
- [ ] Stale submitted review cannot be resubmitted without returning to draft.
- [ ] Blocked validation cannot submit.
- [ ] Unknown references cannot submit.
- [ ] Unsafe source summary cannot submit.
- [ ] Audit event is written for success and security-relevant failure.

## Task 6: Add Package-Backed Editor And Diff Model

**Files:**

- Create `apps/api/src/editor/*`.
- Create `apps/web/src/features/reviews/editor/*`.
- Create `tests/editor/*.test.ts`.

- [ ] Whitelist editable files:
  - `README.md`
  - `current_flow_audit.md`
  - `skill_contract.json`
  - `scenarios.json`
- [ ] Keep `approval.md` read-only.
- [ ] Save edits to a draft snapshot, not local filesystem.
- [ ] Validate after every save.
- [ ] Materialize stored draft snapshots into a controlled OS-temp folder before calling the existing validator, then clean it up.
- [ ] Never accept browser-provided local filesystem paths for validation or diffing.
- [ ] Compute diff from stored previous approved/current draft snapshots.
- [ ] Tie validation and diff results to a specific draft version ID.
- [ ] Reject stale validation results if a newer draft exists.
- [ ] Enforce file size and JSON depth caps.

Tests:

- [ ] Editable file saves and creates a new draft version.
- [ ] `approval.md` save is rejected.
- [ ] Unknown file path save is rejected.
- [ ] Validation reruns after save.
- [ ] Validation materialization uses only stored snapshots and rejects path traversal.
- [ ] Old validation result cannot update newer draft state.
- [ ] Diff output references stored snapshots only.

## Task 7: Add React Frontend

**Files:**

- Create `apps/web/src/app/*`.
- Create `apps/web/src/features/auth/*`.
- Create `apps/web/src/features/reviews/*`.
- Create `apps/web/src/features/admin/*`.
- Create `apps/web/src/shared/api/*`.
- Create `apps/web/src/shared/components/*`.

Screens:

- Login/sign-out.
- Dev review queue.
- Manager pending approvals queue read-only placeholder for submitted records.
- Admin users/roles page for seeded local role assignment.
- Review workspace:
  - file list,
  - inline editor,
  - diff viewer,
  - validation status,
  - mapping/chat/voice coverage status,
  - artifact-level comments,
  - submit control and disabled reasons.

UI rules:

- [ ] First viewport is the usable review workspace, not a landing page.
- [ ] Use work-focused, dense operator UI.
- [ ] Preserve the approved C.B shell: left product rail, active Skills section, central file/editor workspace, and right approval context.
- [ ] No raw CRM records or raw before/after values.
- [ ] No visible tool-specific downstream names.
- [ ] Approval blockers remain visible across desktop, tablet, and mobile.
- [ ] Disabled controls include adjacent reason text.
- [ ] Text labels, not color alone, communicate state.
- [ ] Keyboard focus states are visible.
- [ ] Manager view shows submitted review context but does not approve or reject in Milestone 1.
- [ ] Dev view opens on work context: changed file, diff, validation status, save state, submit readiness.
- [ ] Admin page stays small: user list, role assignment, save config, and no approval bypass language.
- [ ] Queue rows show folder, state, blocker summary, last update, role action, and safe downstream-surface labels.
- [ ] Empty, loading, error, success, and partial states follow the Interaction State Coverage table above.
- [ ] Mobile uses explicit tabs for Files, Diff, Blockers, Comments, and Handoff with approval readiness pinned above tabs.
- [ ] ARIA live regions announce save, validation, submit, and stale-update state changes. Reject and approve announcements belong to the later Manager approval milestone.

Frontend component boundaries:

- [ ] `ReviewShell`: approved app shell, left rail, top state strip, responsive layout.
- [ ] `ReviewQueue`: role-aware queue rows and empty/error/loading states.
- [ ] `ReviewWorkspace`: composes file list, editor, diff, blockers, comments, and actions.
- [ ] `ApprovalReadinessPanel`: server-computed blockers and next action; never duplicated as frontend-only logic.
- [ ] `ArtifactEditor`: whitelisted file editor with draft version and validation state.
- [ ] `ArtifactDiff`: previous approved versus current draft diff tied to version ID.
- [ ] `ArtifactComments`: artifact-level comments only.
- [ ] `ApprovalActions`: submit, disabled reasons, loading states, and later-gate placeholders for approve/reject/export.

Design verification:

- [ ] Screenshot-test desktop, tablet, and mobile review workspace after the first UI pass.
- [ ] Check that the first viewport shows folder, approval state, blocker or next action, and selected file/diff.
- [ ] Check long folder names, long blocker codes, long comments, no reviews, many reviews, expired session, and stale submitted review.
- [ ] Check forbidden copy in rendered DOM, screenshots, and exported Markdown.

## Task 8: Add Read Models

**Files:**

- Create `apps/api/src/read-models/review-queue.ts`.
- Create `apps/api/src/read-models/review-detail.ts`.
- Create `tests/read-models/*.test.ts`.

- [ ] Queue summary endpoint returns one row per review with state, blocker summary, updated timestamp, assigned role visibility, and safe display labels.
- [ ] Detail endpoint returns one complete workspace payload with current draft, previous approved snapshot, diff, validation, comments, role actions, and later-gate export availability.
- [ ] Avoid N+1 queries by loading each list/detail screen with one API response.
- [ ] Keep raw table shape out of frontend DTOs.

Tests:

- [ ] Dev queue excludes Manager-only submitted reviews not relevant to Dev.
- [ ] Manager queue includes submitted reviews and excludes drafts.
- [ ] Detail payload includes allowed actions computed server-side.
- [ ] DTOs contain UI-safe downstream labels only.

## Task 9: Add Playwright E2E

**Files:**

- Create `playwright.config.ts`.
- Create `tests/e2e/*.spec.ts`.
- Add CI browser setup.

E2E paths:

- [ ] Dev logs in, opens queue, edits a file, saves draft, sees validation rerun, submits.
- [ ] Manager logs in and sees submitted review context as pending later approval.
- [ ] Non-Dev submit is blocked.
- [ ] Stale-after-update disables approval.
- [ ] Responsive desktop/tablet/mobile smoke.
- [ ] Keyboard path reaches critical controls in order.
- [ ] UI forbidden-copy check: no `n8n`, `ElevenLabs`, raw CRM, raw payload, sync/write, owner assignment, due date, or verified-live claims.
- [ ] Empty queue shows role-specific next step, not a blank table.
- [ ] API failure keeps the last loaded review visible when possible and shows a retry path.
- [ ] Long names and long blocker text do not overflow buttons, rows, status strips, tabs, or action panels.
- [ ] Approval readiness remains visible before and after mobile tab switches.

## Task 10: Add Local API Integration Tests

**Files:**

- Create `tests/api/*.test.ts`.
- Add local seed/reset docs/scripts.

- [ ] Seed test org, users, roles, and review package.
- [ ] Verify local session failures.
- [ ] Verify role checks on each mutation route.
- [ ] Verify org scoping across seeded orgs.
- [ ] Verify audit persistence.
- [ ] Verify submit record is tied to an immutable draft snapshot.

## Task 11: Add Local Build And Later Distribution Gate

**Files:**

- Update local build docs.
- Add environment variable examples for local API/web execution only.

Local gates:

- [ ] `npm ci`
- [ ] `npm run typecheck`
- [ ] `npm test`
- [ ] `npm run test:api`
- [ ] `npm run test:e2e`
- [ ] `npm run build:api`
- [ ] `npm run build:web`
- [ ] `npm run assert:no-customer-artifacts`
- [ ] `npm run scan:customer-artifacts`
- [ ] `npm run validate:lead-qualification -- fixtures/lead-qualification/valid`

Later distribution gate must specify before customer demo:

- frontend host,
- API host,
- Supabase project setup,
- migration process,
- required environment variables,
- preview deployment behavior,
- production deployment behavior,
- rollback plan.

## Task 12: Final Verification

Run:

```bash
npm run typecheck
npm test
npm run test:api
npm run test:e2e
npm run build:api
npm run build:web
npm run assert:no-customer-artifacts
npm run scan:customer-artifacts
npm run validate:lead-qualification -- fixtures/lead-qualification/valid
```

Expected:

- Typecheck passes.
- Unit/contract/workflow tests pass.
- Local API/store integration tests pass against the deterministic seed.
- Playwright tests pass.
- API and web builds pass.
- No tracked customer artifacts are present.
- Local artifact scanner finds no unsafe customer data.
- Lead-qualification fixture validation passes.

## Failure Modes To Cover

| Codepath | Failure mode | Test | Error handling | User experience |
| --- | --- | --- | --- | --- |
| Import package | Raw CRM payload or invalid schema | Contract + API tests | Reject with safe error | User sees package rejected |
| Save draft | Unknown file or `approval.md` edit | Editor tests | Reject mutation | Dev sees save error |
| Save draft | Snapshot materialization path failure | Editor/workflow tests | Reject validation and preserve draft | Dev sees validation retry path |
| Save draft | Older validation finishes after newer save | Workflow tests | Reject stale result by version ID | Dev sees latest validation only |
| Submit | Draft has validation blockers | Workflow tests | Block submit | Dev sees blockers |
| Submit | Non-Dev user attempts submit | Workflow/API/E2E tests | Reject command | Submit stays unavailable |
| Submit | Stale folder hash | Workflow/API/E2E tests | Move to stale state | Dev sees renewed review required |
| Submit | Unknown references or unsafe source | Workflow tests | Block submit | Dev sees safe blocker |
| Queue | Many reviews | Read-model tests | Single summary query | Queue remains responsive |

No critical failure mode may be silent.

## Test Coverage Diagram

```text
CODE PATHS                                                   USER FLOWS
[existing] src/impact-review/*                               [planned] Dev review flow [->E2E]
  |-- [TESTED-3] schema parsing and closed registries           |-- login as seeded Dev
  |-- [TESTED-3] cross-reference and fixture safety             |-- open review queue
  `-- [TESTED-3] static prototype safety rendering              |-- open updated skill folder
                                                               |-- inspect file, diff, validation, coverage
[planned] packages/contracts/*                                |-- edit supported file
  |-- [GAP->PLAN] skill_folder_update.v0 parse/reject          |-- save draft, rerun validation
  |-- [GAP->PLAN] downstream display DTO forbidden-copy        `-- submit saved version for Manager review
  `-- [GAP->PLAN] adapter to impact read model

[planned] apps/api/*                                          [planned] Manager read-only flow [->E2E]
  |-- [GAP->PLAN] seeded local session auth                     |-- login as seeded Manager
  |-- [GAP->PLAN] org/role checks on every mutation             |-- see submitted review context
  |-- [GAP->PLAN] import package safety                         `-- cannot approve/reject in Milestone 1
  |-- [GAP->PLAN] local store reset and immutable drafts
  |-- [GAP->PLAN] snapshot-to-temp validation adapter          [planned] Admin role config [->E2E]
  |-- [GAP->PLAN] stale validation result rejection             |-- login as seeded Admin
  |-- [GAP->PLAN] submit readiness gate                         `-- edit seeded role list without approval bypass
  `-- [GAP->PLAN] queue/detail read models

[planned] apps/web/*                                          [planned] Error and boundary states
  |-- [GAP->PLAN] shell, queue, workspace, editor, diff          |-- invalid session
  |-- [GAP->PLAN] disabled submit reasons                       |-- API failure with last snapshot visible
  |-- [GAP->PLAN] responsive desktop/tablet/mobile              |-- long names and blocker text
  |-- [GAP->PLAN] keyboard order and ARIA live updates          |-- empty queue
  `-- [GAP->PLAN] forbidden rendered copy                       `-- stale-after-update

COVERAGE TARGET: Existing impact-review code 3/3 covered.
Milestone 1 planned paths 24/24 have required tests in this plan.
QUALITY TARGET: TESTED-3 behavior + edge + error for contracts, workflow commands, API, and E2E.
```

## Worktree Parallelization Strategy

| Step | Modules touched | Depends on |
| --- | --- | --- |
| Contracts | `packages/contracts/`, `tests/contracts/` | — |
| Local store | `apps/api/src/store/`, `apps/api/src/seed/`, `tests/api/store/` | Contracts |
| API foundation | `apps/api/` | Contracts, Local store |
| Workflow commands | `apps/api/src/workflow/`, `tests/workflow/` | Contracts, Local store, API foundation |
| Editor/diff | `apps/api/src/editor/`, `apps/web/src/features/reviews/editor/` | Contracts, Workflow |
| Frontend shell | `apps/web/` | Contracts, API DTOs |
| E2E | `tests/e2e/`, `playwright.config.ts` | API, Frontend, Local store |
| Local build/docs | README/local app docs | All build/test scripts |

Parallel lanes:

- Lane A: Contracts -> adapter tests.
- Lane B: Local store/seed after Contracts.
- Lane C: Frontend shell after Contracts, using mocked API DTOs.
- Lane D: API foundation after Contracts and Local store.
- Lane E: Workflow/editor after API foundation and Local store.
- Lane F: E2E and local build/docs after API + Frontend + Local store converge.

Execution order:

1. Launch Lane A first.
2. Launch Lane B and Lane C in parallel after contracts stabilize.
3. Launch Lane D after local store and contracts are usable.
4. Launch Lane E after API foundation lands.
5. Launch Lane F after the first end-to-end Dev/Manager flow exists.

Conflict flags:

- `packages/contracts/` is a shared dependency. Keep it sequential until schema names stabilize.
- `apps/api/src/workflow/` and `apps/api/src/routes/` should not be edited independently without clear route/command ownership.
- `apps/web/src/features/reviews/` will be conflict-prone if editor, queue, and approval controls are built in the same files. Split components early.

## Review Completion Summary

- Step 0: Scope Challenge — scope reduced per D1 to Milestone 1 C1-C2 app slice.
- Architecture Review: 3 issues found and resolved: full-app overreach, local runtime-store boundary, and snapshot-only validation boundary.
- Code Quality Review: 2 issues found and resolved: stale C3-C4 implementation copy and stale frontend-graduation TODO.
- Test Review: coverage diagram produced, 0 unplanned Milestone 1 gaps remaining after adding local store, snapshot validation, API, and E2E requirements.
- Performance Review: no new issues after keeping queue/detail read models server-computed and one-response-per-screen.
- Design Review: prior review remains applicable for workspace shell, interaction states, responsive behavior, and anti-slop copy rules; root `DESIGN.md` still needs to be promoted before visual QA.
- NOT in scope: written and updated for hosted auth/database, Manager approval/export, CI/CD, and deployment gates.
- What already exists: written.
- TODOS.md updates: hosted approval product graduation TODO updated for the accepted split.
- Failure modes: no unresolved critical silent gaps after planned tests.
- Outside voice: skipped.
- Parallelization: 6 lanes, 3 early parallel lanes after contracts stabilize.
- Lake Score: 4/4 accepted recommendations chose the complete option.
- Overall design score: 8/10 from prior design review. Remaining gap: root design-system contract should be promoted before visual QA.

## GSTACK REVIEW REPORT

| Review | Trigger | Why | Runs | Status | Findings |
|--------|---------|-----|------|--------|----------|
| CEO Review | `/plan-ceo-review` | Scope & strategy | 0 | — | Not run for this implementation rewrite |
| Codex Review | `/codex review` | Independent 2nd opinion | 0 | — | Not run |
| Eng Review | `/plan-eng-review` | Architecture & tests (required) | 1 | CLEAR | 5 issues resolved, 0 critical gaps |
| Design Review | `/plan-design-review` | UI/UX gaps | 1 | ISSUES OPEN | score: 5/10 -> 8/10, 7 design decisions added |
| DX Review | `/plan-devex-review` | Developer experience gaps | 0 | — | Not run |

- **UNRESOLVED:** 1 design-system follow-up remains: create/promote root `DESIGN.md` before visual QA.
- **VERDICT:** ENG CLEARED FOR MILESTONE 1 — implementation can proceed on C1-C2 only. Hosted auth/database, Manager approval/export, and deployment require a later gate.
