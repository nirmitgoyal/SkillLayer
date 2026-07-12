# backend/onyx/connectors/

60+ pluggable data sources. Each one is a subclass of `BaseConnector` (or a
more specific interface) registered in the central factory.

The `add-connector` skill (in `.claude/skills/`) walks through adding a new
connector end-to-end with a full checklist. This file is the *map* — the
skill is the *recipe*.

## Layout

Each connector is its own subdirectory:

```
backend/onyx/connectors/
├── interfaces.py             # base classes, checkpoint protocols
├── factory.py                # _load_connector_class() — runtime dispatch
├── registry.py               # CONNECTOR_CLASS_MAP — DocumentSource → (module, class)
├── models.py                 # shared Document / Section / Checkpoint models
├── credentials_provider.py   # OnyxDBCredentialsProvider
├── connector_runner.py       # generic execution loop
├── cross_connector_utils/    # shared helpers
├── exceptions.py             # ConnectorValidationError etc.
├── confluence/
│   ├── connector.py          # the connector class itself
│   ├── credentials.py        # credential schema (Pydantic)
│   └── ...                   # source-specific helpers
└── <other_source>/...
```

## Interfaces (in `interfaces.py`)

Pick the narrowest one your source supports:

- `BaseConnector[CT]` — the root; generic over checkpoint type `CT`.
- `LoadConnector` — sources that do a full snapshot every run (`load_from_state`).
- `PollConnector` — sources that support time-windowed polling (`poll_source(start, end)`).
- `EventConnector` — push-based webhooks.
- `CheckpointedConnector[CT]` — resumable runs with a typed checkpoint.
- `CredentialsConnector` — anything needing credentials passed in (almost everything).

Multi-interface inheritance is common (`class FooConnector(LoadConnector,
PollConnector, CredentialsConnector)`).

## Adding a connector — minimum changes

1. **Add to the `DocumentSource` enum** in `backend/onyx/configs/constants.py`.
2. **Create `backend/onyx/connectors/<source>/`** with:
   - `connector.py` — the class
   - `credentials.py` — Pydantic credential schema (if not credential-less)
3. **Register** in `backend/onyx/connectors/registry.py` — append to
   `CONNECTOR_CLASS_MAP`:
   ```python
   DocumentSource.MY_SOURCE: ("onyx.connectors.my_source.connector", "MySourceConnector"),
   ```
4. **EE permission sync** (if the source has access-control) — add a folder
   under `backend/ee/onyx/external_permissions/<source>/` mirroring the
   pattern in `confluence/`, `github/`, etc.
5. **Tests** — at minimum a smoke test in
   `backend/tests/external_dependency_unit/connectors/<source>/`. Confluence is
   the reference example for this style.

## Authoring rules

- **Tenant context is implicit.** `get_current_tenant_id()` from
  `shared_configs.contextvars` returns the current request's tenant. Don't
  pass tenant IDs around as args; rely on the context.
- **Don't reach into the DB directly.** Use the helpers in
  `backend/onyx/db/connector.py`, `backend/onyx/db/credentials.py`, etc. —
  the connector layer must stay decoupled from session lifecycle.
- **Use the `OnyxDBCredentialsProvider`** (already wired through
  `factory.py`) to resolve credentials at runtime; never accept a raw
  credentials dict from outside the framework.
- **Checkpoints serialise to JSON.** Keep them small, schema-stable, and
  versioned if you might change the shape.
- **Bound author/user-map caches.** Several connectors (Zendesk, Slack)
  carry in-memory author maps that reset at a hard size limit — copy that
  pattern; don't grow caches unbounded.
- **Raise `ConnectorValidationError`** (from `exceptions.py`) for
  user-fixable problems (bad creds, missing scope). Anything else
  bubbles up as an unexpected failure to the worker.

## Tests

- **Unit tests** — only for complex pure logic (parsing, deduping). Run with
  `uv run pytest backend/tests/unit/connectors/<source> -xv`.
- **External-dependency unit tests** — the main test surface for a connector.
  Run with `python -m dotenv -f .vscode/.env run -- pytest
  backend/tests/external_dependency_unit/connectors/<source>`.
- **Integration tests** — only when the connector interacts with multiple
  Onyx services.

## EE permission overlay

`backend/ee/onyx/external_permissions/<source>/` holds per-source permission
sync (group sync, ACL sync). Pattern:

- `<source>/__init__.py` exports the sync functions.
- The dispatcher in `backend/ee/onyx/background/celery/tasks/doc_permissions/`
  routes to the right module by `DocumentSource`.
- If your source has no access control, you can skip this layer entirely.

## Workers that run connectors

- `docfetching` worker — calls the connector's `poll_source` / `load_from_state`.
- `docprocessing` worker — chunks + embeds + indexes what `docfetching` produced.
- `heavy` worker — pruning (`connector_pruning`), group sync, permission sync.
- `light` worker — connector deletion, doc permissions upsert.

See `backend/onyx/background/CLAUDE.md` for queue routing.
