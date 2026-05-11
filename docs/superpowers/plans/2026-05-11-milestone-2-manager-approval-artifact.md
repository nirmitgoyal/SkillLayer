<!-- /autoplan restore point: /Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/main-autoplan-restore-20260511-222244.md -->
# Milestone 2 Manager Approval Artifact Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the local Manager approve/request-changes loop and deterministic locked `skill_approval_artifact.v0` evidence packet for the submitted `Lead_Qualification_Skill` review.

**Architecture:** Extend the existing Milestone 1 local app without introducing hosted auth, hosted storage, database migrations, deployment, real customer folders, or downstream writes. The Fastify API remains the source of truth for role checks, state transitions, audit events, exported artifact generation, and read models; React renders only API DTOs and safe copy.

**Tech Stack:** Node 24.x, npm 11.x, TypeScript 6.0.3, Zod 4.4.3, Vitest 4.1.5, Fastify, Vite, React, Playwright, resettable local JSON store under `tmp/impact-review-app/`, existing `src/lead-qualification/*` hash and validation helpers.

---

## Source Inputs

- Engineering test plan: Referenced in planning session (ephemeral)
- Existing Milestone 1 plan: `docs/superpowers/plans/2026-05-11-milestone-1-impact-review-app.md`
- Existing app docs: `docs/impact-review-app.md`, `docs/impact-review-qa.md`
- Existing local app implementation: `apps/api`, `apps/web`, `packages/contracts`, `tests`

## Accepted /autoplan Premise Revision

Milestone 2 remains a local Manager approve/request-changes workflow, but the exported artifact is not just a hash receipt. It must be a buyer-trust evidence packet that explains why the submitted skill folder is safe to approve without showing raw CRM data.

The artifact must lock:

- Local-demo scope semantics: this is a resettable local proof, not production approval or retention.
- The interpreted change trace: source update hash, affected rule IDs, and affected scenario IDs.
- The validation proof: validation snapshot hash, mapping state, coverage state, and submitted folder content hash.
- The approval rationale: a short Manager-safe reason that can be read by a buyer or implementation owner.

Buyer acceptance test: Shailendra or an equivalent University Living approver should be able to inspect the packet and answer, "I understand what changed, which scenarios were affected, why validation passed, and what can be handed to the chat or voice implementation owner next."

## Scope Boundary

Milestone 2 includes:

- Manager-only approval of a submitted version.
- Manager-only request-changes with a required safe comment.
- Dev return path from `changes_requested` into a new draft version.
- Approved review read-only state for Dev, Manager, and Admin.
- Manager/Admin export of deterministic `skill_approval_artifact.v0` evidence packet after approval.
- Idempotent export for the same approved version.
- Audit events for approve, request changes, and export.
- Unit, API, read-model, E2E, docs, and forbidden-copy coverage.

Milestone 2 excludes:

- Hosted auth.
- Hosted database or migrations.
- Row access policies.
- Production deployment.
- Real customer folders in the repo.
- Raw CRM records, raw CRM payloads, lead identifiers, transcripts, raw before/after values, n8n, ElevenLabs, sync/write/owner/due-date/live-verification copy.
- Any write to chat, voice, CRM, workflow, or automation systems.
- PDF export.
- Invitations, billing, or production audit retention.

## File Structure

Create:

- `packages/contracts/src/approval-artifact.ts`: `skill_approval_artifact.v0` contract, schema, and safe artifact types.
- `apps/api/src/workflow/approval-artifact.ts`: deterministic artifact builder and artifact hash helper.
- `tests/contracts/approval-artifact.test.ts`: contract and safe-copy tests.
- `tests/workflow/manager-decisions.test.ts`: command-level approve/request-changes/export tests.
- `tests/workflow/approval-artifact.test.ts`: deterministic artifact hash and payload tests.

Modify:

- `packages/contracts/src/index.ts`: export artifact contract.
- `packages/contracts/src/read-models.ts`: add approval decision, export, and action DTOs.
- `packages/contracts/src/workflow.ts`: add `changes_requested`, `approved`, command actions, and result types.
- `tests/contracts/read-models.test.ts`: update deterministic state/action registries.
- `apps/api/src/store/types.ts`: add approval metadata and persisted approval artifact records.
- `apps/api/src/store/local-json-store.ts`: add atomic manager transition and artifact upsert methods.
- `apps/api/src/workflow/commands.ts`: add manager approve, request changes, and export commands.
- `apps/api/src/read-models/review-detail.ts`: expose manager actions, approval state, and artifact export state.
- `apps/api/src/read-models/review-queue.ts`: expose submitted, changes-requested, and approved rows to the right roles.
- `apps/api/src/routes/reviews.ts`: add approve, request-changes, and approval-artifact routes.
- `tests/api/server.test.ts`: cover new API routes and unsafe-input behavior.
- `tests/api/store/local-json-store.test.ts`: cover atomic transitions and idempotent artifact persistence.
- `apps/web/src/shared/api/client.ts`: add Manager decision/export client calls and response types.
- `apps/web/src/features/reviews/ApprovalActions.tsx`: render submit, approve, request-changes, and export actions from server-provided capabilities.
- `apps/web/src/features/reviews/ReviewWorkspace.tsx`: wire action handlers and refresh behavior.
- `tests/e2e/impact-review.spec.ts`: replace the current “no approve controls” Manager test with approve/request-changes/export flows.
- `docs/impact-review-app.md`: document Milestone 2 local-only routes and role capabilities.
- `docs/impact-review-qa.md`: add Manager decision/export QA checks.
- `TODOS.md`: mark the hosted-graduation item as still deferred after local approval/export.

## Data Contract Decisions

Use these exact state and action extensions:

```ts
export const reviewStates = [
  "updated",
  "dev_draft",
  "submitted",
  "changes_requested",
  "approved",
  "stale_after_update"
] as const;
```

```ts
export type ReviewAuditEvent = {
  id: string;
  reviewId: string;
  actorUserId: string;
  action:
    | "import_update"
    | "save_draft"
    | "submit"
    | "comment"
    | "approve"
    | "request_changes"
    | "export_approval_artifact"
    | "role_change"
    | "security_reject";
  createdAt: string;
  summary: string;
};
```

```ts
export type ReviewDetail = {
  submittedVersionId?: string;
  contentHash: string;
  approvalDecision?: {
    state: "none" | "changes_requested" | "approved";
    decidedBy?: string;
    decidedAt?: string;
    submittedVersionId?: string;
    contentHash?: string;
    note?: string;
  };
  approvalArtifact?: {
    available: boolean;
    artifactHash?: string;
    exportedAt?: string;
  };
  allowedActions: Array<
    | "save_draft"
    | "submit"
    | "comment"
    | "approve"
    | "request_changes"
    | "export_approval_artifact"
    | "manage_roles"
  >;
};
```

The exported artifact must be deterministic for the same approved version:

```ts
export const skillApprovalArtifactSchemaVersion = "skill_approval_artifact.v0" as const;

export type SkillApprovalArtifact = {
  schema_version: "skill_approval_artifact.v0";
  artifact_id: string;
  artifact_hash: `sha256:${string}`;
  artifact_scope: {
    environment: "local_demo";
    production_approval: false;
    retention: "resettable_local_store";
  };
  review_id: string;
  folder_label: "Lead_Qualification_Skill";
  submitted_version_id: string;
  submitted_version_number: number;
  content_hash: `sha256:${string}`;
  evidence: {
    source_update_hash: `sha256:${string}`;
    affected_rule_ids: string[];
    affected_scenario_ids: string[];
    validation_snapshot_hash: `sha256:${string}`;
    mapping_state: "mapped";
    coverage_state: "complete";
    approval_rationale: string;
  };
  approved_by: {
    user_id: string;
    role: "manager";
  };
  approved_at: string;
  approval_audit_event_id: string;
  export_audit_event_id: string;
  locked_files: Array<{
    file: RequiredFolderFile;
    content_hash: `sha256:${string}`;
  }>;
  downstream_surfaces: Array<{
    id: DownstreamSurfaceId;
    label: (typeof downstreamSurfaceLabels)[DownstreamSurfaceId];
  }>;
};
```

## Task 1: Extend Contracts For Manager Decisions And Locked Artifact

**Files:**

- Create: `packages/contracts/src/approval-artifact.ts`
- Modify: `packages/contracts/src/index.ts`
- Modify: `packages/contracts/src/workflow.ts`
- Modify: `packages/contracts/src/read-models.ts`
- Create: `tests/contracts/approval-artifact.test.ts`
- Modify: `tests/contracts/read-models.test.ts`

- [ ] **Step 1: Write failing contract tests**

Add `tests/contracts/approval-artifact.test.ts`:

```ts
import { describe, expect, it } from "vitest";

import {
  downstreamSurfaceLabels,
  parseSkillApprovalArtifact,
  requiredFolderFiles,
  skillApprovalArtifactSchemaVersion,
  type SkillApprovalArtifact
} from "../../packages/contracts/src/index.js";

const artifact = {
  schema_version: "skill_approval_artifact.v0",
  artifact_id: "skill_approval_artifact.review.budget.2026-05-11.review-version.ready.2",
  artifact_hash: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  artifact_scope: {
    environment: "local_demo",
    production_approval: false,
    retention: "resettable_local_store"
  },
  review_id: "review.budget.2026-05-11",
  folder_label: "Lead_Qualification_Skill",
  submitted_version_id: "review-version.ready.2",
  submitted_version_number: 2,
  content_hash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  evidence: {
    source_update_hash: "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
    affected_rule_ids: ["budget_rule.fall_2026"],
    affected_scenario_ids: ["scenario.invalid_budget.chat", "scenario.invalid_budget.voice"],
    validation_snapshot_hash: "sha256:eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
    mapping_state: "mapped",
    coverage_state: "complete",
    approval_rationale: "Budget rule update is covered by chat and voice invalid-budget scenarios."
  },
  approved_by: {
    user_id: "user.manager",
    role: "manager"
  },
  approved_at: "2026-05-11T05:02:00.000Z",
  approval_audit_event_id: "audit.approve.review.budget.2026-05-11.2",
  export_audit_event_id: "audit.export_approval_artifact.review.budget.2026-05-11.review-version.ready.2",
  locked_files: requiredFolderFiles.map((file) => ({
    file,
    content_hash: "sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"
  })),
  downstream_surfaces: [
    { id: "chat_surface", label: downstreamSurfaceLabels.chat_surface },
    { id: "voice_surface", label: downstreamSurfaceLabels.voice_surface }
  ]
} satisfies SkillApprovalArtifact;

describe("skill approval artifact contract", () => {
  it("uses the locked v0 schema version", () => {
    expect(skillApprovalArtifactSchemaVersion).toBe("skill_approval_artifact.v0");
    expect(parseSkillApprovalArtifact(artifact)).toEqual(artifact);
  });

  it("rejects raw downstream names and extra fields", () => {
    expect(() =>
      parseSkillApprovalArtifact({
        ...artifact,
        downstream_surfaces: [{ id: "chat_surface", label: "n8n" }]
      })
    ).toThrow();

    expect(() =>
      parseSkillApprovalArtifact({
        ...artifact,
        raw_payload: "sync to n8n"
      })
    ).toThrow();
  });

  it("rejects missing locked files", () => {
    expect(() =>
      parseSkillApprovalArtifact({
        ...artifact,
        locked_files: artifact.locked_files.filter((entry) => entry.file !== "approval.md")
      })
    ).toThrow();
  });
});
```

Update `tests/contracts/read-models.test.ts` state and action assertions:

```ts
expect(reviewStates).toEqual([
  "updated",
  "dev_draft",
  "submitted",
  "changes_requested",
  "approved",
  "stale_after_update"
]);
```

Extend the existing `ReviewDetail` sample:

```ts
approvalDecision: { state: "none" },
approvalArtifact: { available: false },
allowedActions: ["save_draft", "submit", "comment"]
```

Run:

```bash
npm run test:unit -- tests/contracts/approval-artifact.test.ts tests/contracts/read-models.test.ts
```

Expected: FAIL because `approval-artifact.ts`, parser exports, new states, and DTO fields do not exist.

- [ ] **Step 2: Add artifact contract implementation**

Create `packages/contracts/src/approval-artifact.ts`:

```ts
import * as z from "zod";

import {
  downstreamSurfaceIds,
  downstreamSurfaceLabels,
  type DownstreamSurfaceId
} from "./downstream-surfaces.js";
import { requiredFolderFiles, type RequiredFolderFile } from "./folder-files.js";

const safeIdSchema = z
  .string()
  .min(1)
  .max(200)
  .regex(/^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$/);
const sha256HashSchema = z.string().regex(/^sha256:[a-f0-9]{64}$/);

const lockedFileSchema = z
  .object({
    file: z.enum(requiredFolderFiles),
    content_hash: sha256HashSchema
  })
  .strict();

const artifactScopeSchema = z
  .object({
    environment: z.literal("local_demo"),
    production_approval: z.literal(false),
    retention: z.literal("resettable_local_store")
  })
  .strict();

const evidenceSchema = z
  .object({
    source_update_hash: sha256HashSchema,
    affected_rule_ids: z.array(safeIdSchema).min(1),
    affected_scenario_ids: z.array(safeIdSchema).min(1),
    validation_snapshot_hash: sha256HashSchema,
    mapping_state: z.literal("mapped"),
    coverage_state: z.literal("complete"),
    approval_rationale: z.string().min(20).max(500)
  })
  .strict();

const downstreamSurfaceSchema = z.discriminatedUnion("id", [
  z
    .object({
      id: z.literal("chat_surface"),
      label: z.literal(downstreamSurfaceLabels.chat_surface)
    })
    .strict(),
  z
    .object({
      id: z.literal("voice_surface"),
      label: z.literal(downstreamSurfaceLabels.voice_surface)
    })
    .strict()
]);

export const skillApprovalArtifactSchemaVersion = "skill_approval_artifact.v0" as const;

export const skillApprovalArtifactSchema = z
  .object({
    schema_version: z.literal(skillApprovalArtifactSchemaVersion),
    artifact_id: safeIdSchema,
    artifact_hash: sha256HashSchema,
    artifact_scope: artifactScopeSchema,
    review_id: safeIdSchema,
    folder_label: z.literal("Lead_Qualification_Skill"),
    submitted_version_id: safeIdSchema,
    submitted_version_number: z.number().int().positive(),
    content_hash: sha256HashSchema,
    evidence: evidenceSchema,
    approved_by: z
      .object({
        user_id: safeIdSchema,
        role: z.literal("manager")
      })
      .strict(),
    approved_at: z.iso.datetime({ offset: true }),
    approval_audit_event_id: safeIdSchema,
    export_audit_event_id: safeIdSchema,
    locked_files: z
      .array(lockedFileSchema)
      .length(requiredFolderFiles.length)
      .superRefine((files, ctx) => {
        const seen = new Set(files.map((entry) => entry.file));
        for (const file of requiredFolderFiles) {
          if (!seen.has(file)) {
            ctx.addIssue({ code: "custom", message: `Missing locked file: ${file}` });
          }
        }
      }),
    downstream_surfaces: z
      .array(downstreamSurfaceSchema)
      .length(downstreamSurfaceIds.length)
      .superRefine((surfaces, ctx) => {
        const seen = new Set(surfaces.map((surface) => surface.id));
        for (const surfaceId of downstreamSurfaceIds) {
          if (!seen.has(surfaceId)) {
            ctx.addIssue({ code: "custom", message: `Missing downstream surface: ${surfaceId}` });
          }
        }
      })
  })
  .strict();

export type SkillApprovalArtifact = z.infer<typeof skillApprovalArtifactSchema>;
export type SkillApprovalArtifactVersion = typeof skillApprovalArtifactSchemaVersion;
export type SkillApprovalArtifactLockedFile = { file: RequiredFolderFile; content_hash: `sha256:${string}` };
export type SkillApprovalArtifactSurface = { id: DownstreamSurfaceId; label: (typeof downstreamSurfaceLabels)[DownstreamSurfaceId] };

export function parseSkillApprovalArtifact(input: unknown): SkillApprovalArtifact {
  return skillApprovalArtifactSchema.parse(input);
}
```

Modify `packages/contracts/src/index.ts`:

```ts
export * from "./approval-artifact.js";
```

- [ ] **Step 3: Extend workflow and read-model contracts**

Modify `packages/contracts/src/workflow.ts`:

```ts
export const reviewStates = [
  "updated",
  "dev_draft",
  "submitted",
  "changes_requested",
  "approved",
  "stale_after_update"
] as const;
```

Extend `ReviewAuditEvent["action"]` to include:

```ts
| "approve"
| "request_changes"
| "export_approval_artifact"
```

Modify `packages/contracts/src/read-models.ts`:

```ts
export type ApprovalDecisionSummary =
  | { state: "none" }
  | {
      state: "changes_requested";
      decidedBy: string;
      decidedAt: string;
      submittedVersionId: string;
      note: string;
    }
  | {
      state: "approved";
      decidedBy: string;
      decidedAt: string;
      submittedVersionId: string;
      contentHash: string;
    };

export type ApprovalArtifactSummary =
  | { available: false }
  | { available: true; artifactHash?: string; exportedAt?: string };
```

Add these fields to `ReviewDetail`:

```ts
approvalDecision: ApprovalDecisionSummary;
approvalArtifact: ApprovalArtifactSummary;
allowedActions: Array<
  | "save_draft"
  | "submit"
  | "comment"
  | "approve"
  | "request_changes"
  | "export_approval_artifact"
  | "manage_roles"
>;
```

- [ ] **Step 4: Verify contract tests pass**

Run:

```bash
npm run test:unit -- tests/contracts/approval-artifact.test.ts tests/contracts/read-models.test.ts
```

Expected: PASS.

- [ ] **Step 5: Commit contracts**

```bash
git add packages/contracts/src/approval-artifact.ts packages/contracts/src/index.ts packages/contracts/src/workflow.ts packages/contracts/src/read-models.ts tests/contracts/approval-artifact.test.ts tests/contracts/read-models.test.ts
git commit -m "feat: add approval artifact contracts"
```

## Task 2: Add Atomic Local Store Transitions And Artifact Persistence

**Files:**

- Modify: `apps/api/src/store/types.ts`
- Modify: `apps/api/src/store/local-json-store.ts`
- Modify: `tests/api/store/local-json-store.test.ts`

- [ ] **Step 1: Write failing store tests**

Append to `tests/api/store/local-json-store.test.ts`:

```ts
it("approves a submitted current version atomically", async () => {
  const store = createLocalJsonStore({ root });
  await resetLocalJsonStore(store);
  const current = await store.getReviewWithCurrentVersion("org.synthetic", "review.budget.2026-05-11");
  const version = {
    ...current!.version!,
    id: "review-version.ready.2",
    versionNumber: 2,
    validationSnapshot: { status: "passed" as const, generatedAt: "2026-05-11T05:00:00.000Z", blockerCodes: [] },
    contentHash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    createdAt: "2026-05-11T05:00:00.000Z"
  };
  const review = await store.appendVersionAndUpdateReview(version, (record) => ({
    ...record,
    state: "submitted",
    currentVersionId: version.id,
    submittedVersionId: version.id,
    submittedBy: "user.dev",
    submittedAt: "2026-05-11T05:01:00.000Z",
    updatedAt: "2026-05-11T05:01:00.000Z"
  }));

  const approved = await store.approveReviewIfCurrent({
    orgId: "org.synthetic",
    reviewId: review.reviewId,
    expectedSubmittedVersionId: version.id,
    expectedContentHash: version.contentHash,
    approvedBy: "user.manager",
    approvedAt: "2026-05-11T05:02:00.000Z",
    approvalAuditEventId: "audit.approve.review.budget.2026-05-11.2"
  });

  expect(approved).toMatchObject({ ok: true });
  const after = await store.getReviewWithCurrentVersion("org.synthetic", review.reviewId);
  expect(after?.review).toMatchObject({
    state: "approved",
    approvedVersionId: version.id,
    approvedBy: "user.manager",
    approvedAt: "2026-05-11T05:02:00.000Z",
    approvalAuditEventId: "audit.approve.review.budget.2026-05-11.2"
  });
});

it("requests changes while preserving the submitted version for audit", async () => {
  const store = createLocalJsonStore({ root });
  await resetLocalJsonStore(store);
  const current = await store.getReviewWithCurrentVersion("org.synthetic", "review.budget.2026-05-11");
  const version = {
    ...current!.version!,
    id: "review-version.ready.2",
    versionNumber: 2,
    validationSnapshot: { status: "passed" as const, generatedAt: "2026-05-11T05:00:00.000Z", blockerCodes: [] },
    createdAt: "2026-05-11T05:00:00.000Z"
  };
  const review = await store.appendVersionAndUpdateReview(version, (record) => ({
    ...record,
    state: "submitted",
    currentVersionId: version.id,
    submittedVersionId: version.id,
    submittedBy: "user.dev",
    submittedAt: "2026-05-11T05:01:00.000Z",
    updatedAt: "2026-05-11T05:01:00.000Z"
  }));

  const requested = await store.requestChangesIfCurrent({
    orgId: "org.synthetic",
    reviewId: review.reviewId,
    expectedSubmittedVersionId: version.id,
    requestedBy: "user.manager",
    requestedAt: "2026-05-11T05:02:00.000Z",
    requestChangesAuditEventId: "audit.request_changes.review.budget.2026-05-11.2",
    note: "Please add the missing counterexample before approval."
  });

  expect(requested).toMatchObject({ ok: true });
  const after = await store.getReviewWithCurrentVersion("org.synthetic", review.reviewId);
  expect(after?.review).toMatchObject({
    state: "changes_requested",
    currentVersionId: version.id,
    submittedVersionId: version.id,
    changesRequestedBy: "user.manager",
    changesRequestedAt: "2026-05-11T05:02:00.000Z",
    changesRequestedNote: "Please add the missing counterexample before approval."
  });
});

it("upserts approval artifacts idempotently by artifact id", async () => {
  const store = createLocalJsonStore({ root });
  await resetLocalJsonStore(store);
  const review = (await store.listReviews("org.synthetic"))[0]!;
  const artifact = {
    id: "skill_approval_artifact.review.budget.2026-05-11.review-version.ready.2",
    orgId: review.orgId,
    reviewPackageId: review.id,
    reviewId: review.reviewId,
    approvedVersionId: "review-version.ready.2",
    artifactHash: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    payload: {
      schema_version: "skill_approval_artifact.v0",
      artifact_id: "skill_approval_artifact.review.budget.2026-05-11.review-version.ready.2",
      artifact_hash: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      review_id: review.reviewId,
      folder_label: "Lead_Qualification_Skill",
      submitted_version_id: "review-version.ready.2",
      submitted_version_number: 2,
      content_hash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      approved_by: { user_id: "user.manager", role: "manager" },
      approved_at: "2026-05-11T05:02:00.000Z",
      approval_audit_event_id: "audit.approve.review.budget.2026-05-11.2",
      export_audit_event_id: "audit.export_approval_artifact.review.budget.2026-05-11.review-version.ready.2",
      locked_files: [],
      downstream_surfaces: []
    },
    exportedAt: "2026-05-11T05:03:00.000Z"
  };

  const first = await store.upsertApprovalArtifact(artifact);
  const second = await store.upsertApprovalArtifact(artifact);

  expect(first.id).toBe(artifact.id);
  expect(second).toEqual(first);
  expect(await store.listApprovalArtifacts({ reviewPackageId: review.id })).toHaveLength(1);
});
```

Run:

```bash
npm run test:api -- tests/api/store/local-json-store.test.ts
```

Expected: FAIL because store types and methods do not exist.

- [ ] **Step 2: Extend store types**

Modify `apps/api/src/store/types.ts` imports:

```ts
import type {
  RoleName,
  ReviewAuditEvent,
  ReviewState,
  SkillApprovalArtifact
} from "../../../../packages/contracts/src/index.js";
```

Extend `ReviewPackageRecord`:

```ts
approvedVersionId?: string;
approvedBy?: string;
approvedAt?: string;
approvalAuditEventId?: string;
changesRequestedBy?: string;
changesRequestedAt?: string;
changesRequestedNote?: string;
requestChangesAuditEventId?: string;
```

Add:

```ts
export type ApprovalArtifactRecord = {
  id: string;
  orgId: string;
  reviewPackageId: string;
  reviewId: string;
  approvedVersionId: string;
  artifactHash: string;
  payload: SkillApprovalArtifact;
  exportedAt: string;
};
```

Add `approvalArtifacts: ApprovalArtifactRecord[]` to `StoreData`.

Add `ApprovalArtifactRecord` update fields to `ReviewPackageUpdate`.

- [ ] **Step 3: Add store method signatures**

Modify `LocalJsonStore` in `apps/api/src/store/local-json-store.ts`:

```ts
export type ManagerTransitionResult =
  | { ok: true; review: ReviewPackageRecord }
  | { ok: false; reason: "NotFound" | "MissingCurrentVersion" | "WrongState" | "Conflict" };
```

Add methods:

```ts
approveReviewIfCurrent(input: {
  orgId: string;
  reviewId: string;
  expectedSubmittedVersionId: string;
  expectedContentHash: string;
  approvedBy: string;
  approvedAt: string;
  approvalAuditEventId: string;
}): Promise<ManagerTransitionResult>;
requestChangesIfCurrent(input: {
  orgId: string;
  reviewId: string;
  expectedSubmittedVersionId: string;
  requestedBy: string;
  requestedAt: string;
  requestChangesAuditEventId: string;
  note: string;
}): Promise<ManagerTransitionResult>;
upsertApprovalArtifact(artifact: ApprovalArtifactRecord): Promise<ApprovalArtifactRecord>;
listApprovalArtifacts(query: { reviewPackageId: string }): Promise<ApprovalArtifactRecord[]>;
```

- [ ] **Step 4: Implement atomic transitions**

Add helper checks in `local-json-store.ts`:

```ts
function assertApprovalArtifactReviewExists(data: StoreData, artifact: ApprovalArtifactRecord): ReviewPackageRecord {
  const review = data.reviews.find(
    (candidate) =>
      candidate.id === artifact.reviewPackageId &&
      candidate.orgId === artifact.orgId &&
      candidate.reviewId === artifact.reviewId
  );
  if (review === undefined) {
    throw new Error("Review package not found");
  }
  return review;
}
```

Add to `emptyStoreData()`:

```ts
approvalArtifacts: []
```

Implement methods inside `Object.assign(store, { ... })`:

```ts
async approveReviewIfCurrent(input: Parameters<LocalJsonStore["approveReviewIfCurrent"]>[0]) {
  return mutate<ManagerTransitionResult>((data) => {
    const index = data.reviews.findIndex(
      (review) => review.orgId === input.orgId && review.reviewId === input.reviewId
    );
    if (index === -1) {
      return { data, result: { ok: false, reason: "NotFound" as const } };
    }

    const existingReview = data.reviews[index]!;
    const currentVersion = data.versions.find(
      (version) => version.id === existingReview.currentVersionId && version.reviewPackageId === existingReview.id
    );
    if (currentVersion === undefined) {
      return { data, result: { ok: false, reason: "MissingCurrentVersion" as const } };
    }
    if (existingReview.state !== "submitted") {
      return { data, result: { ok: false, reason: "WrongState" as const } };
    }
    if (
      existingReview.submittedVersionId !== input.expectedSubmittedVersionId ||
      existingReview.currentVersionId !== input.expectedSubmittedVersionId ||
      currentVersion.contentHash !== input.expectedContentHash
    ) {
      return { data, result: { ok: false, reason: "Conflict" as const } };
    }

    const updatedReview: ReviewPackageRecord = {
      ...existingReview,
      state: "approved",
      approvedVersionId: input.expectedSubmittedVersionId,
      approvedBy: input.approvedBy,
      approvedAt: input.approvedAt,
      approvalAuditEventId: input.approvalAuditEventId,
      changesRequestedBy: undefined,
      changesRequestedAt: undefined,
      changesRequestedNote: undefined,
      requestChangesAuditEventId: undefined,
      updatedAt: input.approvedAt
    };
    const reviews = [...data.reviews];
    reviews[index] = clone(updatedReview);
    return { data: { ...data, reviews }, result: { ok: true as const, review: clone(updatedReview) } };
  });
},

async requestChangesIfCurrent(input: Parameters<LocalJsonStore["requestChangesIfCurrent"]>[0]) {
  return mutate<ManagerTransitionResult>((data) => {
    const index = data.reviews.findIndex(
      (review) => review.orgId === input.orgId && review.reviewId === input.reviewId
    );
    if (index === -1) {
      return { data, result: { ok: false, reason: "NotFound" as const } };
    }

    const existingReview = data.reviews[index]!;
    const currentVersion = data.versions.find(
      (version) => version.id === existingReview.currentVersionId && version.reviewPackageId === existingReview.id
    );
    if (currentVersion === undefined) {
      return { data, result: { ok: false, reason: "MissingCurrentVersion" as const } };
    }
    if (existingReview.state !== "submitted") {
      return { data, result: { ok: false, reason: "WrongState" as const } };
    }
    if (
      existingReview.submittedVersionId !== input.expectedSubmittedVersionId ||
      existingReview.currentVersionId !== input.expectedSubmittedVersionId
    ) {
      return { data, result: { ok: false, reason: "Conflict" as const } };
    }

    const updatedReview: ReviewPackageRecord = {
      ...existingReview,
      state: "changes_requested",
      changesRequestedBy: input.requestedBy,
      changesRequestedAt: input.requestedAt,
      changesRequestedNote: input.note,
      requestChangesAuditEventId: input.requestChangesAuditEventId,
      approvedVersionId: undefined,
      approvedBy: undefined,
      approvedAt: undefined,
      approvalAuditEventId: undefined,
      updatedAt: input.requestedAt
    };
    const reviews = [...data.reviews];
    reviews[index] = clone(updatedReview);
    return { data: { ...data, reviews }, result: { ok: true as const, review: clone(updatedReview) } };
  });
},

async upsertApprovalArtifact(artifact: ApprovalArtifactRecord) {
  return mutate((data) => {
    assertApprovalArtifactReviewExists(data, artifact);
    const existing = data.approvalArtifacts.find((candidate) => candidate.id === artifact.id);
    if (existing !== undefined) {
      return { data, result: clone(existing) };
    }
    return {
      data: { ...data, approvalArtifacts: [...data.approvalArtifacts, clone(artifact)] },
      result: clone(artifact)
    };
  });
},

async listApprovalArtifacts(query: { reviewPackageId: string }) {
  return clone((await load()).approvalArtifacts.filter((artifact) => artifact.reviewPackageId === query.reviewPackageId));
}
```

- [ ] **Step 5: Allow Dev edits from changes requested**

Modify `editableReviewStates` in `apps/api/src/workflow/commands.ts` after Task 3 starts, or make a small preparatory change here:

```ts
const editableReviewStates = ["updated", "dev_draft", "changes_requested", "stale_after_update"] satisfies ReviewState[];
```

- [ ] **Step 6: Verify store tests pass**

Run:

```bash
npm run test:api -- tests/api/store/local-json-store.test.ts
```

Expected: PASS.

- [ ] **Step 7: Commit store changes**

```bash
git add apps/api/src/store/types.ts apps/api/src/store/local-json-store.ts tests/api/store/local-json-store.test.ts
git commit -m "feat: add local approval state transitions"
```

## Task 3: Add Manager Decision And Export Commands

**Files:**

- Create: `apps/api/src/workflow/approval-artifact.ts`
- Modify: `apps/api/src/workflow/commands.ts`
- Create: `tests/workflow/manager-decisions.test.ts`
- Create: `tests/workflow/approval-artifact.test.ts`

- [ ] **Step 1: Write failing command tests**

Create `tests/workflow/manager-decisions.test.ts` with tests for:

```ts
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { createLocalJsonStore, resetLocalJsonStore } from "../../apps/api/src/store/local-json-store.js";
import {
  approveReview,
  exportApprovalArtifact,
  requestReviewChanges,
  saveDraft,
  submitForManagerReview
} from "../../apps/api/src/workflow/commands.js";

const devAuth = { userId: "user.dev", orgId: "org.synthetic", roles: ["dev" as const] };
const managerAuth = { userId: "user.manager", orgId: "org.synthetic", roles: ["manager" as const] };
const adminAuth = { userId: "user.admin", orgId: "org.synthetic", roles: ["admin" as const] };
const reviewId = "review.budget.2026-05-11";
const readyCreatedAt = "2026-05-11T05:00:00.000Z";

describe("manager decision commands", () => {
  let root: string;
  let store: ReturnType<typeof createLocalJsonStore>;

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), "skilllayer-manager-decisions-"));
    store = createLocalJsonStore({ root });
    await resetLocalJsonStore(store);
  });

  afterEach(async () => {
    await rm(root, { recursive: true, force: true });
  });

  async function submitReadyDraft(): Promise<{ submittedVersionId: string; contentHash: string }> {
    const appendResult = await store.appendCurrentReviewVersion({
      orgId: devAuth.orgId,
      reviewId,
      allowedStates: ["updated", "dev_draft", "changes_requested", "stale_after_update"],
      buildVersion: ({ review, currentVersion, nextVersionNumber }) => ({
        ...currentVersion,
        id: `review-version.ready.${nextVersionNumber}`,
        reviewPackageId: review.id,
        versionNumber: nextVersionNumber,
        createdBy: devAuth.userId,
        validationSnapshot: { status: "passed", generatedAt: readyCreatedAt, blockerCodes: [] },
        diffSnapshot: [],
        createdAt: readyCreatedAt
      }),
      updateReview: (review, version) => ({
        ...review,
        state: "dev_draft",
        currentVersionId: version.id,
        packageSnapshot: {
          ...review.packageSnapshot,
          update_hash: review.packageHash,
          mapping: { ...review.packageSnapshot.mapping, state: "mapped", warnings: [] },
          coverage: { chat_surface: "complete", voice_surface: "complete" }
        },
        updatedAt: readyCreatedAt
      })
    });
    if (!appendResult.ok) {
      throw new Error(`Failed to make ready draft: ${appendResult.reason}`);
    }
    const submitResult = await submitForManagerReview(store, devAuth, { reviewId });
    if (!submitResult.ok) {
      throw new Error(submitResult.message);
    }
    return {
      submittedVersionId: submitResult.value.submittedVersionId,
      contentHash: appendResult.version.contentHash
    };
  }

  it("manager approves a submitted ready version and locks approval metadata", async () => {
    const submitted = await submitReadyDraft();
    const result = await approveReview(store, managerAuth, {
      reviewId,
      submittedVersionId: submitted.submittedVersionId,
      contentHash: submitted.contentHash,
      note: "Approved for local handoff artifact."
    });

    expect(result).toMatchObject({
      ok: true,
      value: {
        state: "approved",
        approvedVersionId: submitted.submittedVersionId,
        contentHash: submitted.contentHash
      },
      auditEvent: { action: "approve" }
    });

    const after = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    expect(after?.review.state).toBe("approved");
    expect(after?.review.approvedVersionId).toBe(submitted.submittedVersionId);
  });

  it("rejects wrong role, wrong state, stale version, and failed validation approvals", async () => {
    const wrongRole = await approveReview(store, devAuth, {
      reviewId,
      submittedVersionId: "review-version.missing",
      contentHash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    });
    expect(wrongRole).toMatchObject({ ok: false, code: "Forbidden" });

    const wrongState = await approveReview(store, managerAuth, {
      reviewId,
      submittedVersionId: "review-version.missing",
      contentHash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    });
    expect(wrongState).toMatchObject({ ok: false, code: "Conflict" });

    const submitted = await submitReadyDraft();
    const stale = await approveReview(store, managerAuth, {
      reviewId,
      submittedVersionId: submitted.submittedVersionId,
      contentHash: "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd"
    });
    expect(stale).toMatchObject({ ok: false, code: "Conflict" });
  });

  it("request changes requires a safe manager comment and lets Dev create a new version", async () => {
    const submitted = await submitReadyDraft();
    const result = await requestReviewChanges(store, managerAuth, {
      reviewId,
      submittedVersionId: submitted.submittedVersionId,
      comment: "Please add the budget edge case before approval."
    });
    expect(result).toMatchObject({
      ok: true,
      value: { state: "changes_requested", submittedVersionId: submitted.submittedVersionId },
      auditEvent: { action: "request_changes" }
    });

    const current = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    const draft = await saveDraft(store, devAuth, {
      reviewId,
      file: "README.md",
      content: `${current!.version!.folderSnapshot["README.md"]}\nRevision after Manager request.\n`
    });
    expect(draft).toMatchObject({ ok: true, value: { state: "dev_draft", versionNumber: 3 } });
    const after = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    expect(after?.review.currentVersionId).not.toBe(submitted.submittedVersionId);
  });

  it("request changes rejects unsafe comments without storing or echoing them", async () => {
    const submitted = await submitReadyDraft();
    const result = await requestReviewChanges(store, managerAuth, {
      reviewId,
      submittedVersionId: submitted.submittedVersionId,
      comment: "Student email is bad@example.com and sync to n8n."
    });

    expect(result).toMatchObject({ ok: false, code: "UnsafeInput" });
    expect(JSON.stringify(result).toLowerCase()).not.toContain("bad@example.com");
    expect(JSON.stringify(result).toLowerCase()).not.toContain("sync to n8n");
  });

  it("exports the same artifact idempotently for manager and admin after approval", async () => {
    const submitted = await submitReadyDraft();
    const approved = await approveReview(store, managerAuth, {
      reviewId,
      submittedVersionId: submitted.submittedVersionId,
      contentHash: submitted.contentHash
    });
    expect(approved.ok).toBe(true);

    const first = await exportApprovalArtifact(store, managerAuth, {
      reviewId,
      approvedVersionId: submitted.submittedVersionId
    });
    const second = await exportApprovalArtifact(store, adminAuth, {
      reviewId,
      approvedVersionId: submitted.submittedVersionId
    });

    expect(first).toMatchObject({ ok: true, value: { artifact: { schema_version: "skill_approval_artifact.v0" } } });
    expect(second).toMatchObject({ ok: true });
    if (!first.ok || !second.ok) {
      throw new Error("Expected export to succeed");
    }
    expect(second.value.artifact).toEqual(first.value.artifact);
    expect(first.value.artifact.artifact_hash).toBe(second.value.artifact.artifact_hash);
    expect(first.value.artifact.content_hash).toBe(submitted.contentHash);
    expect(JSON.stringify(first.value.artifact).toLowerCase()).not.toContain("n8n");
    expect(JSON.stringify(first.value.artifact).toLowerCase()).not.toContain("elevenlabs");
  });
});
```

Create `tests/workflow/approval-artifact.test.ts`:

```ts
import { describe, expect, it } from "vitest";

import { buildSkillApprovalArtifact } from "../../apps/api/src/workflow/approval-artifact.js";
import { requiredFolderFiles } from "../../packages/contracts/src/index.js";

describe("approval artifact builder", () => {
  it("builds deterministic artifact hashes from approved version content", () => {
    const base = buildSkillApprovalArtifact({
      reviewId: "review.budget.2026-05-11",
      submittedVersionId: "review-version.ready.2",
      submittedVersionNumber: 2,
      contentHash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      folderSnapshot: Object.fromEntries(requiredFolderFiles.map((file) => [file, `${file}\n`])) as Record<
        (typeof requiredFolderFiles)[number],
        string
      >,
      approvedBy: "user.manager",
      approvedAt: "2026-05-11T05:02:00.000Z",
      approvalAuditEventId: "audit.approve.review.budget.2026-05-11.2"
    });
    const repeat = buildSkillApprovalArtifact({
      reviewId: "review.budget.2026-05-11",
      submittedVersionId: "review-version.ready.2",
      submittedVersionNumber: 2,
      contentHash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      folderSnapshot: Object.fromEntries(requiredFolderFiles.map((file) => [file, `${file}\n`])) as Record<
        (typeof requiredFolderFiles)[number],
        string
      >,
      approvedBy: "user.manager",
      approvedAt: "2026-05-11T05:02:00.000Z",
      approvalAuditEventId: "audit.approve.review.budget.2026-05-11.2"
    });

    expect(repeat).toEqual(base);
    expect(base.artifact_hash).toMatch(/^sha256:[a-f0-9]{64}$/);
    expect(base.locked_files.map((entry) => entry.file)).toEqual(requiredFolderFiles);
  });
});
```

Run:

```bash
npm run test:unit -- tests/workflow/manager-decisions.test.ts tests/workflow/approval-artifact.test.ts
```

Expected: FAIL because command functions and artifact builder do not exist.

- [ ] **Step 2: Implement deterministic artifact builder**

Create `apps/api/src/workflow/approval-artifact.ts`:

```ts
import canonicalize from "canonicalize";

import {
  downstreamSurfaceLabels,
  requiredFolderFiles,
  skillApprovalArtifactSchema,
  type FileSnapshot,
  type SkillApprovalArtifact
} from "../../../../packages/contracts/src/index.js";
import { sha256NormalizedText } from "../../../../src/lead-qualification/hash.js";

type BuildSkillApprovalArtifactInput = {
  reviewId: string;
  submittedVersionId: string;
  submittedVersionNumber: number;
  contentHash: `sha256:${string}`;
  sourceUpdateHash: `sha256:${string}`;
  affectedRuleIds: string[];
  affectedScenarioIds: string[];
  validationSnapshotHash: `sha256:${string}`;
  approvalRationale: string;
  folderSnapshot: FileSnapshot;
  approvedBy: string;
  approvedAt: string;
  approvalAuditEventId: string;
};

function artifactIdFor(reviewId: string, versionId: string): string {
  return `skill_approval_artifact.${reviewId}.${versionId}`;
}

function exportAuditEventIdFor(reviewId: string, versionId: string): string {
  return `audit.export_approval_artifact.${reviewId}.${versionId}`;
}

function hashCanonicalJson(value: unknown): `sha256:${string}` {
  const canonical = canonicalize(value);
  if (canonical === undefined) {
    throw new Error("Approval artifact is not canonicalizable");
  }
  return sha256NormalizedText(canonical);
}

export function buildSkillApprovalArtifact(input: BuildSkillApprovalArtifactInput): SkillApprovalArtifact {
  const withoutArtifactHash = {
    schema_version: "skill_approval_artifact.v0" as const,
    artifact_id: artifactIdFor(input.reviewId, input.submittedVersionId),
    artifact_scope: {
      environment: "local_demo" as const,
      production_approval: false as const,
      retention: "resettable_local_store" as const
    },
    review_id: input.reviewId,
    folder_label: "Lead_Qualification_Skill" as const,
    submitted_version_id: input.submittedVersionId,
    submitted_version_number: input.submittedVersionNumber,
    content_hash: input.contentHash,
    evidence: {
      source_update_hash: input.sourceUpdateHash,
      affected_rule_ids: input.affectedRuleIds,
      affected_scenario_ids: input.affectedScenarioIds,
      validation_snapshot_hash: input.validationSnapshotHash,
      mapping_state: "mapped" as const,
      coverage_state: "complete" as const,
      approval_rationale: input.approvalRationale
    },
    approved_by: {
      user_id: input.approvedBy,
      role: "manager" as const
    },
    approved_at: input.approvedAt,
    approval_audit_event_id: input.approvalAuditEventId,
    export_audit_event_id: exportAuditEventIdFor(input.reviewId, input.submittedVersionId),
    locked_files: requiredFolderFiles.map((file) => ({
      file,
      content_hash: sha256NormalizedText(input.folderSnapshot[file])
    })),
    downstream_surfaces: [
      { id: "chat_surface" as const, label: downstreamSurfaceLabels.chat_surface },
      { id: "voice_surface" as const, label: downstreamSurfaceLabels.voice_surface }
    ]
  };

  return skillApprovalArtifactSchema.parse({
    ...withoutArtifactHash,
    artifact_hash: hashCanonicalJson(withoutArtifactHash)
  });
}
```

- [ ] **Step 3: Implement manager decision readiness helpers**

In `apps/api/src/workflow/commands.ts`, add:

```ts
type ApproveValue = { state: "approved"; approvedVersionId: string; contentHash: string };
type RequestChangesValue = { state: "changes_requested"; submittedVersionId: string; commentId: string };
type ExportApprovalArtifactValue = { artifact: SkillApprovalArtifact };
```

Add helper:

```ts
function isApprovalReady(review: ReviewPackageRecord, version: ReviewVersionRecord): boolean {
  return (
    review.state === "submitted" &&
    review.submittedVersionId === version.id &&
    version.validationSnapshot.status === "passed" &&
    version.validationSnapshot.blockerCodes.length === 0 &&
    review.packageSnapshot.mapping.state === "mapped" &&
    review.packageSnapshot.mapping.warnings.length === 0 &&
    Object.values(review.packageSnapshot.coverage).every((coverage) => coverage !== "incomplete") &&
    review.packageHash === review.packageSnapshot.update_hash
  );
}
```

Add safe note validation:

```ts
function hasUnsafeManagerNote(note: string | undefined): boolean {
  return note !== undefined && (note.length > maxCommentLength || note.includes("\0") || hasUnsafeCommandContent("manager_note", note));
}
```

- [ ] **Step 4: Implement approve command**

Add to `commands.ts`:

```ts
export async function approveReview(
  store: LocalJsonStore,
  auth: AuthContext,
  input: { reviewId: string; submittedVersionId: string; contentHash: string; note?: string }
): Promise<CommandResult<ApproveValue>> {
  const roleCheck = requireRole(auth, "manager");
  if (!roleCheck.ok) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Forbidden",
      message: "Only managers can approve submitted reviews.",
      summary: "Rejected approve command without required manager role.",
      idSuffix: uniqueSuffix(`approve.role.${auth.userId}`)
    });
  }
  if (hasUnsafeManagerNote(input.note)) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "UnsafeInput",
      message: "Approval note is outside accepted bounds.",
      summary: "Rejected unsafe approval note shape.",
      idSuffix: uniqueSuffix(`approve.unsafe.${auth.userId}`)
    });
  }

  const current = await getReviewWithCurrentVersion(store, auth, input.reviewId);
  if ("ok" in current) {
    return current;
  }
  if (!isApprovalReady(current.review, current.version)) {
    return commandFailure("SubmitBlocked", "Review is not ready for manager approval.");
  }

  const approvedAt = nowIso();
  const auditEvent = buildAuditEvent({
    review: current.review,
    auth,
    action: "approve",
    summary: "Approved submitted review version for locked artifact export.",
    idSuffix: safeIdPart(current.version.id),
    createdAt: approvedAt
  });

  const transition = await store.approveReviewIfCurrent({
    orgId: auth.orgId,
    reviewId: input.reviewId,
    expectedSubmittedVersionId: input.submittedVersionId,
    expectedContentHash: input.contentHash,
    approvedBy: auth.userId,
    approvedAt,
    approvalAuditEventId: auditEvent.id
  });
  if (!transition.ok) {
    return commandFailure(
      transition.reason === "NotFound" ? "NotFound" : "Conflict",
      "Review changed before approval; refresh and try again."
    );
  }

  await insertAuditEvent(store, transition.review, auditEvent);
  return {
    ok: true,
    value: { state: "approved", approvedVersionId: input.submittedVersionId, contentHash: input.contentHash },
    auditEvent
  };
}
```

- [ ] **Step 5: Implement request-changes command**

Add to `commands.ts`:

```ts
export async function requestReviewChanges(
  store: LocalJsonStore,
  auth: AuthContext,
  input: { reviewId: string; submittedVersionId: string; comment: string }
): Promise<CommandResult<RequestChangesValue>> {
  const roleCheck = requireRole(auth, "manager");
  if (!roleCheck.ok) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Forbidden",
      message: "Only managers can request changes on submitted reviews.",
      summary: "Rejected request-changes command without required manager role.",
      idSuffix: uniqueSuffix(`request_changes.role.${auth.userId}`)
    });
  }
  if (
    input.comment.trim().length === 0 ||
    input.comment.length > maxCommentLength ||
    input.comment.includes("\0") ||
    hasUnsafeCommandContent("request_changes", input.comment)
  ) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "UnsafeInput",
      message: "Request-changes comment is outside accepted bounds.",
      summary: "Rejected unsafe request-changes comment shape.",
      idSuffix: uniqueSuffix(`request_changes.unsafe.${auth.userId}`)
    });
  }

  const current = await getReviewWithCurrentVersion(store, auth, input.reviewId);
  if ("ok" in current) {
    return current;
  }
  if (current.review.state !== "submitted" || current.review.submittedVersionId !== input.submittedVersionId) {
    return commandFailure("Conflict", "Review is not in the submitted version requested.");
  }

  const requestedAt = nowIso();
  const auditEvent = buildAuditEvent({
    review: current.review,
    auth,
    action: "request_changes",
    summary: "Requested changes on submitted review version.",
    idSuffix: safeIdPart(current.version.id),
    createdAt: requestedAt
  });

  const transition = await store.requestChangesIfCurrent({
    orgId: auth.orgId,
    reviewId: input.reviewId,
    expectedSubmittedVersionId: input.submittedVersionId,
    requestedBy: auth.userId,
    requestedAt,
    requestChangesAuditEventId: auditEvent.id,
    note: input.comment
  });
  if (!transition.ok) {
    return commandFailure(
      transition.reason === "NotFound" ? "NotFound" : "Conflict",
      "Review changed before request changes; refresh and try again."
    );
  }

  const commentResult = await addArtifactComment(store, auth, { reviewId: input.reviewId, body: input.comment });
  if (!commentResult.ok) {
    return commentResult;
  }

  await insertAuditEvent(store, transition.review, auditEvent);
  return {
    ok: true,
    value: { state: "changes_requested", submittedVersionId: input.submittedVersionId, commentId: commentResult.value.commentId },
    auditEvent
  };
}
```

- [ ] **Step 6: Implement export command**

Add to `commands.ts`:

```ts
export async function exportApprovalArtifact(
  store: LocalJsonStore,
  auth: AuthContext,
  input: { reviewId: string; approvedVersionId: string }
): Promise<CommandResult<ExportApprovalArtifactValue>> {
  if (!hasRole(auth, "manager") && !hasRole(auth, "admin")) {
    return securityReject(store, auth, {
      reviewId: input.reviewId,
      code: "Forbidden",
      message: "Only managers or admins can export approved artifacts.",
      summary: "Rejected export command without manager or admin role.",
      idSuffix: uniqueSuffix(`export.role.${auth.userId}`)
    });
  }

  const current = await getReviewWithCurrentVersion(store, auth, input.reviewId);
  if ("ok" in current) {
    return current;
  }
  if (
    current.review.state !== "approved" ||
    current.review.approvedVersionId !== input.approvedVersionId ||
    current.review.approvedAt === undefined ||
    current.review.approvedBy === undefined ||
    current.review.approvalAuditEventId === undefined
  ) {
    return commandFailure("Conflict", "Approval artifact is not available for this review version.");
  }

  const approvedVersion = await store.getVersion(input.approvedVersionId);
  if (approvedVersion === undefined || approvedVersion.reviewPackageId !== current.review.id) {
    return commandFailure("Conflict", "Approved review version was not found.");
  }

  const artifact = buildSkillApprovalArtifact({
    reviewId: current.review.reviewId,
    submittedVersionId: approvedVersion.id,
    submittedVersionNumber: approvedVersion.versionNumber,
    contentHash: approvedVersion.contentHash as `sha256:${string}`,
    folderSnapshot: approvedVersion.folderSnapshot,
    approvedBy: current.review.approvedBy,
    approvedAt: current.review.approvedAt,
    approvalAuditEventId: current.review.approvalAuditEventId
  });
  const exportedAt = nowIso();
  const artifactRecord = await store.upsertApprovalArtifact({
    id: artifact.artifact_id,
    orgId: current.review.orgId,
    reviewPackageId: current.review.id,
    reviewId: current.review.reviewId,
    approvedVersionId: approvedVersion.id,
    artifactHash: artifact.artifact_hash,
    payload: artifact,
    exportedAt
  });
  const auditEvent = {
    id: artifact.export_audit_event_id,
    reviewId: current.review.reviewId,
    actorUserId: auth.userId,
    action: "export_approval_artifact" as const,
    createdAt: artifactRecord.exportedAt,
    summary: "Exported locked approval artifact."
  };
  await insertAuditEvent(store, current.review, auditEvent);

  return { ok: true, value: { artifact: artifactRecord.payload }, auditEvent };
}
```

- [ ] **Step 7: Fix comment permission for request-changes**

The `requestReviewChanges` command calls `addArtifactComment` while state is already `changes_requested`, which current Manager comment rules do not allow. Either insert the Manager comment before the transition or add a private helper that writes the comment directly after validation. Use the safer private helper:

```ts
async function insertSafeComment(
  store: LocalJsonStore,
  auth: AuthContext,
  review: ReviewPackageRecord,
  body: string,
  createdAt: string
): Promise<string> {
  const commentId = `comment.${safeIdPart(review.reviewId)}.${randomUUID()}`;
  await store.insertComment({
    id: commentId,
    reviewPackageId: review.id,
    authorUserId: auth.userId,
    body,
    createdAt
  });
  return commentId;
}
```

Use `insertSafeComment` inside `requestReviewChanges` instead of `addArtifactComment`.

- [ ] **Step 8: Verify command tests pass**

Run:

```bash
npm run test:unit -- tests/workflow/manager-decisions.test.ts tests/workflow/approval-artifact.test.ts tests/workflow/commands.test.ts
```

Expected: PASS.

- [ ] **Step 9: Commit workflow commands**

```bash
git add apps/api/src/workflow/approval-artifact.ts apps/api/src/workflow/commands.ts tests/workflow/manager-decisions.test.ts tests/workflow/approval-artifact.test.ts
git commit -m "feat: add manager approval commands"
```

## Task 4: Add API Routes For Approve, Request Changes, And Export

**Files:**

- Modify: `apps/api/src/routes/reviews.ts`
- Modify: `tests/api/server.test.ts`

- [ ] **Step 1: Write failing API route tests**

Add route tests to `tests/api/server.test.ts`:

```ts
it("manager approves a submitted review and exports a locked artifact", async () => {
  const versionId = await makeReadyDraft();
  const submitted = await app.inject({
    method: "POST",
    url: `/api/reviews/${reviewId}/submit`,
    headers: { authorization: "Bearer local-dev" }
  });
  expect(submitted.statusCode).toBe(200);

  const detailBeforeApproval = await app.inject({
    method: "GET",
    url: `/api/reviews/${reviewId}`,
    headers: { authorization: "Bearer local-manager" }
  });
  const contentHash = detailBeforeApproval.json().review.contentHash;

  const approval = await app.inject({
    method: "POST",
    url: `/api/reviews/${reviewId}/approve`,
    headers: { authorization: "Bearer local-manager" },
    payload: { submittedVersionId: versionId, contentHash }
  });
  expect(approval.statusCode).toBe(200);
  expect(approval.json()).toMatchObject({ result: { state: "approved", approvedVersionId: versionId } });

  const exportResponse = await app.inject({
    method: "POST",
    url: `/api/reviews/${reviewId}/approval-artifact`,
    headers: { authorization: "Bearer local-manager" },
    payload: { approvedVersionId: versionId }
  });
  expect(exportResponse.statusCode).toBe(200);
  expect(exportResponse.json()).toMatchObject({
    result: {
      artifact: {
        schema_version: "skill_approval_artifact.v0",
        review_id: reviewId,
        submitted_version_id: versionId
      }
    }
  });
  expect(exportResponse.body.toLowerCase()).not.toContain("n8n");
  expect(exportResponse.body.toLowerCase()).not.toContain("elevenlabs");
});

it("manager request changes reopens the review for developer edits", async () => {
  const versionId = await makeReadyDraft();
  await app.inject({
    method: "POST",
    url: `/api/reviews/${reviewId}/submit`,
    headers: { authorization: "Bearer local-dev" }
  });

  const response = await app.inject({
    method: "POST",
    url: `/api/reviews/${reviewId}/request-changes`,
    headers: { authorization: "Bearer local-manager" },
    payload: { submittedVersionId: versionId, comment: "Please add the budget edge case before approval." }
  });
  expect(response.statusCode).toBe(200);
  expect(response.json()).toMatchObject({ result: { state: "changes_requested", submittedVersionId: versionId } });

  const devDetail = await app.inject({
    method: "GET",
    url: `/api/reviews/${reviewId}`,
    headers: { authorization: "Bearer local-dev" }
  });
  expect(devDetail.statusCode).toBe(200);
  expect(devDetail.json().review.allowedActions).toContain("save_draft");
});

it("rejects unsafe manager comments and stale artifact export bodies", async () => {
  const versionId = await makeReadyDraft();
  await app.inject({
    method: "POST",
    url: `/api/reviews/${reviewId}/submit`,
    headers: { authorization: "Bearer local-dev" }
  });

  const unsafe = await app.inject({
    method: "POST",
    url: `/api/reviews/${reviewId}/request-changes`,
    headers: { authorization: "Bearer local-manager" },
    payload: { submittedVersionId: versionId, comment: "Call student@example.com and sync to n8n." }
  });
  expect(unsafe.statusCode).toBe(400);
  expect(unsafe.json()).toMatchObject({ code: "UnsafeInput" });
  expect(unsafe.body.toLowerCase()).not.toContain("student@example.com");
  expect(unsafe.body.toLowerCase()).not.toContain("sync to n8n");

  const exportBeforeApproval = await app.inject({
    method: "POST",
    url: `/api/reviews/${reviewId}/approval-artifact`,
    headers: { authorization: "Bearer local-manager" },
    payload: { approvedVersionId: versionId }
  });
  expect(exportBeforeApproval.statusCode).toBe(409);
});
```

Run:

```bash
npm run test:api -- tests/api/server.test.ts
```

Expected: FAIL because routes and `contentHash` read model field do not exist.

- [ ] **Step 2: Add request schemas and imports**

Modify `apps/api/src/routes/reviews.ts` imports:

```ts
import {
  addArtifactComment,
  approveReview,
  exportApprovalArtifact,
  requestReviewChanges,
  saveDraft,
  submitForManagerReview
} from "../workflow/commands.js";
```

Add schemas:

```ts
const approveBodySchema = z
  .object({
    submittedVersionId: z.string().min(1).max(200),
    contentHash: z.string().regex(/^sha256:[a-f0-9]{64}$/),
    note: z.string().max(4_000).optional()
  })
  .strict();

const requestChangesBodySchema = z
  .object({
    submittedVersionId: z.string().min(1).max(200),
    comment: z.string().min(1).max(4_000)
  })
  .strict();

const approvalArtifactBodySchema = z
  .object({
    approvedVersionId: z.string().min(1).max(200)
  })
  .strict();
```

- [ ] **Step 3: Add routes**

Add to `registerReviewRoutes`:

```ts
app.post("/api/reviews/:reviewId/approve", async (request: FastifyRequest, reply: FastifyReply) => {
  const auth = request.auth;
  if (auth === undefined) {
    return sendUnauthenticated(reply);
  }

  const params = parseReviewParams(request.params);
  const body = approveBodySchema.safeParse(request.body);
  if (params === undefined || !body.success) {
    return invalidInput(reply);
  }

  const result = await approveReview(options.store, auth, {
    reviewId: params.reviewId,
    submittedVersionId: body.data.submittedVersionId,
    contentHash: body.data.contentHash,
    note: body.data.note
  });

  return sendCommandResult(reply, result);
});

app.post("/api/reviews/:reviewId/request-changes", async (request: FastifyRequest, reply: FastifyReply) => {
  const auth = request.auth;
  if (auth === undefined) {
    return sendUnauthenticated(reply);
  }

  const params = parseReviewParams(request.params);
  const body = requestChangesBodySchema.safeParse(request.body);
  if (params === undefined || !body.success) {
    return invalidInput(reply);
  }

  const result = await requestReviewChanges(options.store, auth, {
    reviewId: params.reviewId,
    submittedVersionId: body.data.submittedVersionId,
    comment: body.data.comment
  });

  return sendCommandResult(reply, result);
});

app.post("/api/reviews/:reviewId/approval-artifact", async (request: FastifyRequest, reply: FastifyReply) => {
  const auth = request.auth;
  if (auth === undefined) {
    return sendUnauthenticated(reply);
  }

  const params = parseReviewParams(request.params);
  const body = approvalArtifactBodySchema.safeParse(request.body);
  if (params === undefined || !body.success) {
    return invalidInput(reply);
  }

  const result = await exportApprovalArtifact(options.store, auth, {
    reviewId: params.reviewId,
    approvedVersionId: body.data.approvedVersionId
  });

  return sendCommandResult(reply, result);
});
```

- [ ] **Step 4: Verify API tests pass**

Run:

```bash
npm run test:api -- tests/api/server.test.ts
```

Expected: PASS after Task 5 exposes `contentHash`; if this is run before Task 5, only the content-hash assertion remains failing.

- [ ] **Step 5: Commit routes**

```bash
git add apps/api/src/routes/reviews.ts tests/api/server.test.ts
git commit -m "feat: expose manager approval routes"
```

## Task 5: Update Read Models For Manager Decisions And Export Availability

**Files:**

- Modify: `apps/api/src/read-models/review-detail.ts`
- Modify: `apps/api/src/read-models/review-queue.ts`
- Modify: `tests/read-models/review-read-models.test.ts`
- Modify: `tests/api/server.test.ts`

- [ ] **Step 1: Write failing read-model tests**

Add to `tests/read-models/review-read-models.test.ts`:

```ts
it("manager submitted detail exposes approve and request-changes actions with version hash", async () => {
  const { versionId, contentHash } = await makeSubmittedReadyReview();
  const detail = await buildReviewDetail(store, managerAuth, reviewId);

  expect(detail).toMatchObject({
    state: "submitted",
    submittedVersionId: versionId,
    contentHash,
    approvalDecision: { state: "none" },
    approvalArtifact: { available: false }
  });
  expect(detail?.allowedActions).toEqual(["comment", "approve", "request_changes"]);
});

it("approved detail is read-only and exposes export availability", async () => {
  const { versionId, contentHash } = await makeSubmittedReadyReview();
  const approved = await store.approveReviewIfCurrent({
    orgId: managerAuth.orgId,
    reviewId,
    expectedSubmittedVersionId: versionId,
    expectedContentHash: contentHash,
    approvedBy: managerAuth.userId,
    approvedAt: "2026-05-11T05:02:00.000Z",
    approvalAuditEventId: "audit.approve.review.budget.2026-05-11.2"
  });
  expect(approved.ok).toBe(true);

  const detail = await buildReviewDetail(store, managerAuth, reviewId);
  expect(detail).toMatchObject({
    state: "approved",
    approvalDecision: {
      state: "approved",
      decidedBy: "Manager Reviewer",
      decidedAt: "2026-05-11T05:02:00.000Z",
      submittedVersionId: versionId,
      contentHash
    },
    approvalArtifact: { available: true }
  });
  expect(detail?.allowedActions).toEqual(["comment", "export_approval_artifact"]);
});

it("changes-requested detail is visible to Dev and editable", async () => {
  const { versionId } = await makeSubmittedReadyReview();
  const requested = await store.requestChangesIfCurrent({
    orgId: managerAuth.orgId,
    reviewId,
    expectedSubmittedVersionId: versionId,
    requestedBy: managerAuth.userId,
    requestedAt: "2026-05-11T05:02:00.000Z",
    requestChangesAuditEventId: "audit.request_changes.review.budget.2026-05-11.2",
    note: "Please add the budget edge case before approval."
  });
  expect(requested.ok).toBe(true);

  const detail = await buildReviewDetail(store, devAuth, reviewId);
  expect(detail).toMatchObject({
    state: "changes_requested",
    approvalDecision: {
      state: "changes_requested",
      decidedBy: "Manager Reviewer",
      submittedVersionId: versionId,
      note: "Please add the budget edge case before approval."
    }
  });
  expect(detail?.allowedActions).toContain("save_draft");
});
```

Run:

```bash
npm run test:unit -- tests/read-models/review-read-models.test.ts
```

Expected: FAIL because DTO fields and helpers do not exist.

- [ ] **Step 2: Extend detail DTO builder**

Modify `apps/api/src/read-models/review-detail.ts`:

```ts
const editableReviewStates = new Set<ReviewState>(["updated", "dev_draft", "changes_requested", "stale_after_update"]);
```

Add:

```ts
function approvalDecisionFor(
  review: ReviewPackageRecord,
  version: ReviewVersionRecord,
  users: SeededUser[]
): ReviewDetail["approvalDecision"] {
  if (review.state === "approved" && review.approvedBy && review.approvedAt && review.approvedVersionId) {
    return {
      state: "approved",
      decidedBy: displayNameFor(users, review.approvedBy),
      decidedAt: review.approvedAt,
      submittedVersionId: review.approvedVersionId,
      contentHash: version.contentHash
    };
  }

  if (
    review.state === "changes_requested" &&
    review.changesRequestedBy &&
    review.changesRequestedAt &&
    review.submittedVersionId &&
    review.changesRequestedNote
  ) {
    return {
      state: "changes_requested",
      decidedBy: displayNameFor(users, review.changesRequestedBy),
      decidedAt: review.changesRequestedAt,
      submittedVersionId: review.submittedVersionId,
      note: review.changesRequestedNote
    };
  }

  return { state: "none" };
}
```

Add artifact summary:

```ts
async function approvalArtifactFor(
  store: LocalJsonStore,
  review: ReviewPackageRecord
): Promise<ReviewDetail["approvalArtifact"]> {
  if (review.state !== "approved" || review.approvedVersionId === undefined) {
    return { available: false };
  }

  const artifacts = await store.listApprovalArtifacts({ reviewPackageId: review.id });
  const artifact = artifacts.find((candidate) => candidate.approvedVersionId === review.approvedVersionId);
  return artifact === undefined
    ? { available: true }
    : { available: true, artifactHash: artifact.artifactHash, exportedAt: artifact.exportedAt };
}
```

Update `allowedActionsFor`:

```ts
if (hasRole(auth, "manager") && state === "submitted") {
  actions.add("comment");
  actions.add("approve");
  actions.add("request_changes");
}

if ((hasRole(auth, "manager") || hasRole(auth, "admin")) && state === "approved") {
  actions.add("comment");
  actions.add("export_approval_artifact");
}
```

Add these fields in the returned detail:

```ts
submittedVersionId: current.review.submittedVersionId,
contentHash: current.version.contentHash,
approvalDecision: approvalDecisionFor(current.review, current.version, users),
approvalArtifact: await approvalArtifactFor(store, current.review),
```

- [ ] **Step 3: Update role visibility**

Modify `apps/api/src/routes/reviews.ts`:

```ts
const developerDetailStates = new Set<ReviewState>(["updated", "dev_draft", "changes_requested", "stale_after_update", "approved"]);
```

Update `canReadDetail`:

```ts
return (
  (hasRole(auth, "dev") && developerDetailStates.has(state)) ||
  (hasRole(auth, "manager") && (state === "submitted" || state === "approved")) ||
  hasRole(auth, "admin")
);
```

Modify `apps/api/src/read-models/review-queue.ts`:

```ts
const developerQueueStates = new Set<ReviewState>(["updated", "dev_draft", "changes_requested", "stale_after_update", "approved"]);
const managerQueueStates = new Set<ReviewState>(["submitted", "approved"]);
```

Update `roleActionFor` so approved reviews return `"inspect_submitted"` for Manager and Dev, and Admin keeps `"manage_roles"`.

- [ ] **Step 4: Verify read-model and API tests pass**

Run:

```bash
npm run test:unit -- tests/read-models/review-read-models.test.ts
npm run test:api -- tests/api/server.test.ts
```

Expected: PASS.

- [ ] **Step 5: Commit read models**

```bash
git add apps/api/src/read-models/review-detail.ts apps/api/src/read-models/review-queue.ts apps/api/src/routes/reviews.ts tests/read-models/review-read-models.test.ts tests/api/server.test.ts
git commit -m "feat: expose manager decision read models"
```

## Task 6: Add Manager UI Actions And Export View

**Files:**

- Modify: `apps/web/src/shared/api/client.ts`
- Modify: `apps/web/src/features/reviews/ApprovalActions.tsx`
- Modify: `apps/web/src/features/reviews/ReviewWorkspace.tsx`
- Modify: `apps/web/src/app/styles.css`
- Modify: `tests/e2e/impact-review.spec.ts`

- [ ] **Step 1: Write failing E2E tests**

Replace the existing “Manager can inspect submitted context without approve or reject controls” test in `tests/e2e/impact-review.spec.ts` with:

```ts
test("Manager can approve a submitted review and export the locked artifact", async ({ page }) => {
  await createReadySubmittedReview(page.request);

  await page.goto("/");
  await page.getByRole("button", { name: "Manager" }).click();
  await page.getByRole("button", { name: reviewPackageName }).click();

  await expect(page.locator(".state-strip")).toContainText("submitted");
  await page.getByRole("button", { name: "Approve" }).click();

  await expect(page.locator(".state-strip")).toContainText("approved");
  await expect(page.getByRole("button", { name: "Export approved artifact" })).toBeVisible();

  await page.getByRole("button", { name: "Export approved artifact" }).click();
  await expect(page.getByText("skill_approval_artifact.v0")).toBeVisible();
  await expect(page.getByText(/sha256:[a-f0-9]{64}/)).toBeVisible();
  await expect(page.locator("body")).not.toContainText(forbiddenUiCopy);
  await expect(page.getByRole("button", { name: "Save draft" })).toHaveCount(0);
});

test("Manager requests changes and Dev can revise the returned review", async ({ page }) => {
  await createReadySubmittedReview(page.request);

  await page.goto("/");
  await page.getByRole("button", { name: "Manager" }).click();
  await page.getByRole("button", { name: reviewPackageName }).click();
  await page.getByLabel("Request changes comment").fill("Please add the budget edge case before approval.");
  await page.getByRole("button", { name: "Request changes" }).click();
  await expect(page.locator(".state-strip")).toContainText("changes_requested");

  await page.getByRole("button", { name: "Dev" }).click();
  await page.getByRole("button", { name: reviewPackageName }).click();
  await expect(page.locator(".state-strip")).toContainText("changes_requested");
  await page.getByRole("button", { name: "README.md" }).click();
  await page.getByLabel("File content").fill("# Lead Qualification\n\nRevision after Manager request.\n");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.locator(".state-strip")).toContainText("Version 3");
});
```

Add helper:

```ts
async function createReadySubmittedReview(request: APIRequestContext) {
  await resetSyntheticReviewPackage(request);
  const readyResponse = await request.post(`${apiBaseUrl}/api/test-only/ready-draft`, { headers: localDevAuth });
  expect(readyResponse.ok()).toBe(true);
  const submitResponse = await request.post(`${apiBaseUrl}/api/reviews/${reviewId}/submit`, { headers: localDevAuth });
  expect(submitResponse.ok()).toBe(true);
}
```

If adding a test-only route is not acceptable, keep the current route-mocking style but mock the new approve/request-changes/export responses narrowly for UI behavior. Prefer a test-only API route only when it is gated behind `NODE_ENV === "test"`.

Run:

```bash
npm run test:e2e
```

Expected: FAIL because UI clients and controls do not exist.

- [ ] **Step 2: Add client API calls**

Modify `apps/web/src/shared/api/client.ts`:

```ts
import type { ReviewDetail, ReviewQueueItem, RoleName, SkillApprovalArtifact } from "@skilllayer/contracts";
```

Add:

```ts
export function approveReview(
  token: SessionToken,
  reviewId: string,
  input: { submittedVersionId: string; contentHash: string; note?: string }
) {
  return request(token, `/api/reviews/${encodeURIComponent(reviewId)}/approve`, {
    method: "POST",
    body: JSON.stringify(input)
  });
}

export function requestChanges(
  token: SessionToken,
  reviewId: string,
  input: { submittedVersionId: string; comment: string }
) {
  return request(token, `/api/reviews/${encodeURIComponent(reviewId)}/request-changes`, {
    method: "POST",
    body: JSON.stringify(input)
  });
}

export async function exportApprovalArtifact(
  token: SessionToken,
  reviewId: string,
  input: { approvedVersionId: string }
): Promise<SkillApprovalArtifact> {
  const response = await request<{ result: { artifact: SkillApprovalArtifact } }>(
    token,
    `/api/reviews/${encodeURIComponent(reviewId)}/approval-artifact`,
    {
      method: "POST",
      body: JSON.stringify(input)
    }
  );
  return response.result.artifact;
}
```

- [ ] **Step 3: Render action controls from `allowedActions`**

Modify `ApprovalActions.tsx` props:

```ts
type ApprovalActionsProps = {
  detail: ReviewDetail;
  isSubmitting: boolean;
  isDeciding: boolean;
  isExporting: boolean;
  requestChangesComment: string;
  exportedArtifactSummary: string;
  onRequestChangesCommentChange: (value: string) => void;
  onSubmitReview: () => Promise<void>;
  onApproveReview: () => Promise<void>;
  onRequestChanges: () => Promise<void>;
  onExportArtifact: () => Promise<void>;
};
```

Render Manager controls only when server allows them:

```tsx
{detail.allowedActions.includes("approve") ? (
  <button className="primary-button" type="button" disabled={isDeciding} onClick={() => void onApproveReview()}>
    {isDeciding ? "Approving..." : "Approve"}
  </button>
) : null}

{detail.allowedActions.includes("request_changes") ? (
  <div className="request-changes-form">
    <label htmlFor="request-changes-comment">Request changes comment</label>
    <textarea
      id="request-changes-comment"
      value={requestChangesComment}
      onChange={(event) => onRequestChangesCommentChange(event.target.value)}
    />
    <button
      className="secondary-button"
      type="button"
      disabled={isDeciding || requestChangesComment.trim().length === 0}
      onClick={() => void onRequestChanges()}
    >
      Request changes
    </button>
  </div>
) : null}

{detail.allowedActions.includes("export_approval_artifact") && detail.approvalDecision.state === "approved" ? (
  <div className="artifact-export">
    <button className="primary-button" type="button" disabled={isExporting} onClick={() => void onExportArtifact()}>
      {isExporting ? "Exporting..." : "Export approved artifact"}
    </button>
    {exportedArtifactSummary ? <pre>{exportedArtifactSummary}</pre> : null}
  </div>
) : null}
```

Keep the existing Dev submit controls unchanged for `submit`.

- [ ] **Step 4: Wire workspace handlers**

Modify `ReviewWorkspace.tsx` imports:

```ts
import {
  addComment,
  approveReview,
  exportApprovalArtifact,
  importReview,
  requestChanges,
  saveDraft,
  submitReview,
  type SessionToken
} from "../../shared/api/client";
```

Add state:

```ts
const [decisionState, setDecisionState] = useState<"idle" | "saving" | "error">("idle");
const [exportState, setExportState] = useState<"idle" | "exporting" | "error">("idle");
const [requestChangesComment, setRequestChangesComment] = useState("");
const [exportedArtifactSummary, setExportedArtifactSummary] = useState("");
```

Add handlers:

```ts
async function handleApprove() {
  if (detail.submittedVersionId === undefined || detail.contentHash === undefined) {
    setMessage("Approval requires a submitted version.");
    return;
  }
  setDecisionState("saving");
  setMessage("Approving review.");
  try {
    await approveReview(token, detail.reviewId, {
      submittedVersionId: detail.submittedVersionId,
      contentHash: detail.contentHash
    });
    setDecisionState("idle");
    setMessage("Review approved.");
    await onRefresh(detail.reviewId);
  } catch (error) {
    setDecisionState("error");
    setMessage(error instanceof Error ? error.message : "Approval failed.");
  }
}

async function handleRequestChanges() {
  if (detail.submittedVersionId === undefined) {
    setMessage("Request changes requires a submitted version.");
    return;
  }
  setDecisionState("saving");
  setMessage("Requesting changes.");
  try {
    await requestChanges(token, detail.reviewId, {
      submittedVersionId: detail.submittedVersionId,
      comment: requestChangesComment
    });
    setRequestChangesComment("");
    setDecisionState("idle");
    setMessage("Changes requested.");
    await onRefresh(detail.reviewId);
  } catch (error) {
    setDecisionState("error");
    setMessage(error instanceof Error ? error.message : "Request changes failed.");
  }
}

async function handleExportArtifact() {
  if (detail.approvalDecision.state !== "approved") {
    setMessage("Export requires an approved review.");
    return;
  }
  setExportState("exporting");
  setMessage("Exporting approved artifact.");
  try {
    const artifact = await exportApprovalArtifact(token, detail.reviewId, {
      approvedVersionId: detail.approvalDecision.submittedVersionId
    });
    setExportedArtifactSummary(
      `${artifact.schema_version}\n${artifact.artifact_hash}\n${artifact.submitted_version_id}`
    );
    setExportState("idle");
    setMessage("Approved artifact exported.");
    await onRefresh(detail.reviewId);
  } catch (error) {
    setExportState("error");
    setMessage(error instanceof Error ? error.message : "Artifact export failed.");
  }
}
```

Pass props into `ApprovalActions`.

- [ ] **Step 5: Add minimal styling**

Modify `apps/web/src/app/styles.css`:

```css
.request-changes-form,
.artifact-export {
  display: grid;
  gap: 8px;
}

.request-changes-form textarea {
  min-height: 92px;
  resize: vertical;
}

.artifact-export pre {
  margin: 0;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}
```

- [ ] **Step 6: Verify UI and E2E**

Run:

```bash
npm run build:web
npm run test:e2e
```

Expected: PASS. If the E2E helper needs a test-only ready-draft route, add it in `apps/api/src/routes/reviews.ts` only under a `process.env.NODE_ENV === "test"` guard and cover that guard in `tests/api/server.test.ts`.

- [ ] **Step 7: Commit UI changes**

```bash
git add apps/web/src/shared/api/client.ts apps/web/src/features/reviews/ApprovalActions.tsx apps/web/src/features/reviews/ReviewWorkspace.tsx apps/web/src/app/styles.css tests/e2e/impact-review.spec.ts
git commit -m "feat: add manager approval UI"
```

## Task 7: Update Docs And Safety Checks

**Files:**

- Modify: `docs/impact-review-app.md`
- Modify: `docs/impact-review-qa.md`
- Modify: `TODOS.md`
- Modify: `tests/docs/impact-review-docs.test.ts`

- [ ] **Step 1: Write failing docs test**

Modify `tests/docs/impact-review-docs.test.ts` to require Milestone 2 language:

```ts
expect(appDoc).toContain("POST /api/reviews/:reviewId/approve");
expect(appDoc).toContain("POST /api/reviews/:reviewId/request-changes");
expect(appDoc).toContain("POST /api/reviews/:reviewId/approval-artifact");
expect(appDoc).toContain("skill_approval_artifact.v0");
expect(appDoc).toContain("Hosted auth, hosted database, and deployment remain out of scope for Milestone 2.");
expect(appDoc).toContain("Forbidden UI copy");
```

Run:

```bash
npm run test:unit -- tests/docs/impact-review-docs.test.ts
```

Expected: FAIL until docs are updated.

- [ ] **Step 2: Update app docs**

Modify `docs/impact-review-app.md`:

```md
Milestone 2 adds local Manager approve/request-changes and deterministic `skill_approval_artifact.v0` export. Hosted auth, hosted database, and deployment remain out of scope for Milestone 2.
```

Add routes:

```text
POST /api/reviews/:reviewId/approve
POST /api/reviews/:reviewId/request-changes
POST /api/reviews/:reviewId/approval-artifact
```

Update Manager capabilities:

```md
Manager:

- Sees submitted and approved review context.
- Can approve a submitted review only when the submitted version, validation state, mapping state, scenario coverage, and content hash are ready.
- Can request changes with a required safe comment.
- Can export `skill_approval_artifact.v0` after approval.
- Cannot edit skill folder files.
```

Update excluded behavior:

```md
The app still does not perform hosted authentication, hosted persistence, production deployment, or downstream platform writes.
```

- [ ] **Step 3: Update QA checklist**

Modify `docs/impact-review-qa.md`:

```md
## Manager Approval And Export

- Submitted reviews show Approve and Request changes only for the Manager persona.
- Request changes requires visible comment text and rejects unsafe copy without echoing it.
- Approved reviews hide edit controls for every persona.
- Approved reviews expose Export approved artifact for Manager and Admin.
- Exported artifact visibly identifies `skill_approval_artifact.v0`, the submitted version id, and a `sha256:` hash.
- Re-exporting the same approved review does not change the displayed artifact hash.
```

- [ ] **Step 4: Update TODOs**

Modify `TODOS.md` hosted-graduation item so it says Milestone 2 completes local Manager approval/export only, and hosted auth/database/deploy still require a later gate.

- [ ] **Step 5: Verify docs tests pass**

Run:

```bash
npm run test:unit -- tests/docs/impact-review-docs.test.ts
```

Expected: PASS.

- [ ] **Step 6: Commit docs**

```bash
git add docs/impact-review-app.md docs/impact-review-qa.md TODOS.md tests/docs/impact-review-docs.test.ts
git commit -m "docs: document local manager approval export"
```

## Task 8: Full Verification And Final Review

**Files:**

- No new files.
- Verify all modified files from Tasks 1-7.

- [ ] **Step 1: Run typecheck**

```bash
npm run typecheck
```

Expected: PASS.

- [ ] **Step 2: Run unit tests**

```bash
npm run test:unit
```

Expected: PASS.

- [ ] **Step 3: Run API tests**

```bash
npm run test:api
```

Expected: PASS.

- [ ] **Step 4: Build web app**

```bash
npm run build:web
```

Expected: PASS.

- [ ] **Step 5: Run E2E tests**

```bash
npm run test:e2e
```

Expected: PASS.

- [ ] **Step 6: Run customer-artifact safety checks**

```bash
npm run assert:no-customer-artifacts
npm run scan:customer-artifacts
```

Expected: PASS.

- [ ] **Step 7: Run forbidden-copy scan**

```bash
rg -n "n8n|ElevenLabs|raw CRM|raw payload|sync to|write to workflow|assign owner|due date|verified live" apps/web/src apps/api/src packages/contracts/src docs/impact-review-app.md docs/impact-review-qa.md
```

Expected: exit code `1`, no matches.

- [ ] **Step 8: Inspect diff for scope drift**

```bash
git diff --stat HEAD
git diff -- apps/api apps/web packages/contracts tests docs TODOS.md
```

Expected:

- Only local app, local API, contracts, tests, and docs changed.
- No hosted auth.
- No hosted database.
- No deployment config.
- No migrations.
- No real customer data.
- No downstream platform write integration.

- [ ] **Step 9: Commit final verification fixes**

If verification required fixes:

```bash
git add <fixed-files>
git commit -m "fix: harden local approval artifact flow"
```

If no fixes were required:

```bash
git status --short
```

Expected: clean working tree.

## Self-Review

- Spec coverage: The plan covers Manager approve, Manager request changes, Dev revision after request changes, approved read-only state, deterministic export, route/API coverage, role errors, stale-version conflicts, unsafe comment rejection, audit events, idempotent export, forbidden UI copy, and final validation commands from the eng-review plan.
- Scope check: Hosted auth, hosted database, database migrations, production deployment, and downstream writes are explicitly excluded in the boundary, docs task, and final diff review.
- Type consistency: State names are `changes_requested` and `approved`; action name is `export_approval_artifact`; artifact schema version is `skill_approval_artifact.v0`; route names match the eng-review plan.
- Risk callout: The E2E setup needs a reliable ready-submitted review. Prefer a test-only route guarded by `NODE_ENV === "test"` if direct API setup remains awkward; do not seed the JSON store behind the running API process.

---

## /autoplan Phase 1 - CEO Premise Gate

Review started: 2026-05-11
Base branch: `main`
Target plan: `docs/superpowers/plans/2026-05-11-milestone-2-manager-approval-artifact.md`

### Premise Challenge

| Premise | Evidence Checked | Verdict | Risk |
| --- | --- | --- | --- |
| Milestone 2 should add local Manager approve/request-changes and deterministic `skill_approval_artifact.v0` export. | Plan goal and boundary; `docs/impact-review-app.md`; `TODOS.md`; existing app/contracts/API/web files. | Plausible but not yet proven as the highest-leverage buyer proof. | A local approval workflow can look like generic approval software unless the artifact captures SkillLayer's unique interpreted evidence chain. |
| Local-only remains the right boundary for this milestone. | Plan exclusions; docs graduation gates; synthetic fixture boundary; no hosted auth/database/deploy in scope. | Accepted for safety, but needs explicit local-demo semantics. | Buyers may ask whether their team can actually use it; the milestone must not imply production approval or retention. |
| `Manager` is the right approver role to harden into contracts now. | Plan role model; artifact schema `approved_by.role: "manager"`; local personas. | Questionable. | The real approver may be customer ops, founder, implementation owner, or CS; hard-coding Manager can create product debt. |
| Hash-locked exported artifact is enough to prove approval. | Artifact contract in the plan; current app docs; lead-qualification folder contract. | Not enough. | Hashes prove content stability, not why the change was safe, what scenario evidence was reviewed, or what the implementation owner should trust. |

### What Already Exists

| Sub-problem | Existing Code / Docs |
| --- | --- |
| Lead-qualification folder validation and content locks | `src/lead-qualification/*`, `docs/lead-qualification-folder.md`, synthetic fixtures. |
| Impact review app shell and local workflow | `apps/api`, `apps/web`, `packages/contracts`, `tests/e2e/impact-review.spec.ts`. |
| Safe UI/product language | `DESIGN.md`, `docs/impact-review-design.md`, forbidden-copy tests and scans. |
| Local milestone documentation | `docs/impact-review-app.md`, `docs/impact-review-qa.md`, `TODOS.md`. |

### Dream State Delta

```text
CURRENT
  Local synthetic app can review an updated Lead_Qualification_Skill package.

THIS PLAN
  Local Manager can approve/request changes and export a deterministic artifact.

12-MONTH IDEAL
  A real customer approver trusts a SkillLayer evidence packet that traces an upstream change
  to affected rules, affected scenarios, validation state, approved folder hashes, and
  implementation-owner handoff without exposing raw CRM data.
```

Delta: this plan adds approval mechanics, but the artifact must carry the interpreted evidence chain to become buyer-trust proof instead of a generic approval receipt.

### Implementation Alternatives

| Option | Description | Effort | Risk | CEO Verdict |
| --- | --- | ---: | --- | --- |
| A | Keep the current Manager approval/export plan unchanged. | S | Generic approval flow may not prove the buyer-trust wedge. | User's original direction; safe to continue only if the user confirms. |
| B | Keep the local Manager workflow, but revise the plan so `skill_approval_artifact.v0` becomes an evidence-rich approval packet with affected rules/scenarios, validation snapshot hash, mapping/coverage summary, local-demo semantics, and buyer acceptance script. | M | More files and tests, but stays inside the current milestone blast radius. | Recommended by `/autoplan` principles because it preserves momentum while fixing the core strategic gap. |
| C | Pause Manager workflow hardening and build a shareable buyer-review packet/prototype first. | M | May discard useful local app mechanics already present. | Viable if buyer validation is the only immediate goal. |

### CEO Dual Voices - Consensus Table

| Dimension | Claude Subagent | Codex | Consensus |
| --- | --- | --- | --- |
| Premises valid? | Approval/export premise is plausible but insufficiently buyer-validated. | Do not implement unchanged; approval artifact is not proven as next proof. | DISAGREE with current premise as complete. |
| Right problem to solve? | Stronger problem is buyer trust in the changed skill folder evidence. | Stronger problem is customer-readable approval packet for interpreted change. | CONFIRMED reframe needed. |
| Scope calibration correct? | Local-only is safe, but artifact needs richer evidence. | Local-only can disappoint buyers unless framed as demo proof. | CONFIRMED local boundary needs sharper semantics. |
| Alternatives sufficiently explored? | No; static evidence packet and hosted read-only demo not compared. | No; buyer-review packet dismissed too quickly. | CONFIRMED gap. |
| Competitive/market risks covered? | Generic approval UI is commodity. | Approve/request changes is table stakes. | CONFIRMED risk. |
| 6-month trajectory sound? | Risk of polished approval state nobody treats as real. | Risk fake-token local workflow is not usable by real team. | CONFIRMED concern. |

### CODEX SAYS (CEO - strategy challenge)

Codex's strategic verdict: do not implement the plan unchanged. It found that the plan is engineering-complete for a local simulated approval system but does not establish that the approval artifact is the right next buyer proof. Its strongest objection is that the artifact locks file hashes and downstream surface labels without carrying the decision story: changed rule, affected scenarios, unresolved assumptions, why approval is safe, and what implementation owners should do next.

### CLAUDE SUBAGENT (CEO - strategic independence)

The subagent found the same strategic gap: Manager approval/export is coherent, but the artifact must lock enough business evidence to support the auditable workflow promise. It recommended adding `skill_folder_update` trace identity, affected rule/scenario IDs, validation snapshot hash, mapping/coverage summary, and approved rationale.

### Premise Gate

This is a User Challenge because both outside voices recommend changing the stated direction. The user's original direction remains valid unless explicitly changed.

Recommendation: choose Option B. It keeps the local Manager approve/request-changes loop but changes the artifact and acceptance criteria into buyer-trust evidence, which is the differentiated SkillLayer wedge.

User decision: accepted Option B on 2026-05-12. Continue `/autoplan` with the evidence-packet premise as the plan baseline.

<!-- AUTONOMOUS DECISION LOG -->
## Decision Audit Trail

| # | Phase | Decision | Classification | Principle | Rationale | Rejected |
|---|-------|----------|----------------|-----------|-----------|----------|
| 1 | Phase 0 | Target latest plan file `2026-05-11-milestone-2-manager-approval-artifact.md`. | Mechanical | P6 Bias toward action | Latest modified plan and current repo docs point to Milestone 2 as active review target. | Asking for a file path before inspecting repo evidence. |
| 2 | Phase 0 | Treat UI scope as in-scope. | Mechanical | P1 Choose completeness | Plan changes review actions, workspace behavior, frontend client calls, and E2E UI flows. | Skipping design review. |
| 3 | Phase 0 | Treat DX scope as in-scope. | Mechanical | P1 Choose completeness | Plan changes contracts, API routes, commands, docs, tests, and local developer verification. | Skipping DX review. |
| 4 | Phase 1 | Use SELECTIVE EXPANSION review mode. | Mechanical | P2 Boil lakes | Current plan is close but needs targeted scope additions inside the same milestone blast radius. | Full product expansion or scope reduction. |
| 5 | Phase 1 | Accept Option B premise revision: `skill_approval_artifact.v0` is an evidence-rich buyer-trust packet, not a hash receipt. | User Challenge | User confirmed | The accepted direction preserves the local Manager workflow while fixing the differentiated trust proof. | Continuing with the original hash-receipt premise unchanged. |
| 6 | Phase 1 | Keep hosted auth, hosted database, deployment, production retention, real customer folders, and downstream writes out of Milestone 2. | Mechanical | P3 Pragmatic | Local proof is the right blast-radius boundary for buyer-trust evidence before production access decisions. | Expanding this milestone into hosted production approval. |
| 7 | Phase 1 | Treat `Manager` as a local demo persona, not the final customer approval-role taxonomy. | Mechanical | P5 Explicit over clever | The current local auth model already has Dev, Manager, and Admin; production approver naming belongs to hosted graduation. | Renaming roles inside this local milestone. |
| 8 | Phase 1 | Add a plan guard for the forbidden-copy scanner mismatch in `apps/web/src/features/reviews/ReviewWorkspace.tsx`. | Mechanical | P1 Choose completeness | The final verification command would currently match forbidden phrases inside a client-side regex literal. | Leaving Task 8 with a scanner command that can false-fail. |
| 9 | Phase 1 | Require idempotent export to keep the first exported artifact and audit ID stable for the same approved version. | Mechanical | P1 Choose completeness | The evidence packet is only trustable if repeated export does not mutate the locked proof. | Allowing each export to create a different artifact hash. |
| 10 | Phase 1 | Defer customer-facing buyer packet sharing and hosted read-only review URL to `TODOS.md` graduation criteria. | Mechanical | P2 Boil lakes | It is outside the local milestone and needs customer access, retention, and privacy decisions. | Building hosted buyer sharing now. |

## /autoplan Phase 1 - CEO Completion

### Mode Selection

Mode: SELECTIVE EXPANSION. The accepted expansion is not a new product surface; it is a trust-proof correction inside the existing approval/export blast radius. The plan keeps the local Manager approve/request-changes workflow while treating the exported artifact as a buyer-readable evidence packet.

### System Audit

Examined:

- `AGENTS.md`, `TODOS.md`, `README.md`, `DESIGN.md`.
- Plan files under `docs/superpowers/plans/`, especially the Milestone 1 and Milestone 2 plans.
- App and API surfaces under `apps/api`, `apps/web`, `packages/contracts`, `src/lead-qualification`, and `src/impact-review`.
- Tests under `tests/workflow`, `tests/contracts`, `tests/api`, `tests/read-models`, `tests/e2e`, and `tests/docs`.

The repo is no longer only a validator slice. It now has a local Impact Review app, shared contracts, local JSON persistence, workflow commands, read models, React UI, and E2E tests. That makes Milestone 2 strategically coherent, but it also means verification commands must match the real code shape, not just the intended plan shape.

### NOT In Scope

| Deferred Item | Rationale | Where Captured |
| --- | --- | --- |
| Hosted auth, hosted database, migrations, row access, deployment, and production audit retention. | These require customer-data, security, and owner decisions beyond the local proof. | `TODOS.md` hosted graduation item. |
| Real University Living folders or raw CRM data in the repo. | The project boundary requires committed fixtures to stay synthetic. | `AGENTS.md`, `docs/impact-review-app.md`, `tests/security/scan-customer-artifacts.test.ts`. |
| Runtime writes to chat, voice, CRM, workflow, or automation tools. | Milestone 2 proves approval evidence, not downstream implementation execution. | Scope boundary and forbidden-copy gates. |
| PDF export, shareable hosted buyer URL, invitations, billing, and production access control. | Valuable later, but outside the local Manager approval artifact milestone. | Hosted graduation TODO. |
| Final customer approver role taxonomy. | `Manager` is the current local persona; real approver labels need customer access decisions. | Deferred to hosted/product graduation. |

### What Already Exists

| Sub-problem | Existing Surface | CEO Read |
| --- | --- | --- |
| Validating the five-file skill folder | `src/lead-qualification/*`, `fixtures/lead-qualification/valid`, validator tests | Strong enough to reuse as approval proof input. |
| Local review app and role gates | `apps/api`, `apps/web`, `packages/contracts`, `tests/e2e/impact-review.spec.ts` | Coherent local proof, not production auth. |
| Evidence-packet contract | `packages/contracts/src/approval-artifact.ts` | Correctly locks local-demo semantics, validation proof, affected IDs, and safe rationale. |
| Deterministic artifact builder | `apps/api/src/workflow/approval-artifact.ts` | Uses canonical JSON hashing and schema parse. |
| Manager transitions | `apps/api/src/workflow/commands.ts`, `apps/api/src/store/local-json-store.ts` | Covers approve, request changes, export, stale conflicts, and idempotent artifact storage. |
| Buyer-safe language | `DESIGN.md`, `docs/impact-review-app.md`, E2E forbidden-copy assertions | Mostly strong; one verification mismatch remains for source regex literals. |

### Temporal Interrogation

```text
HOUR 1
  Manager approves a submitted synthetic review.
  Export shows schema version, hash, affected rules/scenarios, validation snapshot, and rationale.

HOUR 6
  Dev revises after requested changes and resubmits.
  Manager can approve the new submitted version only when validation, mapping, coverage, and hashes are ready.

DAY 2
  Demo narrative works: SkillLayer updated the skill folder, Manager reviewed the changed folder, and the exported packet explains why handoff is safe.

MONTH 1
  Buyer asks whether this can be used by a real team.
  Correct answer remains: Milestone 2 is local proof; hosted access, retention, customer data, and production approval authority are a separate gate.

MONTH 6
  Regret risk is a generic approval UI. The mitigation is the accepted evidence-packet premise: the export must explain the interpreted change chain, not just lock hashes.
```

### Error & Rescue Registry

| Method / Surface | Trigger | Current Rescue | User Sees | Gap |
| --- | --- | --- | --- | --- |
| `approveReview` | Non-manager attempts approval. | `securityReject` audit event and `Forbidden`. | "Only managers can approve submitted reviews." | None. |
| `approveReview` | Review is not submitted, content hash stale, validation failed, mapping incomplete, coverage incomplete, or no approvable scenario evidence. | `Conflict`. | Generic not-ready message. | Acceptable for local proof; future hosted product should expose specific readiness reason. |
| `requestReviewChanges` | Empty, unsafe, too long, or raw-data comment. | `UnsafeInput` without echoing unsafe text. | Safe rejection message. | None. |
| `exportApprovalArtifact` | Non-manager/admin attempts export. | `securityReject` audit event and `Forbidden`. | "Only managers or admins can export approved artifacts." | None. |
| `exportApprovalArtifact` | Review not approved or approved version missing. | `Conflict`. | Artifact unavailable message. | None for local proof. |
| `buildSkillApprovalArtifact` | Artifact text or payload violates schema/safe-copy contract. | Zod parse failure. | API command returns failure only if uncaught upstream. | Implementation should keep builder inputs deterministic and covered by workflow tests. |
| Final forbidden-copy scan | Source code contains literal forbidden phrase inside rejection regex. | Current exact `rg` command fails. | Ship gate blocks even though UI does not render the phrase. | Must fix plan/code scanner mismatch before `/ship`. |

### Failure Modes Registry

| Failure Mode | Severity | Mitigation In Plan / Code | Residual Risk |
| --- | --- | --- | --- |
| Export becomes a hash receipt instead of buyer evidence. | Critical | Accepted premise requires interpreted trace, validation proof, local-demo scope, and rationale. | Low if artifact schema stays as currently implemented. |
| Local proof is mistaken for production approval. | High | `artifact_scope.environment = local_demo`, `production_approval = false`, docs graduation gates. | Medium in sales demos; presenter must say this is local proof. |
| Manager role hardens into wrong production role. | Medium | Treat Manager as local persona only. | Medium until hosted access model is designed. |
| Unsafe raw CRM/downstream copy leaks in UI or artifact. | Critical | Safe text schema, command rejection, forbidden-copy tests, no real fixtures. | Medium while source scanner command has literal-pattern false positive. |
| Re-export mutates locked evidence. | High | `upsertApprovalArtifact` returns existing artifact for same approved version. | Low. |
| Dev edits after changes requested without refreshed content locks. | High | `refreshApprovalContentLock` regenerates approval hashes on save. | Low based on command tests. |
| Hosted graduation work sneaks into local milestone. | Medium | Explicit exclusions and TODO gate. | Low if plan stays scoped. |

### Review Sections

| Section | Analysis |
| --- | --- |
| Architecture | The current plan is directionally sound: API owns state transitions and read models, React renders DTOs, and contracts define durable shapes. No production infra should be added. |
| Errors | Error paths are named and mostly covered. The main gap is verification tooling: the forbidden-copy scanner is currently too naive for source code that must reject those phrases. |
| Security | Local auth is intentionally fake and documented as demo selectors. The important security boundary is no raw customer data, no real folders, and no downstream writes. |
| Data / UX edge cases | Request-changes and approval transitions cover wrong role, wrong state, stale version, unsafe text, and idempotent export. |
| Code Quality | The evidence-packet contract is explicit and readable. Avoid adding clever abstraction around approval roles until production access exists. |
| Tests | Existing tests cover contracts, command transitions, read models, API, E2E, and forbidden rendered copy. Add or preserve a verification step that makes the exact final forbidden-copy command pass. |
| Performance | Local JSON store is acceptable for resettable proof. Hosted store performance is out of scope. |
| Observability | Audit events exist for approve, request changes, export, and security rejects. Local proof does not need production telemetry. |
| Deployment | No deployment in scope. The README and docs should continue to present local run commands only. |
| Long-Term Trajectory | Reversibility: 4/5. The local workflow can graduate to hosted auth/storage later without changing the evidence-packet semantics. |
| Design | UI scope remains in Design phase. CEO read: approval readiness and evidence must stay more prominent than handoff context. |

### Scope Decisions

Accepted:

- Evidence-rich `skill_approval_artifact.v0` packet as the trust proof.
- Local-demo semantics in artifact and docs.
- Scenario evidence required before approval/export.
- Verification guard for source-code forbidden-copy false positives.

Deferred:

- Hosted production approval.
- Shareable buyer URL.
- Final customer approver taxonomy.
- PDF export and production audit retention.

### CEO Completion Summary

| Area | Result |
| --- | --- |
| Step 0 | SELECTIVE EXPANSION, accepted evidence-packet premise. |
| Dual voices | 5/6 consensus concerns; both voices challenged original hash-receipt premise. |
| Scope proposals | 1 accepted, 4 deferred. |
| Error/rescue registry | 7 surfaces mapped, 1 verification gap. |
| Failure modes | 7 total, 2 critical, no unresolved premise blocker after user confirmation. |
| Required diagrams | Dream-state and temporal flow produced. |
| Phase 1 verdict | DONE_WITH_CONCERNS: continue, but fix the forbidden-copy scanner mismatch before ship. |

**Phase 1 complete.** Codex: 1 strategic concern from prior voice. Claude subagent: 1 strategic concern from prior voice. Consensus: 5/6 confirmed, 1 original-premise disagreement resolved by user. Passing to Phase 2.
