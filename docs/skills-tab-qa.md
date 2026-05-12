# Skills Tab QA Checklist

Use this checklist against the local app at `http://127.0.0.1:5173` after running `npm run dev:api` and `npm run dev:web`.

## Desktop >= 1200px

- The first screen is the Skills tab, not a review workspace.
- `Lead_Qualification_Skill` is visible as a skill name.
- Status text is visible beside or near the skill name.
- Rows do not show `lead-qualification-skill`, `skilllayer-synthetic/private-skills`, PR numbers, branch names, or head SHAs.
- Rows do not show raw folder contents, file names from the package, resource text, raw CRM data, or diffs.
- Long skill names and failure text wrap inside their containers.

## Tablet 768-1199px

- Skill name and update status remain visible without horizontal scrolling.
- PR status, validation failure, and sync failure states stay readable.
- Secondary layout changes do not expose hidden technical metadata.
- Touch targets remain at least 44px.

## Mobile < 768px

- Layout becomes a single-column Skills list.
- Skill name appears before status.
- Status remains visible at 390px width without clipping.
- The row does not require horizontal scroll to read the skill name and status.
- No in-product editor, diff, approve/request-change, or export control appears.

## Keyboard

- Tab order starts at the product navigation and then moves through Skills rows and retry controls, if present.
- Focus states are visible on rows, links, and buttons.
- Disabled or unavailable actions have adjacent status text rather than hidden tooltip-only explanations.

## Screen Reader

- The Skills tab heading is exposed as the page heading.
- Loading, refresh, validation failure, sync failure, and status changes use text labels, not color alone.
- Nonblocking refresh updates use polite live-region semantics.
- Error states use clear status text without echoing raw package or webhook request content.

## Fake-GitHub Smoke

- Start API with `SKILLLAYER_GITHUB_WEBHOOK_SECRET=local-dev-synthetic-webhook-secret npm run dev:api`.
- Start web with `npm run dev:web`.
- Create a synthetic update with `POST /api/skill-updates` using `fixtures/agent-skills/valid/lead-qualification-skill`.
- Confirm `GET /api/skills` returns `Lead_Qualification_Skill` and safe status.
- Confirm the visible Skills tab shows names/status only.

## Data Safety

- SkillLayer shows names only in the Skills tab.
- User review, edits, commits, and pushes happen outside SkillLayer in the private GitHub repo or local Git tooling.
- No upstream records appear.
- No upstream request bodies appear.
- No lead names, emails, phone numbers, CRM record IDs, transcripts, or raw before/after values appear.
- No package file contents, package diffs, or downstream write instructions appear.
- No Manager/Admin/RBAC controls, approve/request-change controls, or `skill_approval_artifact.v0` export appears in the Milestone 2 entry path.
