# Impact Review QA Checklist

Use this checklist against both Impact Review surfaces:

- The HTML file output by `npm run prototype:impact-review` (the command prints the file path)
- The local app at `http://127.0.0.1:5173` after running `npm run dev:api` and `npm run dev:web`

## Desktop >= 1200px

- Left rail, center impact review, and right handoff targets are all visible.
- At 1440px, the product rail, editor workspace, and approval context rail do not overlap.
- First scan order shows approval blocker, sanitized source summary, affected rule, affected scenarios, folder state, and handoff targets.
- Approval blockers are visible without scrolling.
- Visual priority keeps approval blockers ahead of handoff targets.
- Handoff targets are visually secondary to approval evidence.
- Long folder labels and long blocker text wrap inside their containers.

## Tablet 768-1199px

- Handoff targets move below or after the center impact review.
- In the app, approval context remains reachable when the viewport is between 768px and 1199px.
- Approval blocker remains above affected scenarios.
- Changed files and audit evidence remain reachable without losing context.
- Long folder labels and long blocker text wrap inside their containers.

## Mobile < 768px

- Layout becomes a single-column task stack.
- Approval blockers are not hidden behind tabs.
- Handoff targets may collapse below impact evidence.
- Text stays inside its container and touch targets remain at least 44px.
- At 390px, mobile tabs show Files, Diff, Blockers, Comments, and Handoff without clipping.
- The pinned approval summary remains visible when switching to Diff, Blockers, Comments, and Handoff.

## Keyboard

- Tab order follows workspace nav, approval blocker, source summary, affected rule, affected scenarios, changed files, handoff targets, audit evidence, and approval button.
- In the app, tab order follows persona switcher, queue row, product rail, file list, editor, comments, approval context, and submit action.
- Disabled approval has adjacent text explaining why it is disabled.
- Focus states are visible on interactive rows and buttons.
- Buttons, tabs, queue rows, file rows, and comment controls have visible focus outlines.

## Screen Reader

- Navigation, main impact review, complementary handoff targets, and audit evidence use landmarks.
- The app announces loading, persona changes, saves, comments, submits, and imports through polite ARIA live regions.
- Future accessibility acceptance: if the prototype is promoted beyond static HTML, approval-blocking errors should use assertive live-region semantics.
- Future accessibility acceptance: if the prototype is promoted beyond static HTML, loading or nonblocking status changes should use polite live-region semantics.
- Blocked, warning, ready, and approved states are text labels, not color alone.

## App Failure And Empty States

- Empty queues show `No reviews need your action`.
- API failure leaves the last visible review state in place when possible and surfaces a generic error.
- Persona changes do not leave the previous persona's queue or detail visible after the new request completes.
- Save, submit, comment, and import failures do not echo raw request content.

## Manager Approval And Export

- Submitted reviews show Approve and Request changes only for the Manager persona.
- Request changes requires visible comment text and rejects unsafe copy without echoing it.
- Approved reviews hide edit controls for every persona.
- Approved reviews expose Export approved artifact for Manager and Admin.
- Exported artifact visibly identifies `skill_approval_artifact.v0`, the submitted version id, and a `sha256:` hash.
- Exported artifact also shows local-demo scope, affected rules, affected scenarios, validation snapshot hash, and approval rationale.
- Re-exporting the same approved review does not change the displayed artifact hash.

## Data Safety

- No upstream records appear.
- No upstream request bodies appear.
- No lead names, emails, phone numbers, CRM record IDs, transcripts, or raw before/after values appear.
- Downstream-surface rows do not imply mutation access or runtime confirmation.
- The app UI contains no forbidden copy from the Milestone 2 scanner.
