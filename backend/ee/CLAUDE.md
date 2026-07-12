# backend/ee/

Enterprise overlay. Mirrors a subset of `backend/onyx/` and is loaded *in
addition to* OSS at import time — never instead of. The EE variant
**extends or replaces** specific functions/classes when
`ONYX_IS_EE_ENVIRONMENT=true`.

## The mechanism — `fetch_versioned_implementation()`

Defined in `onyx/utils/variable_functionality.py`. Looks at
`ONYX_IS_EE_ENVIRONMENT`:

- **true** → import `ee.onyx.<module>.<attr>`; if that fails, fall back to
  `onyx.<module>.<attr>` (via `_noop_wrapper`).
- **false** → import `onyx.<module>.<attr>`.

So **both trees are on the import path**. The EE module just selectively
overrides — anything it doesn't define falls through to OSS.

Typical call site (in OSS code that has an EE override):

```python
from onyx.utils.variable_functionality import fetch_versioned_implementation

get_application = fetch_versioned_implementation(
    "onyx.main", "get_application"
)
```

## Mirrored areas (current state)

| EE dir | Mirrors / extends |
|---|---|
| `ee/onyx/access/` | `onyx/access/` — adds external ACL sync logic. |
| `ee/onyx/auth/` | `onyx/auth/` — SAML, SCIM, licence-gated providers. |
| `ee/onyx/background/` | `onyx/background/` — additional Celery tasks (permission sync, group sync). |
| `ee/onyx/configs/` | `onyx/configs/` — EE-only config flags. |
| `ee/onyx/connectors/` | `onyx/connectors/` — EE connector enhancements. |
| `ee/onyx/db/` | `onyx/db/` — EE tables (tenants, billing, licence). |
| `ee/onyx/document_index/` | `onyx/document_index/` — Vespa adapter additions. |
| `ee/onyx/external_permissions/` | (no OSS equivalent) — per-source permission/group sync (jira, github, confluence, sharepoint, teams, salesforce, slack, gmail, google_drive). |
| `ee/onyx/feature_flags/` | `onyx/feature_flags/`. |
| `ee/onyx/hooks/` | `onyx/hooks/`. |
| `ee/onyx/onyxbot/` | `onyx/onyxbot/`. |
| `ee/onyx/prompts/` | `onyx/prompts/`. |
| `ee/onyx/search/` | `onyx/search/`. |
| `ee/onyx/secondary_llm_flows/` | `onyx/secondary_llm_flows/`. |
| `ee/onyx/server/` | `onyx/server/` — adds `scim/`, `reporting/`, `enterprise_settings/`, `evals/`, `user_group/`, `oauth/`, `license/`, `tenants/`, `billing/`, `analytics/`, `token_rate_limits/`. |
| `ee/onyx/utils/` | `onyx/utils/`. |

## When to put code here vs in `onyx/`

- **Behaviour is identical for OSS and EE** → put it in `onyx/`. EE imports
  fall through.
- **EE strictly extends OSS** (e.g. an extra Celery task, an extra router) →
  put the new piece in `ee/onyx/<module>/`. Keep it discoverable: register
  via the same factory / router-mount pattern as OSS so a single
  `fetch_versioned_implementation(...)` call picks up both.
- **EE replaces OSS behaviour** (e.g. SAML wrapper around the OSS auth
  backend) → put the wrapper in `ee/onyx/<module>/` with the same module
  path as OSS, and access it via `fetch_versioned_implementation()`.
- **Licence gating** → check `ee/onyx/server/license/` for the licence
  service; gate features at the EE call site, not by leaking the licence
  check into OSS code.

## Editing checklist

When editing OSS code that has an EE override:

1. `grep -r "<function_name>" backend/ee/onyx/` to find an EE wrapper.
2. If there is one, update both — keep signatures aligned so the wrapper
   still composes cleanly.
3. Run tests with `ONYX_IS_EE_ENVIRONMENT=true` set in `.test.env` for the
   EE path, plus the default for OSS.

## Do not

- Don't import from `ee.onyx.*` directly from OSS code — always go through
  `fetch_versioned_implementation()`.
- Don't move OSS functionality into `ee/` purely to add licence gating — gate
  at the call site instead, so the OSS install still works.
- Don't add new mirrored modules without also adding the OSS half. The EE
  fallback works *for attributes that exist in OSS*; a brand-new EE module
  with no OSS equivalent must be wired into call sites explicitly.
