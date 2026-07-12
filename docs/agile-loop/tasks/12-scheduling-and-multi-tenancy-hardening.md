---
status: done
title: Scheduling and Multi-Tenancy Hardening
phase: 12
---

## Objective

Detection runs automatically every hour for each active tenant via Celery beat
(`DynamicTenantScheduler`), with per-tenant Celery task isolation enforced so
that no cross-tenant evidence or candidate data can leak. A detection run for
Tenant A cannot read, write, or leak any evidence or candidates belonging to
Tenant B.

## Non-goals

- Do not change the detection or clustering logic — that is Phase 11.
- Do not add the auto-PR creation step to the scheduled run yet — that is Phase 13.
- Do not add a new scheduler if `DynamicTenantScheduler` already covers per-tenant Celery beat.

## Inputs

- `.planning/ROADMAP.md` — "Phase 12: Scheduling and Multi-Tenancy Hardening" section.
- Phase 11 detection pipeline (queue task 11; must be merged first).
- Existing `DynamicTenantScheduler` (per-tenant Celery beat infrastructure).
- Onyx multi-tenancy context helpers (`get_session_with_current_tenant()`).
- Requirements: SCHED-01, SCHED-02 in `.planning/REQUIREMENTS.md`.

## Done

1. Each active tenant's detection task is enqueued by `DynamicTenantScheduler`
   on an hourly schedule without manual intervention.
2. A Celery task running for Tenant A can only read and write candidates scoped
   to Tenant A — cross-tenant reads return empty results, not another tenant's
   data (proven by tests).
3. Every enqueue call includes `expires=`; tasks that exceed their internal
   deadline abort cleanly and log the timeout.
4. After an hourly cycle, new candidates from indexed evidence are visible in
   the candidate store under the correct tenant.
5. All new tasks use `@shared_task`; no raw Celery task classes.
