---
status: done
title: Suggestions section on /app/skills (visible, actionable candidates)
phase: 22
---

## Objective

A reviewer on `/app/skills` sees a "Suggestions" section listing every mined
candidate — including below-threshold and failed ones — with confidence,
status pill, evidence count, and per-row actions (Generate / Retry /
Dismiss), and the "Suggest Skills" button requests a full sweep and
immediately reflects that detection is running. `/app/skills` remains a
reviewer surface only: no approval, import, runtime activation, sandbox
push, or execution affordances.

## Inputs

- Design: `docs/superpowers/specs/2026-06-12-robust-skill-suggestions-design.md`
  (section D is this task).
- Depends on tasks 20 (detection `mode` body) and 21 (candidates list +
  generate endpoints) — merged already when this task runs.
- `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx` — skills list page;
  "Suggest Skills" button at ~line 232, `handleSuggestSkills` at ~line 90.
- `web/src/sections/skilllayer/svc.ts` — SWR fetchers +
  `TRUST_PACKET_SWR_CONFIG` (15s `refreshInterval`); add the candidates list
  hook + generate/dismiss callers here.
- `web/src/lib/trustPacket/types.ts` — add the candidate list-item type
  mirroring the backend Pydantic model.
- `web/src/sections/skilllayer/StatusPill.tsx` + readiness mapping in
  `web/src/sections/skilllayer/status.ts` — reuse for candidate rows.
- Existing candidate detail page `/app/skills/candidates/[id]`
  (`SkilllayerCandidateDetail.tsx`) — rows link to it.
- Frontend ↔ backend in dev goes through `http://localhost:3000/api/...`.
- Brand guard: `cd web && npm run brand:leakage:check` must pass (protected
  surface); SkiLLLayer theme rules in `web/src/app/css/skilllayer-theme.css`.

## Done

- `/app/skills` renders a "Suggestions" section fed by
  `GET /api/trust-packet/candidates` (SWR with the shared 15s config):
  each row shows title, summary, confidence, StatusPill, evidence count,
  channel, and links to `/app/skills/candidates/[id]`.
- Row actions: **Generate** on `detected`/`drift_detected` rows (any
  confidence), **Retry** on `failed` rows (same generate endpoint), and
  **Dismiss** using the existing dismissal reason taxonomy. Actions
  optimistically revalidate the SWR caches.
- "Suggest Skills" button sends `{"mode":"full"}` to
  `POST /api/trust-packet/detection/run`, then calls `mutate()` on the
  candidates + skills keys and shows a scanning/in-progress toast.
- No approval/import/activation/execution affordances added anywhere.
- Jest component tests cover: section rendering from a mocked candidates
  payload (incl. failed + below-threshold rows visible), per-status action
  visibility, and button → full-mode request + mutate.
- `cd web && npm test`, `npm run types:check`, `npm run lint`, and
  `npm run brand:leakage:check` all pass.
