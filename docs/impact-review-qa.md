# Impact Review QA Checklist

Use this checklist against:

`/Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/impact-review-handoff-workspace-20260510/fixture-first-prototype.html`

## Desktop >= 1200px

- Left rail, center impact review, and right handoff targets are all visible.
- First scan order shows approval blocker, sanitized source summary, affected rule, affected scenarios, folder state, and handoff targets.
- Approval blockers are visible without scrolling.
- Visual priority keeps approval blockers ahead of handoff targets.
- Handoff targets are visually secondary to approval evidence.

## Tablet 768-1199px

- Handoff targets move below or after the center impact review.
- Approval blocker remains above affected scenarios.
- Changed files and audit evidence remain reachable without losing context.

## Mobile < 768px

- Layout becomes a single-column task stack.
- Approval blockers are not hidden behind tabs.
- Handoff targets may collapse below impact evidence.
- Text stays inside its container and touch targets remain at least 44px.

## Keyboard

- Tab order follows workspace nav, approval blocker, source summary, affected rule, affected scenarios, changed files, handoff targets, audit evidence, and approval button.
- Disabled approval has adjacent text explaining why it is disabled.
- Focus states are visible on interactive rows and buttons.

## Screen Reader

- Navigation, main impact review, complementary handoff targets, and audit evidence use landmarks.
- Future accessibility acceptance: if the prototype is promoted beyond static HTML, approval-blocking errors should use assertive live-region semantics.
- Future accessibility acceptance: if the prototype is promoted beyond static HTML, loading or nonblocking status changes should use polite live-region semantics.
- Blocked, warning, ready, and approved states are text labels, not color alone.

## Data Safety

- No raw CRM records appear.
- No raw CRM payload appears.
- No lead names, emails, phone numbers, CRM record IDs, transcripts, or raw before/after values appear.
- n8n and ElevenLabs rows do not imply write access or live verification.
