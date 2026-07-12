# backend/

Python 3.11. FastAPI + Celery + SQLAlchemy + Alembic + Vespa. Managed by
`uv` from the repo root (`pyproject.toml`); `backend/` does **not** have its
own workspace.

Each `backend/onyx/<module>/` directory carries its own `CLAUDE.md` for its
local conventions; this file holds the conventions that apply to the
backend as a whole.

## Tooling

```bash
uv sync --extra dev         # install (run from repo root)
source .venv/bin/activate   # some tooling (alembic, dotenv) assumes this
uv run ty check             # type check (basedpyright wrapper)
uv run ruff check --fix     # lint
uv run ruff format          # format
```

Ruff is pinned to v0.12.0 (see `pyproject.toml` / `uv.lock`). `ty` is a `[tool.ty]`
+ `[tool.basedpyright]` config; CI skips it (`SKIP=ty` in `prek`) but local
pre-commit runs it — keep types tight or commits won't pass.

## Tests — four flavours, four commands

Activate the venv first (`source .venv/bin/activate`); some tests load
`.test.env` or `.vscode/.env`.

1. **Unit** — no real services, mock everything. Use rarely, mostly for
   complex isolated logic (e.g. `citation_processing.py`).
   ```bash
   uv run pytest backend/tests/unit -xv
   ```
2. **External-dependency unit** — Postgres / Redis / MinIO / Vespa /
   internet must be available, but Onyx services aren't running; the
   function under test is called directly. Mock sparingly. Example:
   `backend/tests/external_dependency_unit/connectors/confluence/test_confluence_group_sync.py`.
   ```bash
   python -m dotenv -f .vscode/.env run -- pytest backend/tests/external_dependency_unit
   ```
3. **Integration** — full Onyx deployment running, no mocks. **Prefer
   this** (or the external-dependency variant). Tests are parallelised at
   directory level. Use the `Manager` classes in
   `backend/tests/integration/common_utils/` and the `admin_user` /
   `regular_user` fixtures rather than calling APIs directly.
   ```bash
   python -m dotenv -f .vscode/.env run -- pytest backend/tests/integration
   ```
4. **Playwright (E2E)** — frontend + backend together. Located at
   `web/tests/e2e/`.
   ```bash
   cd web && npx playwright test <TEST_NAME>
   ```

The `scoped-tests` skill (in `.claude/skills/`) picks the right target for
the files you touched. Use it.

## Error handling — `OnyxError`, never `HTTPException`

A global FastAPI handler turns `OnyxError` into
`{"error_code": "...", "detail": "..."}`. Always raise these:

```python
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError

raise OnyxError(OnyxErrorCode.NOT_FOUND, "Session not found")
raise OnyxError(OnyxErrorCode.UNAUTHENTICATED)
raise OnyxError(OnyxErrorCode.BAD_GATEWAY, detail, status_code_override=upstream_status)
```

Error codes live in `onyx/error_handling/error_codes.py`. Add to that enum
before inventing a new category; don't pass raw `status_code=` to
`HTTPException` and don't import `starlette.status` constants for this.

## LLM tracing — every call must open a tagged span

Every LLM, embedding, rerank, image-gen, voice (STT/TTS), and
intent-classification call must open a span tagged with an `LLMFlow` from
`backend/onyx/tracing/flows.py`:

```python
# Through the LLM abstraction:
with llm_generation_span(llm=llm, flow=LLMFlow.X, input_messages=msgs):
    response = llm.invoke(...)

# Direct provider SDK / litellm / model_server HTTP:
with traced_llm_call(flow=LLMFlow.X, model=..., provider=..., input_messages=msgs):
    ...
```

Rules:

1. Add the `LLMFlow` enum value **before** instrumenting a new operation —
   never pass raw strings.
2. Flow tags name the *operation* (e.g. `IMAGE_EDIT`, `RERANK`), not the
   provider. Provider lives in `model_config["model_provider"]`.
3. The auto-wrap fallback in `onyx/llm/tracing_wrap.py` emits
   `LLMFlow.UNTAGGED_INVOKE` / `UNTAGGED_STREAM` for calls reaching
   `LLM.invoke` / `LLM.stream` without an explicit span. These sentinels
   show up in dashboards — fix the call site, don't rely on the fallback.

## EE overlay

`backend/ee/` mirrors a subset of `backend/onyx/`. `fetch_versioned_implementation()`
(see `onyx/utils/variable_functionality.py`) imports the EE variant when
`ONYX_IS_EE_ENVIRONMENT=true`, otherwise the OSS variant. If you edit OSS
code that has an EE override, check the EE copy too. Full rules:
`backend/ee/CLAUDE.md`.

## SkiLLLayer Trust-Packet rules

Trust-packet authoring has hard rules that apply across `backend/onyx/skills/`,
`backend/onyx/server/features/skills/`, and the corresponding `web/src/app/skills/`:

- Source snapshots, runtime profile, decisive evidence, and selected candidate
  metadata must come from server-approved indexed evidence. **Never** treat
  client-supplied Slack candidate metadata as approval evidence.
- For channel-based discovery: the client provides a channel reference + optional
  time window + optional skill hint; the server loads indexed Slack evidence,
  derives candidates, and **re-resolves** the selected candidate server-side before
  synthesis.
- `/app/skills` is a **generated-skill reviewer surface** — list, view detail,
  show PR/projection/reviewed-import status, let curator/admin users delete
  reviewer state. Never an approval, import, runtime activation, sandbox push,
  or execution surface.
- Generated-skill detail pages should render **server-projected** metadata.
  Use the generated `SKILL.md` description, show the projected directory
  overview, point ready actions to the merged GitHub skill directory rather
  than the already-merged PR.
- GitHub PR review, exact-head checks, and reviewed/import evidence remain
  the source of truth.

## DB scope rule

Put all DB queries under `backend/onyx/db/` or `backend/ee/onyx/db/`. Don't
`session.query(Model)...` from `server/`, `background/`, or `connectors/`
— call a function in `db/` that does it. See `backend/onyx/db/CLAUDE.md`.

## Pre-commit (mirrors CI)

```bash
pre-commit install              # one-time
pre-commit run --all-files
.github/scripts/check-pr-quality.sh    # CI parity for the PR diff
```

Pre-commit runs `uv-sync`, `uv-lock`, `uv-export` (writes
`backend/requirements/{default,dev,ee,model_server}.txt`), ods lazy-import
check, `ty`, `ruff check --fix`, `ruff format`, plus frontend tooling.

## Always strict types

Annotate everything. CI runs `basedpyright` (via `ty`) in strict mode for
the touched files; missing annotations block the merge.
