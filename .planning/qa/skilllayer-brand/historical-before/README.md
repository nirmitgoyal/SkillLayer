# Historical Before-Side Index

This folder localizes the authoritative before-side evidence used by Task 10-01.

Source attribution:

- Original report: `.gstack/qa-reports/qa-report-localhost-3000-2026-05-27.md`
- Original screenshots:
  - `.gstack/qa-reports/screenshots/phase08-initial-login.png`
  - `.gstack/qa-reports/screenshots/phase08-app-shell.png`
  - `.gstack/qa-reports/screenshots/phase08-skills-page.png`
  - `.gstack/qa-reports/screenshots/phase08-source-backed-login-3001.png`

Local copies in this package:

- Login/auth leakage: [phase08-historical-login-auth-onyx.png](phase08-historical-login-auth-onyx.png)
- App-shell/sidebar leakage: [phase08-historical-app-shell-onyx.png](phase08-historical-app-shell-onyx.png)
- Skills-page chrome leakage: [phase08-historical-skills-page-onyx.png](phase08-historical-skills-page-onyx.png)
- Phase 08 alternate-port source-backed comparison: [phase08-source-backed-login-3001.png](phase08-source-backed-login-3001.png)

What these prove from the original Phase 08 report:

- Browser tab/title leakage on `localhost:3000`: `Onyx`
- Favicon leakage on `localhost:3000`: `/onyx.ico`
- Login/auth leakage on `localhost:3000`: `Welcome to Onyx` and `New to Onyx?`
- App-shell/sidebar/header leakage on `localhost:3000`: Onyx logo and `Onyx 0.0.0-dev - Open Source AI Platform`
- Skills-page chrome leakage on `localhost:3000`: Skills page rendered inside the old Onyx app shell

Acceptance note:

- These artifacts are repo-local historical evidence and the strongest available before-side package for Task 10-01.
- They are copied here for reviewer convenience; the originals remain the canonical source files under `.gstack/qa-reports/`.
