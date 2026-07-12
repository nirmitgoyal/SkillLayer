"""onyx-search MCP server — Onyx-shaped structured search.

The article: "the most sophisticated teams built MCP servers exposing
structured search as a tool Claude can call directly."

Helpline's MCP exposes generic Python AST primitives (where_is /
find_references / outline). Onyx is bigger and its work breaks down into a
small set of dominant entity types — connectors, FastAPI routes, Celery
tasks, SQLAlchemy models. This server exposes one tool per entity type,
each AST-based. Faster than reading huge files, more precise than grep.

Tools:
  - find_connector(source) : locate the connector class for a DocumentSource
                             enum value via backend/onyx/connectors/registry.py.
  - find_route(path)       : locate the FastAPI handler for an HTTP path
                             across backend/onyx/server/**/*.py.
  - find_task(name)        : locate a Celery @shared_task by name across
                             backend/onyx/background/celery/tasks/**.
  - find_model(name)       : locate a SQLAlchemy model class in the huge
                             backend/onyx/db/models.py (and the EE mirror)
                             without reading the whole file.

Runs over stdio; wired into the repo via .mcp.json.
Run directly:  uv run python tooling/onyx-search/server.py
"""

from __future__ import annotations

import ast
import functools
import os
from dataclasses import dataclass
from dataclasses import field
from pathlib import Path

from mcp.server.fastmcp import FastMCP

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())

_EXCLUDE_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "env",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "build",
        "dist",
        ".claude",
        ".tox",
        "site-packages",
    }
)

_HTTP_METHODS = frozenset({"get", "post", "put", "patch", "delete", "head", "options"})

mcp = FastMCP("onyx-search")


# --- helpers ------------------------------------------------------------------


@dataclass(frozen=True)
class _Hit:
    path: str
    line: int
    detail: str
    kind: str = field(default="")


def _rel(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


@functools.lru_cache(maxsize=None)
def _read_lines(path: Path) -> tuple[str, ...]:
    """Read a text file and return its lines as a tuple. Cached per process
    for the same reason as _python_files — the MCP server is short-lived."""
    try:
        return tuple(path.read_text(encoding="utf-8").splitlines())
    except OSError:
        return ()


@functools.lru_cache(maxsize=None)
def _python_files(under: Path) -> tuple[Path, ...]:
    """Walk `under` and return every `*.py` file. Cached for the life of the
    process — the MCP server is short-lived per session, so stale-cache risk
    is acceptable. New files added mid-session are not picked up until the
    MCP process restarts."""
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(under):
        dirnames[:] = [d for d in dirnames if d not in _EXCLUDE_DIRS]
        for filename in filenames:
            if filename.endswith(".py"):
                files.append(Path(dirpath) / filename)
    return tuple(sorted(files))


def _parse(path: Path) -> ast.Module | None:
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return None


def _str_literal(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


# --- find_connector -----------------------------------------------------------


def _connector_hits(source: str) -> list[_Hit]:
    """Look up `source` (case-insensitive, accepts enum-name or slug) inside
    backend/onyx/connectors/registry.py's CONNECTOR_CLASS_MAP."""
    registry = ROOT / "backend" / "onyx" / "connectors" / "registry.py"
    tree = _parse(registry)
    if tree is None:
        return []
    needle = source.strip().upper().replace("-", "_")

    # Narrow to the module-level CONNECTOR_CLASS_MAP assignment. Walking the
    # whole tree would also pick up any function-local Dict keyed by
    # DocumentSource.* — brittle if such a dict is ever added.
    map_dict: ast.Dict | None = None
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            if (
                len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
                and stmt.targets[0].id == "CONNECTOR_CLASS_MAP"
                and isinstance(stmt.value, ast.Dict)
            ):
                map_dict = stmt.value
                break
        elif isinstance(stmt, ast.AnnAssign):
            if (
                isinstance(stmt.target, ast.Name)
                and stmt.target.id == "CONNECTOR_CLASS_MAP"
                and isinstance(stmt.value, ast.Dict)
            ):
                map_dict = stmt.value
                break
    if map_dict is None:
        return []

    hits: list[_Hit] = []
    for key, value in zip(map_dict.keys, map_dict.values):
        # Keys like DocumentSource.CONFLUENCE -> Attribute(attr="CONFLUENCE")
        attr_name: str | None = None
        if isinstance(key, ast.Attribute):
            attr_name = key.attr
        if attr_name is None or attr_name.upper() != needle:
            continue
        # Value is one of:
        #   - tuple form: ("onyx.connectors.confluence.connector", "ConfluenceConnector")
        #   - call form:  ConnectorMapping(module_path="...", class_name="...")
        module_lit: str | None = None
        class_lit: str | None = None
        if isinstance(value, ast.Tuple) and len(value.elts) == 2:
            module_lit = _str_literal(value.elts[0])
            class_lit = _str_literal(value.elts[1])
        elif isinstance(value, ast.Call):
            for kw in value.keywords:
                if kw.arg == "module_path":
                    module_lit = _str_literal(kw.value)
                elif kw.arg == "class_name":
                    class_lit = _str_literal(kw.value)
            # Positional fallback: ConnectorMapping("module", "Class")
            if module_lit is None and class_lit is None and len(value.args) >= 2:
                module_lit = _str_literal(value.args[0])
                class_lit = _str_literal(value.args[1])

        if module_lit and class_lit:
            hits.append(
                _Hit(
                    path=_rel(registry),
                    line=key.lineno,
                    detail=f"[registry] {attr_name} -> {module_lit}.{class_lit}",
                    kind="registry",
                )
            )
            # Resolve the implementation file for a second hit.
            # module_path is dotted relative to `backend/` (e.g.
            # "onyx.connectors.confluence.connector"), so build the file path
            # off `backend/`.
            impl_path = ROOT / "backend" / (module_lit.replace(".", "/") + ".py")
            if impl_path.is_file():
                impl_line = _find_class_line(impl_path, class_lit) or 1
                hits.append(
                    _Hit(
                        path=_rel(impl_path),
                        line=impl_line,
                        detail=f"[impl] class {class_lit}",
                        kind="impl",
                    )
                )
    return hits


def _find_class_line(path: Path, class_name: str) -> int | None:
    tree = _parse(path)
    if tree is None:
        return None
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return node.lineno
    return None


@mcp.tool()
def find_connector(source: str) -> str:
    """Locate a connector class by DocumentSource — e.g. "CONFLUENCE",
    "confluence", or "google-drive".

    Reads `backend/onyx/connectors/registry.py`'s `CONNECTOR_CLASS_MAP` via
    AST (not substring), then opens the registered module to point at the
    actual `class FooConnector` line. Returns the registry entry and the
    implementation location.
    """
    hits = _connector_hits(source)
    if not hits:
        return (
            f"no connector found for {source!r}. "
            f"Open backend/onyx/configs/constants.py to see DocumentSource values, "
            f"or backend/onyx/connectors/registry.py for the registered set."
        )
    lines = [f"{len(hits)} location(s) for connector {source!r}:"]
    for hit in hits:
        lines.append(f"  {hit.path}:{hit.line}  {hit.detail}")
    return "\n".join(lines)


# --- find_route ---------------------------------------------------------------


def _router_prefixes(tree: ast.Module) -> dict[str, str]:
    """Map module-level `<name> = APIRouter(prefix=...)` assignments to their
    prefix string. Default to "" when no prefix is declared. Handles multiple
    targets, e.g. `admin_router = router = APIRouter(...)`."""
    # Limitations (intentional — broaden later if Onyx adopts these patterns):
    #   - Only module-level assignments are scanned. Routers created inside
    #     `if/try/with` or function bodies (e.g. `if FF: router = APIRouter(...)`)
    #     are missed — their routes will be composed with prefix="".
    #   - Only the literal callee `APIRouter` is recognised. Aliased imports
    #     (`from fastapi import APIRouter as R`) and factory wrappers
    #     (`router = make_router(...)`) skip extraction.
    #   - Only string-literal `prefix=` values are extracted. Dynamic prefixes
    #     (`prefix=settings.PREFIX`, `prefix=f"/api/{VER}"`) resolve to "".
    prefixes: dict[str, str] = {}
    for stmt in tree.body:
        names: list[str] = []
        value: ast.expr | None = None
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name):
                    names.append(tgt.id)
            value = stmt.value
        elif isinstance(stmt, ast.AnnAssign):
            if isinstance(stmt.target, ast.Name):
                names.append(stmt.target.id)
            value = stmt.value
        if not names or value is None:
            continue
        if not isinstance(value, ast.Call):
            continue
        func = value.func
        callee: str | None = None
        if isinstance(func, ast.Name):
            callee = func.id
        elif isinstance(func, ast.Attribute):
            callee = func.attr
        if callee != "APIRouter":
            continue
        prefix = ""
        for kw in value.keywords:
            if kw.arg == "prefix":
                lit = _str_literal(kw.value)
                if lit is not None:
                    prefix = lit
                break
        for name in names:
            prefixes[name] = prefix
    return prefixes


def _compose_route(prefix: str, route: str) -> str:
    """Join an APIRouter prefix with a decorator route literal.

    Mirrors FastAPI's behavior — strip a trailing slash from the prefix and a
    leading slash from the route, join with a single '/', then collapse any
    trailing slash unless the result is '/'.
    """
    p = prefix.rstrip("/")
    r = route.lstrip("/")
    if not r:
        full = p or "/"
    else:
        full = f"{p}/{r}"
    if len(full) > 1:
        full = full.rstrip("/") or "/"
    return full


def _route_hits(http_path: str) -> list[_Hit]:
    """Search every backend/onyx/server/**/*.py (and EE mirror) for a router
    decorator whose composed path (APIRouter prefix + decorator literal)
    matches `http_path`."""
    server_root = ROOT / "backend" / "onyx" / "server"
    ee_server_root = ROOT / "backend" / "ee" / "onyx" / "server"
    targets: list[Path] = []
    for root_dir in (server_root, ee_server_root):
        if root_dir.is_dir():
            # Walk every .py file. Modules with no @router.* decorators cost
            # only a parse and yield zero hits — acceptable.
            targets.extend(_python_files(root_dir))

    needle = http_path.rstrip("/").lower() or "/"
    hits: list[_Hit] = []
    for path in targets:
        tree = _parse(path)
        if tree is None:
            continue
        prefixes = _router_prefixes(tree)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call):
                    continue
                func = dec.func
                method_name: str | None = None
                router_name: str | None = None
                if isinstance(func, ast.Attribute):
                    method_name = func.attr.lower()
                    if isinstance(func.value, ast.Name):
                        router_name = func.value.id
                if method_name not in _HTTP_METHODS:
                    continue
                if not dec.args:
                    continue
                route_arg = _str_literal(dec.args[0])
                if route_arg is None:
                    continue
                # Combine router prefix with route literal when the router
                # was declared at module scope; otherwise treat prefix as "".
                prefix = prefixes.get(router_name, "") if router_name else ""
                full_path = _compose_route(prefix, route_arg)
                if needle in full_path.lower():
                    label = router_name or "router"
                    hits.append(
                        _Hit(
                            path=_rel(path),
                            line=node.lineno,
                            detail=(
                                f"@{label}.{method_name}({full_path!r}) "
                                f"-> {node.name}(...)"
                            ),
                        )
                    )
    return hits


@mcp.tool()
def find_route(path: str) -> str:
    """Locate the FastAPI handler for an HTTP path — e.g. "/chat/send-message",
    "/persona", or a partial fragment like "chat/send".

    Walks every `.py` file under `backend/onyx/server/` and
    `backend/ee/onyx/server/`, AST-parses each, composes the router's
    `prefix=` with each decorator's route literal, and returns substring
    matches.
    """
    hits = _route_hits(path)
    if not hits:
        return (
            f"no FastAPI route matches {path!r}. "
            f"Check backend/onyx/server/ (and backend/ee/onyx/server/) for the right "
            f"feature module — routes can live in any `.py` file, not only `api.py`."
        )
    lines = [f"{len(hits)} route(s) matching {path!r}:"]
    for hit in hits:
        lines.append(f"  {hit.path}:{hit.line}  {hit.detail}")
    return "\n".join(lines)


# --- find_task ----------------------------------------------------------------


def _task_hits(name: str) -> list[_Hit]:
    """Search every backend/onyx/background/celery/tasks/** (and EE mirror) for
    a @shared_task whose `name=` matches, or whose decorated function name
    matches."""
    task_roots = [
        ROOT / "backend" / "onyx" / "background" / "celery" / "tasks",
        ROOT / "backend" / "ee" / "onyx" / "background" / "celery" / "tasks",
    ]
    targets: list[Path] = []
    for tr in task_roots:
        if tr.is_dir():
            targets.extend(_python_files(tr))

    needle = name.strip()
    hits: list[_Hit] = []
    for path in targets:
        tree = _parse(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                # @shared_task, @shared_task(...), @celery_app.task(...) etc.
                dec_name: str | None = None
                kw_name: str | None = None
                if isinstance(dec, ast.Name):
                    dec_name = dec.id
                elif isinstance(dec, ast.Attribute):
                    dec_name = dec.attr
                elif isinstance(dec, ast.Call):
                    func = dec.func
                    if isinstance(func, ast.Name):
                        dec_name = func.id
                    elif isinstance(func, ast.Attribute):
                        dec_name = func.attr
                    for kw in dec.keywords:
                        if kw.arg == "name":
                            kw_name = _str_literal(kw.value)
                if dec_name not in {"shared_task", "task"}:
                    continue
                if kw_name == needle or node.name == needle:
                    hits.append(
                        _Hit(
                            path=_rel(path),
                            line=node.lineno,
                            detail=(
                                f"@{dec_name}"
                                + (f"(name={kw_name!r})" if kw_name else "")
                                + f" -> {node.name}(...)"
                            ),
                        )
                    )
    return hits


@mcp.tool()
def find_task(name: str) -> str:
    """Locate a Celery task by name — e.g. "vespa_metadata_sync_task" or any
    string passed as the `name=` keyword to `@shared_task`.

    Walks `backend/onyx/background/celery/tasks/**` (and the EE mirror),
    AST-parses each module, and returns every `@shared_task` / `@*.task`
    decorator whose `name=` kwarg or wrapped function name matches.
    """
    hits = _task_hits(name)
    if not hits:
        return (
            f"no Celery task matches {name!r}. "
            f"Check backend/onyx/background/celery/tasks/ for the right area folder, "
            f"or backend/onyx/background/celery/tasks/beat_schedule.py for periodic tasks."
        )
    lines = [f"{len(hits)} task(s) matching {name!r}:"]
    for hit in hits:
        lines.append(f"  {hit.path}:{hit.line}  {hit.detail}")
    return "\n".join(lines)


# --- find_model ---------------------------------------------------------------


def _model_hits(name: str) -> list[_Hit]:
    """Search the giant models.py (and EE mirror) for `class <name>(...)`."""
    model_files = [
        ROOT / "backend" / "onyx" / "db" / "models.py",
        ROOT / "backend" / "ee" / "onyx" / "db" / "models.py",
    ]
    needle = name.strip()
    hits: list[_Hit] = []
    for path in model_files:
        if not path.is_file():
            continue
        tree = _parse(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            if node.name == needle:
                # 5-line excerpt around the class header.
                excerpt = _excerpt(path, node.lineno, lines_after=4)
                bases = ", ".join(ast.unparse(b) for b in node.bases) or ""
                detail = (
                    f"class {node.name}({bases}):" if bases else f"class {node.name}:"
                )
                hits.append(
                    _Hit(
                        path=_rel(path),
                        line=node.lineno,
                        detail=f"{detail}\n{excerpt}",
                    )
                )
    return hits


def _excerpt(path: Path, start: int, lines_after: int) -> str:
    lines = _read_lines(path)
    end = min(len(lines), start + lines_after)
    out: list[str] = []
    for n in range(start, end + 1):
        if 1 <= n <= len(lines):
            out.append(f"    {n}: {lines[n - 1]}")
    return "\n".join(out)


@mcp.tool()
def find_model(name: str) -> str:
    """Locate a SQLAlchemy model class — e.g. "ChatSession", "Persona", "User".

    `backend/onyx/db/models.py` is ~6,300 lines; reading it whole costs ~30k
    tokens. This tool AST-parses the file (and the EE mirror), finds
    `class <name>(...)`, and returns the line plus a 5-line excerpt so the
    base classes and the first few columns are visible without a full Read.
    """
    hits = _model_hits(name)
    if not hits:
        return (
            f"no SQLAlchemy model class named {name!r} found. "
            f"Try grepping `^class .*{name}` in backend/onyx/db/models.py to "
            f"find a near-match."
        )
    lines = [f"{len(hits)} model(s) named {name!r}:"]
    for hit in hits:
        lines.append(f"  {hit.path}:{hit.line}")
        lines.append(f"    {hit.detail}")
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
