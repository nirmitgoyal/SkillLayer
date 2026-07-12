# Phase 19-01 — Wave-0 Summary

**Status:** DONE
**Date:** 2026-06-14
**Branch:** `agile-loop/23-phase19-01-gates-security-tests-icon`
**Plan:** `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-01-PLAN.md`

## What landed

### Task 1 — G1 + G2 pre-code gates (D-15, D-16)

`G1-G2-SIGNOFF.md` already existed (commits `6bcfdcd66` + `3bd50a7f9`,
2026-06-12 / 2026-06-14). Verified the file satisfies the plan's
acceptance grep:

- Both `## G1` and `## G2` sections present.
- G1 security-team verdict recorded: **approved**.
- G2 draft-PR URL recorded:
  `https://github.com/nirmitgoyal/g2-spike-phase19-202606140554/pull/1`.
- `grep -E "(-----BEGIN|ghs_|eyJ)" G1-G2-SIGNOFF.md` exits **1** (no
  secret material).

Two G2 follow-ups carry forward to Plan 03 (must resolve before
production code lands, per the file):

1. App scope must be trimmed to the exact `contents:write`,
   `pull_requests:write`, `metadata:read` triple (current dev App has
   extras).
2. Spike install used `repository_selection: all`; production install
   must be `selected` (single repo per customer per D-15 + D-04).

### Task 2 — Security-tests-first suite RED (D-05)

Three new modules under
`backend/tests/unit/onyx/skills/trust_packet/`:

| File                             | Purpose                                                                                                                                                                                                                                                                                                                               |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `conftest_github_app.py`         | Shared fixtures (NOT pytest-auto-discovered): `FakeInstallRow`, sentinel PEM / App-JWT / installation-token strings (carrying `-----BEGIN` / `eyJ` / `ghs_` prefixes), fake `GithubIntegration` factory.                                                                                                                              |
| `test_github_app_security.py`    | 12 `def test_` functions — mint success, mint-failure → typed `OnyxError`, cross-tenant isolation, no-secret-in-logs (mint + publish-error caplog), App scope minimization, CSRF valid / forged / expired / replay-burned-jti, xfail stubs naming `reviewed_import.py:169` slug pin + `authoring_lifecycle.py:151` payload validator. |
| `test_reviewed_import_tenant.py` | `test_reject_tenant_b_target` + `test_accept_own_target` plus four other-pin stubs covering all six hard-pins. Guarded by `skipif` on the not-yet-built install-row resolver (plan 02 T1) so the REJECT/ACCEPT pair doesn't XPASS as a side-effect of the vendor pin.                                                                 |

All behavior tests land **xfail or skip** against the seams that land in
plans 02–04; the modules collect cleanly and `pytest -x` exits 0.

**Verification (run fresh against commit `bd95f72d9`):**

```
$ uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py \
                 backend/tests/unit/onyx/skills/trust_packet/test_reviewed_import_tenant.py \
                 --collect-only -q
18 tests collected in 0.19s  (exit 0)

$ uv run pytest .../test_github_app_security.py .../test_reviewed_import_tenant.py -x
11 skipped, 7 xfailed in 0.29s  (exit 0)

$ uv run pytest backend/tests/unit/onyx/skills/trust_packet/ --collect-only -q
520 tests collected in 0.90s  (exit 0; new modules do not break siblings)

$ grep -c "def test_" .../test_github_app_security.py         → 12  (≥11)
$ grep -q "ghs_" .../test_github_app_security.py              → 0   (present)
$ grep -q "BEGIN" .../test_github_app_security.py             → 0   (present)
$ grep -q "eyJ" .../test_github_app_security.py               → 0   (present)
$ grep -q "def test_reject_tenant_b_target" .../test_reviewed_import_tenant.py → 0
$ grep -q "def test_accept_own_target"      .../test_reviewed_import_tenant.py → 0
$ ! grep -q "tenant_id" .../test_reviewed_import_tenant.py    → 0   (D-01: no per-row tenant column)
$ ! grep -q "exc_info" .../test_*.py .../conftest_github_app.py → 0  (no exc_info leakage)
```

### Task 3 — SvgGithub Opal icon (T10 / D-10 prerequisite)

- New file `web/lib/opal/src/icons/github.tsx` — mirrors
  `settings.tsx` prop handling (`IconProps`, `size`, 16×16 `viewBox`,
  `currentColor`, spreads `...props`); renders the standard GitHub
  octocat mark as a single filled path.
- `web/lib/opal/src/icons/index.ts` adds
  `export { default as SvgGithub } from "@opal/icons/github";` in
  alphabetical position between `SvgFolderPlus` and `SvgGlobe`.
- Forbidden legacy `web/src/components/icons/icons.tsx` untouched
  (web/CLAUDE.md icon guardrail).

**Verification:**

```
$ cd web && npm run types:check     → exit 0
$ grep -q "SvgGithub" web/lib/opal/src/icons/github.tsx   → 0  (present)
$ grep -q "SvgGithub" web/lib/opal/src/icons/index.ts     → 0  (present)
$ grep -q "github" web/src/components/icons/icons.tsx     → 1  (literal absent; legacy file untouched)
$ grep -q "viewBox" web/lib/opal/src/icons/github.tsx     → 0
$ grep -q "currentColor" web/lib/opal/src/icons/github.tsx → 0
```

## Commits on branch

- `bd95f72d9` test(trust-packet): land RED Phase 19 GitHub-App security tests
- `12e12cae6` feat(opal): add SvgGithub icon for Phase 19 admin Connect UI

(Task 1 produced no new commits — G1+G2 record was committed in `6bcfdcd66`

- `3bd50a7f9` ahead of this Wave-0 plan execution.)

## What is now unblocked

- **Plan 02 (T1)** can build the schema-per-tenant `github_install`
  ORM + DEFAULT-tree Alembic migration. Once `get_github_install`
  exists, `test_reviewed_import_tenant.py::test_reject_tenant_b_target`
  and `test_accept_own_target` unskip and assert future-correct
  behavior against the seam.
- **Plan 03 (T2)** can build `mint_installation_token` and CSRF
  state helpers in `github_auth.py`. The matching tests in
  `test_github_app_security.py` will unskip and assert no-secret-in-logs,
  CSRF forged/expired/replay, scope minimization, etc.
- **Plan 04 (T4)** flips the six hard-pin tests from xfail to PASS
  by routing each pin through the server-resolved install-row target.
- **Plan 06 (T10)** can import `SvgGithub` from `@opal/icons` for
  the admin Connect UI without touching the forbidden legacy icons
  file.

## Carry-over

- Slug-pin generalization (`reviewed_import.py:169` /
  `_require_phase_6_skill`) — explicitly named in
  `test_reviewed_import_slug_pin_must_be_addressed` /
  `test_reject_slug_pin`. Plan 04 must answer it.
- Authoring lifecycle payload validator
  (`authoring_lifecycle.py:151`) — same: named in xfail stubs so it
  cannot quietly slip.
- G2 follow-ups (App scope trim, `repository_selection: selected`) —
  carried in `G1-G2-SIGNOFF.md` for Plan 03.

## Re-verification log (agile-loop run 2026-06-14)

Re-ran the full acceptance gate block on the merged state of `main`
(post-#207 / post-`cd382fab4`) inside the agile-loop worktree to confirm
no downstream commit drifted the Wave-0 contract:

```
$ grep -E "^## G1" G1-G2-SIGNOFF.md && grep -E "^## G2" G1-G2-SIGNOFF.md
## G1 — Customer security sign-off (D-15)
## G2 — Engineering first-proof (D-16)

$ grep -E "Security-team verdict" G1-G2-SIGNOFF.md
- **Security-team verdict:** approved

$ grep -E "Draft PR URL:.*https://github.com/" G1-G2-SIGNOFF.md
- **Draft PR URL:** https://github.com/nirmitgoyal/g2-spike-phase19-202606140554/pull/1

$ grep -E "(-----BEGIN|ghs_|eyJ)" G1-G2-SIGNOFF.md; echo "exit=$?"
exit=1

$ cd backend && uv run pytest tests/unit/onyx/skills/trust_packet/test_github_app_security.py tests/unit/onyx/skills/trust_packet/test_reviewed_import_tenant.py -x
================== 10 skipped, 7 xfailed, 1 xpassed in 0.32s ===================

$ uv run pytest tests/unit/onyx/skills/trust_packet/ --collect-only -q
520 tests collected in 6.87s

$ grep -c "def test_" tests/unit/onyx/skills/trust_packet/test_github_app_security.py → 12
$ secrets-ok | names-ok | legacy-untouched

$ cd web && npm run types:check
> tsgo --noEmit --project tsconfig.types.json
exit=0
```

All four `Done` criteria from
`docs/agile-loop/tasks/23-phase19-01-gates-security-tests-icon.md`
re-asserted green. No drift since PR #207 merge.
