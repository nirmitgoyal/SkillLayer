---
status: done
title: Source-Cite Popover, Dismiss Taxonomy, and Post-Action States
phase: 15
---

## Objective

Reviewers can hover a source-cite chip and see a signed-token-gated preview of
the original evidence; they can dismiss a candidate with a structured reason
(with 5-second undo); and dismissal reasons persist to the DB for future data
collection. Every cited claim is verifiably grounded in a real,
server-approved source.

## Non-goals

- Do not feed dismissal data back into the extraction LLM prompt — that is Phase 17 (post-ship).
- Do not build the playground route — that is Phase 16 (post-ship).
- Free-text `dismissed_notes` are stored reviewer-only and are never replayed to an LLM.
- The signed-token endpoint enforces HMAC + 24h TTL + tenant+candidate+evidence_ref scope; never accepts client-supplied metadata.

## Inputs

- `.planning/ROADMAP.md` — "Phase 15: Source-Cite Popover, Dismiss Taxonomy, and Post-Action States" section.
- Phase 14 candidate review screen and `SourceCite` chip placeholders (queue task 14; must be merged first).
- Existing HMAC token infrastructure (or implement new signed-token endpoint per §2/§13 of handoff).
- `HANDOFF-candidate-review.md` §13 (source-preview popover states), §18 (`DismissDialog` layout).
- `source-preview-popover.png` and `candidate-review-20260609/variant-C-edge-states.png` mockups.
- Requirements: REVIEW-02, FEEDBACK-01, FEEDBACK-02 in `.planning/REQUIREMENTS.md`.

## Done

1. A reviewer hovering a source-cite chip sees a server-rendered preview of the
   original evidence (author, channel, date, quoted message) — no
   client-supplied metadata is ever rendered. The endpoint uses HMAC-SHA256,
   24h TTL, scoped to `tenant_id + candidate_id + evidence_ref`, requires an
   authenticated SSO session (token alone is not auth), and raises `OnyxError`
   on invalid/expired tokens.
2. An expired signed token shows a "Refresh link" call-to-action (re-mints the
   token); a fetch failure shows "Try again"; neither state crashes the screen
   or shows stale client data.
3. A reviewer can dismiss a candidate by selecting a required structured reason
   (`IRRELEVANT / DUPLICATE / WRONG_POLICY / CONFLICTING_EVIDENCE /
   GOOD_BUT_DEFERRED / OFF_DOMAIN` enum column on `candidate_skills`, with
   `dismissed_notes` as a separate nullable text column); the dismiss is
   optimistic with a 5-second undo toast (`role="status"`, real `Undo` button);
   after 5 seconds the dismissal is final and persisted.
4. The `DismissDialog` is focus-trapped, with required radio-list reason,
   optional `dismissed_notes` always visible, `Dismiss candidate` (destructive)
   + `Cancel`; the dismiss button is disabled until a reason is selected.
5. `dismissed_notes` are stored in the DB but never included in any LLM prompt,
   generation call, or API response to clients.
6. Unit tests prove signed-token scope enforcement: wrong tenant, wrong
   candidate, and expired token are all rejected (403/`OnyxError`) before any
   evidence is served.
7. `cd web && npm run brand:leakage:check` passes.
