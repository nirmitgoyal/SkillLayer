<!-- /autoplan restore point: /Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/main-autoplan-restore-20260512-134344.md -->

# Milestone 2 GitHub PR-Backed Skill Updates Implementation Plan

**Status:** AUTOPLAN_APPROVED_AS_IS

**Approved:** 2026-05-12. User accepted the final gate as-is.

**Goal:** Replace the local approval/export loop with a GitHub PR-backed skill update loop. SkillLayer creates and tracks pull requests in each company's private skill repository, then shows updated skill names in the product Skills tab.

**Core product boundary:** SkillLayer owns PR creation, PR metadata sync, package validation, and a names-only Skills tab. The User reviews, edits, and pushes the updated skill folder in the private GitHub repository outside SkillLayer.

**Explicitly removed from this plan:** role personas, RBAC, in-product folder editing, in-product approve/request-changes actions, Manager/Admin concepts, and `skill_approval_artifact.v0` export.

**Reference inputs:**

- User revision on 2026-05-12: remove roles/RBAC and switch to the GitHub PR flow.
- GitHub example: `anthropics/skills/skills/algorithmic-art`, a skill folder containing `SKILL.md`, `LICENSE.txt`, and `templates/`.
- Agent Skills spec: a skill is a folder with required `SKILL.md`; `SKILL.md` has YAML frontmatter; `name` and `description` are required; `name` must match the parent directory and use lowercase letters, numbers, and hyphens.
- Packaging rule from user: ZIP contains the skill folder as the archive root, not loose files at the ZIP root.

## Accepted Flow

1. SkillLayer detects or receives an updated skill package for a company.
2. SkillLayer validates the package against SkillLayer safety checks and Agent Skills folder rules.
3. SkillLayer creates or updates a PR in that company's private GitHub repo.
4. SkillLayer stores only PR metadata, package validation metadata, changed skill names, and the latest observed PR head SHA.
5. The Skills tab shows the updated skill names only.
6. The User opens the private repo/PR in GitHub or local Git tooling, reviews/edits the updated folder, and pushes commits to the PR branch. This is outside SkillLayer.
7. SkillLayer receives a GitHub webhook or polling result for the PR update.
8. The Skills tab marks those skill names as `Update received` after the server records a private repo sync update.

## Naming Decision

The product may display the customer-readable label `Lead_Qualification_Skill`, because that is the language already used with the buyer. The Git-packaged Agent Skill folder should be spec-compliant:

```text
skills/
  lead-qualification-skill/
    SKILL.md
    resources/
```

`SKILL.md` frontmatter:

```yaml
---
name: lead-qualification-skill
description: Updates and validates University Living lead qualification behavior for skill-compatible agents. Use when reviewing lead qualification policy, routing, budget, handoff, or scenario changes.
---
```

SkillLayer stores both:

- `displayName`: `Lead_Qualification_Skill`
- `agentSkillName`: `lead-qualification-skill`

This keeps the product readable while preserving cross-platform Agent Skills compatibility. If the private company repo must keep the legacy underscore folder name, this plan requires an explicit compatibility exception and a failing spec-compliance warning.

## Product Scope

### In Scope

- One private GitHub repo per company.
- Company repo config in local synthetic seed data, using the same shape that a later customer repo setup can fill.
- GitHub adapter boundary with a fake local adapter as the default.
- Env-gated real GitHub adapter implementation covered by mocked tests only.
- Idempotent create-or-update PR behavior for each skill update.
- PR branch creation with deterministic branch naming.
- PR metadata sync from webhooks and a polling fallback.
- Skills tab list showing updated skill names only.
- Package validation for Agent Skills folder layout and ZIP-root correctness.
- Synthetic `lead-qualification-skill` fixture based on the open Agent Skills structure.
- Documentation for private repo setup, packaging, and local smoke testing.

### Not In Scope

- Product-owned review or editing of skill folder contents.
- Product-owned approve, reject, or request-changes workflow.
- Role-specific screens, role switching, role mutation APIs, RBAC matrices, or permission demos.
- Rendering raw customer CRM data, private skill folder contents, full diffs, or scenario payloads in the Skills tab.
- Merging PRs, resolving conflicts, or editing files in GitHub on behalf of the User.
- Callable API/runtime enforcement for chat, voice, CRM, n8n, or ElevenLabs.
- Real customer GitHub App installation, permission grants, or live private-repo writes.
- Real customer skill folders committed to this repo.

## Existing Code Leverage

| Existing Surface | Reuse | Change Needed |
|---|---|---|
| `src/lead-qualification/*` | Reuse validator, hashing, PII checks, path-boundary safety, report shape. | Add Agent Skills folder/package checks on top of current folder validation. |
| `packages/contracts/src/skill-folder-update.ts` | Reuse as the input concept for updated skill metadata. | Replace review-submission semantics with PR-backed update semantics. |
| `packages/contracts/src/read-models.ts` | Reuse DTO export boundary. | Add `SkillUpdatePr`, `SkillListItem`, and `SkillPackageValidation` read models. |
| `apps/api/src/store/local-json-store.ts` | Reuse local deterministic persistence. | Store company repo config, skill update records, PR metadata, webhook deliveries, and sync state. |
| `apps/api/src/routes/reviews.ts` | Replace as product route family. | Move PR-backed behavior into `skill-updates` and `skills` routes. |
| `apps/web/src/features/reviews/*` | Reuse layout patterns only where useful. | Replace review workspace with a focused Skills tab. No folder editor. |
| `tests/security/scan-customer-artifacts.test.ts` | Keep as safety gate. | Add synthetic private-repo fixture checks and no-content-rendering assertions. |

## Architecture

```text
CRM/change detector or local seed
        |
        v
Skill update materializer
        |
        v
Agent Skill package validator
        |
        v
GitHub adapter boundary
  | create/update branch
  | create/update PR
  | read PR head SHA/status
        |
        v
Local store
  | company repo config
  | update record
  | PR metadata
  | package validation summary
  | changed skill names only
        |
        v
API read models
        |
        v
Skills tab
  | skill names
  | update status
  | safe update timestamp
```

### GitHub Adapter

Create `apps/api/src/github/skill-repo-adapter.ts`:

```ts
export interface SkillRepoPrInput {
  companyId: string;
  repo: {
    owner: string;
    name: string;
    defaultBranch: string;
  };
  updateId: string;
  branchName: string;
  skillFolders: Array<{
    displayName: string;
    agentSkillName: string;
    relativePath: string;
    files: Array<{
      path: string;
      content: string;
    }>;
  }>;
  summary: {
    title: string;
    body: string;
    validationSummaryHash: string;
  };
}

export interface SkillRepoPr {
  provider: "github";
  repoFullName: string;
  prNumber: number;
  prUrl: string;
  branchName: string;
  baseBranch: string;
  headSha: string;
  state: "open" | "closed" | "merged";
}

export interface SkillRepoAdapter {
  createOrUpdateSkillPr(input: SkillRepoPrInput): Promise<SkillRepoPr>;
  getPullRequest(repoFullName: string, prNumber: number): Promise<SkillRepoPr>;
}
```

Implement two adapters:

- `FakeSkillRepoAdapter` for tests and local smoke runs.
- `GitHubSkillRepoAdapter` behind explicit environment configuration, covered by mocked tests and disabled by default in the local proof.

The env-gated adapter defines the future real-GitHub boundary, but Milestone 2 does not require customer GitHub App installation, permission grants, or live private-repo writes. When that graduation gate opens, the adapter should use a GitHub App installation token, not a personal access token. The app needs the smallest viable permissions: repository contents write, pull requests write, metadata read, and webhook delivery for pull request events.

### Data Model

Add store records:

```ts
export interface CompanySkillRepoConfig {
  companyId: string;
  repoProvider: "github";
  repoFullName: string;
  defaultBranch: string;
  skillsRoot: "skills";
  installationId?: string;
  active: boolean;
}

export interface SkillUpdateRecord {
  updateId: string;
  companyId: string;
  status:
    | "validation_failed"
    | "pr_create_failed"
    | "pr_created"
    | "pr_updated"
    | "sync_failed";
  changedSkills: Array<{
    displayName: string;
    agentSkillName: string;
    relativePath: string;
  }>;
  validationSummaryHash: string;
  repoFullName?: string;
  prNumber?: number;
  prUrl?: string;
  branchName?: string;
  headSha?: string;
  latestObservedPrHeadSha?: string;
  createdAt: string;
  updatedAt: string;
  lastSyncedAt?: string;
}

export interface GithubWebhookDelivery {
  deliveryId: string;
  event: "pull_request";
  repoFullName: string;
  prNumber: number;
  action: string;
  headSha: string;
  receivedAt: string;
}
```

### Idempotency

Idempotency means repeated calls for the same logical update return the same open PR instead of creating duplicates.

- Deterministic branch: `skilllayer/update-${updateId}`.
- `updateId` must already be lowercase branch-safe text using only letters, numbers, `.`, `_`, and `-`; reject lossy forms that would normalize onto another update branch.
- Deterministic PR title: `SkillLayer update: ${changedSkillNames.join(", ")}`.
- If an open PR already exists for the update branch, remove stale files under the skill folder, update current files, and append a short PR body section with the new validation summary hash.
- If the same `validationSummaryHash` and same `headSha` already exist, return the existing PR metadata with no write.

### Security And Privacy

- Verify GitHub webhook signatures before reading payload fields.
- Ignore webhook events for repos that do not match `CompanySkillRepoConfig`.
- Never render raw skill folder content, raw CRM data, or Git diffs in the Skills tab.
- Store only names, PR metadata, validation hashes, and status.
- Keep customer folders out of this repo. Test fixtures stay synthetic.
- Reject package paths that escape the configured `skills/` root.
- Reject symlinks, hidden root files, unexpected archive roots, and ZIPs that place files directly at the archive root.
- Redact GitHub API errors before returning them to the browser.

## API Plan

| Route | Method | Purpose |
|---|---:|---|
| `/api/skill-updates` | `POST` | Validate an updated skill package and create/update the company GitHub PR. |
| `/api/skill-updates/:updateId` | `GET` | Return PR metadata and changed skill names for one update. |
| `/api/skills` | `GET` | Return names/status-only Skills tab rows with a safe update timestamp. |
| `/api/github/webhooks` | `POST` | Verify GitHub webhook and update PR head/status metadata. |
| `/api/readyz` | `GET` | Include fake/real GitHub adapter mode and webhook configuration readiness. |

Example `GET /api/skills` response:

```json
{
  "items": [
    {
      "displayName": "Lead_Qualification_Skill",
      "status": "update_received",
      "updatedAt": "2026-05-12T08:00:00Z"
    }
  ]
}
```

The browser must not receive `repoFullName`, `prNumber`, `prUrl`, `branchName`, `headSha`, `latestObservedPrHeadSha`, `latestObservedPrBaseSha`, `files`, `diff`, raw `SKILL.md`, raw `resources`, or customer data through this route.

## UI Plan

Build a focused Skills tab, not a review workspace.

Primary view:

- Header: `Skills`
- Table or dense list of skill names.
- Status column: `Update pending`, `Update received`, `Validation pending`, `Validation failed`, or `Sync failed`.
- Updated timestamp.
- Do not display PR number, repo name, PR body, diff, branch file paths, SHAs, or folder contents.

States:

- Loading: skeleton rows sized to the final table layout.
- Empty: `No skill updates yet.`
- Validation failed: show skill name and safe failure category only.
- PR create failed: show safe action text, not GitHub token or raw API response.
- Sync failed: show last successful update timestamp and retry affordance if the API supports it.

Responsive behavior:

- Desktop: table with name, status, and timestamp.
- Mobile: stacked rows with skill name first and status below.
- Keyboard: rows and retry actions reachable without mouse.
- Screen reader: status changes announced through a live region.

## Agent Skills Package Rules

Add validation for each changed skill package:

- Folder contains `SKILL.md` at the skill folder root.
- `SKILL.md` frontmatter includes required `name` and `description`.
- `name` matches parent folder and uses lowercase letters, numbers, and hyphens.
- `description` is non-empty and use-case specific.
- Optional directories such as `resources/`, `scripts/`, `references/`, `assets/`, and `templates/` are allowed.
- ZIP archive root contains the skill folder itself.
- ZIP archive root must not contain loose `SKILL.md` files directly.
- Package validator returns a safe summary with file counts and validation check IDs, not file contents.

Synthetic fixture:

```text
fixtures/agent-skills/valid/lead-qualification-skill/
  SKILL.md
  resources/
    lead-qualification-policy.md
```

Packaging fixture:

```text
lead-qualification-skill.zip
  lead-qualification-skill/
    SKILL.md
    resources/
      lead-qualification-policy.md
```

## Implementation Tasks

### Task 1: Replace Review Contracts With PR-Backed Contracts

Files:

- Create `packages/contracts/src/skill-update-pr.ts`
- Update `packages/contracts/src/read-models.ts`
- Update `packages/contracts/src/index.ts`
- Add `tests/contracts/skill-update-pr.test.ts`
- Add `tests/contracts/read-models.test.ts` cases for names-only skill rows

Acceptance:

- Contract schemas reject raw folder file maps in Skills tab responses.
- Contract schemas accept `displayName` plus `agentSkillName`.
- PR-specific contract schemas include PR metadata and update status.
- No role or approval action fields are required by new PR-backed DTOs.

### Task 2: Add Agent Skills Package Validation

Files:

- Create `src/agent-skills/package-validator.ts`
- Create `src/agent-skills/zip-structure.ts`
- Create `tests/agent-skills/package-validator.test.ts`
- Create synthetic fixtures under `fixtures/agent-skills/`

Acceptance:

- Valid `lead-qualification-skill` fixture passes.
- Legacy `Lead_Qualification_Skill` folder returns a spec warning or failure depending on strict mode.
- ZIP with loose root files fails.
- ZIP with skill folder root passes.
- Extra raw customer data fixtures are blocked by existing security scanner.

### Task 3: Add Skill Update Store Records

Files:

- Update `apps/api/src/store/types.ts`
- Update `apps/api/src/store/local-json-store.ts`
- Update `tests/api/store/local-json-store.test.ts`
- Update seed data in `apps/api/src/seed/synthetic-review-package.ts` or replace with `synthetic-skill-updates.ts`

Acceptance:

- Store persists company repo config.
- Store persists one update record per update ID.
- Store persists webhook delivery IDs for replay protection.
- Reset seed creates deterministic PR-backed skill update examples.

### Task 4: Add GitHub Adapter Boundary

Files:

- Create `apps/api/src/github/skill-repo-adapter.ts`
- Create `apps/api/src/github/fake-skill-repo-adapter.ts`
- Create `apps/api/src/github/github-skill-repo-adapter.ts`
- Add `tests/api/github/fake-skill-repo-adapter.test.ts`
- Add `tests/api/github/github-skill-repo-adapter.contract.test.ts` with mocked HTTP

Acceptance:

- Fake adapter returns deterministic PR metadata.
- Real adapter is environment-gated and cannot run accidentally in tests.
- Create/update PR path is idempotent for the same `updateId`.
- GitHub API failures map to safe error codes.

### Task 5: Add API Routes

Files:

- Create `apps/api/src/routes/skill-updates.ts`
- Create `apps/api/src/routes/skills.ts`
- Create `apps/api/src/routes/github-webhooks.ts`
- Update `apps/api/src/server.ts`
- Add `tests/api/server.test.ts` coverage

Acceptance:

- `POST /api/skill-updates` validates package metadata and creates/updates PR.
- `GET /api/skills` returns names/status-only rows with safe update timestamps and no PR identity fields.
- `POST /api/github/webhooks` verifies signatures and updates `latestObservedPrHeadSha`.
- Unknown repo webhook events are ignored.
- Duplicate webhook delivery IDs are idempotent.

### Task 6: Replace Product UI With Skills Tab

Files:

- Create `apps/web/src/features/skills/SkillsTab.tsx`
- Create `apps/web/src/features/skills/SkillStatusPill.tsx`
- Update `apps/web/src/app/App.tsx`
- Update `apps/web/src/shared/api/client.ts`
- Retire or hide review-workspace routes from Milestone 2 entry path
- Add `tests/e2e/skills-tab.spec.ts`

Acceptance:

- User sees updated skill names only.
- User does not see raw folder content, raw diff, folder editor, approve buttons, or request-change controls.
- Skills tab updates after webhook/poll state changes.
- Mobile layout keeps skill name and status visible without horizontal scrolling.

### Task 7: Docs And Smoke Path

Files:

- Update `README.md`
- Update `docs/impact-review-app.md` or replace with `docs/skills-pr-flow.md`
- Update `docs/impact-review-qa.md` or replace with `docs/skills-tab-qa.md`
- Update `docs/lead-qualification-folder.md`
- Update `docs/schema-migrations.md`
- Update `TODOS.md`

Acceptance:

- Docs describe one private GitHub repo per company.
- Docs describe Agent Skills folder and ZIP package structure.
- Docs give a local fake-GitHub smoke path.
- Docs state that User review/edit/push happens outside SkillLayer.
- Docs state that SkillLayer shows names only in the Skills tab.

## Test Plan

### Unit And Contract Tests

- `tests/contracts/skill-update-pr.test.ts`
- `tests/contracts/read-models.test.ts`
- `tests/agent-skills/package-validator.test.ts`
- `tests/api/github/fake-skill-repo-adapter.test.ts`
- `tests/api/store/local-json-store.test.ts`

Required assertions:

- PR-backed DTOs do not contain role/action approval fields.
- Skills rows contain names and metadata only.
- Agent Skills naming is enforced.
- ZIP root structure is enforced.
- Fake GitHub adapter is deterministic.

### API Tests

- `POST /api/skill-updates` happy path creates `pr_created`.
- Repeated `POST /api/skill-updates` for same `updateId` returns same PR.
- Validation failure does not call adapter.
- GitHub failure stores `pr_create_failed`.
- Webhook with valid signature updates latest PR head SHA.
- Webhook with invalid signature returns rejected status and stores no update.
- Webhook for unknown repo is ignored.

### UI Tests

- Skills tab shows `Lead_Qualification_Skill` as a name-only row.
- Skills tab does not render `SKILL.md` contents.
- Skills tab does not render folder diff text.
- Skills tab changes status from `Update pending` to `Update received`.
- Validation failure shows safe category only.
- Mobile viewport has no overlapping text or hidden status.

### Security Tests

- Existing customer artifact scanner stays green.
- No raw customer folder fixture is committed.
- No GitHub token appears in logs or browser responses.
- Webhook signature verification fails closed.
- Path traversal inside package ZIP is rejected.

### Focused Validation Commands

```bash
npm run typecheck
npm run test:unit
npm run test:api
npm run test:e2e
npm run assert:no-customer-artifacts
```

For the plan-only stage, run:

```bash
git diff --check
rg -n "Manager|Admin|Dev persona|RBAC|skill_approval_artifact|approve|request changes" docs/superpowers/plans/2026-05-12-milestone-2-github-pr-skill-updates.md TODOS.md
```

The grep may find historical completed-plan files, but the new active plan and active TODO items should not depend on those concepts.

## Failure Modes Registry

| Failure Mode | User Impact | Mitigation |
|---|---|---|
| Company repo config missing | Update cannot create PR. | Store `pr_create_failed` with safe setup message. |
| GitHub App lacks permission | PR creation fails. | Ready check reports missing installation/permission without exposing token data. |
| PR branch already exists | Duplicate or failed update. | Deterministic branch plus create-or-update behavior. |
| Same update submitted twice | Duplicate PRs clutter private repo. | Use `updateId` and branch lookup before writing. |
| Webhook delivery duplicated | Status flaps or duplicate audit records. | Store delivery ID and make webhook handling idempotent. |
| Webhook missed | Skills tab does not show latest PR update. | Poll open PRs on refresh or scheduled sync. |
| PR edited offline with new head SHA | Product must reflect update. | Store `latestObservedPrHeadSha` and show `Update received`. |
| User expects product editor | User looks for controls that no longer exist. | UI copy and docs make GitHub/local review boundary explicit. |
| Legacy folder name violates Agent Skills spec | Cross-platform package fails. | Use spec-compliant `agentSkillName` and display legacy label separately. |
| ZIP root is wrong | Agent clients cannot import skill. | Package validator rejects loose-root ZIPs. |
| Raw skill content leaks in UI | Customer privacy breach. | Names-only read model and no-content E2E assertions. |
| GitHub API rate limit | Update delayed. | Safe retry with backoff and status preserved. |

## CEO Review

### Premise Challenge

| Premise | Verdict | Decision |
|---|---|---|
| Users want GitHub PRs, not in-product review. | Accepted. The new flow is clearer and maps to how technical customers already review code. | Product becomes PR orchestration and status, not editor/approval. |
| Roles/RBAC are not needed for the wedge. | Accepted. They added surface area before buyer proof. | Remove from Milestone 2. |
| Skills tab should show names only. | Accepted. This is a privacy and trust constraint. | Raw folders/diffs stay in private GitHub. |
| Agent Skills spec compatibility matters now. | Accepted. User explicitly referenced agentskills.io and a public skill example. | Add package validation and spec-compliant folder naming. |
| PR updated means product updated. | Needs precision. It means latest PR head SHA observed, not deployed or runtime-active. | Use product-safe `Update received` copy and keep deployment/runtime activation out of scope. |

### Dream State Delta

```text
CURRENT
  Local review app with role/approval lineage and synthetic fixtures.

THIS PLAN
  SkillLayer creates/updates private company PRs and shows names-only skill update status.

12-MONTH IDEAL
  SkillLayer observes business changes, proposes spec-compliant skill updates,
  opens private repo PRs, validates packages, syncs with GitHub checks,
  and lets customers keep ownership of review/merge in their repo.
```

### Alternatives Considered

| Alternative | Effort | Risk | Decision |
|---|---:|---|---|
| Keep in-product review and approval. | M | Conflicts with user revision and keeps unnecessary RBAC. | Rejected. |
| Product only shows PR links, never creates PRs. | S | Too passive; does not satisfy "system automatically creates a PR." | Rejected. |
| Product creates PR and renders full folder diff. | M | Privacy risk and violates names-only constraint. | Rejected. |
| Product creates PR and shows names/status only. | M | Requires GitHub integration and webhook security. | Accepted. |

### CEO Completion Summary

- Strategic direction is tighter than the old Manager approval plan.
- The wedge now sells "SkillLayer proposes concrete skill repo changes" instead of "SkillLayer hosts a shadow review system."
- The main buyer-facing proof is a private GitHub PR plus a clean Skills tab status, not a local approval artifact.

## Design Review

### Design Scope

UI scope is active because the Skills tab changes what the User sees.

### Information Hierarchy

1. Skill name.
2. Update status.
3. Safe update timestamp or failure state.
4. Retry state, only if supported without exposing PR metadata.

Do not lead with evidence packets, raw validation JSON, folder diffs, or downstream tool labels.

### Design Scorecard

| Dimension | Score | Finding | Decision |
|---|---:|---|---|
| Clarity | 8/10 | Names-only list is clear if status labels are precise. | Use `Update pending` and `Update received`. |
| Privacy | 9/10 | Names-only constraint is strong. | Add no-content tests. |
| Empty/error states | 7/10 | Needs safe error copy. | Define validation, PR failure, and sync failure states. |
| Responsiveness | 7/10 | Table can break on mobile. | Use stacked mobile rows. |
| Accessibility | 7/10 | Status changes need announcements. | Add live region and keyboard coverage. |
| Domain fit | 8/10 | PR-backed flow matches technical customers. | Keep GitHub boundary explicit. |
| Visual restraint | 8/10 | Dense operational UI is enough. | No hero or marketing layout. |

## Engineering Review

### Architecture Assessment

The biggest architecture change is moving write ownership out of the local review app and into a GitHub adapter boundary. That is the right split, because SkillLayer should not pretend to own customer review/edit behavior when the User is already working in Git.

Key engineering constraints:

- All real GitHub writes must go through an adapter interface.
- Tests must use the fake adapter by default.
- Product read models must never include raw skill file content.
- Webhook verification must fail closed.
- PR sync must be idempotent.

### Eng Consensus Table

| Dimension | Assessment |
|---|---|
| Architecture sound? | Yes, if GitHub is behind an adapter and fake adapter is default for tests. |
| Test coverage sufficient? | Sufficient only with package, webhook, idempotency, and no-content UI tests. |
| Performance risks addressed? | Yes for this scale; GitHub polling must be bounded. |
| Security threats covered? | Needs explicit webhook signature, repo allowlist, and no-token logging tests. |
| Error paths handled? | Covered by planned validation/pr/sync failure states. |
| Deployment risk manageable? | Manageable if real GitHub mode is opt-in via environment. |

### Code Quality Decisions

| Finding | Decision |
|---|---|
| Existing `reviews` naming will confuse the new flow. | Introduce `skill-updates` and `skills` routes for new surfaces. Keep old review code only if still used by prior milestones. |
| Existing `roles.ts` should not be extended. | Do not add new dependencies on it. Remove from new contracts. |
| Approval artifact code is now outside Milestone 2. | Do not build new code on it. Leave old implementation only if needed for historical compatibility until cleanup. |

### Test Diagram

```text
Package validation
  valid folder -> pass
  legacy name -> warning/fail by strict mode
  wrong ZIP root -> fail
  path traversal -> fail

PR creation
  first update -> create branch + PR
  repeated update -> same PR
  adapter failure -> safe failure

PR sync
  valid webhook -> update head SHA
  duplicate webhook -> no duplicate state
  invalid signature -> reject
  unknown repo -> ignore

Skills tab
  Update pending -> name visible
  Update received -> status updated
  validation failed -> safe category
  raw content -> absent
```

## DX Review

### Developer Journey

| Stage | Target Experience |
|---|---|
| Install | `npm ci` |
| Validate | `npm run typecheck && npm run test:unit` |
| Seed | deterministic fake GitHub update appears after reset |
| Run API | fake adapter mode by default |
| Run web | open Skills tab |
| Create update | `POST /api/skill-updates` local synthetic payload |
| Observe PR | fake PR metadata appears |
| Simulate PR push | webhook fixture updates head SHA |
| Verify UI | Skills tab shows updated skill names only |

### TTHW Target

Target time-to-hello-world: under 8 minutes for a new developer to see a fake PR-backed skill update in the Skills tab.

Minimum docs path:

```bash
npm ci
npm run typecheck
npm run test:unit
npm run dev:api
npm run dev:web
```

Then open the local web app and view the Skills tab seeded with `Lead_Qualification_Skill`.

### DX Scorecard

| Dimension | Score | Required Fix |
|---|---:|---|
| Getting started | 6/10 | Add one fake-GitHub smoke path. |
| API naming | 8/10 | Use `skill-updates`, `skills`, and `github-webhooks`. |
| Error messages | 7/10 | Safe problem/cause/fix for GitHub and package failures. |
| Docs | 6/10 | Add `docs/skills-pr-flow.md`. |
| Upgrade path | 6/10 | Document migration from review/approval terms. |
| Dev environment | 7/10 | Fake adapter default keeps secrets out of local setup. |
| Observability | 7/10 | Add ready check and safe adapter mode display. |
| Escape hatches | 6/10 | Allow fake adapter mode and strict package validation mode. |

## Decision Audit Trail

| # | Phase | Decision | Classification | Principle | Rationale | Rejected |
|---|---|---|---|---|---|---|
| 1 | CEO | Replace product-owned review/approval with GitHub PR orchestration. | Mechanical | Bias toward action | User explicitly changed the flow and it reduces product surface area. | Local approval/export loop |
| 2 | CEO | Remove role personas and RBAC from Milestone 2. | Mechanical | Explicit over clever | The new flow has one User concept and review/edit happens outside SkillLayer. | Role-gated screens and APIs |
| 3 | CEO | Treat `PR updated` as latest observed PR head SHA, not merged/deployed. | Taste | Explicit over clever | User wording says PR updated, not merged; status must be precise to avoid overclaiming. | Treating PR update as production approval |
| 4 | CEO/Eng | Use spec-compliant `lead-qualification-skill` package name with `Lead_Qualification_Skill` display label. | User Challenge | Completeness | Agent Skills spec requires lowercase/hyphen name matching the folder, while the legacy label uses underscores/caps. | Using legacy folder name as canonical package path |
| 5 | Eng | Add GitHub adapter interface plus fake adapter. | Mechanical | DRY | Keeps tests deterministic and isolates external write behavior. | Direct GitHub calls in route handlers |
| 6 | Eng | Store names, PR metadata, hashes, and status only. | Mechanical | Completeness | Protects customer content and satisfies names-only UI constraint. | Storing/rendering raw folder contents |
| 7 | Design | Replace review workspace with Skills tab. | Mechanical | Explicit over clever | The product now displays updated skills, not edits folders. | Folder editor UI |
| 8 | DX | Add fake-GitHub local smoke path. | Mechanical | Bias toward action | New contributors need to test the flow without secrets or private repos. | Requiring real GitHub credentials for local proof |

## Final Gate

**Decision:** APPROVED_AS_IS on 2026-05-12.

### Auto-Decided

- GitHub PR-backed flow replaces the Manager approval/export plan.
- New code should use `skill-updates`, `skills`, and `github-webhooks` route names.
- Fake GitHub adapter is required for local tests.
- Skills tab shows names/status only.
- Package validation enforces Agent Skills structure and ZIP root shape.

### User Challenge

**Canonical folder name:** The existing display label `Lead_Qualification_Skill` conflicts with the open Agent Skills naming rule. This plan keeps the display label but uses `lead-qualification-skill` as the package folder and `SKILL.md` name. Your original label stays visible to users; the repo package becomes compatible with Agent Skills clients.

**Approved resolution:** Use `Lead_Qualification_Skill` as the product display label and `lead-qualification-skill` as the canonical Agent Skills package folder/name.

### Taste Choice

**Meaning of "PR updated":** I recommend internal `pr_updated` = "SkillLayer observed a new PR head SHA" and public copy `Update received`. This is precise while keeping private repo mechanics out of the Skills tab.

**Approved resolution:** Use product-safe `Update received` copy for latest observed PR head SHA. Do not imply deploy, approval, or runtime activation.

## Definition Of Done

- Active Milestone 2 plan no longer depends on roles, RBAC, in-product approval, or approval artifact export.
- New contracts and routes model GitHub PR-backed skill updates.
- Agent Skills package validation covers folder naming, `SKILL.md`, and ZIP root structure.
- Fake GitHub adapter supports deterministic local tests.
- Real GitHub adapter is environment-gated and documented.
- Skills tab shows updated skill names only.
- Webhook sync updates latest observed PR head SHA.
- Tests prove raw folder content is not rendered.
- Docs give the User the clear boundary: review/edit/push happens in GitHub/local Git, not in SkillLayer.

## GSTACK REVIEW REPORT

| Review | Verdict | Key Outcome |
|---|---|---|
| CEO | REVISED | Product scope narrowed to PR orchestration and names-only skill status. |
| Design | REVISED | Review workspace replaced by focused Skills tab. |
| Engineering | REVISED | GitHub adapter, package validator, webhook sync, and no-content read models added. |
| DX | REVISED | Fake-GitHub local path required before real private repo setup. |
| Final Gate | APPROVED_AS_IS | User accepted canonical Agent Skills folder naming plus legacy product display label. |
