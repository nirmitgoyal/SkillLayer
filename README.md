# SkillLayer

SkillLayer validates customer-readable lead-qualification skill folders and synthetic Agent Skills packages before private GitHub PRs hand those updates to implementation owners.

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

## Agent Skills Package Shape

Milestone 2 uses one private GitHub repo per company for Agent Skills packages. The local synthetic repo name is the only committed example:

```text
skilllayer-synthetic/private-skills
  skills/
    lead-qualification-skill/
      SKILL.md
      resources/
        lead-qualification-policy.md
```

ZIP packages use the same single-folder root:

```text
lead-qualification-skill.zip
  lead-qualification-skill/
    SKILL.md
    resources/
      lead-qualification-policy.md
```

SkillLayer may show `Lead_Qualification_Skill` as the product display label, but the Agent Skills package folder and `SKILL.md` name are `lead-qualification-skill`.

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
npm test -- tests/impact-review tests/docs
```

## Skills PR Flow

Milestone 2 is a local fake-GitHub proof for PR-backed skill updates. SkillLayer validates a synthetic Agent Skills folder or ZIP package, creates or updates a deterministic PR in the company private repo, syncs webhook status, and shows names/status only in the Skills tab.

The User reviews folder content, edits files, commits, and pushes in the private GitHub repo or local Git tooling outside SkillLayer. The Milestone 2 entry path has no in-product folder editor, raw folder content, diffs, approve/request-change controls, Manager/Admin/RBAC flow, or `skill_approval_artifact.v0` export.

Relevant routes:

```text
POST /api/skill-updates
GET  /api/skills
POST /api/github/webhooks
```

Run the API with an explicit local webhook secret:

```bash
SKILLLAYER_GITHUB_WEBHOOK_SECRET=local-dev-synthetic-webhook-secret npm run dev:api
```

Run the web app:

```bash
npm run dev:web
```

Open:

```text
http://127.0.0.1:5173
```

Create a synthetic fake-GitHub skill update:

```bash
# Set your token in the environment (for local dev, use "local-dev")
export DEV_TOKEN="local-dev"

curl -sS -X POST http://127.0.0.1:4173/api/skill-updates \
  -H "authorization: Bearer ${DEV_TOKEN}" \
  -H 'content-type: application/json' \
  -d '{
    "updateId": "update.readme-smoke.2026-05-12",
    "changedSkills": [
      {
        "displayName": "Lead_Qualification_Skill",
        "agentSkillName": "lead-qualification-skill",
        "relativePath": "skills/lead-qualification-skill"
      }
    ],
    "packagePath": "fixtures/agent-skills/valid/lead-qualification-skill",
    "packageMetadata": { "revision": "readme-smoke" }
  }'
```

Validate docs and the local proof surface:

```bash
npx vitest run tests/docs
npm run typecheck
```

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
- `docs/skills-pr-flow.md`: local fake-GitHub PR-backed skill update flow.
- `docs/skills-tab-qa.md`: Skills tab responsive, accessibility, and data-safety QA checklist.
