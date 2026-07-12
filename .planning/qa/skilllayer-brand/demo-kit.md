# Phase 10 Demo Kit

Date: 2026-05-29 19:05 IST

Recorded commit: `8a0659511`

Current review branch: `codex/skilllayer-demo-qa-readiness-ralph`

Evidence capture branch: `main` at the same product commit

Accepted source-backed browser target: `http://127.0.0.1:3100`

Readiness from this artifact: `PASSED`

Readiness: PASSED

## Two-Line Demo Opener

SkillLayer is the product layer for turning approved source evidence into source-backed skill compilation and review.
The demo path below shows SkillLayer-first identity across login, app shell, reviewer surfaces, and technical proof for commit `8a0659511`.

## Technical Disclosure

`Onyx powers indexing and retrieval for this deployment; SkillLayer is the product layer for source-backed skill compilation and review.`

## Logo Sheet

- Primary logo SVG: [web/public/skilllayer/skilllayer-logo.svg](../../../web/public/skilllayer/skilllayer-logo.svg)
- Primary logo PNG: [web/public/skilllayer/skilllayer-logo.png](../../../web/public/skilllayer/skilllayer-logo.png)
- Dark logo SVG: [web/public/skilllayer/skilllayer-logo-dark.svg](../../../web/public/skilllayer/skilllayer-logo-dark.svg)
- Dark logo PNG: [web/public/skilllayer/skilllayer-logo-dark.png](../../../web/public/skilllayer/skilllayer-logo-dark.png)
- Logotype SVG: [web/public/skilllayer/skilllayer-logotype.svg](../../../web/public/skilllayer/skilllayer-logotype.svg)
- Logotype PNG: [web/public/skilllayer/skilllayer-logotype.png](../../../web/public/skilllayer/skilllayer-logotype.png)
- Dark logotype SVG: [web/public/skilllayer/skilllayer-logotype-dark.svg](../../../web/public/skilllayer/skilllayer-logotype-dark.svg)
- Dark logotype PNG: [web/public/skilllayer/skilllayer-logotype-dark.png](../../../web/public/skilllayer/skilllayer-logotype-dark.png)
- Source art: [web/public/skilllayer/source/SkillLayer.svg](../../../web/public/skilllayer/source/SkillLayer.svg)

## Favicon Preview

- Favicon asset: [web/public/skilllayer/skilllayer-favicon.ico](../../../web/public/skilllayer/skilllayer-favicon.ico)
- Browser proof for the recorded commit: [logs/source-backed-browser-observations-3100.json](logs/source-backed-browser-observations-3100.json)
- Login/auth screenshot from the accepted source-backed target: [screenshots/source-backed-login-auth-3100.png](screenshots/source-backed-login-auth-3100.png)

## Core Demo Screenshots

- App shell expanded light: [web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots/skilllayer-brand-app-shell-expanded-light-admin-darwin.png](../../../web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots/skilllayer-brand-app-shell-expanded-light-admin-darwin.png)
- App shell expanded dark: [web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots/skilllayer-brand-app-shell-expanded-dark-admin-darwin.png](../../../web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots/skilllayer-brand-app-shell-expanded-dark-admin-darwin.png)
- Trust-packet detail ready light: [web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots/skilllayer-brand-skill-detail-ready-light-admin-darwin.png](../../../web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots/skilllayer-brand-skill-detail-ready-light-admin-darwin.png)
- Trust-packet detail ready dark: [web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots/skilllayer-brand-skill-detail-ready-dark-admin-darwin.png](../../../web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots/skilllayer-brand-skill-detail-ready-dark-admin-darwin.png)
- Skills index light: [web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots/skilllayer-brand-skills-index-light-admin-darwin.png](../../../web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots/skilllayer-brand-skills-index-light-admin-darwin.png)
- Skills index dark: [web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots/skilllayer-brand-skills-index-dark-admin-darwin.png](../../../web/tests/e2e/skilllayer-brand-visual.spec.ts-snapshots/skilllayer-brand-skills-index-dark-admin-darwin.png)

## Before/After Identity Leakage Comparison

Before-side Onyx leakage package:

- Login/auth before: [historical-before/phase08-historical-login-auth-onyx.png](historical-before/phase08-historical-login-auth-onyx.png)
- App shell before: [historical-before/phase08-historical-app-shell-onyx.png](historical-before/phase08-historical-app-shell-onyx.png)
- Skills page before: [historical-before/phase08-historical-skills-page-onyx.png](historical-before/phase08-historical-skills-page-onyx.png)
- Historical index and attribution: [historical-before/README.md](historical-before/README.md)

After-side SkillLayer evidence for the recorded commit:

- Login/auth after: [screenshots/source-backed-login-auth-3100.png](screenshots/source-backed-login-auth-3100.png)
- App shell after: [screenshots/source-backed-app-shell-3100.png](screenshots/source-backed-app-shell-3100.png)
- Skills index after: [screenshots/source-backed-skills-index-3100.png](screenshots/source-backed-skills-index-3100.png)
- Light/dark screenshot matrix: [screenshot-index.md](screenshot-index.md)

## Command Summary

- Git + source-backed proof: [logs/git-branch-commit-dirty.txt](logs/git-branch-commit-dirty.txt), [logs/source-backed-3100-launch-context.txt](logs/source-backed-3100-launch-context.txt), [logs/current-checkout-dev-server-3100.log](logs/current-checkout-dev-server-3100.log), [logs/dev-server-3100-process.txt](logs/dev-server-3100-process.txt)
- Static and unit checks: [logs/brand-assets-check.txt](logs/brand-assets-check.txt), [logs/brand-leakage-check.txt](logs/brand-leakage-check.txt), [logs/types-check.txt](logs/types-check.txt), [logs/focused-brand-jest.txt](logs/focused-brand-jest.txt)
- Browser smoke and visual matrix: [logs/phase10-task10-03-smoke-playwright.txt](logs/phase10-task10-03-smoke-playwright.txt), [logs/phase10-task10-03-visual-bootstrap.txt](logs/phase10-task10-03-visual-bootstrap.txt), [logs/phase10-task10-03-visual-verify.txt](logs/phase10-task10-03-visual-verify.txt), [logs/phase10-task10-03-visual-verify-ee-enabled.txt](logs/phase10-task10-03-visual-verify-ee-enabled.txt)

## Leakage Allowlist Note

- Allowlist execution artifact: [logs/brand-leakage-check.txt](logs/brand-leakage-check.txt)
- The current allowlist is limited to technical disclosures and non-rendered compatibility references recorded in Task 10-02 of [README.md](README.md).
- No allowlisted entry is intended to restore primary browser-visible Onyx branding in the demo path.

## Source-Backed Browser Proof

- Accepted target: `http://127.0.0.1:3100`
- Launch context tied to the recorded commit: [logs/source-backed-3100-launch-context.txt](logs/source-backed-3100-launch-context.txt)
- Current-checkout dev-server log: [logs/current-checkout-dev-server-3100.log](logs/current-checkout-dev-server-3100.log)
- Process provenance: [logs/dev-server-3100-process.txt](logs/dev-server-3100-process.txt)
- Browser-observed title/favicon/copy: [logs/source-backed-browser-observations-3100.json](logs/source-backed-browser-observations-3100.json)

## Screenshot Index

- Full screenshot matrix index: [screenshot-index.md](screenshot-index.md)

## Confused-User Gate Packet

- Evidence link for reviewer handoff: [demo-kit.md](demo-kit.md)
- Reviewer handoff target: original stakeholder who raised the concern, or a substitute non-implementing product/design reviewer if that stakeholder is unavailable
- Reviewer assigned in this run: Nirmit
- Reviewer substitution status: original stakeholder response recorded in the Codex thread; no substitute reviewer needed
- Screenshot context: review the before/after comparison, favicon preview, light/dark app shell screenshots, trust-packet detail screenshots, and full screenshot index for commit `8a0659511` on `http://127.0.0.1:3100`
- Exact question to ask: `Does this still feel like Onyx with SkillLayer on top?`
- Answer: no
- Accepted answer values: `yes`, `no`, `unclear`, `unavailable`

## Current Status

- The manual confused-user gate is satisfied by the stakeholder answer `no`.
- Task 10-02 and Task 10-03 evidence are green, so Ralph Phase 10 can continue from this unblocked evidence packet.
