# Phase 7: Admin Panel UI Restriction - Research

**Researched:** 2026-05-26 [VERIFIED: system date]
**Domain:** Next.js admin sidebar navigation visibility [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:50]
**Confidence:** HIGH [VERIFIED: codebase inspection]

## User Constraints

- This phase is planning/research only; application code must not be edited during research. [VERIFIED: user prompt]
- If an artifact is written, the only artifact path is `.planning/phases/07-admin-panel-ui-restriction/07-RESEARCH.md`. [VERIFIED: user prompt]
- The requested change is UI navigation visibility, not backend route authorization, unless frontend code evidence proves a guard must change. [VERIFIED: user prompt]
- The only admin sidebar tabs that should remain visible are `Language Models`, `Chat Preferences`, `Existing Connectors`, `Add Connector`, `Index Settings`, and `Users & Requests`. [VERIFIED: user prompt]
- The six remaining tabs must stay under their current existing sidebar sections. [VERIFIED: user prompt]
- The research must include exact route keys and paths, likely implementation files, test targets, risks, and recommended verification. [VERIFIED: user prompt]

## Summary

The narrow implementation surface is `web/src/sections/sidebar/AdminSidebar.tsx`, where `buildItems` constructs the default admin sidebar item list and assigns each item to a section before grouping and rendering. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:50] The shared route catalog is `web/src/lib/admin-routes.ts`, but it is used by page headers and other admin pages, so the planner should not remove route entries from `ADMIN_ROUTES` just to hide navigation. [VERIFIED: codebase: web/src/lib/admin-routes.ts:45] [VERIFIED: codebase: web/src/refresh-pages/admin/LanguageModelsPage.tsx:20]

The best plan is to preserve the existing `buildItems` ordering, feature gating, disabled/error metadata, and section assignment, then filter the resulting sidebar items by an allowlist of the six requested route paths before `groupBySection` is called. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:218] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:232] This keeps `Language Models` and `Chat Preferences` in the unlabeled top section, `Existing Connectors`, `Add Connector`, and `Index Settings` in `Documents & Knowledge`, and `Users`/`Users & Requests` in `Permissions`. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:74] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:97] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:124]

**Primary recommendation:** Add a small route-path allowlist in `AdminSidebar.tsx` and apply it to `allItems` before search/filter grouping; do not change backend route access or page components. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:230] [VERIFIED: codebase: web/src/layouts/admin/Layout.tsx:13]

**Post-execution gap update (2026-05-26):** Source inspection after an execution attempt showed `web/src/sections/sidebar/AdminSidebar.tsx` still adding `WEB_SEARCH`, `IMAGE_GENERATION`, `VOICE`, `CODE_INTERPRETER`, `AGENTS`, `MCP_ACTIONS`, `OPENAPI_ACTIONS`, `API_KEYS`, `SLACK_BOTS`, and `DISCORD_BOTS`, and `web/src/lib/admin-routes.ts` still had `ADMIN_ROUTES.USERS.sidebarLabel: "Users"`. The focused Playwright spec existed, but the source implementation had not landed in the default admin sidebar. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:76] [VERIFIED: codebase: web/src/lib/admin-routes.ts:174]

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|--------------|----------------|-----------|
| Sidebar tab visibility | Browser / Client | Frontend Server | The sidebar is a client component that calls `usePathname`, SWR/user/settings hooks, and renders `SidebarTab` links. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:1] |
| Admin route authorization | Frontend Server | Backend API | The admin layout calls `requireAdminAuth` before rendering children, and this phase should not change direct route authorization. [VERIFIED: codebase: web/src/layouts/admin/Layout.tsx:13] [VERIFIED: user prompt] |
| Route metadata | Browser / Client | Frontend Server | `ADMIN_ROUTES` is a shared route metadata catalog for sidebar labels and page titles. [VERIFIED: codebase: web/src/lib/admin-routes.ts:45] |
| E2E verification | Browser / Client | API / Backend | Playwright admin tests log in and inspect rendered admin pages against `localhost:3000`. [VERIFIED: codebase: web/playwright.config.ts:31] [VERIFIED: codebase: AGENTS.md:299] |

## Project Constraints (from AGENTS.md)

- Use `AGENTS.md` as authoritative guidance and do not create or update `CLAUDE.md` for routing. [VERIFIED: codebase: AGENTS.md:5]
- Keep changes surgical and strictly typed in TypeScript. [VERIFIED: codebase: AGENTS.md:176]
- For frontend code, prefer existing Opal/refresh components and avoid legacy `web/src/components` for new components. [VERIFIED: codebase: web/AGENTS.md:10] [VERIFIED: codebase: web/AGENTS.md:15]
- Do not use raw HTML input/button components for new UI; use existing component libraries. [VERIFIED: codebase: web/AGENTS.md:390]
- Use icons from `web/src/icons`/Opal icon surfaces already used by the sidebar; do not add external icon libraries. [VERIFIED: codebase: web/AGENTS.md:282] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:17]
- For Playwright, the admin app is normally reachable at `http://localhost:3000`, and test login credentials are provisioned by the e2e setup. [VERIFIED: codebase: AGENTS.md:39]
- Planning docs should include issues, important notes, implementation strategy, and tests, and should not include timeline or rollback sections. [VERIFIED: codebase: AGENTS.md:351]

## Phase Scope Evidence

| Source | Finding | Planning Impact |
|--------|---------|-----------------|
| `.planning/ROADMAP.md` | The checked-in roadmap currently lists six chat-to-PR skill-authoring phases, not this admin sidebar Phase 7. [VERIFIED: codebase: .planning/ROADMAP.md:11] | Treat the user prompt as the phase source of truth for this research artifact. [VERIFIED: user prompt] |
| `.planning/REQUIREMENTS.md` | Checked-in requirements focus on chat-to-PR skill authoring and do not define admin sidebar restriction requirements. [VERIFIED: codebase: .planning/REQUIREMENTS.md:13] | Do not map this phase to existing `CTP-*` requirements. [VERIFIED: codebase: .planning/REQUIREMENTS.md:91] |
| `.planning/config.json` | No `.planning/config.json` file was present during research. [VERIFIED: shell: test -f .planning/config.json] | Treat validation and security sections as enabled by default. [ASSUMED] |
| `.planning/graphs/graph.json` | No knowledge graph file was present during research. [VERIFIED: shell: test -f .planning/graphs/graph.json] | No graph-derived architectural context is available. [VERIFIED: shell] |

## Standard Stack

### Core

| Library / Tool | Version | Purpose | Why Standard |
|----------------|---------|---------|--------------|
| Next.js | 16.2.6 | Admin routes and app layout. [VERIFIED: npm registry] | The web app depends on `next` and uses Next app-router files under `web/src/app/admin`. [VERIFIED: codebase: web/package.json:80] [VERIFIED: codebase: web/src/app/admin/layout.tsx:1] |
| React | 19.2.4 | Client sidebar rendering. [VERIFIED: npm registry] | `AdminSidebar.tsx` is a React client component. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:1] |
| TypeScript | 7.0.0-dev.20260424.2 via `@typescript/native-preview` | Type checking. [VERIFIED: npm registry] | The repo uses `npm run types:check` with `tsgo --noEmit`. [VERIFIED: codebase: web/package.json:15] |
| Opal components/icons | workspace `@onyx-ai/opal@0.1.2` | Sidebar tabs, dividers, icons, and layout primitives. [VERIFIED: npm list] | The admin sidebar imports `SidebarTab`, `Divider`, and icons from Opal packages. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:14] |

### Supporting

| Library / Tool | Version | Purpose | When to Use |
|----------------|---------|---------|-------------|
| Playwright | 1.56.1 installed | E2E visibility verification. [VERIFIED: npm list] | Use for rendered sidebar href/text/section assertions. [VERIFIED: codebase: web/playwright.config.ts:28] |
| Jest | 29.7.0 | Optional unit/component tests. [VERIFIED: npm registry] | Use only if the implementation exports a pure helper; otherwise Playwright is enough. [VERIFIED: codebase: web/jest.config.js:134] |
| oxlint | 1.64.0 | Frontend lint. [VERIFIED: npm registry] | Run after TypeScript changes. [VERIFIED: codebase: web/package.json:13] |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Filtering the built sidebar item list | Delete or mutate route entries from `ADMIN_ROUTES` | This risks breaking page headers and non-sidebar route metadata users. [VERIFIED: codebase: web/src/lib/admin-routes.ts:45] |
| Filtering in `AdminSidebar.tsx` | Redirect hidden routes in Next middleware/layout | This would become route authorization/navigation control, which is out of scope for this phase. [VERIFIED: user prompt] |
| Playwright rendered-sidebar test | Jest-only pure helper test | Jest is faster, but it would not verify real section rendering, search interaction, and href output. [VERIFIED: codebase: web/tests/e2e/admin/admin_pages.spec.ts:15] |

**Installation:** No new package installation is recommended. [VERIFIED: codebase: web/package.json:30]

## Package Legitimacy Audit

No external packages are recommended or installed for this phase. [VERIFIED: codebase inspection] `slopcheck` was not available during research, but no package legitimacy gate is required because the plan should use existing dependencies only. [VERIFIED: shell: command -v slopcheck]

## Route Inventory

### Allowed Sidebar Routes

| User-Facing Request | Route Key | Path | Route Title | Current Sidebar Label | Current Section | Source |
|---------------------|-----------|------|-------------|-----------------------|-----------------|--------|
| Language Models | `LLM_MODELS` | `/admin/configuration/language-models` | `Language Models` | `Language Models` | Unlabeled top section | [VERIFIED: codebase: web/src/lib/admin-routes.ts:128] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:76] |
| Chat Preferences | `CHAT_PREFERENCES` | `/admin/configuration/chat-preferences` | `Chat Preferences` | `Chat Preferences` | Unlabeled top section | [VERIFIED: codebase: web/src/lib/admin-routes.ts:122] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:81] |
| Existing Connectors | `INDEXING_STATUS` | `/admin/indexing/status` | `Existing Connectors` | `Existing Connectors` | `Documents & Knowledge` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:50] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:99] |
| Add Connector | `ADD_CONNECTOR` | `/admin/add-connector` | `Add Connector` | `Add Connector` | `Documents & Knowledge` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:56] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:100] |
| Index Settings | `INDEX_SETTINGS` | `/admin/configuration/index-settings` | `Index Settings` | `Index Settings` | `Documents & Knowledge` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:158] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:103] |
| Users & Requests | `USERS` | `/admin/users` | `Users & Requests` | `Users` | `Permissions` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:170] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:126] |

**Important label note:** The route title for `USERS` is `Users & Requests`, but the current sidebar label is `Users`. [VERIFIED: codebase: web/src/lib/admin-routes.ts:173] The narrowest implementation preserves the current sidebar label unless the planner locks a product decision to rename that visible tab. [ASSUMED]

### Sidebar Routes To Hide

| Current Section | Route Key / Special Item | Path | Source |
|----------------|--------------------------|------|--------|
| Unlabeled | `WEB_SEARCH` | `/admin/configuration/web-search` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:134] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:77] |
| Unlabeled | `IMAGE_GENERATION` | `/admin/configuration/image-generation` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:140] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:78] |
| Unlabeled | `VOICE` | `/admin/configuration/voice` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:146] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:79] |
| Unlabeled | `CODE_INTERPRETER` | `/admin/configuration/code-interpreter` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:152] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:80] |
| Unlabeled | `CUSTOM_ANALYTICS` | `/admin/performance/custom-analytics` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:200] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:83] |
| Unlabeled | `Upgrade Plan` special item | `/admin/billing` | [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:158] |
| `Agents & Actions` | `AGENTS` | `/admin/agents` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:80] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:93] |
| `Agents & Actions` | `MCP_ACTIONS` | `/admin/actions/mcp` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:98] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:94] |
| `Agents & Actions` | `OPENAPI_ACTIONS` | `/admin/actions/open-api` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:104] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:95] |
| `Documents & Knowledge` | `DOCUMENT_SETS` | `/admin/documents/sets` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:62] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:101] |
| `Documents & Knowledge` | `INDEX_MIGRATION` | `/admin/document-index-migration` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:218] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:109] |
| `Integrations` | `API_KEYS` | `/admin/service-accounts` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:176] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:116] |
| `Integrations` | `SLACK_BOTS` | `/admin/bots` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:86] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:117] |
| `Integrations` | `DISCORD_BOTS` | `/admin/discord-bot` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:92] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:118] |
| `Integrations` | `HOOKS` | `/admin/hooks` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:224] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:119] |
| `Permissions` | `GROUPS` | `/admin/groups` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:116] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:127] |
| `Permissions` | `SCIM` | `/admin/scim` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:230] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:128] |
| `Organization` | `BILLING` | `/admin/billing` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:212] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:135] |
| `Organization` | `TOKEN_RATE_LIMITS` | `/admin/token-rate-limits` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:182] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:138] |
| `Organization` | `THEME` | `/admin/theme` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:206] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:143] |
| `Usage` | `USAGE` | `/admin/performance/usage` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:188] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:148] |
| `Usage` | `QUERY_HISTORY` | `/admin/performance/query-history` | [VERIFIED: codebase: web/src/lib/admin-routes.ts:194] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:149] |

## Architecture Patterns

### System Architecture Diagram

```text
Admin route page load
  -> web/src/app/admin/layout.tsx
  -> requireAdminAuth()
  -> ClientLayout
  -> if pathname starts /admin/connectors
       -> custom connector creation sidebar path
     else
       -> AdminSidebar
       -> buildItems(role/settings/license/feature flags)
       -> allowlist filter for six route paths
       -> sidebar search filter
       -> groupBySection()
       -> render enabled SidebarTabs and disabled SidebarTabs
```

This diagram reflects the current layout flow plus the recommended allowlist insertion point. [VERIFIED: codebase: web/src/layouts/admin/Layout.tsx:11] [VERIFIED: codebase: web/src/layouts/admin/ClientLayout.tsx:23] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:218]

### Recommended Project Structure

```text
web/src/sections/sidebar/AdminSidebar.tsx   # primary implementation point
web/src/lib/admin-routes.ts                 # route metadata source; avoid broad edits
web/tests/e2e/admin/admin_sidebar_visibility.spec.ts  # recommended focused E2E
```

The primary implementation file is `AdminSidebar.tsx` because it owns item construction, filtering, grouping, and rendering. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:50]

### Pattern 1: Build Then Filter By Allowed Paths

**What:** Keep existing construction logic, then restrict visible items by route path. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:50]

**When to use:** Use when the desired behavior is sidebar visibility only and existing route/page access must remain unchanged. [VERIFIED: user prompt]

**Example:**

```typescript
// Source: local code pattern in web/src/sections/sidebar/AdminSidebar.tsx
const ALLOWED_ADMIN_SIDEBAR_PATHS = new Set<string>([
  ADMIN_ROUTES.LLM_MODELS.path,
  ADMIN_ROUTES.CHAT_PREFERENCES.path,
  ADMIN_ROUTES.INDEXING_STATUS.path,
  ADMIN_ROUTES.ADD_CONNECTOR.path,
  ADMIN_ROUTES.INDEX_SETTINGS.path,
  ADMIN_ROUTES.USERS.path,
]);

const allItems = buildItems(/* existing args */).filter((item) =>
  ALLOWED_ADMIN_SIDEBAR_PATHS.has(item.link)
);
```

This pattern preserves role and feature gating because it filters after the existing item list is built. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:218]

**Post-execution verification requirement:** The executor must be able to find `ALLOWED_ADMIN_SIDEBAR_PATHS` in `AdminSidebar.tsx` and `sidebarLabel: "Users & Requests"` in `admin-routes.ts`; otherwise the browser will continue rendering the full admin sidebar even if the test file exists. [VERIFIED: codebase inspection]

### Pattern 2: Preserve Section Assignment

**What:** Preserve each item's existing `section` value and let `groupBySection` render current sections. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:62] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:171]

**When to use:** Use for this phase because the user requires the six tabs to remain under existing sidebar sections. [VERIFIED: user prompt]

**Example:**

```typescript
// Source: current local grouping pattern
const enabled = filtered.filter((item) => !item.disabled);
const disabled = filtered.filter((item) => item.disabled);
const enabledGroups = groupBySection(enabled);
const disabledGroups = groupBySection(disabled);
```

This avoids manually rebuilding section headers. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:232]

### Anti-Patterns to Avoid

- **Mutating `ADMIN_ROUTES` to remove hidden pages:** `ADMIN_ROUTES` feeds page-level route titles and labels, not only sidebar tabs. [VERIFIED: codebase: web/src/lib/admin-routes.ts:45] [VERIFIED: codebase: web/src/refresh-pages/admin/IndexSettingsPage/index.tsx:95]
- **Rebuilding the sidebar from scratch:** `buildItems` already encodes curator/admin gating, vector DB gating, enterprise disabled states, billing/license state, and `needs_reindexing` error state. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:50]
- **Adding backend redirects or permission failures for hidden links:** The user scoped this to UI navigation visibility, and the existing admin layout already performs admin auth. [VERIFIED: user prompt] [VERIFIED: codebase: web/src/layouts/admin/Layout.tsx:13]
- **Moving allowed tabs into one new section:** The user explicitly requires current existing sections. [VERIFIED: user prompt]

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Route metadata | A duplicate route-name/path object | `ADMIN_ROUTES` | It is already the local single route metadata source. [VERIFIED: codebase: web/src/lib/admin-routes.ts:45] |
| Sidebar section ordering | A new static tree | Existing `buildItems` plus filter | Existing code already applies role, feature, license, and settings conditions. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:50] |
| Route security | A hidden-route authorization system | Existing `requireAdminAuth` | The phase is UI visibility, not backend authorization. [VERIFIED: user prompt] [VERIFIED: codebase: web/src/layouts/admin/Layout.tsx:13] |
| Test login setup | Custom auth setup | Existing Playwright admin storage/global setup | Admin e2e tests already use `admin_auth.json` and global setup. [VERIFIED: codebase: web/tests/e2e/admin/admin_pages.spec.ts:6] [VERIFIED: codebase: web/playwright.config.ts:7] |

**Key insight:** The sidebar is a projection of existing route metadata and environment gates; filtering that projection is safer than changing route definitions or page access. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:218]

## Common Pitfalls

### Pitfall 1: Treating Sidebar Hiding As Authorization

**What goes wrong:** Hidden routes become inaccessible by redirect or permission error. [ASSUMED]
**Why it happens:** Sidebar visibility and route authorization are easy to conflate. [ASSUMED]
**How to avoid:** Keep the change inside `AdminSidebar.tsx` unless the planner receives a new locked authorization requirement. [VERIFIED: user prompt]
**Warning signs:** Edits in `requireAdminAuth`, middleware, backend API permission code, or admin page route files. [VERIFIED: codebase: web/src/layouts/admin/Layout.tsx:13]

### Pitfall 2: Renaming `Users` Without Product Approval

**What goes wrong:** The visible sidebar label changes from `Users` to `Users & Requests` even though the current route metadata separates title and sidebar label. [VERIFIED: codebase: web/src/lib/admin-routes.ts:170]
**Why it happens:** The user listed the page title, while current sidebar text is `Users`. [VERIFIED: user prompt] [VERIFIED: codebase: web/src/lib/admin-routes.ts:174]
**How to avoid:** Plan either an explicit product decision to rename the sidebar tab, or preserve the existing label while keeping the `USERS` route. [ASSUMED]
**Warning signs:** A diff in `ADMIN_ROUTES.USERS.sidebarLabel`. [VERIFIED: codebase: web/src/lib/admin-routes.ts:174]

### Pitfall 3: Losing Existing Feature Gating

**What goes wrong:** Allowed tabs show up in environments where the existing code would hide them, such as vector DB disabled environments. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:59]
**Why it happens:** A hardcoded six-item sidebar bypasses `buildItems`. [ASSUMED]
**How to avoid:** Filter the already-built list rather than replacing the list. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:218]
**Warning signs:** New JSX that manually renders six `SidebarTab`s. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:263]

### Pitfall 4: Missing Disabled Group Cleanup

**What goes wrong:** Disabled hidden routes still appear below the divider with enterprise-only tooltips. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:287]
**Why it happens:** Filtering only enabled items leaves `disabledGroups` untouched. [ASSUMED]
**How to avoid:** Filter `allItems` before splitting into `enabled` and `disabled`. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:230]
**Warning signs:** `Groups`, `SCIM`, `Spending Limits`, `Appearance & Theming`, `Usage Statistics`, or `Query History` still render as disabled tabs. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:127]

### Pitfall 5: Overlooking Custom Connector Creation Sidebar

**What goes wrong:** The planner expects `AdminSidebar` tests to cover `/admin/connectors/[connector]` pages, but `ClientLayout` skips `AdminSidebar` for those paths. [VERIFIED: codebase: web/src/layouts/admin/ClientLayout.tsx:23]
**Why it happens:** `Add Connector` links into a custom connector setup flow with `CreateConnectorSidebar`. [VERIFIED: codebase: web/src/sections/sidebar/CreateConnectorSidebar.tsx:23]
**How to avoid:** Scope the requested admin sidebar restriction to the default admin sidebar, and leave connector setup step navigation untouched unless the product asks otherwise. [ASSUMED]
**Warning signs:** Diffs in `CreateConnectorSidebar.tsx`, `StepSidebarWrapper.tsx`, or `/admin/connectors/[connector]` files. [VERIFIED: codebase: web/src/sections/sidebar/CreateConnectorSidebar.tsx:8]

## Code Examples

### Focused Playwright Assertion

```typescript
// Source: local Playwright pattern from web/tests/e2e/admin/admin_pages.spec.ts
const allowedHrefs = [
  "/admin/configuration/language-models",
  "/admin/configuration/chat-preferences",
  "/admin/indexing/status",
  "/admin/add-connector",
  "/admin/configuration/index-settings",
  "/admin/users",
];

const sidebar = page.locator('[class*="group/SidebarWrapper"]');
const hrefs = await sidebar.locator('a[href^="/admin/"]').evaluateAll((links) =>
  links.map((link) => link.getAttribute("href"))
);

expect(new Set(hrefs)).toEqual(new Set(allowedHrefs));
```

The selector matches the existing admin page discovery test. [VERIFIED: codebase: web/tests/e2e/admin/admin_pages.spec.ts:20]

### Section Preservation Assertion

```typescript
// Source: current visible section names in AdminSidebar.tsx
await expect(sidebar.getByText("Documents & Knowledge")).toBeVisible();
await expect(sidebar.getByText("Permissions")).toBeVisible();
await expect(sidebar.locator('a[href="/admin/add-connector"]')).toBeVisible();
await expect(sidebar.locator('a[href="/admin/users"]')).toBeVisible();
```

The allowed connector/index tabs currently belong to `Documents & Knowledge`, and the users tab belongs to `Permissions`. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:97] [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:124]

## State of the Art

| Old Approach | Current Local Approach | When Changed | Impact |
|--------------|------------------------|--------------|--------|
| Route-specific sidebar link definitions scattered across pages | Shared `ADMIN_ROUTES` plus `AdminSidebar.buildItems` | Current checkout as of 2026-05-26 | Planner should reuse the existing route catalog and sidebar builder. [VERIFIED: codebase: web/src/lib/admin-routes.ts:45] |
| Visual admin coverage hardcodes a page list | `admin_pages.spec.ts` discovers visible admin links from the sidebar | Current checkout as of 2026-05-26 | Restricting the sidebar automatically narrows that visual smoke coverage to visible links. [VERIFIED: codebase: web/tests/e2e/admin/admin_pages.spec.ts:15] |

**Deprecated/outdated:** No deprecated external library choice was identified for this UI-only phase. [VERIFIED: codebase inspection]

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Missing `.planning/config.json` means validation/security sections should be treated as enabled. | Phase Scope Evidence | Planner may include extra validation/security planning if the intended config lives outside the repo. |
| A2 | Resolved after planning: use the visible sidebar label `Users & Requests` because the user listed that as one of the six tabs. | Route Inventory | Low; the page title already uses this text and the phase now locks it. |
| A3 | The `/admin/connectors/[connector]` custom creation sidebar is out of scope for "admin sidebar tabs." | Common Pitfalls | Connector setup pages may keep their own step sidebar even after default admin sidebar restriction. |

## Open Questions (RESOLVED)

1. **Should the visible `USERS` sidebar label become `Users & Requests`?**
   - What we know: The route title is `Users & Requests`, but the sidebar label is `Users`. [VERIFIED: codebase: web/src/lib/admin-routes.ts:173]
   - Resolution: Yes. The visible sidebar tab should be `Users & Requests` because the user listed that exact tab name in the allowed set. [VERIFIED: user prompt]
   - Plan impact: Update only `ADMIN_ROUTES.USERS.sidebarLabel`; leave path and page title unchanged. [VERIFIED: codebase: web/src/lib/admin-routes.ts:170]

2. **Should hidden admin pages remain accessible by direct URL?**
   - What we know: The user scoped this to UI navigation visibility and not backend route authorization. [VERIFIED: user prompt]
   - Resolution: Yes. Hidden pages remain governed by existing admin auth and direct URL behavior. [VERIFIED: user prompt]
   - Plan impact: Add a direct hidden-route Playwright assertion for `/admin/agents` so the phase proves it did not add a new redirect or authorization failure. [ASSUMED]

3. **Should the `admin_pages.spec.ts` visual baseline be refreshed?**
   - What we know: That test discovers sidebar links and screenshots each discovered admin page. [VERIFIED: codebase: web/tests/e2e/admin/admin_pages.spec.ts:15]
   - Resolution: Run the new focused sidebar test first, then run `admin_pages.spec.ts` without broad snapshot churn unless the repo's visual workflow explicitly requires refreshed baselines. [ASSUMED]
   - Plan impact: Keep snapshot updates out of the implementation plan; record any visual-baseline blocker separately. [ASSUMED]

## Environment Availability

| Dependency | Required By | Available | Version / Status | Fallback |
|------------|-------------|-----------|------------------|----------|
| Node.js | TypeScript/lint/test commands | yes | v22.14.0 [VERIFIED: shell: node --version] | none needed |
| npm | Web scripts | yes | 10.9.2 [VERIFIED: shell: npm --version] | none needed |
| pnpm | Alternate package manager | yes | 1.22.22 [VERIFIED: shell: pnpm --version] | Use npm because `web/package.json` defines npm scripts. [VERIFIED: codebase: web/package.json:8] |
| Playwright | E2E verification | yes | 1.56.1 installed [VERIFIED: npm list] | Jest-only helper test if local services are unavailable. [ASSUMED] |
| `localhost:3000` | Live Playwright verification | no | HTTP 502 during research [VERIFIED: curl http://localhost:3000/admin/configuration/language-models] | Wait for/restart local web/nginx stack before running E2E. [ASSUMED] |
| Docker Onyx services | E2E backend/frontend stack | partial | Containers were running, but api/web were recently recreated and API health was still starting. [VERIFIED: docker compose ps] | Use static checks until stack is healthy. [ASSUMED] |
| Context7 CLI (`ctx7`) | Optional library docs lookup | no | `ctx7 not found` [VERIFIED: shell: command -v ctx7] | Local codebase plus npm registry verification was sufficient for this UI-only phase. [VERIFIED: codebase inspection] |
| `gsd-sdk` | GSD init/commit helper | no | `command not found` during research [VERIFIED: shell: gsd-sdk query init.phase-op 7] | Direct file inspection and manual artifact write. [VERIFIED: shell] |

**Missing dependencies with no fallback:**
- None for static planning and artifact writing. [VERIFIED: shell]

**Missing dependencies with fallback:**
- `localhost:3000` returned 502, so Playwright execution should wait for a healthy local stack or use static checks while blocked. [VERIFIED: curl http://localhost:3000/] [ASSUMED]
- `ctx7` is unavailable, but no external framework API decision is needed for this local UI visibility phase. [VERIFIED: shell: command -v ctx7] [ASSUMED]

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | Playwright `@playwright/test` 1.56.1 for E2E; Jest 29.7.0 optional for pure helper tests. [VERIFIED: npm list] |
| Config file | `web/playwright.config.ts` and `web/jest.config.js`. [VERIFIED: codebase: web/playwright.config.ts:6] [VERIFIED: codebase: web/jest.config.js:134] |
| Quick run command | `cd web && npm run types:check && npm run lint` [VERIFIED: codebase: web/package.json:13] |
| Focused E2E command | `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin` [VERIFIED: codebase: web/playwright.config.ts:38] |
| Existing visual smoke command | `cd web && npx playwright test tests/e2e/admin/admin_pages.spec.ts --project=admin` [VERIFIED: codebase: web/tests/e2e/admin/admin_pages.spec.ts:31] |

### Phase Requirements -> Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|--------------|
| ADMIN-UI-01 | Sidebar exposes only the six allowed admin hrefs. [VERIFIED: user prompt] | E2E | `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin` | no - Wave 0 |
| ADMIN-UI-02 | Allowed hrefs remain under current sections, including an empty/null section for the unlabeled top-section routes. [VERIFIED: user prompt] | E2E | `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin` | no - Wave 0 |
| ADMIN-UI-03 | Hidden routes do not render as enabled or disabled sidebar tabs. [VERIFIED: user prompt] | E2E | `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin` | no - Wave 0 |
| ADMIN-UI-04 | Users sidebar tab uses the requested `Users & Requests` label. [VERIFIED: user prompt] | E2E | `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin` | no - Wave 0 |
| ADMIN-UI-05 | Hidden-sidebar behavior does not add a direct-route authorization or redirect change. [VERIFIED: user prompt] | E2E | `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin` | no - Wave 0 |

### Sampling Rate

- Per task commit: `cd web && npm run types:check && npm run lint`. [VERIFIED: codebase: web/package.json:13]
- Per wave merge: `cd web && npx playwright test tests/e2e/admin/admin_sidebar_visibility.spec.ts --project=admin`. [ASSUMED]
- Phase gate: focused E2E green plus `admin_pages.spec.ts` green or explicitly blocked by local `localhost:3000` health. [VERIFIED: curl http://localhost:3000/] [ASSUMED]

### Wave 0 Gaps

- [ ] `web/tests/e2e/admin/admin_sidebar_visibility.spec.ts` - covers allowed hrefs, hidden href absence, and section placement. [ASSUMED]
- [ ] Optional Jest helper test only if implementation extracts/exports a pure allowlist helper. [ASSUMED]
- [ ] Local `localhost:3000` health - current status was 502 during research. [VERIFIED: curl http://localhost:3000/]

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|------------------|
| V2 Authentication | yes | Existing admin layout calls `requireAdminAuth`; no change recommended. [VERIFIED: codebase: web/src/layouts/admin/Layout.tsx:13] |
| V3 Session Management | no direct change | Existing Playwright storage/auth setup remains unchanged. [VERIFIED: codebase: web/playwright.config.ts:42] |
| V4 Access Control | yes | Treat sidebar hiding as non-security UI; do not weaken existing admin auth or claim hidden routes are unauthorized. [VERIFIED: user prompt] |
| V5 Input Validation | no direct change | This phase does not add user input handling beyond existing sidebar search. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:252] |
| V6 Cryptography | no | No cryptography changes are involved. [VERIFIED: codebase inspection] |

### Known Threat Patterns for This Stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Hidden route treated as permission boundary | Elevation of privilege | Keep `requireAdminAuth` as the real guard and document UI-only scope. [VERIFIED: codebase: web/src/layouts/admin/Layout.tsx:13] [VERIFIED: user prompt] |
| Route catalog mutation breaks direct page metadata | Tampering | Filter rendered sidebar items, not shared route definitions. [VERIFIED: codebase: web/src/lib/admin-routes.ts:45] |
| Disabled hidden enterprise tabs still visible | Information disclosure | Filter before enabled/disabled grouping. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:232] |

## Sources

### Primary (HIGH confidence)

- `AGENTS.md` - project-level instructions, test guidance, planning guidance. [VERIFIED: codebase: AGENTS.md:1]
- `web/AGENTS.md` - frontend component, icon, text, and style standards. [VERIFIED: codebase: web/AGENTS.md:1]
- `.planning/ROADMAP.md` - current checked-in roadmap context. [VERIFIED: codebase: .planning/ROADMAP.md:1]
- `.planning/REQUIREMENTS.md` - current checked-in requirement context. [VERIFIED: codebase: .planning/REQUIREMENTS.md:1]
- `web/src/lib/admin-routes.ts` - admin route keys, paths, titles, and sidebar labels. [VERIFIED: codebase: web/src/lib/admin-routes.ts:49]
- `web/src/sections/sidebar/AdminSidebar.tsx` - default admin sidebar construction and rendering. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:50]
- `web/src/layouts/admin/ClientLayout.tsx` - default versus custom connector sidebar split. [VERIFIED: codebase: web/src/layouts/admin/ClientLayout.tsx:23]
- `web/src/layouts/admin/Layout.tsx` - existing admin auth boundary. [VERIFIED: codebase: web/src/layouts/admin/Layout.tsx:13]
- `web/tests/e2e/admin/admin_pages.spec.ts` - existing admin sidebar discovery and visual smoke pattern. [VERIFIED: codebase: web/tests/e2e/admin/admin_pages.spec.ts:15]
- `web/tests/e2e/admin/default-agent.spec.ts` and `disable_default_agent.spec.ts` - Chat Preferences page E2E coverage. [VERIFIED: codebase: web/tests/e2e/admin/default-agent.spec.ts:41]
- `web/tests/e2e/admin/index-settings/index_settings.spec.ts` - Index Settings E2E coverage. [VERIFIED: codebase: web/tests/e2e/admin/index-settings/index_settings.spec.ts:104]
- `web/tests/e2e/admin/users/users.spec.ts` and `UsersAdminPage.ts` - Users page E2E coverage. [VERIFIED: codebase: web/tests/e2e/admin/users/users.spec.ts:56]
- `web/tests/e2e/admin/llm_provider_setup.spec.ts` - Language Models E2E coverage. [VERIFIED: codebase: web/tests/e2e/admin/llm_provider_setup.spec.ts:247]

### Secondary (MEDIUM confidence)

- npm registry checks for installed package versions and repository metadata. [VERIFIED: npm registry]
- Local environment checks for Node, npm, Docker services, and `localhost:3000`. [VERIFIED: shell]

### Tertiary (LOW confidence)

- None. [VERIFIED: codebase inspection]

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - current versions were verified from `web/package.json`, `npm list`, and npm registry output. [VERIFIED: codebase: web/package.json:80] [VERIFIED: npm list]
- Architecture: HIGH - sidebar construction, route metadata, and auth layout were directly inspected. [VERIFIED: codebase: web/src/sections/sidebar/AdminSidebar.tsx:50] [VERIFIED: codebase: web/src/layouts/admin/Layout.tsx:13]
- Pitfalls: MEDIUM - most pitfalls are directly grounded in code, while product-label interpretation and connector custom-sidebar scope need planner confirmation. [VERIFIED: codebase: web/src/lib/admin-routes.ts:170] [ASSUMED]

**Research date:** 2026-05-26 [VERIFIED: system date]
**Valid until:** 2026-06-25 for this local UI-navigation plan, unless admin sidebar structure changes first. [ASSUMED]
