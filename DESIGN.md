# SkillLayer Design Contract

## Impact Review App

- Build a dense dark operator workspace, not a marketing page.
- Use the SkillLayer shell: left product rail, active Skills area, central file/editor workspace, and right approval context.
- The first logged-in screen opens on work: queue if no active review is selected, review workspace if a review is active.
- Keep approval readiness, selected changed file, diff, and blockers visible before secondary context.
- Do not render raw CRM payloads, raw before/after values, raw lead identifiers, transcripts, chat logs, voice logs, or specific downstream tool names.
- Use display language: Chat surface, Voice surface, downstream surface, implementation owner, approved artifact.
- Use amber for review-required and blocker states, green for passed or ready states, and red for destructive failure or rejection only.
- Pair color with text labels for every status.
- Keep `approval.md` read-only and show the reason beside the file.
- Mobile uses tabs for Files, Diff, Blockers, Comments, and Handoff, with approval readiness pinned above tabs.
- Every interactive target is at least 44px tall.
- Every form field has a visible label.
- Save, validation, submit, stale-update, and auth state changes announce through an ARIA live region.
