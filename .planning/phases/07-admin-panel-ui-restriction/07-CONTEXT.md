# Phase 7: Admin Panel UI Restriction - Context

**Gathered:** 2026-05-26
**Status:** Ready for planning
**Source:** User request plus Phase 7 research

<domain>
## Phase Boundary

The admin panel's default sidebar should hide every admin tab except:

- `Language Models`
- `Chat Preferences`
- `Existing Connectors`
- `Add Connector`
- `Index Settings`
- `Users & Requests`

The six allowed tabs must remain under their current existing sidebar sections. This is a UI-navigation visibility change, not an authorization or route-removal change.
</domain>

<decisions>
## Implementation Decisions

### Sidebar allowlist
- Implement the restriction by filtering the default admin sidebar item list after existing role, feature, settings, license, disabled, and error-state logic has built the items.
- The allowed route keys are `LLM_MODELS`, `CHAT_PREFERENCES`, `INDEXING_STATUS`, `ADD_CONNECTOR`, `INDEX_SETTINGS`, and `USERS`.
- Do not rebuild the sidebar with hardcoded JSX.

### Section preservation
- Preserve each allowed item's existing `section` value.
- `Language Models` and `Chat Preferences` stay in the unlabeled top section.
- `Existing Connectors`, `Add Connector`, and `Index Settings` stay under `Documents & Knowledge`.
- `Users & Requests` stays under `Permissions`.

### Users tab label
- The current route title is `Users & Requests`, but the current sidebar label is `Users`.
- For this phase, the visible sidebar tab should match the user's requested text: `Users & Requests`.

### Authorization boundary
- Hidden sidebar tabs are not an access-control boundary.
- Do not modify `requireAdminAuth`, Next middleware, backend permission checks, API authorization, or admin page route files for hidden pages.
- Direct URL access remains governed by existing admin auth behavior.

### Connector setup sidebar
- `/admin/connectors/[connector]` uses a custom connector setup sidebar and is out of scope.

### the agent's Discretion
- The executor may choose whether to keep the allowlist in `AdminSidebar.tsx` or extract a small local helper in the same file, as long as no new abstraction is introduced outside the sidebar module without a concrete test need.
</decisions>

<canonical_refs>
## Canonical References

### Frontend guidance
- `AGENTS.md` - project-wide rules, planning shape, and test guidance.
- `web/AGENTS.md` - frontend standards for admin/settings pages, Opal components, and strict TypeScript.

### Admin sidebar implementation
- `web/src/sections/sidebar/AdminSidebar.tsx` - default admin sidebar item construction, grouping, search, disabled section rendering, and final tab rendering.
- `web/src/lib/admin-routes.ts` - shared admin route metadata and sidebar labels.
- `web/src/layouts/admin/ClientLayout.tsx` - default admin sidebar versus custom connector sidebar boundary.
- `web/src/layouts/admin/Layout.tsx` - existing admin auth boundary.

### Verification references
- `web/tests/e2e/admin/admin_pages.spec.ts` - existing sidebar discovery and admin page smoke coverage pattern.
- `web/tests/e2e/admin/users/users.spec.ts` - users page title coverage.
- `web/tests/e2e/admin/llm_provider_setup.spec.ts` - language models route coverage.
- `web/tests/e2e/admin/index-settings/index_settings.spec.ts` - index settings route coverage.
</canonical_refs>

<specifics>
## Specific Ideas

- Prefer an allowlist of route paths derived from `ADMIN_ROUTES.*.path` values, not duplicated string literals.
- Name the allowlist `ALLOWED_ADMIN_SIDEBAR_PATHS` inside `web/src/sections/sidebar/AdminSidebar.tsx` so source verification can assert the implementation landed in the correct sidebar.
- Apply the allowlist before splitting items into enabled and disabled groups so hidden enterprise-only tabs do not appear as disabled items.
- Add a focused Playwright spec that reads sidebar `a[href^="/admin/"]` values and compares them to the six allowed hrefs.
- Assert hidden labels such as `Agents`, `Document Sets`, `Service Accounts`, `Groups`, `Plans & Billing`, `Usage Statistics`, `Web Search`, `Image Generation`, `Voice`, and `Code Interpreter` are not visible in the sidebar.
- Assert the section headers `Documents & Knowledge` and `Permissions` are present with the allowed hrefs below them.
- Treat local `localhost:3000` returning `502` as a verification blocker, not as plan failure.
- Post-execution gap observed on 2026-05-26: the focused test existed, but `AdminSidebar.tsx` still built the full admin item list and `ADMIN_ROUTES.USERS.sidebarLabel` was still `Users`; therefore browser-visible hidden tabs prove the phase was not implemented.
</specifics>

<deferred>
## Deferred Ideas

- Backend route authorization for hidden admin pages.
- Middleware redirects for hidden admin pages.
- Removing admin route metadata from `ADMIN_ROUTES`.
- Custom connector setup sidebar changes under `/admin/connectors/[connector]`.
- Broader admin IA redesign or role-specific navigation policies.
</deferred>

---

*Phase: 07-admin-panel-ui-restriction*
*Context gathered: 2026-05-26*
