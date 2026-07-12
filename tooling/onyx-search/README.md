# onyx-search MCP server

AST-based structured search for the Onyx codebase. Exposes four tools over
MCP stdio, each tuned to a dominant Onyx entity type:

- `find_connector(source)` — locate the connector class for a `DocumentSource`.
- `find_route(path)` — locate the FastAPI handler for an HTTP path.
- `find_task(name)` — locate a Celery `@shared_task` by name.
- `find_model(name)` — locate a SQLAlchemy model class in the huge
  `backend/onyx/db/models.py` (without reading the whole file).

All four are AST-based — they parse the relevant Python module and match
against real definitions, not substring grep. The article calls this
"structured search as a callable tool"; it's the alternative to text
matching that catches false positives in comments, docstrings, and unrelated
identifiers.

## Wiring

The server is wired in `/.mcp.json` at the repo root:

```jsonc
{
  "mcpServers": {
    "onyx-search": {
      "command": "uv",
      "args": ["run", "python", "tooling/onyx-search/server.py"]
    }
  }
}
```

Claude Code starts the server automatically when the project loads.

## Running directly

For a sanity check or to extend the server:

```bash
uv run python tooling/onyx-search/server.py
```

The process waits for MCP messages on stdin. To smoke-test the handshake:

```bash
# (run from a Python REPL or another script; the MCP protocol is JSON-RPC)
```

## Why entity-specific tools

Helpline's MCP exposes generic AST primitives (`where_is`, `find_references`,
`outline`). Those are great for the Helpline shape — small services, lots
of cross-referencing. Onyx's edit patterns are dominated by four entity
types, and a tool per type returns more useful first-call output:

- `find_connector("CONFLUENCE")` → registry entry + class location in two lines.
- `find_route("/chat/send-message")` → the FastAPI handler, by route literal.
- `find_task("vespa_metadata_sync_task")` → the `@shared_task` line.
- `find_model("ChatSession")` → line + 5-line excerpt, without reading 6,300 lines.

The complete index of every Python def / call in the repo would be huge;
this server limits AST work to the four trees those entity types actually
live in.
