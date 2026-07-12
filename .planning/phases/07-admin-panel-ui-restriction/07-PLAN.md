---
phase: 7
plan: 07-admin-panel-ui-restriction
type: execute
wave: 1
depends_on: []
files_modified:
  - web/src/sections/sidebar/AdminSidebar.tsx
  - web/src/lib/admin-routes.ts
  - web/tests/e2e/admin/admin_sidebar_visibility.spec.ts
revision: 2
autonomous: true
requirements:
  - ADMIN-UI-01
  - ADMIN-UI-02
  - ADMIN-UI-03
  - ADMIN-UI-04
  - ADMIN-UI-05
---

# Phase 7 Plan: Admin Panel UI Restriction

<objective>
Restrict the default admin sidebar to only the six requested tabs while preserving their existing sections and leaving route authorization unchanged.
</objective>

<must_haves>
- The default admin sidebar exposes exactly these hrefs: `/admin/configuration/language-models`, `/admin/configuration/chat-preferences`, `/admin/indexing/status`, `/admin/add-connector`, `/admin/configuration/index-settings`, and `/admin/users`.
- `Language Models` and `Chat Preferences` remain in the unlabeled top section.
- `Existing Connectors`, `Add Connector`, and `Index Settings` remain under `Documents & Knowledge`.
- `Users & Requests` remains under `Permissions`.
- Hidden default admin routes do not render as enabled or disabled sidebar tabs.
- No backend, middleware, or admin route authorization behavior changes.
</must_haves>

<information_architecture>
## Admin Sidebar Information Architecture

This phase changes navigation discovery, not page authorization. The admin's
first scan should show a reduced, stable default sidebar:

1. Search field.
2. Core configuration: `Language Models`, then `Chat Preferences`.
3. Documents & Knowledge: `Existing Connectors`, `Add Connector`, `Index Settings`.
4. Permissions: `Users & Requests`.
5. Existing footer actions such as `Exit Admin Panel` and account controls.

If only three navigation concepts can be visible, they are:

1. Model/chat configuration.
2. Connector/index management.
3. User/request management.

ASCII structure:

```text
Admin Panel
├─ Search
├─ Language Models
├─ Chat Preferences
├─ Documents & Knowledge
│  ├─ Existing Connectors
│  ├─ Add Connector
│  └─ Index Settings
├─ Permissions
│  └─ Users & Requests
└─ Footer
   ├─ Exit Admin Panel
   └─ Account controls
```

Direct navigation to a hidden admin route, for example `/admin/agents`, must
continue to load according to existing admin auth behavior. The hidden route
does not become selected in the sidebar, and the reduced sidebar remains the
stable wayfinding surface. This is acceptable because the product request is
to hide discovery of the default admin routes, not to remove or redirect those
pages.
</information_architecture>

<interaction_states>
## Admin Sidebar Interaction States

The sidebar restriction must preserve the existing shell behavior while making
the reduced navigation set predictable. State specs describe what the admin
sees, not backend internals.

| Feature | Loading | Empty | Error | Success | Partial |
| --- | --- | --- | --- | --- | --- |
| Initial admin sidebar render | Existing sidebar shell remains stable while settings, license, and user role data resolve. Do not flash hidden tabs during loading. | Not applicable; the allowed route list is static. | Existing page-level or provider error behavior remains unchanged. Do not add sidebar-specific error banners. | Search field, six allowed links, existing footer actions, and account controls render. | If settings or license data is still resolving, show only allowed links that existing role/settings logic has already admitted; never show hidden disabled routes. |
| Sidebar search | Search input remains available in the header. Search filters only the six allowed links. | A hidden-route query such as `Agents` or `Web Search` shows no matching sidebar tabs and must not reveal hidden routes as disabled results. | Existing input behavior remains unchanged; no new search error state. | Matching allowed links remain in their original sections. Section labels continue to reflect visible matches. | A query that matches only one allowed link keeps that link in its existing section context where applicable. |
| Folded sidebar search | Folded search icon remains visible. Activating it unfolds the sidebar and focuses the search input. | If the search query has no allowed matches, the sidebar shows no admin tab matches and keeps footer/account controls available. | Existing folded-sidebar behavior remains unchanged. | The admin can unfold, search, and select from the six allowed links. | If the sidebar is folded on a directly opened hidden route, unfolding still shows the reduced default nav with no selected hidden item. |
| Direct hidden-route visit | Existing admin page loading behavior remains unchanged. | The hidden route does not appear in the sidebar and does not create a temporary nav item. | Existing route authorization and page error behavior remain unchanged. | The hidden page can load for authorized admins, while the sidebar remains reduced and no hidden tab is selected. | If the current hidden page depends on enterprise/settings data, the page handles that dependency; the sidebar still does not reveal hidden disabled tabs. |
| Users label | Existing route/page loading behavior remains unchanged. | Not applicable. | Existing users page error behavior remains unchanged. | `/admin/users` appears as `Users & Requests` under `Permissions`. | The route path and page title remain unchanged even if the sidebar label is the only metadata being inspected. |

Empty states must be quiet and non-promotional. Do not add explanatory copy like
`No items found` to this phase unless the existing sidebar search component
already provides it. The important empty-state rule is that hidden admin routes
stay hidden even when searched.
</interaction_states>

<user_journey>
## Admin Journey And Trust Arc

The reduced admin sidebar should make the default admin panel feel calmer and
more task-focused without implying that hidden routes were removed or secured.

| Step | User does | User feels | Plan specifies |
| --- | --- | --- | --- |
| 1 | Opens `/admin/configuration/language-models`. | Oriented: the first scan shows model/chat setup, connector/index work, and users. | Six allowed links render in stable existing sections. Hidden routes are absent from enabled and disabled groups. |
| 2 | Scans for common setup work. | Less distracted: advanced or enterprise-only routes no longer compete for attention. | Keep `Language Models` and `Chat Preferences` first; keep document/index work grouped; keep users under permissions. |
| 3 | Searches for a hidden route such as `Agents`. | Clear but not overexplained: no visible sidebar match appears. | Sidebar search filters only the allowed route set and does not reveal hidden routes as disabled matches. |
| 4 | Opens `/admin/agents` directly from a bookmark or old link. | Not blocked: route behavior is unchanged, but the reduced sidebar does not claim the page is part of default navigation. | Direct hidden-route access remains governed by existing auth; no hidden sidebar tab is selected or temporarily created. |
| 5 | Returns to one of the six visible tabs. | Trust restored: the default admin panel has a small, predictable navigation set. | Clicking any visible sidebar tab returns to the stable six-tab navigation hierarchy. |

Time-horizon design:

- First 5 seconds: the admin understands the default admin panel has a smaller,
  intentional navigation set.
- First 5 minutes: search and direct links do not leak hidden route discovery.
- Long-term: the UI restriction is trusted as navigation simplification, not
  mistaken for a security or authorization boundary.
</user_journey>

<design_system_alignment>
## Design System Alignment

This phase must reuse the existing Onyx admin shell and sidebar vocabulary.
Do not introduce a custom six-tab sidebar, new visual tokens, or one-off
navigation components.

Reuse these existing surfaces:

- `SidebarLayouts.Root`, `SidebarLayouts.Header`, `SidebarLayouts.Body`, and
  `SidebarLayouts.Footer` from `web/src/layouts/sidebar-layouts.tsx`.
- `SidebarTab`, `Divider`, and existing Opal icons already used by the admin
  sidebar.
- `SidebarSection` for section headings such as `Documents & Knowledge` and
  `Permissions`.
- `ADMIN_ROUTES` from `web/src/lib/admin-routes.ts` as the route metadata source
  of truth for path, title, icon, and sidebar label.
- Existing `buildItems(...)`, feature gating, role gating, disabled state, error
  state, and search filtering behavior, with the allowlist applied at the item
  list boundary before grouping and rendering.

Do not add:

- Hardcoded JSX that renders exactly six tabs independent of `ADMIN_ROUTES`.
- New sidebar colors, spacing, border radius, typography, or icons.
- New approval/security copy in the sidebar.
- New cards, banners, hero treatments, or dashboard widgets.
</design_system_alignment>

<responsive_accessibility>
## Responsive And Accessibility Requirements

This phase is a no-regression change for the existing admin sidebar interaction
model. Do not introduce a new mobile or tablet navigation pattern.

Responsive and folded-sidebar behavior:

- Folded sidebar behavior remains unchanged: the search icon is visible, and
  activating it unfolds the sidebar and focuses the search input.
- The reduced six-link set is the only admin navigation set in both folded and
  expanded sidebar states.
- Existing footer actions remain reachable after the link list is reduced.
- Full phone/tablet redesign remains out of scope for this phase.

Keyboard behavior:

- Keyboard tab order follows the visible DOM order: search, the six allowed
  admin links, footer actions, then account controls.
- Hidden routes are not keyboard-focusable from the sidebar.
- `Enter` or `Space` on folded search continues to unfold and focus the search
  input through the existing sidebar behavior.
- Do not add custom key handlers unless required by existing components.

Screen-reader behavior:

- Every visible sidebar link keeps a stable accessible name matching the visible
  label, including `Users & Requests`.
- Hidden routes are not exposed as disabled links or offscreen sidebar content.
- Existing `SidebarTab` selected-state semantics remain unchanged for visible
  links.
- Direct hidden-route pages must not create a fake selected sidebar item or a
  screen-reader-only hidden-route tab.

Contrast and touch targets:

- Do not change colors, type scale, spacing, or touch target sizing in this
  phase.
- Existing sidebar components remain responsible for contrast, focus rings, and
  pointer/touch target behavior.
</responsive_accessibility>

<threat_model>
## UI-Only Restriction Threat Model

**Threat:** The implementation is mistaken for a security boundary.
**Mitigation:** Keep changes in sidebar rendering and tests; do not change `requireAdminAuth`, middleware, backend API permission code, or hidden page route files.

**Threat:** Hidden enterprise-only routes still appear in the disabled sidebar group.
**Mitigation:** Filter the built item list before splitting into enabled and disabled groups.

**Threat:** Route metadata changes break page headers or route consumers.
**Mitigation:** Preserve `ADMIN_ROUTES` entries and only update `USERS.sidebarLabel` to match the requested visible tab text.
</threat_model>

<post_execution_gap>
## 2026-05-26 Gap Update

An execution attempt left the default admin sidebar unchanged: `AdminSidebar.tsx` still builds the full route list, and `ADMIN_ROUTES.USERS.sidebarLabel` is still `Users`. A focused Playwright spec exists, but the source implementation did not land in the actual default admin sidebar. Changes to `web/src/sections/sidebar/AppSidebar.tsx` do not satisfy this phase because the reported bug is in the `/admin/*` default sidebar rendered by `AdminSidebar.tsx`.

This revision adds source gates: the phase cannot be marked complete unless `AdminSidebar.tsx` contains `ALLOWED_ADMIN_SIDEBAR_PATHS`, `admin-routes.ts` contains `sidebarLabel: "Users & Requests"`, and browser/Playwright verification confirms hidden admin tabs are absent.
</post_execution_gap>

<tasks>
<task id="07-01" type="execute">
<title>Add focused sidebar visibility coverage</title>
<files>
- web/tests/e2e/admin/admin_sidebar_visibility.spec.ts
</files>
<read_first>
- web/tests/e2e/admin/admin_pages.spec.ts
- web/tests/e2e/admin/users/users.spec.ts
- web/playwright.config.ts
- web/src/sections/sidebar/AdminSidebar.tsx
- web/src/lib/admin-routes.ts
</read_first>
<action>
Create `web/tests/e2e/admin/admin_sidebar_visibility.spec.ts`. Use `test.use({ storageState: "admin_auth.json" })`. Navigate to `/admin/configuration/language-models`. Scope assertions to the default sidebar container selected with `[class*="group/SidebarWrapper"]`. Assert the sidebar admin href set exactly equals:
`/admin/configuration/language-models`, `/admin/configuration/chat-preferences`, `/admin/indexing/status`, `/admin/add-connector`, `/admin/configuration/index-settings`, `/admin/users`.
Assert hidden labels `Web Search`, `Image Generation`, `Voice`, `Code Interpreter`, `Agents`, `MCP Actions`, `OpenAPI Actions`, `Document Sets`, `Service Accounts`, `Groups`, `SCIM`, `Plans & Billing`, `Spending Limits`, `Appearance & Theming`, `Usage Statistics`, and `Query History` are not visible inside the sidebar. Build a link-to-section map from sidebar DOM order by walking each rendered `SidebarSection` heading and its following links. Assert `/admin/configuration/language-models` and `/admin/configuration/chat-preferences` map to an empty/null section or appear before the first rendered `SidebarSection` heading. Assert `/admin/indexing/status`, `/admin/add-connector`, and `/admin/configuration/index-settings` map to `Documents & Knowledge`; assert `/admin/users` maps to `Permissions`; assert the users link text is `Users & Requests`. Add a direct-route check that navigates to `/admin/agents` as admin and asserts the route is not newly redirected or authorization-blocked; this proves hidden-sidebar behavior is UI-only.
Add focused design-state assertions: search for a hidden route label such as `Agents` and assert no hidden sidebar result appears; clear the query and assert an allowed route such as `Language Models` remains searchable; assert the `/admin/users` link has accessible name `Users & Requests`; use keyboard navigation to verify hidden routes are not focusable from the sidebar while visible links remain reachable in DOM order.
</action>
<acceptance_criteria>
- `web/tests/e2e/admin/admin_sidebar_visibility.spec.ts` exists.
- The spec contains all six allowed href strings.
- The spec contains at least one negative assertion for a hidden enabled route and one hidden disabled route.
- The spec asserts `Users & Requests` for the `/admin/users` sidebar link.
- The spec contains a section mapping assertion, not only loose text presence.
- The spec asserts the two top-section hrefs are before the first section heading or map to an empty/null section.
- The spec directly visits `/admin/agents` and asserts existing admin route access is unchanged.
- The spec asserts sidebar search filters only the six allowed links and never reveals hidden routes as disabled or enabled matches.
- The spec asserts visible sidebar links expose accessible names matching their visible labels.
- The spec includes a focused keyboard reachability check for visible sidebar links and confirms hidden routes are not sidebar-focusable.
- The spec does not use snapshot updates or broad visual baselines.
</acceptance_criteria>
<done>
- Focused Playwright coverage exists for ADMIN-UI-01 through ADMIN-UI-05.
- The test file type-checks; final behavioral pass is gated in task 07-04 after implementation.
</done>
<verify>
cd web && npm run types:check
</verify>
</task>

<task id="07-02" type="execute">
<title>Filter the default admin sidebar to the allowed route set</title>
<files>
- web/src/sections/sidebar/AdminSidebar.tsx
</files>
<read_first>
- web/src/sections/sidebar/AdminSidebar.tsx
- web/src/lib/admin-routes.ts
- .planning/phases/07-admin-panel-ui-restriction/07-CONTEXT.md
- .planning/phases/07-admin-panel-ui-restriction/07-RESEARCH.md
</read_first>
<action>
In `web/src/sections/sidebar/AdminSidebar.tsx`, add `const ALLOWED_ADMIN_SIDEBAR_PATHS = new Set<string>(...)` derived from `ADMIN_ROUTES.LLM_MODELS.path`, `ADMIN_ROUTES.CHAT_PREFERENCES.path`, `ADMIN_ROUTES.INDEXING_STATUS.path`, `ADMIN_ROUTES.ADD_CONNECTOR.path`, `ADMIN_ROUTES.INDEX_SETTINGS.path`, and `ADMIN_ROUTES.USERS.path`. Apply it immediately after `buildItems(...)` returns and before `useFilter(...)`, `enabled`, `disabled`, and `groupBySection(...)` are computed. Preserve the existing `buildItems` logic, item `section`, `disabled`, and `error` fields. Do not render a hardcoded six-tab sidebar. Do not edit `ClientLayout`, `Layout`, `AppSidebar.tsx`, middleware, backend auth, or admin page route files.
</action>
<acceptance_criteria>
- `AdminSidebar.tsx` still calls `buildItems(...)` with the existing role/settings/license arguments.
- `AdminSidebar.tsx` contains the exact constant name `ALLOWED_ADMIN_SIDEBAR_PATHS`.
- The built sidebar items are filtered against the six allowed `ADMIN_ROUTES.*.path` values before `useFilter(...)`.
- Hidden routes cannot reach either `enabledGroups` or `disabledGroups`.
- No direct route authorization, middleware, backend API, `AppSidebar.tsx`, or page component files are modified for hidden routes.
</acceptance_criteria>
<done>
- The sidebar item allowlist is implemented at the item-list boundary.
- The default sidebar continues to use existing grouping and search behavior over the filtered list.
- `rg -n "ALLOWED_ADMIN_SIDEBAR_PATHS" web/src/sections/sidebar/AdminSidebar.tsx` exits 0.
</done>
<verify>
rg -n "ALLOWED_ADMIN_SIDEBAR_PATHS" web/src/sections/sidebar/AdminSidebar.tsx && cd web && npm run types:check
</verify>
</task>

<task id="07-03" type="execute">
<title>Rename the visible users sidebar tab</title>
<files>
- web/src/lib/admin-routes.ts
</files>
<read_first>
- web/src/lib/admin-routes.ts
- web/src/refresh-pages/admin/UsersPage/index.tsx
- web/tests/e2e/admin/users/users.spec.ts
- web/tests/e2e/admin/admin_sidebar_visibility.spec.ts
</read_first>
<action>
Change only `ADMIN_ROUTES.USERS.sidebarLabel` from `Users` to `Users & Requests`. Do not change `ADMIN_ROUTES.USERS.path`, `ADMIN_ROUTES.USERS.title`, users page routing, users page content, or users API behavior.
</action>
<acceptance_criteria>
- `web/src/lib/admin-routes.ts` has `ADMIN_ROUTES.USERS.sidebarLabel: "Users & Requests"`.
- `ADMIN_ROUTES.USERS.path` remains `/admin/users`.
- The users page title remains `Users & Requests`.
- No other admin route sidebar labels are renamed.
</acceptance_criteria>
<done>
- The visible sidebar label for `/admin/users` is `Users & Requests`.
- No route path or page behavior changed with the label update.
- `rg -n 'sidebarLabel: "Users & Requests"' web/src/lib/admin-routes.ts` exits 0.
</done>
<verify>
rg -n 'sidebarLabel: "Users & Requests"' web/src/lib/admin-routes.ts && cd web && npm run types:check
</verify>
</task>

<task id="07-04" type="execute">
<title>Run final frontend verification</title>
<files>
- web/src/sections/sidebar/AdminSidebar.tsx
- web/src/lib/admin-routes.ts
- web/tests/e2e/admin/admin_sidebar_visibility.spec.ts
</files>
<read_first>
- web/package.json
- web/playwright.config.ts
- web/tests/e2e/admin/admin_sidebar_visibility.spec.ts
- web/tests/e2e/admin/admin_pages.spec.ts
</read_first>
<action>
Run the final frontend checks for the phase. First run the source gates: `rg -n "ALLOWED_ADMIN_SIDEBAR_PATHS" web/src/sections/sidebar/AdminSidebar.tsx` and `rg -n 'sidebarLabel: "Users & Requests"' web/src/lib/admin-routes.ts`. If either source gate fails, stop; the phase is incomplete even if the test file exists. Then run `cd web && npm run types:check`, `cd web && npm run lint`, `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin`, and `cd web && npx playwright test tests/e2e/admin/admin_pages.spec.ts --project=admin`. If `localhost:3000` returns `502 Bad Gateway` or the local stack is not serving the current checkout, record that as an environment blocker with the exact command/output instead of weakening the plan or changing unrelated infrastructure.
</action>
<acceptance_criteria>
- Source gate for `ALLOWED_ADMIN_SIDEBAR_PATHS` exits 0.
- Source gate for `sidebarLabel: "Users & Requests"` exits 0.
- TypeScript exits 0.
- Lint exits 0, or any failures are unrelated pre-existing failures explicitly recorded.
- Focused sidebar Playwright spec exits 0 against a healthy local stack.
- Existing `admin_pages.spec.ts` exits 0 against a healthy local stack, or a local-stack health blocker is recorded.
- A manual/browser screenshot of `/admin/configuration/language-models` does not show hidden tabs such as `Web Search`, `Image Generation`, `Voice`, `Code Interpreter`, `Agents`, `MCP Actions`, `OpenAPI Actions`, `Document Sets`, `Service Accounts`, `Slack Integration`, or `Discord Integration`.
- Focused sidebar verification confirms hidden-route search produces no sidebar results, allowed-route search still works, visible links have accessible names, and hidden routes are not keyboard-focusable from the sidebar.
</acceptance_criteria>
<done>
- Final static and browser verification is green, or the exact local-stack blocker is documented.
- No unrelated dirty worktree files are modified or reverted.
- The final report names the source gate results; a visible sidebar screenshot with hidden tabs still present is a failure, not a warning.
</done>
<verify>
rg -n "ALLOWED_ADMIN_SIDEBAR_PATHS" web/src/sections/sidebar/AdminSidebar.tsx && rg -n 'sidebarLabel: "Users & Requests"' web/src/lib/admin-routes.ts && cd web && npm run types:check && npm run lint && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin && npx playwright test tests/e2e/admin/admin_pages.spec.ts --project=admin
</verify>
</task>
</tasks>

<verification>
1. Static checks: `cd web && npm run types:check` and `cd web && npm run lint`.
2. Focused behavior: `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin`.
3. Regression smoke: `cd web && npx playwright test tests/e2e/admin/admin_pages.spec.ts --project=admin`.
4. Manual browser smoke if Playwright is unavailable: log in as `admin_user@example.com`, open `/admin/configuration/language-models`, confirm only the six allowed sidebar links render, confirm hidden routes do not appear in search, and confirm direct navigation to a hidden admin route still uses existing auth behavior.
</verification>

<success_criteria>
- The admin sidebar item set and visible labels match the six-tab request exactly.
- Existing section placement is preserved.
- The implementation is limited to sidebar visibility and the `Users & Requests` visible label.
- Source gates prove the implementation landed in `AdminSidebar.tsx` and `admin-routes.ts`, not only in tests or unrelated sidebars.
- Verification results or environment blockers are recorded before marking the phase complete.
</success_criteria>

## What Already Exists

- `DESIGN.md` exists and defines a quiet, desktop-first reviewer/admin workspace direction. This phase aligns with it by reusing the existing admin shell and avoiding new visual patterns.
- `web/AGENTS.md` exists and directs new frontend work toward Opal and existing layout primitives.
- `web/src/sections/sidebar/AdminSidebar.tsx` already owns the default admin sidebar item construction, grouping, search, folded behavior, and rendering.
- `web/src/lib/admin-routes.ts` already owns route metadata for admin path, icon, title, and sidebar label.
- `web/tests/e2e/admin/admin_sidebar_visibility.spec.ts` already covers the six-link restriction, section placement, hidden-label absence, users label, and direct hidden-route access.

## NOT In Scope

- Backend, middleware, or direct route authorization changes. This is a navigation discovery change, not a security boundary.
- A new sidebar visual design, new tokens, new icons, new colors, or a custom hardcoded six-tab sidebar.
- A full phone/tablet admin navigation redesign.
- A full screen-reader, touch-target, or focus-ring audit across all admin pages.
- Connector creation step navigation under `/admin/connectors/[connector]`, unless a later product request targets that custom sidebar separately.
- Approval, import, sandbox push, or runtime activation behavior.

## Implementation Tasks

Synthesized from this review's findings. Each task derives from a specific
finding above. Run with Claude Code or Codex; checkbox as you ship.

- [ ] **T1 (P2, human: ~45min / CC: ~10min)** — `web/tests/e2e/admin/admin_sidebar_visibility.spec.ts` — Add design-state assertions for reduced admin sidebar behavior
  - Surfaced by: Pass 7 — accepted decision 7A requires hidden-route search, allowed-route search, accessible names, and keyboard reachability to be verified instead of only documented.
  - Files: `web/tests/e2e/admin/admin_sidebar_visibility.spec.ts`
  - Verify: `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin`

_No new tasks from AI Slop Risk._
_No new tasks from TODO review; broader sidebar accessibility audit was explicitly skipped as not valuable enough for this phase._

## GSTACK REVIEW REPORT

| Review | Trigger | Why | Runs | Status | Findings |
|--------|---------|-----|------|--------|----------|
| CEO Review | `/plan-ceo-review` | Scope & strategy | 3 | issues_open | mode: SELECTIVE_EXPANSION, 0 critical gaps, 4 unresolved |
| Codex Review | `/codex review` | Independent 2nd opinion | 0 | - | - |
| Eng Review | `/plan-eng-review` | Architecture & tests (required) | 7 | issues_open | 9 issues, 7 critical gaps, 8 unresolved |
| Design Review | `/plan-design-review` | UI/UX gaps | 6 | clean | score: 6/10 -> 9/10, 6 decisions |
| DX Review | `/plan-devex-review` | Developer experience gaps | 3 | issues_open | score: 5.9/10 -> 8.3/10, TTHW: blocked -> <5min queued / <15min PR |

- **UNRESOLVED:** 18 unresolved decisions across latest CEO, Eng, Design, and DX review entries.
- **VERDICT:** Design Review cleared on current HEAD. Eng Review is still required before shipping because the latest Eng Review entry is open and predates current HEAD by 14 commits.
