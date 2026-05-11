# SkillLayer

SkillLayer validates a customer-readable lead-qualification skill folder before it is handed to chat, voice, or CRM implementation owners.

## Five-Minute Quickstart

```bash
npm ci
npm run typecheck
npm test
npm run assert:no-customer-artifacts
npm run scan:customer-artifacts
npm run validate:lead-qualification -- fixtures/lead-qualification/valid
```

Expected result:

```json
{
  "schema_version": "lead_qualification_validation_report.v0.1",
  "status": "passed",
  "approval_blocked": false
}
```

The validator script writes machine-readable JSON to stdout and a one-line human summary to stderr. When automation runs through npm and needs parseable stdout, use `npm --silent run validate:lead-qualification -- fixtures/lead-qualification/valid` so npm lifecycle text stays out of stdout.

## Folder Shape

```text
Lead_Qualification_Skill/
  README.md
  current_flow_audit.md
  skill_contract.json
  scenarios.json
  approval.md
```

Real customer folders stay outside this repo by default. The committed folder under `fixtures/lead-qualification/valid` is synthetic and exists only for local verification.

## Main Commands

```bash
npm run typecheck
npm test
npm run assert:no-customer-artifacts
npm run scan:customer-artifacts
npm run validate:lead-qualification -- fixtures/lead-qualification/valid
```

## Impact Review Prototype

The fixture-first Impact Review prototype uses synthetic data only. It renders SkillLayer's interpreted impact of an upstream budget-rule update without raw CRM records, lead data, or live n8n/ElevenLabs writes.

Run:

```bash
npm run prototype:impact-review
```

The command prints the output path (defaults to `tmp/fixture-first-prototype.html`, or override with a custom path argument)

Verify the contract and UI support docs:

```bash
npm test -- tests/impact-review tests/docs/impact-review-docs.test.ts
```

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

For parallel worktrees, create a local `.env` from `.env.example` and choose unused ports:

```bash
SKILLLAYER_API_PORT=4273
SKILLLAYER_WEB_PORT=5273
VITE_API_BASE_URL=http://127.0.0.1:4273
SKILLLAYER_ALLOWED_ORIGINS=http://127.0.0.1:5273,http://localhost:5273
```

The API, Vite dev server, and Playwright config read the repo-root `.env`. Keep `.env` local to each worktree.

## Documentation

- `AGENTS.md`: Codex project instructions, skill routing, and scope boundaries.
- `SECURITY.md`: customer-artifact privacy rules and safety guard commands.
- `CHANGELOG.md`: release notes by version.
- `TODOS.md`: open follow-up work and completed validator milestones.
- `docs/validator.md`: CLI output, exit codes, report schema, and error codes.
- `docs/lead-qualification-folder.md`: required five-file folder contract.
- `docs/schema-migrations.md`: schema-version support and migration policy.
- `docs/impact-review-app.md`: local Impact Review app architecture, routes, roles, and graduation gates.
