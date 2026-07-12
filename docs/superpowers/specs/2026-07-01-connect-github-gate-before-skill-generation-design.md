# Connect-GitHub soft gate before skill generation

**Date:** 2026-07-01
**Status:** Approved — ready for implementation plan
**Scope:** Frontend only (`web/`). No backend, DB, or API changes.

## Problem

Today both skill-generation triggers run with no GitHub check:

- **Suggest Skills** — `POST /api/trust-packet/detection/run` (a multi-minute detection sweep + LLM cost).
- **Generate** (single candidate → trust packet) — `POST /api/trust-packet/candidates/{id}/generate`.

GitHub is only required _later_, at publish time (auto-PR opens a PR into the tenant's connected
repo). A user with no `GitHubInstall` row can generate skills they can never publish — a dead-end
that burns a detection sweep and LLM tokens and ends in a gated/unpublishable state.

This feature pulls the GitHub requirement forward: when GitHub is **not** connected, prompt the
user to connect **before** the generation runs.

## Decisions (locked)

1. **Soft gate, not hard block.** Generation is never forbidden. The prompt is a nudge with a
   **"Generate anyway"** escape hatch. Because generation is always allowed, **the backend is
   untouched** — no new endpoints, no rejection, no typed error. The gate is purely frontend UX.
2. **Modal intercept, routing to the existing connect panel.** When a disconnected user clicks a
   trigger, a modal intercepts the click. Its primary action routes to the existing
   `/admin/skills/github` panel (`GitHubConnectPanel`), which already owns install, the 7 callback
   outcomes, reconnect banners, status, and admin-gating. The modal stays "dumb" — it only routes.

## Existing infrastructure reused (no new backend/API)

| Piece                                             | Location                                                                                                       | Role in this feature                                                                              |
| ------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| `useGitHubConnectStatus()`                        | `web/src/lib/trustPacket/githubConnect.ts:38`                                                                  | SWR hook → `{ connected, account_login, target_repo, publish_state }`. Source of "is connected?". |
| `GET /api/trust-packet/github/status`             | `install_api.py:162` (`current_user`)                                                                          | Backing endpoint for the hook. Already exists.                                                    |
| `GitHubConnectPanel` @ `/admin/skills/github`     | `web/src/sections/skilllayer/GitHubConnectPanel.tsx`, `web/src/app/admin/skills/github/page.tsx`               | Route target of "Connect GitHub". Owns the full connect UX + permissions.                         |
| `ConfirmationModalLayout`                         | `@/refresh-components/layouts/ConfirmationModalLayout` — **already imported** by `SkilllayerSkillsPage.tsx:10` | The modal shell for the gate dialog. No new modal primitive.                                      |
| `handleSuggestSkills` / `handleGenerateCandidate` | `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx:185` / `:247`                                            | The two funnels the gate wraps.                                                                   |

## Behavior

- **Connected** (`status.connected === true`) → trigger fires immediately, no modal. Unchanged UX.
- **Disconnected** (`status.connected === false`) → modal intercepts:
  > **Connect GitHub to publish your skills**
  > Skills you generate open a pull request into your connected GitHub repo. Connect GitHub so the
  > skill can be published once it's ready.
  >
  > **[Connect GitHub]** (primary) → routes to `/admin/skills/github`
  > **[Generate anyway]** (secondary) → runs the original action
- **Status still loading** (`status === undefined`, no error) → **fail-open**: the action proceeds.
  We only block on a _known_ disconnected state, so a slow status fetch never blocks a connected
  user. Worst case: one missed nudge.
- **Re-prompt cadence:** the modal appears on every trigger while disconnected. Once connected it
  never appears. No dismissal-memory / persistence in v1.

## Architecture — one shared gate

A single hook centralizes the gate so both funnels (and any future trigger) share identical logic.

### `useConnectGitHubGate()` — new hook

`web/src/hooks/useConnectGitHubGate.ts` (hook-per-file, per `web/CLAUDE.md §6`).

Wraps `useGitHubConnectStatus()`. Returns:

- `isKnownDisconnected: boolean` — `status?.connected === false` (loading/error → `false`, i.e.
  fail-open).
- `requestGate(onProceed: () => void): void` — stashes `onProceed` and opens the modal.
- `modalState` — `{ open, onConnect, onProceed, onClose }` for the page to render the modal.
  - `onConnect` → `router.push("/admin/skills/github")` (Next `useRouter` from `next/navigation`),
    then closes the modal.
  - `onProceed` → closes the modal and calls the stashed `onProceed`.

### Wiring in `SkilllayerSkillsPage.tsx`

The two funnels gate themselves at their top via a `bypassGate` param, so **all existing call
sites stay unchanged** (e.g. the two `handleGenerateCandidate` call sites at lines 465/468, and
the picker's "Save & suggest skills" → `handleSaveBusinessTypes` → `handleSuggestSkills` chain):

```ts
async function handleSuggestSkills(
  businessTypes: BusinessType[],
  bypassGate = false,
): Promise<void> {
  if (businessTypes.length === 0) return;
  if (!bypassGate && isKnownDisconnected) {
    requestGate(() => void handleSuggestSkills(businessTypes, true));
    return;
  }
  // ...existing body unchanged...
}

async function handleGenerateCandidate(
  candidateId: string,
  bypassGate = false,
): Promise<void> {
  if (!bypassGate && isKnownDisconnected) {
    requestGate(() => void handleGenerateCandidate(candidateId, true));
    return;
  }
  // ...existing body unchanged...
}
```

The page renders one `ConfirmationModalLayout` driven by `modalState`. `Connect GitHub` is the
confirm action; `Generate anyway` is the secondary/cancel action re-labeled.

**Note on the suggest chain:** `handleSaveBusinessTypes` persists the business type (admin-only,
harmless) and _then_ calls `handleSuggestSkills`. Gating at the top of `handleSuggestSkills` means
the cheap persist may complete before the modal appears; only the expensive sweep is gated. This is
intentional and correct — persisting a business type has no GitHub dependency.

## Connect-state semantics (explicit)

- **Gate on `connected` only.** A connected-but-broken `publish_state`
  (`app_uninstalled` / `permission_denied` / `repo_moved`) is **out of scope** — the existing
  reconnect banner on the panel/floor already surfaces it. This gate is strictly connected vs not.
- **Curator vs admin edge (accepted for v1):** generation is `current_curator_or_admin_user`, but
  GitHub _install_ is `FULL_ADMIN_PANEL_ACCESS` (admin-only). A non-admin curator who clicks
  "Connect GitHub" lands on the panel, which shows its own "ask an admin" gated state. The modal
  stays dumb; the panel owns permission messaging. No capability check in the modal.

## Out of scope (YAGNI)

- Any backend / API / DB change.
- Hard blocking or backend rejection.
- `publish_state` health-gating.
- "Generate anyway" telemetry / analytics.
- Per-session or persisted dismissal memory.
- Adapting the modal CTA per role (curator vs admin) — the panel handles it.

## Testing

Jest (`cd web && npm test`), colocated with existing `SkilllayerSkillsPage.test.tsx`:

- **Hook** (`useConnectGitHubGate.test.ts`):
  - `connected === true` → `isKnownDisconnected === false`.
  - `connected === false` → `isKnownDisconnected === true`.
  - `status === undefined` (loading) → `isKnownDisconnected === false` (fail-open).
  - `requestGate(fn)` opens the modal and stashes `fn`; `onProceed` runs `fn` and closes;
    `onConnect` calls `router.push("/admin/skills/github")` and closes.
- **Page** (extend `SkilllayerSkillsPage.test.tsx`):
  - Disconnected + click Suggest Skills → detection NOT called, modal shown.
  - Disconnected + Generate anyway → `runTrustPacketDetection` / `generateCandidate` called once.
  - Disconnected + Connect GitHub → routed to `/admin/skills/github`, detection NOT called.
  - Connected → trigger fires immediately, no modal.

## Guards / conventions

- **Brand leakage:** `/app/skills` is protected chrome → **must** run
  `cd web && npm run brand:leakage:check` before commit (per repo `CLAUDE.md`).
- **Formatter is oxfmt** (not prettier): expect whole-file reformat churn on touched files; commit
  it. Do not run `npx prettier`.
- **Component standards** (`web/CLAUDE.md`): Opal `Button`/`Text`, custom color classes only, no
  `dark:`, absolute `@/` imports, regular functions for components, hook-per-file.
- Types: `cd web && npm run types:check`. Lint: `cd web && npm run lint`.

## Files

| Action   | Path                                                                                    |
| -------- | --------------------------------------------------------------------------------------- |
| **new**  | `web/src/hooks/useConnectGitHubGate.ts`                                                 |
| **new**  | `web/src/hooks/useConnectGitHubGate.test.ts`                                            |
| **edit** | `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx` (gate two funnels, render modal) |
| **edit** | `web/src/sections/skilllayer/SkilllayerSkillsPage.test.tsx` (gate cases)                |

Optional: a thin `ConnectGitHubGateModal.tsx` wrapper around `ConfirmationModalLayout` if the
inline JSX in the page grows awkward; otherwise render `ConfirmationModalLayout` directly.
