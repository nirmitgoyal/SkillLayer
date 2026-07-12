# skiLLLayer Design System

This file defines the V1 product design rules for the skiLLLayer trust-packet UI.
It complements `web/AGENTS.md`; it does not replace Onyx frontend standards.

## Product Surface

V1 is a desktop-first reviewer workspace for real generated Skill Folders. The
user is a tech lead checking the generated skill's current review state and, when
ready, inspecting the merged GitHub skill directory.

The first shipped screens are:

- Skills index with real generated skills.
- Skill detail for a generated skill.
- Status header, generated skill description, directory overview, and `View
  skill` action for ready projections.

Do not build a marketing page, onboarding tour, dashboard mosaic, or broad skill
catalog before multiple real generated skills exist.

## Visual Direction

Use the Balsamiq files as layout references only:

- Sparse workspace.
- Persistent left navigation on desktop.
- Simple skill/evidence/test records.
- Minimal color.
- Clear review hierarchy.

Do not copy sketchy Balsamiq strokes, handwritten type, prototype controls, or
rough wireframe styling into production. The shipped UI should feel precise,
quiet, and review-safe.

## Component Rules

Follow `web/AGENTS.md`:

- Prefer Opal components and layout primitives from `web/lib/opal/src/`.
- Use refresh components only when Opal has no fit.
- Avoid new usage of legacy `web/src/components/`.
- Do not hand-roll buttons, focus states, hover states, or disabled states when
  Opal already provides the interaction pattern.

Mapping for V1:

| Need | Direction |
| --- | --- |
| Page shell and navigation | Reuse existing Onyx sidebar/app shell patterns. |
| Header and action row | Use Opal layout primitives such as `ContentAction` or existing page-header patterns. |
| Primary action | Use Opal `Button` for `View skill` when the projection is ready. |
| Skill record | Use or create a focused entity card/row under `web/src/sections/cards/` only if needed. |
| Directory overview | Compact file/folder list from server-projected artifact metadata. |
| Empty/error state | Use the closest Opal or Onyx pattern, with trust-packet-specific copy. |
| Status badge | Use shared status tokens or one shared status component, never inline one-off colors. |

## Information Hierarchy

Skills index:

1. Sidebar navigation.
2. Search.
3. Generated skill records.
4. Readiness, PR state, and last refreshed timestamp.

No `Filter by` or `Sort by` controls in V1. Add them only after multiple real
generated skills exist.

Skill detail:

1. Review-status header.
2. Generated skill description from `SKILL.md` frontmatter.
3. Directory overview of generated skill contents.
4. `View skill` action that opens the merged GitHub directory when ready.

The reviewer should know in the first five seconds whether the PR is ready,
blocked, stale, draft, or validation failed.

## Status Language

Use restrained status color plus visible text. Never rely on color alone.

Required labels:

- `Ready`
- `Blocked`
- `Stale`
- `Draft`
- `Validation failed`
- `pass`
- `fail`
- `needs source`

Status colors should be calm and high contrast. Avoid decorative gradients,
purple-blue SaaS palettes, icon circles, and generic AI-generated visual tropes.

## Content Rules

Use reviewer-safe, concrete copy:

- Say what is ready, blocked, stale, or missing.
- Name the source of failure when safe: GitHub unavailable, unapproved source,
  source drift, missing evidence, source conflict, unsafe evidence, validation
  failure.
- Do not show raw stack traces.
- Do not imply in-app approval. GitHub PR review remains the source of truth.

## Desktop V1 Scope

V1 assumes desktop review.

Desktop layout:

- Persistent left sidebar.
- Status-first detail header.
- Directory overview below the status header.
- `View skill` in the header action area when the projection is ready.

Minimum usability:

- Long titles, hashes, run IDs, snippets, and test names must wrap or truncate
  safely.
- Text must not overflow cards, buttons, badges, or dense rows.
- Disabled actions should be omitted or, when visible, show a reason.
- Error states must provide a recovery action when one exists.

Deferred until after the Swish pilot:

- Tablet layout.
- Phone navigation.
- Touch-target sizing.
- Full keyboard traversal audit.
- Screen-reader landmark audit.
- Mobile no-hover replacements for every tooltip.

## Anti-Patterns

Do not ship:

- Fake future skill cards.
- Inactive filter/sort controls for a one-skill index.
- Marketing hero sections.
- Dashboard-card mosaics.
- Decorative gradients or blobs.
- Icons in colored circles as decoration.
- Prototype-style Balsamiq visuals in production.
- Approval controls inside skiLLLayer.
