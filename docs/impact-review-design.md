# Skills Tab Design Contract

This file replaces the old Impact Review And Handoff Workspace design contract. Milestone 2 is now the PR-backed Skills tab entry path, not an in-product approval workspace.

## Product Boundary

- Show updated skill names and safe update status in the Skills tab.
- Keep `Lead_Qualification_Skill` as the product display label.
- Keep `lead-qualification-skill` as the Agent Skills package folder and `SKILL.md` frontmatter name.
- Use one private GitHub repo per company for skill packages; local docs and fixtures use only `skilllayer-synthetic/private-skills`.
- User review, edits, commits, and pushes happen outside SkillLayer in the private GitHub repo or local Git tooling.
- SkillLayer creates or updates PRs, records safe PR metadata, syncs webhooks, and validates synthetic Agent Skills folders or ZIP packages.

## Names-Only Rule

The Skills tab shows names and status only. It must not render:

- raw Agent Skills folder contents;
- package file names such as `SKILL.md` or resource file names;
- package resource text;
- raw folder diffs;
- raw CRM records or raw CRM payloads;
- lead names, emails, phone numbers, CRM record IDs, transcripts, or raw before/after values;
- downstream write targets or runtime integration details;
- PR numbers, private repo names, branch names, or head SHAs in the visible row.

## Visual System

- Use a focused Skills tab, not a review workspace.
- Place skill name first, update status second, and recovery or retry controls only when needed.
- Keep rows dense enough for scanning but leave status text readable at desktop, tablet, and mobile widths.
- Use cards only for repeated skill rows or modal surfaces.
- Do not put cards inside cards.
- Use neutral status styling for `Update pending`, positive styling for `Update received`, and clear error styling for validation or sync failures.
- Status color is never the only signal; every state needs visible text.

## Product Copy

Use precise status language:

- `Update pending`
- `Update received`
- `Validation failed`
- `Sync failed`

Do not use copy that implies merge, approval, deployment, runtime activation, downstream writes, or production readiness unless that lifecycle step is explicitly implemented.

Forbidden active-entry-path surfaces:

- in-product approval controls;
- in-product request-change controls;
- approval artifact export controls;
- Manager/Admin/RBAC controls;
- approval-blocker workspace copy;
- local handoff workspace copy;

## Responsive And Accessibility Rules

- At desktop width, each row shows the skill name and status without exposing private repo metadata.
- At tablet width, the skill name and status remain visible without horizontal scrolling.
- At mobile width, each row becomes a single-column item with skill name before status.
- Long skill names and failure text wrap inside their containers.
- Tab order starts at product navigation and then moves through Skills rows and retry controls, if present.
- Focus states are visible on rows, links, and buttons.
- Loading, refresh, validation failure, sync failure, and status changes use text labels, not color alone.
- Nonblocking refresh updates use polite live-region semantics.

## State Rules

- A skill row can show `Update pending` when SkillLayer has created or updated a private repo change request and has not observed a newer head.
- A skill row can show `Update received` only when SkillLayer observes the latest private repo change head.
- Validation failure state must not echo raw package content, package path internals beyond the safe synthetic fixture path, or webhook payloads.
- Sync failure state must not echo raw GitHub response bodies or secrets.
- The UI must not expose an in-product folder editor, diff viewer, approve/request-change flow, Manager/Admin/RBAC controls, or `skill_approval_artifact.v0` export in the Milestone 2 entry path.
