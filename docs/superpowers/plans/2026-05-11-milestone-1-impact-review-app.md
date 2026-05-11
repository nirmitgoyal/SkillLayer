# Milestone 1 Impact Review App Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first local product slice of the SkillLayer Impact Review app: a Dev can open a synthetic updated `Lead_Qualification_Skill` package, inspect changed files, edit allowed files, save a versioned draft, see validation and blocker state, and submit the saved draft for Manager review.

**Architecture:** Add a Vite React frontend, a local Fastify API, a shared contracts package, and resettable JSON-backed demo persistence under `tmp/impact-review-app/`. The API owns auth, role checks, workflow transitions, validation, diff generation, read models, and submit readiness; the browser renders server read models and never edits local filesystem paths directly.

**Tech Stack:** Node 24.x, npm 11.x, TypeScript 6.0.3, Zod 4.4.3, Vitest 4.1.5, Fastify, Vite, React, Playwright, existing `src/lead-qualification/*` validator modules, existing `src/impact-review/*` safety and read-model foundation.

---

## Scope Boundary

Milestone 1 includes:

- Local web app with Dev, Manager, and Admin entry points.
- Local API with seeded auth tokens, role checks, review import, draft save, submit, comments, queue read models, and review-detail read models.
- Shared contracts for roles, review states, blocker codes, downstream display labels, `skill_folder_update.v0`, queue DTOs, detail DTOs, and command results.
- JSON demo store reset from committed synthetic seed data.
- Package-backed editor for `README.md`, `current_flow_audit.md`, `skill_contract.json`, and `scenarios.json`.
- `approval.md` visible as read-only with a lock reason.
- Synchronous validation and diff generation per saved draft version.
- Submit-for-Manager-review command with server-computed disabled reasons.
- Playwright coverage for the Dev review path, Manager read-only submitted context, forbidden UI copy, and responsive visibility of approval blockers.

Milestone 1 excludes:

- Real customer folders committed to this repo.
- Raw CRM payloads, lead data, raw before/after values, CRM IDs, transcripts, or raw contact data in fixtures, API responses, logs, rendered DOM, screenshots, or errors.
- Direct writes to chat, voice, CRM, or automation platforms.
- Hosted auth, hosted database, database migrations, row-access policies, production deployment, Manager approve/reject, locked approved artifact export, PDF export, billing, invitations, line-level comments, and production audit retention.

## Existing Code To Reuse

- `src/lead-qualification/validator.ts`: validates a five-file skill folder.
- `src/lead-qualification/path-boundary.ts`: required file list, size caps, path safety, and safe file reads.
- `src/lead-qualification/report.ts`: validation report shape and sanitized errors.
- `src/lead-qualification/hash.ts`: normalized SHA-256 hashes.
- `src/impact-review/schema.ts`: current `skilllayer_impact_review.v0.1` schema.
- `src/impact-review/cross-reference.ts`: impact reference checks, unsafe fixture checks, approval-ready predicate, and validation summary builder.
- `fixtures/lead-qualification/valid/*`: synthetic baseline folder files.
- `fixtures/impact-review/budget-rule-missing-scenario.json`: synthetic blocked impact fixture.

## File Structure

Create these top-level areas:

```text
apps/
  api/
    src/
      auth/
      editor/
      read-models/
      routes/
      seed/
      store/
      workflow/
      dev.ts
      server.ts
    tsconfig.json
    tsconfig.build.json
  web/
    src/
      app/
      features/
        admin/
        auth/
        reviews/
      shared/
        api/
        components/
    index.html
    tsconfig.json
    vite.config.ts
packages/
  contracts/
    src/
      blockers.ts
      downstream-surfaces.ts
      folder-files.ts
      index.ts
      read-models.ts
      roles.ts
      skill-folder-update.ts
      workflow.ts
    tsconfig.json
tests/
  api/
  contracts/
  e2e/
  editor/
  read-models/
  workflow/
```

Modify these existing files:

- `.gitignore`: add `tmp/`.
- `package.json`: add app scripts and dependencies while keeping current validator scripts.
- `tsconfig.json`: include app and package references without breaking current tests.
- `vitest.config.ts`: keep Node tests as the default and include new API/workflow/contract tests.
- `README.md`: add local app commands and clarify that Milestone 1 uses synthetic local state.
- `DESIGN.md`: add the role-gated app design contract before visual QA.

## Data Contracts

Milestone 1 state names:

```ts
export const reviewStates = ["updated", "dev_draft", "submitted", "stale_after_update"] as const;
export const roleNames = ["dev", "manager", "admin"] as const;
export const editableFolderFiles = ["README.md", "current_flow_audit.md", "skill_contract.json", "scenarios.json"] as const;
export const readOnlyFolderFiles = ["approval.md"] as const;
export const downstreamSurfaceIds = ["chat_surface", "voice_surface"] as const;
```

Milestone 1 command result shape:

```ts
export type CommandResult<T> =
  | { ok: true; value: T; auditEvent: ReviewAuditEvent }
  | { ok: false; code: CommandFailureCode; message: string; auditEvent?: ReviewAuditEvent };
```

User-facing downstream labels:

```ts
export const downstreamSurfaceLabels = {
  chat_surface: "Chat surface",
  voice_surface: "Voice surface"
} as const;
```

The UI must not render `n8n`, `ElevenLabs`, `sync to tool`, `write to workflow`, `raw CRM`, `raw payload`, `assign owner`, `due date`, or `verified live`.

## Task 1: Add Design Contract And Scaffold Scripts

**Files:**

- Create `DESIGN.md`
- Modify `.gitignore`
- Modify `package.json`
- Modify `tsconfig.json`
- Modify `vitest.config.ts`
- Create `apps/api/tsconfig.json`
- Create `apps/api/tsconfig.build.json`
- Create `apps/web/tsconfig.json`
- Create `apps/web/vite.config.ts`
- Create `apps/web/index.html`
- Create `packages/contracts/tsconfig.json`

- [ ] **Step 1: Add the root design contract**

Create `DESIGN.md` with this content:

```md
# SkillLayer Design Contract

## Impact Review App

- Build a dense dark operator workspace, not a marketing page.
- Use the SkillLayer shell: left product rail, active Skills area, central file/editor workspace, and right approval context.
- The first logged-in screen opens on work: queue if no active review is selected, review workspace if a review is active.
- Keep approval readiness, selected changed file, diff, and blockers visible before secondary context.
- Do not render raw CRM payloads, raw before/after values, raw lead identifiers, transcripts, chat logs, voice logs, or specific downstream tool names.
- Use display language: Chat surface, Voice surface, downstream surface, implementation owner, approved artifact.
- Use amber for review-required and blocker states, green for passed or ready states, and red for destructive failure or rejection only.
- Pair color with text labels for every status.
- Keep `approval.md` read-only and show the reason beside the file.
- Mobile uses tabs for Files, Diff, Blockers, Comments, and Handoff, with approval readiness pinned above tabs.
- Every interactive target is at least 44px tall.
- Every form field has a visible label.
- Save, validation, submit, stale-update, and auth state changes announce through an ARIA live region.
```

- [ ] **Step 2: Add runtime-state ignore rule**

Modify `.gitignore` so it contains:

```gitignore
tmp/
```

- [ ] **Step 3: Install app dependencies**

Run:

```bash
npm install fastify @fastify/cors vite react react-dom @vitejs/plugin-react
npm install --save-dev @types/react @types/react-dom @playwright/test jsdom
```

Expected:

```text
package.json and package-lock.json update successfully
```

- [ ] **Step 4: Add app scripts without removing current scripts**

Modify the root `package.json` `scripts` block to include these entries in addition to the existing validator, security, fixture, typecheck, test, and prototype scripts:

```json
{
  "dev:api": "tsx apps/api/src/dev.ts",
  "dev:web": "vite --config apps/web/vite.config.ts --host 127.0.0.1",
  "build:api": "tsc -p apps/api/tsconfig.build.json",
  "build:web": "vite build --config apps/web/vite.config.ts",
  "test:unit": "vitest run tests/contracts tests/workflow tests/editor tests/read-models",
  "test:api": "vitest run tests/api",
  "test:e2e": "playwright test"
}
```

- [ ] **Step 5: Add TypeScript project boundaries**

Modify root `tsconfig.json` so `references` includes:

```json
[
  { "path": "./packages/contracts" },
  { "path": "./apps/api" },
  { "path": "./apps/web" }
]
```

Keep the existing `include` entries for `scripts/**/*.ts`, `src/**/*.ts`, `tests/**/*.ts`, and `vitest.config.ts`.

- [ ] **Step 6: Add API TypeScript configs**

Create `apps/api/tsconfig.json`:

```json
{
  "extends": "../../tsconfig.json",
  "compilerOptions": {
    "composite": true,
    "rootDir": "../..",
    "noEmit": true,
    "types": ["node"]
  },
  "include": ["src/**/*.ts", "../../packages/contracts/src/**/*.ts", "../../src/**/*.ts"]
}
```

Create `apps/api/tsconfig.build.json`:

```json
{
  "extends": "./tsconfig.json",
  "compilerOptions": {
    "noEmit": false,
    "outDir": "../../dist/api",
    "declaration": true,
    "declarationMap": true
  }
}
```

- [ ] **Step 7: Add web TypeScript and Vite configs**

Create `apps/web/tsconfig.json`:

```json
{
  "extends": "../../tsconfig.json",
  "compilerOptions": {
    "composite": true,
    "rootDir": "../..",
    "jsx": "react-jsx",
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "noEmit": true,
    "types": ["vite/client"]
  },
  "include": ["src/**/*.ts", "src/**/*.tsx", "../../packages/contracts/src/**/*.ts"]
}
```

Create `apps/web/vite.config.ts`:

```ts
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  root: resolve(__dirname),
  build: {
    outDir: "../../dist/web",
    emptyOutDir: true
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: false
  },
  resolve: {
    alias: {
      "@skilllayer/contracts": resolve(__dirname, "../../packages/contracts/src")
    }
  }
});
```

Create `apps/web/index.html`:

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>SkillLayer Impact Review</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/app/main.tsx"></script>
  </body>
</html>
```

- [ ] **Step 8: Verify scaffold**

Run:

```bash
npm run typecheck
npm test
```

Expected:

```text
TypeScript exits 0
Vitest exits 0
```

- [ ] **Step 9: Commit scaffold**

```bash
git add DESIGN.md .gitignore package.json package-lock.json tsconfig.json vitest.config.ts apps packages
git commit -m "chore: scaffold impact review app"
```

## Task 2: Add Shared Contracts

**Files:**

- Create `packages/contracts/src/folder-files.ts`
- Create `packages/contracts/src/roles.ts`
- Create `packages/contracts/src/blockers.ts`
- Create `packages/contracts/src/downstream-surfaces.ts`
- Create `packages/contracts/src/workflow.ts`
- Create `packages/contracts/src/skill-folder-update.ts`
- Create `packages/contracts/src/read-models.ts`
- Create `packages/contracts/src/index.ts`
- Create `tests/contracts/skill-folder-update.test.ts`
- Create `tests/contracts/read-models.test.ts`

- [ ] **Step 1: Write failing contract tests**

Create `tests/contracts/skill-folder-update.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import {
  downstreamSurfaceLabels,
  parseSkillFolderUpdate,
  skillFolderUpdateSchemaVersion,
  toImpactReviewInput
} from "../../packages/contracts/src/index.js";

const folderFiles = {
  "README.md": "# Lead Qualification\n",
  "current_flow_audit.md": "# Current flow\n",
  "skill_contract.json": JSON.stringify({
    schema_version: "lead_qualification_skill_contract.v0.1",
    skill_version: "lead_qualification_skill.v0.1",
    fields: [{ id: "budget", label: "Budget", required: true }],
    universities: [{ id: "uni.leeds", display_name: "Leeds", aliases: [] }],
    room_types: [{ id: "room.studio", label: "Studio" }],
    budget_rules: [{ id: "budget.monthly_gbp", label: "Monthly GBP budget" }],
    actions: [{ id: "action.qualify", label: "Qualify", type: "complete" }],
    handoffs: [{ id: "handoff.sales", label: "Sales handoff", owner: "Sales" }],
    ambiguous_inputs: [],
    measurement_labels: [{ id: "measure.qualified", label: "Qualified" }]
  }),
  "scenarios.json": JSON.stringify({
    schema_version: "lead_qualification_scenarios.v0.1",
    scenarios: []
  }),
  "approval.md": "# Approval\n"
};

const validUpdate = {
  schema_version: skillFolderUpdateSchemaVersion,
  org_id: "org.synthetic",
  review_id: "review.budget.2026-05-11",
  folder_label: "Lead_Qualification_Skill",
  source_summary: {
    source_summary_id: "source.summary.budget.2026-05-11",
    source_system: "CRM",
    change_kind: "budget_rule_update",
    received_at: "2026-05-11T04:00:00.000Z",
    affected_business_area: "lead_qualification",
    sanitized_reason: "Accommodation budget rule changed upstream"
  },
  previous_hash: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  update_hash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  files: folderFiles,
  changed_files: ["skill_contract.json", "scenarios.json"],
  mapping: {
    state: "mapped_with_warnings",
    affected_rule_ids: ["budget.monthly_gbp"],
    warnings: ["missing_edge_case"]
  },
  coverage: {
    chat_surface: "incomplete",
    voice_surface: "incomplete"
  }
};

describe("skill_folder_update.v0", () => {
  it("parses the app input package and adapts it to the impact read model input", () => {
    const parsed = parseSkillFolderUpdate(validUpdate);
    const impactInput = toImpactReviewInput(parsed);

    expect(parsed.files["approval.md"]).toContain("# Approval");
    expect(impactInput.schema_version).toBe("skilllayer_impact_review.v0.1");
    expect(impactInput.folder.files).toEqual([
      "README.md",
      "current_flow_audit.md",
      "skill_contract.json",
      "scenarios.json",
      "approval.md"
    ]);
  });

  it("rejects raw CRM fields and raw before-after values", () => {
    expect(() =>
      parseSkillFolderUpdate({
        ...validUpdate,
        source_summary: {
          ...validUpdate.source_summary,
          crm_record_id: "crm.lead.123456",
          raw_before_value: "850",
          raw_after_value: "900"
        }
      })
    ).toThrow();
  });

  it("rejects missing required folder files", () => {
    const { "approval.md": _approval, ...files } = folderFiles;
    expect(() => parseSkillFolderUpdate({ ...validUpdate, files })).toThrow();
  });

  it("exposes only UI-safe downstream labels", () => {
    expect(downstreamSurfaceLabels).toEqual({
      chat_surface: "Chat surface",
      voice_surface: "Voice surface"
    });
    expect(JSON.stringify(downstreamSurfaceLabels).toLowerCase()).not.toContain("n8n");
    expect(JSON.stringify(downstreamSurfaceLabels).toLowerCase()).not.toContain("elevenlabs");
  });
});
```

- [ ] **Step 2: Run the failing contract tests**

Run:

```bash
npm test -- tests/contracts/skill-folder-update.test.ts
```

Expected:

```text
FAIL tests/contracts/skill-folder-update.test.ts
Cannot find module '../../packages/contracts/src/index.js'
```

- [ ] **Step 3: Add folder, role, blocker, downstream, and workflow registries**

Create `packages/contracts/src/folder-files.ts`:

```ts
export const requiredFolderFiles = [
  "README.md",
  "current_flow_audit.md",
  "skill_contract.json",
  "scenarios.json",
  "approval.md"
] as const;

export const editableFolderFiles = ["README.md", "current_flow_audit.md", "skill_contract.json", "scenarios.json"] as const;
export const readOnlyFolderFiles = ["approval.md"] as const;

export type RequiredFolderFile = (typeof requiredFolderFiles)[number];
export type EditableFolderFile = (typeof editableFolderFiles)[number];
```

Create `packages/contracts/src/roles.ts`:

```ts
export const roleNames = ["dev", "manager", "admin"] as const;

export type RoleName = (typeof roleNames)[number];
```

Create `packages/contracts/src/blockers.ts`:

```ts
export const submitBlockerCodes = [
  "MissingSavedDraft",
  "ValidationFailed",
  "MissingScenarioCoverage",
  "MappingAmbiguous",
  "MappingUnmapped",
  "StaleContentHash",
  "UnsafeSourceSummary",
  "UnknownReference",
  "WrongRole",
  "WrongState"
] as const;

export type SubmitBlockerCode = (typeof submitBlockerCodes)[number];
```

Create `packages/contracts/src/downstream-surfaces.ts`:

```ts
export const downstreamSurfaceIds = ["chat_surface", "voice_surface"] as const;
export type DownstreamSurfaceId = (typeof downstreamSurfaceIds)[number];

export const downstreamSurfaceLabels: Record<DownstreamSurfaceId, string> = {
  chat_surface: "Chat surface",
  voice_surface: "Voice surface"
};

export const coverageStates = ["complete", "incomplete", "not_applicable"] as const;
export type CoverageState = (typeof coverageStates)[number];
```

Create `packages/contracts/src/workflow.ts`:

```ts
import type { RoleName } from "./roles.js";
import type { SubmitBlockerCode } from "./blockers.js";

export const reviewStates = ["updated", "dev_draft", "submitted", "stale_after_update"] as const;
export type ReviewState = (typeof reviewStates)[number];

export const commandFailureCodes = [
  "Unauthenticated",
  "Forbidden",
  "InvalidInput",
  "NotFound",
  "Conflict",
  "SubmitBlocked",
  "UnsafeInput"
] as const;

export type CommandFailureCode = (typeof commandFailureCodes)[number];

export type AuthContext = {
  userId: string;
  orgId: string;
  roles: RoleName[];
};

export type SubmitBlocker = {
  code: SubmitBlockerCode;
  message: string;
};

export type ReviewAuditEvent = {
  id: string;
  reviewId: string;
  actorUserId: string;
  action: "import_update" | "save_draft" | "submit" | "comment" | "role_change" | "security_reject";
  createdAt: string;
  summary: string;
};

export type CommandResult<T> =
  | { ok: true; value: T; auditEvent: ReviewAuditEvent }
  | { ok: false; code: CommandFailureCode; message: string; auditEvent?: ReviewAuditEvent };
```

- [ ] **Step 4: Add `skill_folder_update.v0` parser and adapter**

Create `packages/contracts/src/skill-folder-update.ts` with strict Zod schemas for:

- `schema_version: "skill_folder_update.v0"`
- safe IDs using `/^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$/`
- exact required `files`
- duplicate-free `changed_files`
- sanitized source summary
- `coverage.chat_surface` and `coverage.voice_surface`

Export:

```ts
export const skillFolderUpdateSchemaVersion = "skill_folder_update.v0" as const;
export const skillFolderUpdateSchema = z.object({ ... }).strict();
export type SkillFolderUpdate = z.infer<typeof skillFolderUpdateSchema>;
export function parseSkillFolderUpdate(input: unknown): SkillFolderUpdate;
export function toImpactReviewInput(update: SkillFolderUpdate): ImpactReview;
```

`toImpactReviewInput()` must:

- Keep `source_summary` unchanged.
- Use `mapping.affected_rule_ids`.
- Build one affected rule row per affected rule with `state` equal to the mapping state.
- Start `affected_scenarios` as an empty list when no scenario evidence exists.
- Set validation to `failed` with `MissingScenarioCoverage` when any coverage is `incomplete`.
- Use `chat_surface` and `voice_surface` only in app DTOs, not in the old `skilllayer_impact_review.v0.1` fixture schema.

- [ ] **Step 5: Add read-model DTOs**

Create `packages/contracts/src/read-models.ts`:

```ts
import type { SubmitBlocker } from "./workflow.js";
import type { RequiredFolderFile } from "./folder-files.js";
import type { ReviewState } from "./workflow.js";

export type FileSnapshot = Record<RequiredFolderFile, string>;

export type ReviewQueueItem = {
  reviewId: string;
  folderLabel: "Lead_Qualification_Skill";
  state: ReviewState;
  blockerSummary: string;
  updatedAt: string;
  roleAction: "edit_draft" | "inspect_submitted" | "manage_roles";
  downstreamSurfaces: Array<{ id: "chat_surface" | "voice_surface"; label: string; coverage: "complete" | "incomplete" | "not_applicable" }>;
};

export type ReviewDetail = {
  reviewId: string;
  folderLabel: "Lead_Qualification_Skill";
  state: ReviewState;
  currentVersionId: string;
  versionNumber: number;
  selectedFile: RequiredFolderFile;
  files: FileSnapshot;
  editableFiles: RequiredFolderFile[];
  readOnlyFiles: Array<{ file: RequiredFolderFile; reason: string }>;
  diff: Array<{ file: RequiredFolderFile; added: number; removed: number; changed: boolean }>;
  validation: { status: "passed" | "failed"; generatedAt: string; blockerCodes: string[] };
  submitReadiness: { ready: boolean; blockers: SubmitBlocker[] };
  comments: Array<{ id: string; authorName: string; body: string; createdAt: string }>;
  allowedActions: Array<"save_draft" | "submit" | "comment" | "manage_roles">;
};
```

- [ ] **Step 6: Export contracts**

Create `packages/contracts/src/index.ts`:

```ts
export * from "./blockers.js";
export * from "./downstream-surfaces.js";
export * from "./folder-files.js";
export * from "./read-models.js";
export * from "./roles.js";
export * from "./skill-folder-update.js";
export * from "./workflow.js";
```

- [ ] **Step 7: Run contract tests**

Run:

```bash
npm test -- tests/contracts
```

Expected:

```text
PASS tests/contracts/skill-folder-update.test.ts
```

- [ ] **Step 8: Commit contracts**

```bash
git add packages/contracts tests/contracts
git commit -m "feat: add impact review contracts"
```

## Task 3: Add Synthetic Seed Data And Local Store

**Files:**

- Create `apps/api/src/seed/synthetic-review-package.ts`
- Create `apps/api/src/store/types.ts`
- Create `apps/api/src/store/local-json-store.ts`
- Create `apps/api/src/store/reset.ts`
- Create `tests/api/store/local-json-store.test.ts`

- [ ] **Step 1: Write failing store tests**

Create `tests/api/store/local-json-store.test.ts`:

```ts
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { createLocalJsonStore, resetLocalJsonStore } from "../../../apps/api/src/store/local-json-store.js";

let root: string;

beforeEach(async () => {
  root = await mkdtemp(join(tmpdir(), "skilllayer-store-"));
});

afterEach(async () => {
  await rm(root, { recursive: true, force: true });
});

describe("local JSON store", () => {
  it("resets to deterministic synthetic users, roles, package, and initial version", async () => {
    const store = createLocalJsonStore({ root });
    await resetLocalJsonStore(store);

    const users = await store.listUsers();
    const reviews = await store.listReviews("org.synthetic");

    expect(users.map((user) => user.email).sort()).toEqual([
      "admin@skilllayer.local",
      "dev@skilllayer.local",
      "manager@skilllayer.local"
    ]);
    expect(reviews).toHaveLength(1);
    expect(reviews[0]?.state).toBe("updated");
    expect(reviews[0]?.currentVersionId).toBeDefined();
  });

  it("rejects duplicate review IDs inside one org", async () => {
    const store = createLocalJsonStore({ root });
    await resetLocalJsonStore(store);
    const review = (await store.listReviews("org.synthetic"))[0];
    await expect(store.insertReviewPackage(review)).rejects.toThrow("Duplicate review_id");
  });

  it("keeps draft versions immutable after insertion", async () => {
    const store = createLocalJsonStore({ root });
    await resetLocalJsonStore(store);
    const review = (await store.listReviews("org.synthetic"))[0]!;
    const version = await store.getVersion(review.currentVersionId);

    await expect(
      store.updateVersion(version.id, {
        ...version,
        versionNumber: 99
      })
    ).rejects.toThrow("Review versions are immutable");
  });
});
```

- [ ] **Step 2: Run the failing store tests**

Run:

```bash
npm test -- tests/api/store/local-json-store.test.ts
```

Expected:

```text
FAIL tests/api/store/local-json-store.test.ts
Cannot find module '../../../apps/api/src/store/local-json-store.js'
```

- [ ] **Step 3: Add store entity types**

Create `apps/api/src/store/types.ts` with:

```ts
import type { RoleName, ReviewAuditEvent, ReviewState } from "../../../../packages/contracts/src/index.js";
import type { SkillFolderUpdate } from "../../../../packages/contracts/src/skill-folder-update.js";
import type { RequiredFolderFile } from "../../../../packages/contracts/src/folder-files.js";

export type SeededUser = {
  id: string;
  email: string;
  displayName: string;
};

export type RoleMembership = {
  userId: string;
  orgId: string;
  role: RoleName;
};

export type ReviewPackageRecord = {
  id: string;
  orgId: string;
  reviewId: string;
  state: ReviewState;
  packageHash: string;
  packageSnapshot: SkillFolderUpdate;
  currentVersionId: string;
  submittedVersionId?: string;
  submittedBy?: string;
  submittedAt?: string;
  updatedAt: string;
};

export type ReviewVersionRecord = {
  id: string;
  reviewPackageId: string;
  versionNumber: number;
  createdBy: string;
  folderSnapshot: Record<RequiredFolderFile, string>;
  validationSnapshot: { status: "passed" | "failed"; generatedAt: string; blockerCodes: string[] };
  diffSnapshot: Array<{ file: RequiredFolderFile; added: number; removed: number; changed: boolean }>;
  contentHash: string;
  createdAt: string;
};

export type ReviewCommentRecord = {
  id: string;
  reviewPackageId: string;
  authorUserId: string;
  body: string;
  createdAt: string;
};

export type StoreData = {
  users: SeededUser[];
  roles: RoleMembership[];
  reviews: ReviewPackageRecord[];
  versions: ReviewVersionRecord[];
  comments: ReviewCommentRecord[];
  auditEvents: ReviewAuditEvent[];
};
```

- [ ] **Step 4: Add synthetic seed package**

Create `apps/api/src/seed/synthetic-review-package.ts`:

```ts
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { sha256NormalizedText } from "../../../../src/lead-qualification/hash.js";
import { parseSkillFolderUpdate } from "../../../../packages/contracts/src/index.js";

function readFixture(file: string): string {
  return readFileSync(resolve(process.cwd(), "fixtures", "lead-qualification", "valid", file), "utf8");
}

export function buildSyntheticSkillFolderUpdate() {
  return parseSkillFolderUpdate({
    schema_version: "skill_folder_update.v0",
    org_id: "org.synthetic",
    review_id: "review.budget.2026-05-11",
    folder_label: "Lead_Qualification_Skill",
    source_summary: {
      source_summary_id: "source.summary.budget.2026-05-11",
      source_system: "CRM",
      change_kind: "budget_rule_update",
      received_at: "2026-05-11T04:00:00.000Z",
      affected_business_area: "lead_qualification",
      sanitized_reason: "Accommodation budget rule changed upstream"
    },
    previous_hash: sha256NormalizedText("previous synthetic package"),
    update_hash: sha256NormalizedText("updated synthetic package"),
    files: {
      "README.md": readFixture("README.md"),
      "current_flow_audit.md": readFixture("current_flow_audit.md"),
      "skill_contract.json": readFixture("skill_contract.json"),
      "scenarios.json": readFixture("scenarios.json"),
      "approval.md": readFixture("approval.md")
    },
    changed_files: ["skill_contract.json", "scenarios.json"],
    mapping: {
      state: "mapped_with_warnings",
      affected_rule_ids: ["budget.monthly_gbp"],
      warnings: ["missing_edge_case"]
    },
    coverage: {
      chat_surface: "incomplete",
      voice_surface: "incomplete"
    }
  });
}
```

- [ ] **Step 5: Add local JSON store**

Create `apps/api/src/store/local-json-store.ts` with a `createLocalJsonStore({ root })` factory. It must:

- Store one `store.json` file below `root`.
- Create parent directories with `mkdir(..., { recursive: true })`.
- Use atomic writes through `store.json.tmp` followed by `rename`.
- Expose `listUsers`, `listRoles`, `listReviews`, `getReviewByReviewId`, `insertReviewPackage`, `getVersion`, `insertVersion`, `updateVersion`, `insertAuditEvent`, `listAuditEvents`, `insertComment`, and `listComments`.
- Throw `Duplicate review_id` when inserting an existing `orgId + reviewId`.
- Throw `Review versions are immutable` from `updateVersion`.

- [ ] **Step 6: Add deterministic reset**

Add `resetLocalJsonStore(store)` in `apps/api/src/store/local-json-store.ts`. It must seed:

- `dev.local` user with `dev` role.
- `manager.local` user with `manager` role.
- `admin.local` user with `admin` role.
- one review package from `buildSyntheticSkillFolderUpdate()`.
- one version with version number `1`, created by `system.seed`, and copied folder snapshot.

- [ ] **Step 7: Run store tests**

Run:

```bash
npm test -- tests/api/store/local-json-store.test.ts
```

Expected:

```text
PASS tests/api/store/local-json-store.test.ts
```

- [ ] **Step 8: Commit store**

```bash
git add apps/api/src/seed apps/api/src/store tests/api/store
git commit -m "feat: add local impact review store"
```

## Task 4: Add Workflow Commands, Validation, And Diff

**Files:**

- Create `apps/api/src/workflow/authz.ts`
- Create `apps/api/src/workflow/diff.ts`
- Create `apps/api/src/workflow/validation.ts`
- Create `apps/api/src/workflow/evaluate-submit-readiness.ts`
- Create `apps/api/src/workflow/commands.ts`
- Create `tests/workflow/commands.test.ts`
- Create `tests/editor/validation-materialization.test.ts`

- [ ] **Step 1: Write failing workflow command tests**

Create `tests/workflow/commands.test.ts`:

```ts
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { saveDraft, submitForManagerReview } from "../../apps/api/src/workflow/commands.js";
import { createLocalJsonStore, resetLocalJsonStore } from "../../apps/api/src/store/local-json-store.js";

let root: string;
let store: ReturnType<typeof createLocalJsonStore>;

const devAuth = { userId: "user.dev", orgId: "org.synthetic", roles: ["dev" as const] };
const managerAuth = { userId: "user.manager", orgId: "org.synthetic", roles: ["manager" as const] };

beforeEach(async () => {
  root = await mkdtemp(join(tmpdir(), "skilllayer-workflow-"));
  store = createLocalJsonStore({ root });
  await resetLocalJsonStore(store);
});

afterEach(async () => {
  await rm(root, { recursive: true, force: true });
});

describe("workflow commands", () => {
  it("saves an editable file as a new immutable draft version", async () => {
    const result = await saveDraft(store, devAuth, {
      reviewId: "review.budget.2026-05-11",
      file: "README.md",
      content: "# Lead Qualification\n\nSynthetic draft edit.\n"
    });

    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.value.state).toBe("dev_draft");
      expect(result.value.versionNumber).toBe(2);
      expect(result.auditEvent.action).toBe("save_draft");
    }
  });

  it("rejects edits to approval.md", async () => {
    const result = await saveDraft(store, devAuth, {
      reviewId: "review.budget.2026-05-11",
      file: "approval.md",
      content: "# changed\n"
    });

    expect(result).toMatchObject({ ok: false, code: "Forbidden" });
  });

  it("blocks submit while validation or coverage blockers remain", async () => {
    await saveDraft(store, devAuth, {
      reviewId: "review.budget.2026-05-11",
      file: "README.md",
      content: "# Lead Qualification\n\nSynthetic draft edit.\n"
    });

    const result = await submitForManagerReview(store, devAuth, {
      reviewId: "review.budget.2026-05-11"
    });

    expect(result).toMatchObject({ ok: false, code: "SubmitBlocked" });
    expect(result.ok).toBe(false);
  });

  it("rejects Manager submit attempts", async () => {
    const result = await submitForManagerReview(store, managerAuth, {
      reviewId: "review.budget.2026-05-11"
    });

    expect(result).toMatchObject({ ok: false, code: "Forbidden" });
  });
});
```

- [ ] **Step 2: Run failing workflow tests**

Run:

```bash
npm test -- tests/workflow/commands.test.ts
```

Expected:

```text
FAIL tests/workflow/commands.test.ts
Cannot find module '../../apps/api/src/workflow/commands.js'
```

- [ ] **Step 3: Add authorization helpers**

Create `apps/api/src/workflow/authz.ts`:

```ts
import type { AuthContext, RoleName } from "../../../../packages/contracts/src/index.js";

export function hasRole(auth: AuthContext, role: RoleName): boolean {
  return auth.roles.includes(role);
}

export function requireRole(auth: AuthContext, role: RoleName): { ok: true } | { ok: false; message: string } {
  if (hasRole(auth, role)) {
    return { ok: true };
  }
  return { ok: false, message: `Requires ${role} role.` };
}
```

- [ ] **Step 4: Add diff model**

Create `apps/api/src/workflow/diff.ts`:

```ts
import { requiredFolderFiles, type FileSnapshot } from "../../../../packages/contracts/src/index.js";

function countChangedLines(previousText: string, currentText: string): { added: number; removed: number; changed: boolean } {
  const previousLines = previousText.split("\n");
  const currentLines = currentText.split("\n");
  const max = Math.max(previousLines.length, currentLines.length);
  let added = 0;
  let removed = 0;

  for (let index = 0; index < max; index += 1) {
    const previous = previousLines[index];
    const current = currentLines[index];
    if (previous === current) {
      continue;
    }
    if (previous === undefined) {
      added += 1;
    } else if (current === undefined) {
      removed += 1;
    } else {
      added += 1;
      removed += 1;
    }
  }

  return { added, removed, changed: added > 0 || removed > 0 };
}

export function buildFolderDiff(previous: FileSnapshot, current: FileSnapshot) {
  return requiredFolderFiles.map((file) => ({
    file,
    ...countChangedLines(previous[file], current[file])
  }));
}
```

- [ ] **Step 5: Add validation materialization**

Create `apps/api/src/workflow/validation.ts`. It must:

- Accept a stored `FileSnapshot`.
- Create an OS-temp directory with `mkdtemp(join(tmpdir(), "skilllayer-review-"))`.
- Write exactly the five required folder files.
- Run `validateLeadQualificationFolder(tempFolder)`.
- Delete the temp folder in a `finally` block.
- Return `{ status, generatedAt, blockerCodes }` only.
- Never accept a browser-provided filesystem path.

- [ ] **Step 6: Add submit readiness evaluation**

Create `apps/api/src/workflow/evaluate-submit-readiness.ts`. It must return blockers for:

- missing saved draft,
- validation failed,
- mapping ambiguous,
- mapping unmapped,
- missing scenario coverage,
- stale content hash,
- unsafe source summary,
- unknown reference,
- wrong role,
- wrong state.

Use this exact public function:

```ts
export function evaluateSubmitReadiness(input: {
  auth: AuthContext;
  review: ReviewPackageRecord;
  version: ReviewVersionRecord | undefined;
}): { ready: boolean; blockers: SubmitBlocker[] };
```

- [ ] **Step 7: Add workflow commands**

Create `apps/api/src/workflow/commands.ts` and export:

```ts
export async function saveDraft(store: LocalJsonStore, auth: AuthContext, input: { reviewId: string; file: RequiredFolderFile; content: string }): Promise<CommandResult<{ state: ReviewState; versionId: string; versionNumber: number }>>;

export async function submitForManagerReview(store: LocalJsonStore, auth: AuthContext, input: { reviewId: string }): Promise<CommandResult<{ state: "submitted"; submittedVersionId: string }>>;

export async function addArtifactComment(store: LocalJsonStore, auth: AuthContext, input: { reviewId: string; body: string }): Promise<CommandResult<{ commentId: string }>>;
```

Command rules:

- `saveDraft` requires `dev`.
- `saveDraft` accepts only editable files.
- `saveDraft` creates a new full folder snapshot and increments version number.
- `saveDraft` reruns validation and stores a diff tied to that version.
- `submitForManagerReview` requires `dev`.
- `submitForManagerReview` calls `evaluateSubmitReadiness()` and does not duplicate readiness logic.
- Every successful command writes an audit event.
- Security-relevant failures write `security_reject` audit events.

- [ ] **Step 8: Run workflow and editor tests**

Run:

```bash
npm test -- tests/workflow tests/editor
```

Expected:

```text
PASS tests/workflow/commands.test.ts
PASS tests/editor/validation-materialization.test.ts
```

- [ ] **Step 9: Commit workflow**

```bash
git add apps/api/src/workflow tests/workflow tests/editor
git commit -m "feat: add impact review workflow commands"
```

## Task 5: Add Fastify API

**Files:**

- Create `apps/api/src/auth/local-session.ts`
- Create `apps/api/src/read-models/review-queue.ts`
- Create `apps/api/src/read-models/review-detail.ts`
- Create `apps/api/src/routes/health.ts`
- Create `apps/api/src/routes/me.ts`
- Create `apps/api/src/routes/reviews.ts`
- Create `apps/api/src/routes/admin.ts`
- Create `apps/api/src/server.ts`
- Create `apps/api/src/dev.ts`
- Create `tests/api/server.test.ts`
- Create `tests/read-models/review-read-models.test.ts`

- [ ] **Step 1: Write failing API tests**

Create `tests/api/server.test.ts`:

```ts
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { buildServer } from "../../apps/api/src/server.js";

let root: string;

beforeEach(async () => {
  root = await mkdtemp(join(tmpdir(), "skilllayer-api-"));
});

afterEach(async () => {
  await rm(root, { recursive: true, force: true });
});

describe("impact review API", () => {
  it("serves health without exposing secrets", async () => {
    const app = await buildServer({ storeRoot: root });
    const response = await app.inject({ method: "GET", url: "/healthz" });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual({ ok: true });
    await app.close();
  });

  it("requires a local session for review routes", async () => {
    const app = await buildServer({ storeRoot: root });
    const response = await app.inject({ method: "GET", url: "/api/reviews" });

    expect(response.statusCode).toBe(401);
    expect(response.json()).toMatchObject({ code: "Unauthenticated" });
    await app.close();
  });

  it("returns a Dev review queue with UI-safe downstream labels", async () => {
    const app = await buildServer({ storeRoot: root });
    const response = await app.inject({
      method: "GET",
      url: "/api/reviews",
      headers: { authorization: "Bearer local-dev" }
    });

    expect(response.statusCode).toBe(200);
    const body = response.json();
    expect(body.items[0].folderLabel).toBe("Lead_Qualification_Skill");
    expect(JSON.stringify(body).toLowerCase()).not.toContain("n8n");
    expect(JSON.stringify(body).toLowerCase()).not.toContain("elevenlabs");
  });

  it("rejects Manager draft saves", async () => {
    const app = await buildServer({ storeRoot: root });
    const response = await app.inject({
      method: "POST",
      url: "/api/reviews/review.budget.2026-05-11/draft",
      headers: { authorization: "Bearer local-manager" },
      payload: { file: "README.md", content: "# bad\n" }
    });

    expect(response.statusCode).toBe(403);
    expect(response.json()).toMatchObject({ code: "Forbidden" });
    await app.close();
  });
});
```

- [ ] **Step 2: Run failing API tests**

Run:

```bash
npm run test:api -- tests/api/server.test.ts
```

Expected:

```text
FAIL tests/api/server.test.ts
Cannot find module '../../apps/api/src/server.js'
```

- [ ] **Step 3: Add local session auth**

Create `apps/api/src/auth/local-session.ts` with:

```ts
import type { AuthContext } from "../../../../packages/contracts/src/index.js";

const sessions: Record<string, AuthContext> = {
  "local-dev": { userId: "user.dev", orgId: "org.synthetic", roles: ["dev"] },
  "local-manager": { userId: "user.manager", orgId: "org.synthetic", roles: ["manager"] },
  "local-admin": { userId: "user.admin", orgId: "org.synthetic", roles: ["admin"] }
};

export function verifyLocalSession(authorization: string | undefined): AuthContext | undefined {
  const token = authorization?.startsWith("Bearer ") ? authorization.slice("Bearer ".length) : undefined;
  return token === undefined ? undefined : sessions[token];
}
```

- [ ] **Step 4: Add API server**

Create `apps/api/src/server.ts`. It must:

- Build a Fastify app.
- Register CORS for `http://127.0.0.1:5173` and `http://localhost:5173`.
- Reset the local store on startup when `resetOnStart` is true.
- Decorate requests with `auth` from `verifyLocalSession()`.
- Return `{ code, message }` for all API errors.
- Avoid echoing raw payload content in errors.

Export:

```ts
export async function buildServer(options: { storeRoot: string; resetOnStart?: boolean }): Promise<FastifyInstance>;
```

- [ ] **Step 5: Add routes**

Add these routes:

```text
GET /healthz
GET /api/me
GET /api/reviews
GET /api/reviews/:reviewId
POST /api/reviews/import
POST /api/reviews/:reviewId/draft
POST /api/reviews/:reviewId/comments
POST /api/reviews/:reviewId/submit
GET /api/admin/users
POST /api/admin/users/:userId/roles
```

Route rules:

- `/healthz` returns `{ ok: true }`.
- all `/api/*` routes require auth.
- Admin routes require `admin`.
- Draft and submit require `dev`.
- Manager can read submitted review details but cannot save drafts or submit.
- Invalid request bodies return HTTP 400 with `InvalidInput`.
- Forbidden actions return HTTP 403 with `Forbidden`.

- [ ] **Step 6: Add read models**

Create `apps/api/src/read-models/review-queue.ts` and `apps/api/src/read-models/review-detail.ts`.

Queue rules:

- Dev sees `updated`, `dev_draft`, and `stale_after_update`.
- Manager sees `submitted`.
- Admin sees all synthetic reviews.
- Queue rows include folder label, state, blocker summary, update time, role action, and safe downstream labels.

Detail rules:

- Include one full payload for the workspace.
- Include server-computed `allowedActions`.
- Include server-computed `submitReadiness`.
- Include read-only `approval.md` lock reason.
- Include comments with display names.

- [ ] **Step 7: Add dev server entry**

Create `apps/api/src/dev.ts`:

```ts
import { resolve } from "node:path";
import { buildServer } from "./server.js";

const app = await buildServer({
  storeRoot: resolve(process.cwd(), "tmp", "impact-review-app"),
  resetOnStart: true
});

await app.listen({ host: "127.0.0.1", port: 4173 });
console.log("Impact Review API listening on http://127.0.0.1:4173");
```

- [ ] **Step 8: Run API and read-model tests**

Run:

```bash
npm run test:api
npm test -- tests/read-models
```

Expected:

```text
PASS tests/api/server.test.ts
PASS tests/read-models/review-read-models.test.ts
```

- [ ] **Step 9: Commit API**

```bash
git add apps/api tests/api tests/read-models
git commit -m "feat: add local impact review api"
```

## Task 6: Add React Frontend

**Files:**

- Create `apps/web/src/app/main.tsx`
- Create `apps/web/src/app/App.tsx`
- Create `apps/web/src/app/styles.css`
- Create `apps/web/src/shared/api/client.ts`
- Create `apps/web/src/shared/components/StatusPill.tsx`
- Create `apps/web/src/features/auth/Login.tsx`
- Create `apps/web/src/features/reviews/ReviewShell.tsx`
- Create `apps/web/src/features/reviews/ReviewQueue.tsx`
- Create `apps/web/src/features/reviews/ReviewWorkspace.tsx`
- Create `apps/web/src/features/reviews/ArtifactEditor.tsx`
- Create `apps/web/src/features/reviews/ArtifactDiff.tsx`
- Create `apps/web/src/features/reviews/ApprovalReadinessPanel.tsx`
- Create `apps/web/src/features/reviews/ArtifactComments.tsx`
- Create `apps/web/src/features/reviews/ApprovalActions.tsx`
- Create `apps/web/src/features/admin/AdminUsers.tsx`

- [ ] **Step 1: Add API client**

Create `apps/web/src/shared/api/client.ts`:

```ts
import type { ReviewDetail, ReviewQueueItem } from "@skilllayer/contracts";

const apiBase = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:4173";

export type SessionToken = "local-dev" | "local-manager" | "local-admin";

async function request<T>(token: SessionToken, path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${apiBase}${path}`, {
    ...init,
    headers: {
      "content-type": "application/json",
      authorization: `Bearer ${token}`,
      ...(init.headers ?? {})
    }
  });

  if (!response.ok) {
    const error = (await response.json()) as { code: string; message: string };
    throw new Error(`${error.code}: ${error.message}`);
  }

  return (await response.json()) as T;
}

export function listReviews(token: SessionToken): Promise<{ items: ReviewQueueItem[] }> {
  return request(token, "/api/reviews");
}

export function getReview(token: SessionToken, reviewId: string): Promise<ReviewDetail> {
  return request(token, `/api/reviews/${encodeURIComponent(reviewId)}`);
}

export function saveDraft(token: SessionToken, reviewId: string, input: { file: string; content: string }) {
  return request(token, `/api/reviews/${encodeURIComponent(reviewId)}/draft`, {
    method: "POST",
    body: JSON.stringify(input)
  });
}

export function submitReview(token: SessionToken, reviewId: string) {
  return request(token, `/api/reviews/${encodeURIComponent(reviewId)}/submit`, {
    method: "POST",
    body: JSON.stringify({})
  });
}
```

- [ ] **Step 2: Add app shell**

Create `ReviewShell` with:

- left rail labels: `Connectors`, `Workflows`, `Suggested Skills`, `Skills`.
- active `Skills` state.
- top state strip with review ID, state, version, and blocker summary.
- central workspace slot.
- right context slot.
- mobile tab controls for Files, Diff, Blockers, Comments, Handoff.

- [ ] **Step 3: Add queue and login flow**

Rules:

- Login is a local persona switcher with Dev, Manager, Admin buttons.
- Dev defaults to `local-dev`.
- Manager defaults to `local-manager`.
- Admin defaults to `local-admin`.
- No marketing copy appears on the first screen.
- Empty queue text is role-specific: `No reviews need your action`.

- [ ] **Step 4: Add workspace components**

Component responsibilities:

- `ReviewWorkspace`: owns selected file, active mobile tab, save state, and refresh after save or submit.
- `ArtifactEditor`: renders textarea for editable files and read-only panel for `approval.md`.
- `ArtifactDiff`: renders per-file added, removed, and changed state.
- `ApprovalReadinessPanel`: renders blockers from `detail.submitReadiness.blockers`.
- `ArtifactComments`: renders artifact-level comments only.
- `ApprovalActions`: renders submit button and server-provided disabled reasons.

The frontend must never recompute submit readiness. It renders the API result.

- [ ] **Step 5: Add CSS**

`apps/web/src/app/styles.css` must satisfy:

- dark app background,
- fixed-width left rail on desktop,
- central editor grid,
- right approval context rail,
- 8px or smaller border radius on cards and panels,
- no nested cards,
- no gradient blobs,
- 16px minimum body text,
- 44px minimum buttons and tab targets,
- visible focus outline,
- pinned approval summary on mobile,
- responsive tabs below 768px.

- [ ] **Step 6: Add forbidden-copy guard in the UI code**

Search the web source after implementation:

```bash
rg -n "n8n|ElevenLabs|raw CRM|raw payload|sync to|write to workflow|assign owner|due date|verified live" apps/web/src
```

Expected:

```text
no matches
```

- [ ] **Step 7: Build the web app**

Run:

```bash
npm run build:web
```

Expected:

```text
vite build exits 0
dist/web contains index.html and assets
```

- [ ] **Step 8: Commit frontend**

```bash
git add apps/web
git commit -m "feat: add impact review frontend"
```

## Task 7: Add Playwright E2E

**Files:**

- Create `playwright.config.ts`
- Create `tests/e2e/impact-review.spec.ts`

- [ ] **Step 1: Add Playwright config**

Create `playwright.config.ts`:

```ts
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 30_000,
  use: {
    baseURL: "http://127.0.0.1:5173",
    trace: "retain-on-failure"
  },
  webServer: [
    {
      command: "npm run dev:api",
      url: "http://127.0.0.1:4173/healthz",
      reuseExistingServer: true
    },
    {
      command: "npm run dev:web -- --port 5173",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: true
    }
  ],
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 1000 } } },
    { name: "tablet", use: { ...devices["iPad Mini"] } },
    { name: "mobile", use: { ...devices["iPhone 13"] } }
  ]
});
```

- [ ] **Step 2: Write E2E tests**

Create `tests/e2e/impact-review.spec.ts`:

```ts
import { expect, test } from "@playwright/test";

test("Dev can inspect, edit, save, and see submit blockers", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Dev" }).click();
  await page.getByRole("row", { name: /Lead_Qualification_Skill/ }).click();

  await expect(page.getByText("Approval blocked")).toBeVisible();
  await expect(page.getByText("Lead_Qualification_Skill")).toBeVisible();
  await expect(page.getByText("Missing scenario coverage")).toBeVisible();

  await page.getByRole("button", { name: "README.md" }).click();
  await page.getByLabel("File content").fill("# Lead Qualification\n\nSynthetic draft edit.\n");
  await page.getByRole("button", { name: "Save draft" }).click();

  await expect(page.getByText(/Draft version 2/)).toBeVisible();
  await expect(page.getByRole("button", { name: /Submit/ })).toBeDisabled();
  await expect(page.getByText("Missing scenario coverage")).toBeVisible();
});

test("Manager can inspect submitted queue context without approve or reject controls", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Manager" }).click();
  await expect(page.getByText("No reviews need your action").or(page.getByText("Pending Manager review"))).toBeVisible();
  await expect(page.getByRole("button", { name: /Approve/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Reject/ })).toHaveCount(0);
});

test("UI does not render forbidden raw or downstream-tool copy", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Dev" }).click();
  await expect(page.locator("body")).not.toContainText(/n8n|ElevenLabs|raw CRM|raw payload|sync to|write to workflow|assign owner|due date|verified live/i);
});

test("approval readiness stays visible on mobile tabs", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Dev" }).click();
  await page.getByRole("row", { name: /Lead_Qualification_Skill/ }).click();
  await page.getByRole("tab", { name: "Diff" }).click();
  await expect(page.getByText("Approval blocked")).toBeVisible();
  await page.getByRole("tab", { name: "Comments" }).click();
  await expect(page.getByText("Approval blocked")).toBeVisible();
});
```

- [ ] **Step 3: Run E2E**

Run:

```bash
npm run test:e2e
```

Expected:

```text
4 passed
```

- [ ] **Step 4: Commit E2E**

```bash
git add playwright.config.ts tests/e2e
git commit -m "test: add impact review e2e coverage"
```

## Task 8: Add Documentation And Final Gates

**Files:**

- Modify `README.md`
- Create `docs/impact-review-app.md`
- Modify `docs/impact-review-qa.md` if it exists; create it if absent

- [ ] **Step 1: Update README commands**

Add:

````md
## Impact Review App

Milestone 1 is a local synthetic app slice. It does not use real customer folders, hosted auth, hosted database, downstream tool writes, Manager approval, or approved artifact export.

Run the API:

```bash
npm run dev:api
```

Run the web app:

```bash
npm run dev:web
```

Open:

```text
http://127.0.0.1:5173
```

Local personas:

- Dev: can edit supported files, save a draft, and submit only when blockers clear.
- Manager: can inspect submitted context, without approve or reject actions in Milestone 1.
- Admin: can inspect seeded users and roles.
````

- [ ] **Step 2: Add app docs**

Create `docs/impact-review-app.md` with:

- architecture diagram,
- local state location `tmp/impact-review-app/`,
- seed reset behavior,
- route list,
- role capabilities,
- submit blockers,
- forbidden UI copy list,
- customer-data boundary,
- graduation gates for hosted auth/database and Manager approval/export.

- [ ] **Step 3: Add QA checklist**

Ensure `docs/impact-review-qa.md` covers:

- desktop 1440px,
- tablet 768-1199px,
- mobile 390px,
- keyboard order,
- focus visibility,
- ARIA live region announcements,
- 44px touch targets,
- no forbidden copy,
- long folder name,
- long blocker text,
- empty queue,
- API failure with last visible review state.

- [ ] **Step 4: Run final verification**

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
rg -n "n8n|ElevenLabs|raw CRM|raw payload|sync to|write to workflow|assign owner|due date|verified live" apps/web/src dist/web
```

Expected:

```text
typecheck exits 0
vitest exits 0
api tests exit 0
playwright exits 0
api build exits 0
web build exits 0
customer artifact guard exits 0
customer artifact scanner exits 0
lead qualification fixture validation status is passed
forbidden-copy search exits 1 with no matches
```

- [ ] **Step 5: Commit docs**

```bash
git add README.md docs/impact-review-app.md docs/impact-review-qa.md
git commit -m "docs: add impact review app runbook"
```

## Execution Order

1. Task 1: scaffold and scripts.
2. Task 2: contracts.
3. Task 3: local store.
4. Task 4: workflow commands, validation, and diff.
5. Task 5: API routes and read models.
6. Task 6: React frontend.
7. Task 7: Playwright E2E.
8. Task 8: docs and final gates.

## Parallelization Plan

- Keep Task 1 and Task 2 sequential because every later task depends on contract names and package layout.
- After Task 2, a store worker can own `apps/api/src/store`, `apps/api/src/seed`, and `tests/api/store`.
- After Task 2, a frontend worker can own `apps/web/src` using mocked DTOs, as long as it does not edit `packages/contracts`.
- After Task 3, an API worker can own `apps/api/src/routes`, `apps/api/src/auth`, and server tests.
- After Task 4, a workflow worker can own `apps/api/src/workflow` and `tests/workflow`.
- Keep Playwright E2E sequential after API and frontend converge.

## Failure Modes To Pin

| Path | Failure | Required test |
| --- | --- | --- |
| Contract parse | raw CRM fields enter source summary | `tests/contracts/skill-folder-update.test.ts` rejects strict extra keys |
| Store insert | duplicate review ID in same org | `tests/api/store/local-json-store.test.ts` rejects duplicate |
| Draft save | browser tries to edit `approval.md` | `tests/workflow/commands.test.ts` returns `Forbidden` |
| Draft save | browser sends a local path | `tests/editor/validation-materialization.test.ts` proves validation uses stored snapshots only |
| Validation | old result races newer draft | workflow test rejects stale version ID |
| Submit | validation blockers remain | workflow test returns `SubmitBlocked` |
| Submit | Manager submits | API and workflow tests return `Forbidden` |
| Read model | frontend receives downstream tool names | contract and API tests search serialized DTO |
| UI | forbidden copy appears in DOM | Playwright forbidden-copy test fails |
| Mobile | blocker hidden behind tabs | Playwright mobile tab test keeps `Approval blocked` visible |

## Self-Review

Spec coverage:

- Milestone 1 Dev review workflow maps to Tasks 2 through 7.
- Local synthetic persistence maps to Task 3.
- Server-owned readiness, validation, diff, and workflow guards map to Task 4.
- API and role surfaces map to Task 5.
- Operator workspace UI maps to Task 6 and `DESIGN.md`.
- E2E and responsive verification map to Task 7.
- Docs and final command gates map to Task 8.

Placeholder scan:

- This plan uses concrete file paths, function names, command names, state names, and expected outputs.
- No task relies on unspecified production hosting, customer data, or downstream tool writes.

Type consistency:

- `ReviewState`, `RoleName`, `RequiredFolderFile`, `ReviewQueueItem`, `ReviewDetail`, `CommandResult`, `ReviewAuditEvent`, and `SkillFolderUpdate` are defined in `packages/contracts/src/*` before API and web tasks consume them.
- API, workflow, store, and frontend tasks use the same `reviewId`, `versionId`, `state`, `submitReadiness`, and downstream surface names.

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-05-11-milestone-1-impact-review-app.md`.

Two execution options:

1. Subagent-Driven (recommended): dispatch a fresh subagent per task, review between tasks, and keep contract/store/API/frontend ownership separate.
2. Inline Execution: execute tasks in this session using `superpowers:executing-plans`, with checkpoints after contracts, store/workflow, API, frontend, and E2E.
