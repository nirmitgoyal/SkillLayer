# Impact Review Design Contract

This contract applies to the fixture-first Impact Review And Handoff Workspace prototype.

## Product Boundary

- Show SkillLayer's interpreted impact of an upstream budget-rule update.
- Do not display raw CRM records, raw CRM payloads, lead names, emails, phone numbers, CRM record IDs, transcripts, or raw before/after values.
- Keep `Lead_Qualification_Skill` as the reviewed source of truth.
- Keep n8n chatbot and ElevenLabs voice as read-only handoff targets.
- Do not show write, sync, mutate, assign, due-date, or live verification actions.

## Visual System

- Use a dark operator workspace.
- Keep the approved C.B shell shape: left product rail, active Skills tab, selected `Lead_Qualification_Skill`, center impact review, right read-only handoff targets.
- Use restrained amber for `Approval blocked` and missing evidence.
- Use green only for verified pass or ready states.
- Cards are only for repeated entities: affected rules, affected scenarios, changed files, and handoff targets.
- Do not put cards inside cards.
- Keep handoff target rows visually secondary to approval blockers and affected scenarios.

## Product Copy

- Use `Upstream budget-rule update interpreted by SkillLayer`.
- Use `Approval blocked`.
- Use `Missing scenario coverage`.
- Use `Read-only handoff target`.
- Use `Approve for handoff` only when fixture state is approval-ready.

## State Rules

- Approval is disabled when mapping is `ambiguous` or `unmapped`.
- Approval is disabled when validation status is `failed`.
- Approval is disabled when `content_hash_status` is `stale`.
- Approval is disabled when any affected scenario is `affected_review_required` or `missing_edge_case`.
- Handoff targets remain `blocked_pending_approval` until approval is complete.
- Disabled approval controls must show explicit disabled reasons near the control.
- The prototype must remain backed by fixture-only data and the generated gstack HTML output.
