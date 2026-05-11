# Impact Review App

Milestone 1 is a local, synthetic Impact Review workspace for `Lead_Qualification_Skill`. It shows SkillLayer's interpreted impact of a budget-rule update and lets local personas review the generated skill folder before any implementation owner works in chat, voice, or CRM systems.

It is not a hosted product slice. It does not include real customer folders, hosted auth, hosted database, downstream writes, Manager approval, or approved artifact export.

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

- Sees `updated`, `dev_draft`, and `stale_after_update` review states.
- Edits `README.md`, `current_flow_audit.md`, `skill_contract.json`, and `scenarios.json`.
- Cannot directly edit `approval.md`.
- Can save drafts and submit only when the API returns no submit blockers.

Manager:

- Sees submitted review context.
- Can inspect the submitted skill folder and comment.
- Has no approve or reject controls in Milestone 1.

Admin:

- Can inspect all synthetic review queue states.
- Can inspect seeded users and their local roles.
- Role mutation is intentionally non-persistent in the local store.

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

The app UI must not render copy that implies raw upstream access, downstream tool mutation, owner assignment, due dates, or live implementation verification.

Forbidden UI terms checked by the final gate:

```text
n8n
ElevenLabs
raw CRM
raw payload
sync to
write to workflow
assign owner
due date
verified live
```

Run:

```bash
rg -n "n8n|ElevenLabs|raw CRM|raw payload|sync to|write to workflow|assign owner|due date|verified live" apps/web/src dist/web
```

Expected result: no matches and exit code `1`.

## Customer Data Boundary

Committed data must stay synthetic. The app must not display raw CRM records, raw CRM payloads, lead names, emails, phone numbers, CRM record IDs, transcripts, raw before or after values, or real customer folders. Real customer folders should remain outside this repo unless a future customer-data workflow is explicitly approved.

The app shows:

- The reviewed skill folder files.
- Server-computed validation state, diff state, and submit blockers.
- Safe downstream surface labels such as `Chat surface` and `Voice surface`.
- Read-only handoff context only.

The app does not show or perform:

- Real CRM record inspection.
- Downstream chat, voice, or workflow writes.
- Manager approval or rejection.
- Export of approved artifacts.

## Graduation Gates

Before graduating beyond Milestone 1, confirm all of the following:

- Hosted auth owner, roles, and access model.
- Hosted database or storage model and migration plan.
- Customer access pattern for private skill folders.
- Customer-data handling policy and approved fixtures or redaction path.
- Manager approval semantics, including approve, reject, export, and audit behavior.
- Implementation owners for chat, voice, CRM, and workflow systems.
- Explicit buyer pull for moving from local review workspace to production connectors.
