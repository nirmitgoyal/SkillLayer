# backend/onyx/server/

FastAPI routers. Each feature has its own folder; the central `main.py`
mounts them all.

## Layout

```
server/
├── __init__.py
├── models.py            # cross-feature request/response models
├── auth_check.py        # startup check: every route has an auth dependency
├── api_key/             # API key CRUD
├── auth/                # auth endpoints (login, logout, register, OAuth)
├── documents/           # document indexing/search endpoints
├── features/            # feature-flagged surfaces (skills, sandbox, etc.)
├── manage/              # admin endpoints
├── query_and_chat/      # chat + search streaming endpoints
├── kg/                  # knowledge graph endpoints
├── evals/, metrics/, settings/, ...
├── middleware/          # auth, CORS, captcha, error handlers
└── token_rate_limits/
```

EE extends this with `backend/ee/onyx/server/` (`scim/`, `reporting/`,
`enterprise_settings/`, `license/`, `tenants/`, `billing/`, `analytics/`,
etc.). The OSS `main.py` calls `fetch_versioned_implementation("onyx.main",
"get_application")` so the EE version of `get_application()` adds the EE
routers on top.

## Adding a route

1. **Create** `server/<feature>/api.py`:

   ```python
   from fastapi import APIRouter, Depends

   from onyx.auth.users import current_user
   # For an admin-only route, gate with require_permission instead of current_user:
   #   from onyx.auth.permissions import require_permission
   #   from onyx.db.enums import Permission
   #   user: User = Depends(require_permission(Permission.FULL_ADMIN_PANEL_ACCESS))
   from onyx.db.engine.sql_engine import get_session
   from onyx.db.models import User
   from onyx.error_handling.error_codes import OnyxErrorCode
   from onyx.error_handling.exceptions import OnyxError

   router = APIRouter(prefix="/my-feature", tags=["my-feature"])

   @router.get("/items/{item_id}")
   def get_item(
       item_id: str,
       user: User = Depends(current_user),
       db_session = Depends(get_session),
   ) -> ItemResponse:                                # <-- annotate the return
       item = fetch_item(item_id, db_session)
       if not item:
           raise OnyxError(OnyxErrorCode.NOT_FOUND, "Item not found")
       return item
   ```

2. **Mount** in `onyx/main.py`'s `get_application()` (or the EE override):
   ```python
   from onyx.server.my_feature.api import router as my_feature_router
   application.include_router(my_feature_router)
   ```
3. **Models** — request/response shapes go in
   `server/<feature>/models.py` (or `server/models.py` if cross-feature).
   Pydantic BaseModel.

## Hard rules

- **No `response_model=`.** Annotate the return type on the function
  instead. The wrapper around FastAPI's serialiser is tuned for plain type
  annotations; `response_model=` silently strips fields and confuses the
  OpenAPI generator.
- **Always raise `OnyxError`, never `HTTPException`.** A global handler
  converts `OnyxError` into `{"error_code": "...", "detail": "..."}`. Codes
  in `onyx/error_handling/error_codes.py`.
  ```python
  raise OnyxError(OnyxErrorCode.NOT_FOUND, "Session not found")
  raise OnyxError(OnyxErrorCode.UNAUTHENTICATED)
  raise OnyxError(OnyxErrorCode.BAD_GATEWAY, detail, status_code_override=upstream_status)
  ```
- **DB queries belong in `backend/onyx/db/`.** Don't write
  `session.query(...)` here — call a function from `db/`. Endpoints stay
  thin.
- **Use the right user dependency.** `current_user`,
  `current_curator_or_admin_user`, `current_chat_accessible_user`,
  `current_limited_user`, `optional_user`, `current_user_from_websocket` —
  all live in `onyx/auth/users.py`. There is **no** `current_admin_user`; for
  full-admin gating use
  `Depends(require_permission(Permission.FULL_ADMIN_PANEL_ACCESS))`
  (`require_permission` from `onyx/auth/permissions.py`, `Permission` from
  `onyx/db/enums.py`) — see `onyx/server/settings/api.py` and
  `onyx/server/api_key/api.py` for live usage. Picking the wrong one is the
  most common auth bug.
- **Tenant comes from the session.** Use `Depends(get_session)` — it scopes
  the schema to the current tenant (it wraps `get_session_with_current_tenant`)
  and additionally rejects unauthenticated access to the shared schema in
  multi-tenant mode; you don't pass `tenant_id` as a path or query param. Do
  **not** write `Depends(get_session_with_current_tenant)` directly: that is a
  `@contextmanager`, not a generator dependency, so FastAPI can't drive its
  teardown and every request 500s with `'_GeneratorContextManager' object has
no attribute 'throw'`. The context-manager form is for non-FastAPI code
  (Celery tasks, scripts): `with get_session_with_current_tenant() as s: ...`.
- **Streaming endpoints** in `query_and_chat/` use FastAPI's
  `StreamingResponse` with NDJSON. Don't reinvent — copy from
  `query_and_chat/chat_backend.py`.

## Calling the backend in dev

Frontend and backend run on different ports locally (web on 3000, api_server
on 8080). **Always call through the frontend** (`http://localhost:3000/api/...`)
— it proxies, and the proxy carries the right cookies/headers. Direct
8080 calls miss the proxy's tenant/auth wiring.

## Middleware

`server/middleware/` holds auth, captcha, tenant-resolution, and error
handlers. The order of `app.add_middleware(...)` calls in `main.py` matters
— tenant resolution must run _before_ anything that opens a DB session.

## Tests

```bash
# API contract tests (mocked deps)
uv run pytest backend/tests/api -xv

# Integration tests for the route end-to-end
python -m dotenv -f .vscode/.env run -- pytest backend/tests/integration/tests/<feature>
```

For chat / streaming endpoints, the canonical reference is
`backend/tests/integration/tests/streaming_endpoints/test_chat_stream.py`.

## OnyxApiClient

When writing tests or scripts, prefer `OnyxApiClient`
(`backend/tests/integration/common_utils/`) over raw `requests` — it
handles auth, tenants, retries, and is what the integration suite uses.
