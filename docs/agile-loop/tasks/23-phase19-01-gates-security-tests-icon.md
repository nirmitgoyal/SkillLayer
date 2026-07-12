---
status: done
title: Phase 19-01 — Record G1+G2 sign-off + land RED security tests + add Opal SvgGithub
phase: 19-enterprise-github-app-for-per-repo-skill-authoring
---

## Objective

Land the Wave-0 foundations for the Enterprise GitHub App phase: (1) confirm
the recorded G1 (customer security sign-off) + G2 (engineering first-proof)
gates in `G1-G2-SIGNOFF.md` satisfy plan-01's acceptance grep, (2) author the
security-tests-first suite (mint, cross-tenant, no-secret-in-logs, scope
minimization, CSRF, reviewed-import REJECT/ACCEPT) against the not-yet-built
seams so they collect cleanly and land RED (xfail/skip) — ready for plans 03
and 04 to flip them green — and (3) add `SvgGithub` to Opal so plan 06's
admin Connect UI can import it without touching the forbidden legacy icons
file. This is the security-tests-first mandate (D-05) plus the icon
prerequisite for T10.

## Inputs

- Plan: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-01-PLAN.md`
  — three `<task>` blocks; follow each `<read_first>` / `<action>` /
  `<acceptance_criteria>` block verbatim. Plan tasks 2 and 3 are
  `type="auto"`; plan task 1 is the human checkpoint and is already done
  (see existing `G1-G2-SIGNOFF.md`) — the checkpoint reduces to a `grep -E`
  verification, no human input required.
- Phase context: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-CONTEXT.md`
  (the locked decisions D-01…D-16 and the canonical refs).
- Patterns: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-PATTERNS.md`
  (the `test_github_app_security.py` mock-seam + caplog patterns; the
  no-secret-in-logs enforcement section).
- Research: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-RESEARCH.md`
  (## Validation Architecture: Phase Requirements → Test Map; ## Test
  diagram).
- UI spec: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-UI-SPEC.md`
  (Icon guardrail — `SvgGithub` must come from `@opal/icons`).
- Existing G1/G2 record: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/G1-G2-SIGNOFF.md`
  (already signed off 2026-06-12 / 2026-06-14; T2 unblocked per commit
  `6bcfdcd66`).
- Icon precedent: `web/lib/opal/src/icons/settings.tsx` (exact `IconProps`
  - `viewBox` + `currentColor` shape to mirror) and
    `web/lib/opal/src/icons/index.ts` (re-export pattern).
- Legacy icon file forbidden: `web/CLAUDE.md` — never touch
  `web/src/components/icons/icons.tsx`.
- Test directory conventions: existing modules in
  `backend/tests/unit/onyx/skills/trust_packet/` (import shape, fixture
  conventions).
- `CLAUDE.md` (root) + `backend/CLAUDE.md` (Trust-Packet guardrails,
  `OnyxError` not `HTTPException`, no inline `session.query`, scoped
  pytest dir).

## Done

- `G1-G2-SIGNOFF.md` exists with both a `G1` and a `G2` section, the G1
  security-team verdict recorded as `approved`, the G2 draft-PR URL
  present, and
  `grep -E "(-----BEGIN|ghs_|eyJ)" .planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/G1-G2-SIGNOFF.md`
  returns exit 1 (no secret material).
- `backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py`
  and `test_reviewed_import_tenant.py` + shared `conftest_github_app.py`
  exist; `uv run pytest <those two files> --collect-only -q` exits 0
  and `uv run pytest <those two files> -x` exits 0 with each behavior
  test marked `xfail`/`skip` (none ERROR).
- The security suite asserts the three secret prefixes (`-----BEGIN`,
  `ghs_`, `eyJ`) absent across mint + publish-error paths via caplog,
  and contains ≥11 `def test_` functions covering: mint success,
  mint-failure → typed `OnyxError`, cross-tenant isolation, no-secret-in-logs
  (mint + publish-error), scope minimization, CSRF valid / forged /
  expired / replay-burned-jti, reviewed-import REJECT(tenant B) /
  ACCEPT(own), and xfail stubs for the slug pin (`reviewed_import.py:169`)
  - payload validator (`authoring_lifecycle.py:151`).
- `web/lib/opal/src/icons/github.tsx` exports default `SvgGithub`
  (mirroring `settings.tsx`: `IconProps`, `size`, 16×16 `viewBox`,
  `currentColor`); `web/lib/opal/src/icons/index.ts` adds
  `export { default as SvgGithub } from "@opal/icons/github";`;
  `cd web && npm run types:check` exits 0; `web/src/components/icons/icons.tsx`
  is unchanged (the legacy file is forbidden by `web/CLAUDE.md`).
- Per-file `uv run pytest backend/tests/unit/onyx/skills/trust_packet/ --collect-only -q`
  exits 0; the unit dir matching what changed runs clean (scoped-tests
  rule — do NOT run the full suite).
- A summary at
  `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-01-SUMMARY.md`
  records what landed.
