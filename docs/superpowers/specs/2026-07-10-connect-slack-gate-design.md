# Connect-Slack Gate for the Suggest Skills Floor

Date: 2026-07-10
Status: Approved

## Problem

Skill-suggestion discovery mines indexed Slack evidence exclusively
(`slack_skill_discovery.py`). A tenant with no Slack connector can click
"Suggest Skills" and gets a guaranteed-empty sweep: the floor shows
"Grounding in progress" for the full 15-minute client settle window
(`DETECTION_SETTLE_MS`), then silently gives up with an unchanged skeleton
floor. Observed in production (tenant with Google Drive only): reads as
"stuck forever". The floor never tells the user Slack is a prerequisite.

## Decision summary

- Gate strength: persistent banner on the floor AND the Suggest Skills
  button disabled while the tenant has no Slack connector. No modal.
- Predicate: at least one Slack connector row exists for the tenant
  (source = SLACK). Connector deletion removes the row, so row existence is
  the "active" predicate. Indexing progress / document counts are out of
  scope.
- Wiring: a `slack_connected: bool` field on the existing
  `GET /trust-packet/suggestions` response. No new route, no new hook.

## Backend

- `SuggestionFloor` (the `/trust-packet/suggestions` response model) gains
  `slack_connected: bool`.
- Computed in the endpoint handler in
  `backend/onyx/server/features/trust_packet/api.py`:
  `bool(fetch_connectors(db_session, sources=[DocumentSource.SLACK]))`
  (`fetch_connectors` already exists in `backend/onyx/db/connector.py`).
- Compose logic in `compose.py` stays pure; the flag is endpoint-level
  tenant state, not per-row state.
- No migration. No new route. RBAC unchanged (endpoint is already
  curator-or-admin).

## Frontend

- Add `slack_connected` to the suggestions response interface
  (`web/src/lib/trustPacket/suggestionFloor.interfaces.ts`) and pass it
  through `floorViewModel`.
- `SkilllayerFloor`: when `slack_connected === false`, render a
  `CandidateBanner` (warning tier) above the rows.
  - Title: "Connect Slack to get skill suggestions"
  - Body: "Suggestions are mined from your Slack workspace. Connect Slack
    and let it index, then run Suggest Skills."
  - CTA: "Connect Slack", routing to the Slack connector setup page at
    `/admin/connectors/slack` (the `admin/connectors/[connector]` route).
- `SkilllayerSkillsPage` (owns the Suggest Skills button and the detection
  POST): call the same suggestions SWR hook the floor uses (identical key,
  deduped by SWR - no extra request). While the flag is `false`:
  - Suggest Skills button disabled, tooltip "Connect Slack first".
  - Detection POST handler early-returns defensively.

## Fail-open

Flag missing, loading, or fetch error = treated as connected: no banner,
button enabled. The gate engages only on an explicit `false`. Mirrors the
existing GitHub connect gate (`useConnectGitHubGate.isKnownDisconnected`).
The Ingestion API connector (present on every tenant) never lifts the gate
because the predicate filters on source = SLACK.

## Testing

- Backend unit tests for the suggestions endpoint: `slack_connected` is
  `false` with no Slack connector row, `true` with one.
- FE `SkilllayerFloor.test.tsx`: banner renders when the flag is `false`;
  absent when `true` or missing.
- FE page test: button disabled and detection POST not fired when the flag
  is `false`; fail-open (enabled) when the flag is missing or the fetch
  errored.

## Out of scope (deliberate)

- Indexing-progress states ("Slack connected, still indexing").
- A GitHub-gate-style modal on click.
- A reusable `/trust-packet/slack/status` route + hook - add when a second
  consumer appears.
- The sibling UX defects found in the same debug: silent end-of-settle
  empty state, and PENDING_PR (no GitHub App install) rendering as
  grounding.
