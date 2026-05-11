# Impact Review App

Milestone 2 is a local, synthetic Impact Review workspace for `Lead_Qualification_Skill`. It shows SkillLayer's interpreted impact of a budget-rule update and lets local personas review the generated skill folder before any implementation owner works in chat, voice, or CRM systems.

Milestone 2 adds local Manager approve/request-changes and deterministic `skill_approval_artifact.v0` evidence-packet export. Hosted auth, hosted database, and deployment remain out of scope for Milestone 2.

It is not a hosted product slice. It does not include real customer folders, hosted auth, hosted database, downstream writes, or production deployment.

## Architecture

```mermaid
flowchart LR
  Browser["Vite React app\napps/web"] --> API["Fastify API\napps/api"]
  API --> Contracts["Shared contracts\npackages/contracts"]
  API --> Store["Resettable JSON store\ntmp/impact-review-app/store.json"]
  API --> Validator["Lead qualification validator\nsrc/lead-qualification"]
  Store --> Fixtures["Synthetic fixture folder\nfixtures/lead-qualification/valid"]
```

The browser renders API read models. It never reads local filesystem paths directly and never recomputes submit readiness. The API owns local persona auth, role checks, workflow commands, validation, diffs, comments, audit events, and queue/detail read models.

## Local State

Runtime state lives under:

```text
tmp/impact-review-app/
```

The default development API uses `tmp/impact-review-app/store.json`. `npm run dev:api` resets this store on startup from the committed synthetic fixture package. `POST /api/reviews/import` also resets the store to the same synthetic review package. This makes local demos repeatable and keeps real customer folders out of the repo.

## Routes

```text
GET  /healthz
GET  /api/me
GET  /api/reviews
GET  /api/reviews/:reviewId
POST /api/reviews/import
POST /api/reviews/:reviewId/draft
POST /api/reviews/:reviewId/comments
POST /api/reviews/:reviewId/submit
POST /api/reviews/:reviewId/approve
POST /api/reviews/:reviewId/request-changes
POST /api/reviews/:reviewId/approval-artifact
GET  /api/admin/users
POST /api/admin/users/:userId/roles
```

Local auth uses fixed Bearer tokens only:

```text
Bearer local-dev
Bearer local-manager
Bearer local-admin
```

These tokens are local demo selectors, not production credentials.

## Role Capabilities

Dev:

- Sees `updated`, `dev_draft`, `changes_requested`, `approved`, and `stale_after_update` review states.
- Edits `README.md`, `current_flow_audit.md`, `skill_contract.json`, and `scenarios.json`.
- Cannot directly edit `approval.md`.
- Can save drafts and submit only when the API returns no submit blockers.

Manager:

- Sees submitted, changes-requested, and approved review context.
- Approves a submitted review only when the submitted version, validation state, mapping state, scenario coverage, and content hash are ready.
- Requests changes and must include a safe comment.
- Exports the `skill_approval_artifact.v0` evidence packet upon approval.
- Cannot edit skill folder files.

Admin:

- Has access to all synthetic review queue states.
- Inspects seeded users and their local roles.
- Exports the `skill_approval_artifact.v0` artifact upon approval.
- Role mutations remain non-persistent in the local store.

## Approval Evidence Packet

The exported `skill_approval_artifact.v0` packet is deterministic for the same approved version. It locks:

- Local-demo scope semantics: `local_demo`, `production_approval: false`, and resettable local retention.
- Interpreted change trace: source update hash, affected rule IDs, and affected scenario IDs.
- Validation proof: submitted folder content hash, validation snapshot hash, mapped state, and complete coverage state.
- Manager-safe approval rationale explaining why the submitted skill folder can be handed to the next implementation owner.

The packet must not include raw upstream records, upstream request bodies, lead identifiers, transcripts, raw before/after values, or downstream write instructions.

## Submit Blockers

The API returns submit readiness with structured blocker codes and messages. The frontend renders these messages as-is and does not calculate readiness locally.

Current blocker codes:

```text
MissingSavedDraft
ValidationFailed
MissingScenarioCoverage
MappingAmbiguous
MappingUnmapped
StaleContentHash
UnsafeSourceSummary
UnknownReference
WrongRole
WrongState
```

## Forbidden UI Copy

The app UI must not render copy that implies upstream-record browsing, downstream mutation, ownership scheduling, or runtime confirmation.

Forbidden UI copy remains checked by automated gates.

Run the final forbidden-copy scanner from the Milestone 2 plan against the UI, API, contracts, and these docs. Expected result: no matches and exit code `1`.

## Customer Data Boundary

Committed data must stay synthetic. The app must not display upstream records, upstream request bodies, lead names, emails, phone numbers, upstream record IDs, transcripts, before/after field values, or real customer folders. Real customer folders should remain outside this repo unless a future customer-data workflow is explicitly approved.

The app shows:

- The reviewed skill folder files.
- Server-computed validation state, diff state, and submit blockers.
- Safe downstream surface labels such as `Chat surface` and `Voice surface`.
- Read-only handoff context only.

The app does not show or perform:

- Real CRM record inspection.
- Downstream chat, voice, or workflow writes.
- Production approval retention.
- Hosted user management.
- PDF export.

## Graduation Gates

The app still does not perform hosted authentication, hosted persistence, production deployment, or downstream platform writes.

Before graduating beyond Milestone 2, confirm all of the following:

- Hosted auth owner, roles, and access model.
- Hosted database or storage model and migration plan.
- Customer access pattern for private skill folders.
- Customer-data handling policy and approved fixtures or redaction path.
- Production approval semantics, including retention, customer access, and audit behavior.
- Implementation owners for chat, voice, CRM, and workflow systems.
- Explicit buyer pull for moving from local review workspace to production connectors.
