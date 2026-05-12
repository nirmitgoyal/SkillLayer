# Skills PR Flow

Milestone 2 uses a GitHub PR-backed skill update loop. SkillLayer validates synthetic Agent Skills folder or ZIP packages, creates or updates deterministic private-repo pull requests, and shows names/status only in the product Skills tab.

This replaces the old local Manager approval/export workspace for the Milestone 2 entry path. User review, edits, commits, and pushes happen outside SkillLayer in the private GitHub repository or local Git tooling.

## Private Repo Model

Each company gets one private GitHub repository for its Agent Skills packages. The local synthetic proof uses only:

```text
skilllayer-synthetic/private-skills
```

Do not add real-looking customer namespaces to fixtures or docs. Real customer folders stay outside this repo by default.

Inside a company repo, skill packages are stored under `skills/`:

```text
private-skills/
  skills/
    lead-qualification-skill/
      SKILL.md
      resources/
        lead-qualification-policy.md
```

The product display label may be `Lead_Qualification_Skill`, but the Agent Skills package folder and `SKILL.md` frontmatter name are `lead-qualification-skill`.

ZIP packages use the same single-folder root:

```text
lead-qualification-skill.zip
  lead-qualification-skill/
    SKILL.md
    resources/
      lead-qualification-policy.md
```

## Product Boundary

SkillLayer owns:

- validating the submitted Agent Skills folder or ZIP package;
- creating or updating the company private-repo PR;
- recording PR number, PR URL, branch, head SHA, and latest observed PR head SHA;
- syncing GitHub pull request webhooks;
- returning names/status-only rows for the Skills tab.

The User owns, outside SkillLayer:

- opening the private GitHub PR or checking out the PR branch locally;
- reviewing folder contents and diffs;
- editing `SKILL.md` or package resources;
- committing and pushing changes to the PR branch.

Milestone 2 does not include an in-product folder editor, raw folder content, raw diffs, approve/request-change controls, Manager/Admin/RBAC flow, or `skill_approval_artifact.v0` export in the entry path.

## Routes

```text
GET  /healthz
POST /api/skill-updates
GET  /api/skills
POST /api/github/webhooks
```

`POST /api/skill-updates` validates the package and creates or updates a PR through the local fake GitHub adapter by default. The real adapter is behind explicit environment configuration and is not required for the local proof. `updateId` must already be canonical lowercase branch-safe text, using only letters, numbers, `.`, `_`, and `-`, so distinct update IDs cannot collapse onto the same PR branch.

`GET /api/skills` returns the Skills tab read model with skill display names, safe status, and update timestamp only. PR identity and sync metadata stay in server-side update records. Agent Skills package names stay in server-side update records or PR-specific contracts. The Skills tab must not receive or render repo names, PR numbers, PR URLs, branch names, SHAs, raw package files, or diffs.

`POST /api/github/webhooks` updates the latest observed PR head SHA. The webhook secret must be explicit in server options or environment. Local development sets a synthetic secret:

```text
SKILLLAYER_GITHUB_WEBHOOK_SECRET=local-dev-synthetic-webhook-secret
```

## Local Fake-GitHub Smoke Path

Install and verify the repo:

```bash
npm ci
npm run typecheck
npx vitest run tests/docs
```

Start the local API in one terminal:

```bash
SKILLLAYER_GITHUB_WEBHOOK_SECRET=local-dev-synthetic-webhook-secret npm run dev:api
```

Start the web app in a second terminal:

```bash
npm run dev:web
```

Open:

```text
http://127.0.0.1:5173
```

Create a synthetic PR-backed skill update:

```bash
# Set your token in the environment (for local dev, use "local-dev")
export SKILL_UPDATES_TOKEN="local-dev"

curl -sS -X POST http://127.0.0.1:4173/api/skill-updates \
  -H "authorization: Bearer ${SKILL_UPDATES_TOKEN}" \
  -H 'content-type: application/json' \
  -d '{
    "updateId": "update.docs-smoke.2026-05-12",
    "changedSkills": [
      {
        "displayName": "Lead_Qualification_Skill",
        "agentSkillName": "lead-qualification-skill",
        "relativePath": "skills/lead-qualification-skill"
      }
    ],
    "packagePath": "fixtures/agent-skills/valid/lead-qualification-skill",
    "packageMetadata": { "revision": "docs-smoke" }
  }'
```

Expected local result: validation passes, the response references `skilllayer-synthetic/private-skills`, and the Skills tab at `http://127.0.0.1:5173` shows `Lead_Qualification_Skill` with a safe update status. It must not render `SKILL.md` contents, package resource text, raw CRM data, diffs, Manager actions, approve/request-change controls, or `skill_approval_artifact.v0`.

## Graduation Gates

Before using the real GitHub adapter or customer repositories, confirm:

- private repo owner and one-repo-per-company setup;
- GitHub App installation and permissions;
- webhook secret source and rotation owner;
- hosted persistence and migration plan;
- customer access policy;
- implementation owner for the private repo PR workflow;
- explicit buyer pull for moving beyond the local fake-GitHub proof.
