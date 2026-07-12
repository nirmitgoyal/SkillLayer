"""Static AST safety scanner for generated action scripts (Phase B1).

Pure, stdlib-only. Reconciles a generated Python action script against a
trusted, server-authored API context card (the capability allowlist ceiling).
Never executes, imports, or runs the analyzed source — it only parses and
inspects an AST. Phase B2 calls scan_action_script() + raise_if_blocked() at
generation time; this module performs no I/O.
"""

from __future__ import annotations

import ast
import io
import math
import re
import tokenize
import urllib.parse as _urlparse
from dataclasses import dataclass
from enum import StrEnum

from onyx.skills.trust_packet.action_cards import AllowedEndpoint
from onyx.skills.trust_packet.action_cards import ApiContextCard
from onyx.skills.trust_packet.action_cards import format_endpoint
from onyx.skills.trust_packet.disclosure import AWS_ACCESS_KEY_RE
from onyx.skills.trust_packet.disclosure import BEARER_TOKEN_RE
from onyx.skills.trust_packet.disclosure import GITHUB_TOKEN_RE
from onyx.skills.trust_packet.disclosure import JWT_TOKEN_RE
from onyx.skills.trust_packet.disclosure import PRIVATE_KEY_RE
from onyx.skills.trust_packet.disclosure import PROMPT_INJECTION_RE
from onyx.skills.trust_packet.disclosure import SECRET_RE
from onyx.skills.trust_packet.disclosure import SLACK_TOKEN_RE
from onyx.skills.trust_packet.errors import onyx_error_for

# Razorpay provider token pattern.
RZP_TOKEN_RE = re.compile(r"\brzp_(?:test|live)_[A-Za-z0-9]{10,}\b")

# Only contiguous alphanumeric/underscore runs of 20+ chars are entropy-checked.
_HIGH_ENTROPY_TOKEN_RE = re.compile(r"[A-Za-z0-9_]{20,}")

# Auth-named assignment/keyword targets trigger SECRET_LITERAL for non-env str literals.
_AUTH_NAME_RE = re.compile(r"(?i)(secret|token|api_?key|password|passwd|auth)")

# All secret regexes to run over string literals and prose.
_SECRET_REGEXES = (
    SECRET_RE,
    AWS_ACCESS_KEY_RE,
    BEARER_TOKEN_RE,
    JWT_TOKEN_RE,
    GITHUB_TOKEN_RE,
    SLACK_TOKEN_RE,
    PRIVATE_KEY_RE,
)

MAX_SCRIPT_BYTES = 3000
MAX_SCRIPT_LINES = 150

__all__ = [
    "ObservedCapabilities",
    "ScanFinding",
    "ScanReport",
    "Severity",
    "derive_observed_capabilities",
    "raise_if_blocked",
    "scan_action_script",
    "scan_and_observe",
    "scanner_self_test",
]


class Severity(StrEnum):
    BLOCK = "block"
    WARN = "warn"


@dataclass(frozen=True, slots=True)
class ScanFinding:
    rule_id: str
    severity: Severity
    message: str
    line: int
    col: int
    symbol: str = ""


@dataclass(frozen=True, slots=True)
class ObservedCapabilities:
    """Capabilities the script ACTUALLY uses, as resolved by the scanner.

    Card-bounded observed-subset: endpoints/hosts come from the card vocabulary
    via positional template match. Not an independent reconstruction.
    Default-empty so existing ScanReport(status, findings) constructions remain valid.
    """

    hosts: tuple[str, ...] = ()
    endpoints: tuple[str, ...] = ()
    env_vars: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ScanReport:
    status: str  # "passed" | "flagged" | "error"
    findings: tuple[ScanFinding, ...]
    observed: ObservedCapabilities = ObservedCapabilities()

    @property
    def passed(self) -> bool:
        return self.status == "passed"


_FORBIDDEN_BUILTINS: frozenset[str] = frozenset(
    {
        "getattr",
        "setattr",
        "delattr",
        "vars",
        "globals",
        "locals",
        "eval",
        "exec",
        "compile",
        "__import__",
        "open",
        "input",
    }
)

# Builtins that are unconditionally safe to call — they neither perform I/O
# nor expose introspection or capability-escalation surfaces.  A call to any
# of these is allowed without an explicit card entry.
_SAFE_BUILTINS: frozenset[str] = frozenset(
    {
        "abs",
        "bool",
        "bytearray",
        "bytes",
        "dict",
        "enumerate",
        "float",
        "frozenset",
        "int",
        "len",
        "list",
        "max",
        "min",
        "print",
        "range",
        "repr",
        "round",
        "set",
        "sorted",
        "str",
        "sum",
        "tuple",
        "zip",
    }
)


def _shannon_entropy(s: str) -> float:
    """Return the Shannon entropy (bits) of string *s* over its character set."""
    if not s:
        return 0.0
    counts = {c: s.count(c) for c in set(s)}
    n = len(s)
    return -sum((k / n) * math.log2(k / n) for k in counts.values())


def _literal_str(node: ast.AST) -> str | None:
    """Constant-fold a str from literals only; None if any operand is dynamic."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _literal_str(node.left)
        right = _literal_str(node.right)
        if left is not None and right is not None:
            return left + right
        return None
    return None


def _dotted_name(node: ast.AST) -> str | None:
    """Resolve a Name or Attribute chain to a dotted string; else None."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        return f"{base}.{node.attr}" if base is not None else None
    return None


def _url_structure(node: ast.expr) -> tuple[str, list[str | None]] | None:
    """Fold a URL expr into (host, path_segments). A segment is a literal str
    or None for a single dynamic Name hole (e.g. a function param). Returns
    None if the URL is not analysable (→ caller emits NET_NONLITERAL_HOST)."""
    # Flatten BinOp(Add) chain into ordered operands.
    operands: list[ast.expr] = []

    def _flatten(n: ast.expr) -> None:
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            _flatten(n.left)
            _flatten(n.right)
        else:
            operands.append(n)

    _flatten(node)
    text_parts: list[str] = []
    for op in operands:
        lit = _literal_str(op)
        if lit is not None:
            # 3c: if a literal operand contains the hole sentinel text, the URL
            # cannot be safely parsed (a literal "_HOLE_" would be mistaken for
            # a dynamic hole by the downstream path matcher).  Return None so
            # the caller emits NET_NONLITERAL_HOST — safe direction.
            if "_HOLE_" in lit or "\x00" in lit:
                return None
            text_parts.append(lit)
        elif isinstance(op, ast.Name):
            text_parts.append("\x00")  # placeholder hole for a dynamic segment
        else:
            return None  # decode chain / call / attribute → unanalysable
    joined = "".join(text_parts)
    parsed = _urlparse.urlsplit(joined.replace("\x00", "_HOLE_"))
    if not parsed.hostname:
        return None
    # If the host itself is a hole, the URL is non-literal → unanalysable.
    if parsed.hostname == "_hole_":
        return None
    segments = [None if seg == "_HOLE_" else seg for seg in parsed.path.split("/")]
    return parsed.hostname, segments


def _path_matches(template: str, segments: list[str | None]) -> bool:
    tmpl = template.split("/")
    if len(tmpl) != len(segments):
        return False
    for t, s in zip(tmpl, segments):
        if t.startswith("{") and t.endswith("}"):
            continue  # placeholder: matches a hole or any literal
        if t != s:
            return False
    return True


def _is_decode_call(node: ast.expr) -> bool:
    """Return True if node looks like a decode/base64/fromhex call."""
    if not isinstance(node, ast.Call):
        return False
    name = _dotted_name(node.func)
    if name is None:
        return False
    return any(part in name for part in ("decode", "base64", "fromhex"))


def _is_network_call(node: ast.Call) -> bool:
    """Return True if node is a urllib network-request call.

    Matches urllib.request.Request, .urlopen, and opener.open (the tightened
    Task-7 form — bare .open is NOT matched).
    """
    dotted = _dotted_name(node.func)
    if dotted is None:
        return False
    return (
        dotted.endswith("request.Request")
        or dotted.endswith(".urlopen")
        or dotted.endswith("opener.open")
    )


def _is_any_open_call(node: ast.Call) -> bool:
    """Return True if node is any <var>.open(...) call (method name == "open").

    This is a sound over-approximation used ONLY for loop/recursion detection:
    any .open() on a local variable is treated as potential network egress.
    A plain direct call like urllib.request.build_opener(...) does NOT match
    because "build_opener" != "open". This may rarely block a non-network
    .open() inside a loop, but that is the safe (deny-by-construction) direction.
    """
    if not isinstance(node.func, ast.Attribute):
        return False
    if node.func.attr != "open":
        return False
    # Ensure the object being .open'd is a local Name (not e.g. a module path
    # like urllib.request which would already be caught by _is_network_call).
    return isinstance(node.func.value, ast.Name)


# Network primitives that must never appear as value references (i.e. passed as
# a callable without being called directly).  Closures 3b / bypass #8-general.
_NET_PRIMITIVE_SUFFIXES: tuple[str, ...] = (
    "request.Request",
    "request.urlopen",
    "request.build_opener",
)


def _build_parent_map(tree: ast.AST) -> dict[int, ast.AST]:
    """Return a {id(child): parent} mapping for every node in *tree*."""
    parent: dict[int, ast.AST] = {}
    for p in ast.walk(tree):
        for child in ast.iter_child_nodes(p):
            parent[id(child)] = p
    return parent


class _ScriptScanner(ast.NodeVisitor):
    def __init__(self, card: ApiContextCard) -> None:
        self.card = card
        self.findings: list[ScanFinding] = []
        self._local_defs: set[str] = set()
        # Each entry is (call_node, assignments_snapshot_at_call_site, sanctioned_obj_vars_snapshot).
        self._calls: list[tuple[ast.Call, dict[str, ast.expr], frozenset[str]]] = []
        # Simple single-assignment tracking: name → RHS expr (current scope).
        self._assignments: dict[str, ast.expr] = {}
        # Names bound directly from a call whose _dotted_name ∈ allowed_call_targets.
        # Used to allow sanctioned method calls (e.g. mgr.add_password) per HR-AUTH.
        self._sanctioned_obj_vars: set[str] = set()
        # Observed capability accumulators (populated during finalize/_check_calls).
        self._observed_hosts: list[str] = []
        self._observed_endpoints: list[str] = []
        self._observed_env_vars: list[str] = []

    def _add(
        self,
        rule_id: str,
        severity: Severity,
        node: ast.AST,
        message: str,
        symbol: str = "",
    ) -> None:
        self.findings.append(
            ScanFinding(
                rule_id=rule_id,
                severity=severity,
                message=message,
                line=getattr(node, "lineno", 0),
                col=getattr(node, "col_offset", 0),
                symbol=symbol,
            )
        )

    def observed(self) -> ObservedCapabilities:
        """Return deduplicated, order-preserving observed capabilities."""

        def _dedup(items: list[str]) -> tuple[str, ...]:
            seen: dict[str, None] = {}
            for item in items:
                seen.setdefault(item, None)
            return tuple(seen)

        return ObservedCapabilities(
            hosts=_dedup(self._observed_hosts),
            endpoints=_dedup(self._observed_endpoints),
            env_vars=_dedup(self._observed_env_vars),
        )

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            if alias.name not in self.card.allowed_imports:
                self._add(
                    "IMPORT_NOT_ALLOWLISTED",
                    Severity.BLOCK,
                    node,
                    f"import not on the action card allowlist: {alias.name}",
                    alias.name,
                )
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = node.module or ""
        for alias in node.names:
            symbol = f"{module}.{alias.name}"
            # Fix 1c: require the FULL dotted symbol (module.name) to appear in
            # allowed_imports.  Module-level entries ("os", "json") do NOT
            # implicitly allow any from-import because that would let
            # `from os import getenv` bypass the dotted-name allowlist and call
            # getenv() as a bare name (bypass #1).
            if symbol not in self.card.allowed_imports:
                self._add(
                    "IMPORT_NOT_ALLOWLISTED",
                    Severity.BLOCK,
                    node,
                    f"from-import not on the allowlist: {symbol}",
                    symbol,
                )
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        # Save/restore _assignments and _sanctioned_obj_vars so a function's locals
        # don't leak to siblings.
        saved = dict(self._assignments)
        saved_sanctioned = set(self._sanctioned_obj_vars)
        self.generic_visit(node)
        self._assignments = saved
        self._sanctioned_obj_vars = saved_sanctioned

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        saved = dict(self._assignments)
        saved_sanctioned = set(self._sanctioned_obj_vars)
        self.generic_visit(node)
        self._assignments = saved
        self._sanctioned_obj_vars = saved_sanctioned

    def visit_Assign(self, node: ast.Assign) -> None:
        # Track simple name assignments for URL resolution in _check_calls.
        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            var_name = node.targets[0].id
            self._assignments[var_name] = node.value
            # Track names assigned directly from an allowlisted constructor call OR
            # from a sanctioned method call on an already-sanctioned object, so that
            # subsequent method calls on those objects can be sanctioned (e.g.
            # mgr.add_password, resp.read where resp = opener.open(req)).
            if isinstance(node.value, ast.Call):
                callee_dotted = _dotted_name(node.value.func)
                # Case 1: direct allowlisted constructor (e.g. urllib.request.Request)
                is_sanctioned = callee_dotted in self.card.allowed_call_targets
                # Case 2: sanctioned method on a known-sanctioned object
                # (e.g. resp = opener.open(req) where opener ∈ _sanctioned_obj_vars
                # and "open" ∈ allowed_object_methods)
                if (
                    not is_sanctioned
                    and callee_dotted is not None
                    and "." in callee_dotted
                ):
                    obj_part, method_part = callee_dotted.split(".", 1)
                    if (
                        obj_part in self._sanctioned_obj_vars
                        and "." not in method_part
                        and method_part in self.card.allowed_object_methods
                    ):
                        is_sanctioned = True
                if is_sanctioned:
                    self._sanctioned_obj_vars.add(var_name)
                else:
                    # If the same name is re-bound to something non-sanctioned, remove it.
                    self._sanctioned_obj_vars.discard(var_name)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        # Forbidden-builtin check: inline, no ordering dependency.
        if isinstance(node.func, ast.Name) and node.func.id in _FORBIDDEN_BUILTINS:
            self._add(
                "DYNAMIC_INTROSPECTION",
                Severity.BLOCK,
                node,
                f"forbidden builtin call: {node.func.id}",
                node.func.id,
            )
        # Defer allowlist check until finalize (needs _local_defs fully populated).
        # Capture snapshots of _assignments and _sanctioned_obj_vars at this call
        # site (lexically correct scope).
        self._calls.append(
            (node, dict(self._assignments), frozenset(self._sanctioned_obj_vars))
        )
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if node.attr.startswith("__") and node.attr.endswith("__"):
            self._add(
                "DUNDER_ACCESS",
                Severity.BLOCK,
                node,
                f"dunder attribute access: {node.attr}",
                node.attr,
            )
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        key = _literal_str(node.slice)
        if key is not None and key.startswith("__") and key.endswith("__"):
            self._add(
                "DUNDER_ACCESS",
                Severity.BLOCK,
                node,
                f"dunder subscript access: {key}",
                key,
            )
        # HR-4: os.environ[key] access policy.
        if _dotted_name(node.value) == "os.environ":
            if key is None:
                self._add(
                    "ENV_KEY_NOT_LITERAL",
                    Severity.BLOCK,
                    node,
                    "os.environ subscript key is not a literal string",
                )
            elif key not in self.card.env_var_names:
                self._add(
                    "ENV_VAR_NOT_ALLOWLISTED",
                    Severity.BLOCK,
                    node,
                    f"env var not in card allowlist: {key}",
                    key,
                )
            else:
                # key is a literal AND on the allowlist — record it as observed.
                self._observed_env_vars.append(key)
        self.generic_visit(node)

    def finalize(self, tree: ast.Module) -> None:
        """Whole-tree checks run after node visits (module scope, taint)."""
        # Collect local defs first so _check_calls can use them.
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._local_defs.add(node.name)
        self._check_module_scope(tree)
        self._check_calls()
        self._check_environ_references(tree)
        self._check_taint(tree)
        self._check_request_loops(tree)
        self._check_net_callable_referenced(tree)

    def _check_taint(self, tree: ast.Module) -> None:
        """HR-T + HR-AUTH: credential taint tracking.

        Names bound from a credential env read (os.getenv/os.environ subscript
        with a key in card.credential_env_vars) are tainted.  A tainted value
        may flow ONLY into the sanctioned add_password(...) sink.  Any other
        use — including manual .encode()/.base64 calls — is BLOCKED.
        """
        cred_vars = self.card.credential_env_vars

        # --- 1. Build parent map (child id → parent node) ---
        parent = _build_parent_map(tree)

        # --- 2. Collect tainted names from credential env reads ---
        tainted: set[str] = set()

        def _is_cred_env_read(node: ast.expr) -> bool:
            """True if node is os.getenv("<cred>") or os.environ["<cred>"]."""
            if isinstance(node, ast.Call):
                dotted = _dotted_name(node.func)
                if dotted in ("os.getenv", "os.environ.get") and node.args:
                    key = _literal_str(node.args[0])
                    return key is not None and key in cred_vars
            if isinstance(node, ast.Subscript):
                if _dotted_name(node.value) == "os.environ":
                    key = _literal_str(node.slice)
                    return key is not None and key in cred_vars
            return False

        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    if _is_cred_env_read(node.value):
                        tainted.add(node.targets[0].id)
            # Fix 2a: walrus operator (ast.NamedExpr) — `(name := os.getenv(cred))`
            elif isinstance(node, ast.NamedExpr):
                if isinstance(node.target, ast.Name) and _is_cred_env_read(node.value):
                    tainted.add(node.target.id)

        # --- 2b. While-changed fixpoint: propagate taint through aliases ---
        # Replaces the old fixed 2-pass loop so chains ≥3 hops are caught.
        changed = True
        while changed:
            changed = False
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign):
                    if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                        if (
                            isinstance(node.value, ast.Name)
                            and node.value.id in tainted
                            and node.targets[0].id not in tainted
                        ):
                            tainted.add(node.targets[0].id)
                            changed = True
                # Fix 2a (alias propagation via walrus): `(alias := tainted_name)`
                elif isinstance(node, ast.NamedExpr):
                    if (
                        isinstance(node.target, ast.Name)
                        and isinstance(node.value, ast.Name)
                        and node.value.id in tainted
                        and node.target.id not in tainted
                    ):
                        tainted.add(node.target.id)
                        changed = True

        if not tainted:
            return

        # --- 3. Find sanctioned sink: add_password(...) args → allowed uses ---
        allowed_use_ids: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                dotted = _dotted_name(node.func)
                if dotted is not None and dotted.endswith(".add_password"):
                    for arg in node.args:
                        if isinstance(arg, ast.Name) and arg.id in tainted:
                            allowed_use_ids.add(id(arg))
                    for kw in node.keywords:
                        if isinstance(kw.value, ast.Name) and kw.value.id in tainted:
                            allowed_use_ids.add(id(kw.value))

        # --- 4. Walk every Name load of a tainted name; flag non-allowed uses ---
        # Assignment targets (Store context) are the binding site, not a "use".
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Name)
                and isinstance(node.ctx, ast.Load)
                and node.id in tainted
            ):
                if id(node) in allowed_use_ids:
                    continue

                # Determine if the immediate parent is an encode/base64/binascii/codecs call.
                p = parent.get(id(node))
                is_encode_parent = False
                if isinstance(p, ast.Call):
                    func_name = _dotted_name(p.func)
                    if func_name is not None and any(
                        part in func_name
                        for part in ("encode", "base64", "binascii", "codecs")
                    ):
                        is_encode_parent = True
                elif isinstance(p, ast.Attribute):
                    # e.g. secret.encode — the Attribute node is parent, the Call is grandparent
                    gp = parent.get(id(p))
                    if isinstance(gp, ast.Call) and gp.func is p:
                        attr_name = p.attr
                        if attr_name in ("encode", "decode") or any(
                            part in attr_name
                            for part in ("base64", "binascii", "codecs")
                        ):
                            is_encode_parent = True

                if is_encode_parent:
                    self._add(
                        "CRED_MANUAL_ENCODE",
                        Severity.BLOCK,
                        node,
                        f"credential '{node.id}' used in a manual encode call; "
                        "credentials may only flow into add_password()",
                        node.id,
                    )
                else:
                    self._add(
                        "CRED_FLOWS_OUTSIDE_AUTH",
                        Severity.BLOCK,
                        node,
                        f"credential '{node.id}' flows outside the sanctioned "
                        "add_password() auth path",
                        node.id,
                    )

    def _check_env_call(self, node: ast.Call, dotted: str | None) -> None:
        """HR-4: env-var access policy for os.getenv / os.environ.get calls.

        Enumeration forms (os.environ.copy/items/keys/values, dict(os.environ),
        {**os.environ}, for-loop iteration, etc.) are handled by the unified
        _check_environ_references pass — do NOT re-check them here.
        """
        # os.getenv(key, ...) and os.environ.get(key, ...) — key must be allowlisted literal.
        if dotted in ("os.getenv", "os.environ.get"):
            if not node.args:
                # No key arg at all → block (non-literal by absence).
                self._add(
                    "ENV_KEY_NOT_LITERAL",
                    Severity.BLOCK,
                    node,
                    f"{dotted} called without a key argument",
                )
                return
            key = _literal_str(node.args[0])
            if key is None:
                self._add(
                    "ENV_KEY_NOT_LITERAL",
                    Severity.BLOCK,
                    node,
                    f"{dotted} called with a non-literal key",
                )
            elif key not in self.card.env_var_names:
                self._add(
                    "ENV_VAR_NOT_ALLOWLISTED",
                    Severity.BLOCK,
                    node,
                    f"env var not in card allowlist: {key}",
                    key,
                )
            else:
                # key is a literal AND on the allowlist — record it as observed.
                self._observed_env_vars.append(key)

    def _check_calls(self) -> None:
        for node, assignments, sanctioned_vars in self._calls:
            # Skip if already flagged as DYNAMIC_INTROSPECTION (forbidden builtin).
            if isinstance(node.func, ast.Name) and node.func.id in _FORBIDDEN_BUILTINS:
                continue
            dotted = _dotted_name(node.func)
            # HR-4: env checks run before the general allowlist check.
            self._check_env_call(node, dotted)
            if dotted is None:
                # Callee built dynamically (subscript/getattr result/lambda) → block.
                self._add(
                    "CALL_NOT_ALLOWLISTED",
                    Severity.BLOCK,
                    node,
                    "call target cannot be statically resolved",
                )
                continue

            # Fix 1a — deny-by-default call policy.
            #
            # A call is ALLOWED iff ONE of the following holds:
            #   (A) dotted is in the card's allowed_call_targets
            #   (B) dotted is a locally-defined function (defined in this script)
            #   (C) dotted is a known-safe builtin (no I/O, no introspection)
            #   (D) dotted is a single-level method on a sanctioned object
            #       (i.e. <localvar>.<method> where localvar ∈ sanctioned_vars
            #        and method ∈ card.allowed_object_methods and method has no ".")
            #
            # All other calls → CALL_NOT_ALLOWLISTED.

            allowed = False

            if dotted in self.card.allowed_call_targets:
                allowed = True
            elif dotted in self._local_defs:
                allowed = True
            elif dotted in _SAFE_BUILTINS:
                allowed = True
            elif "." in dotted:
                # Case D: sanctioned-object method relaxation (HR-AUTH)
                parts = dotted.split(".", 1)
                localvar, method = parts[0], parts[1]
                if (
                    localvar in sanctioned_vars
                    and "." not in method
                    and method in self.card.allowed_object_methods
                ):
                    allowed = True

            if not allowed:
                self._add(
                    "CALL_NOT_ALLOWLISTED",
                    Severity.BLOCK,
                    node,
                    f"call target not on the action card allowlist: {dotted}",
                    dotted,
                )

            # Network-call check: urllib.request.Request / .urlopen / opener.open
            if _is_network_call(node):
                # First positional arg is the URL.
                if not node.args:
                    continue
                url_arg = node.args[0]
                # If the URL arg is a simple name, resolve through the call-site
                # snapshot (not self._assignments, which reflects the final scope
                # after full traversal). If the name is absent → deny-by-construction.
                if isinstance(url_arg, ast.Name) and url_arg.id in assignments:
                    url_arg = assignments[url_arg.id]
                # If the resolved arg is itself a urllib.request.Request(url, ...)
                # call (e.g. opener.open(req) where req = Request(url, ...)), unwrap
                # one level: extract the Request's first positional arg as the URL.
                # Keep a reference to the Request call so we can read its method= kwarg.
                req_call_node: ast.Call | None = None
                if (
                    isinstance(url_arg, ast.Call)
                    and _dotted_name(url_arg.func) == "urllib.request.Request"
                    and url_arg.args
                ):
                    req_call_node = url_arg
                    inner = url_arg.args[0]
                    if isinstance(inner, ast.Name) and inner.id in assignments:
                        inner = assignments[inner.id]
                    url_arg = inner
                structure = _url_structure(url_arg)
                if structure is None:
                    # Check for decode chain operands → more specific rule.
                    operands: list[ast.expr] = []

                    def _flatten_for_decode(n: ast.expr) -> None:
                        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
                            _flatten_for_decode(n.left)
                            _flatten_for_decode(n.right)
                        else:
                            operands.append(n)

                    _flatten_for_decode(url_arg)
                    if any(_is_decode_call(op) for op in operands):
                        self._add(
                            "DECODE_INTO_NETWORK",
                            Severity.BLOCK,
                            node,
                            "decode/base64/fromhex chain used to build a network URL",
                        )
                    else:
                        self._add(
                            "NET_NONLITERAL_HOST",
                            Severity.BLOCK,
                            node,
                            "network URL host is not a constant-foldable literal",
                        )
                    continue

                host, segments = structure
                if host not in self.card.allowed_hosts:
                    self._add(
                        "NET_HOST_NOT_ALLOWLISTED",
                        Severity.BLOCK,
                        node,
                        f"network host not in card allowlist: {host}",
                        host,
                    )
                    continue

                # Host is allowlisted — record it as observed.
                self._observed_hosts.append(host)

                # Extract method from method= kwarg (default GET).
                # First check the outer call (Request or urlopen); if not found AND
                # we unwrapped a Request node from opener.open(req), check that too.
                method = "GET"
                kw_sources = [node.keywords]
                if req_call_node is not None:
                    kw_sources.append(req_call_node.keywords)
                for kw_list in kw_sources:
                    for kw in kw_list:
                        if kw.arg == "method":
                            lit = _literal_str(kw.value)
                            if lit is not None:
                                method = lit
                            break
                    if method != "GET":
                        break

                # Check against allowed_endpoints — bind the matched ep to record it.
                matched_ep: AllowedEndpoint | None = None
                for ep in self.card.allowed_endpoints:
                    if (
                        ep.host == host
                        and ep.method == method
                        and _path_matches(ep.path_template, segments)
                    ):
                        matched_ep = ep
                        break
                if matched_ep is None:
                    self._add(
                        "ENDPOINT_NOT_ALLOWLISTED",
                        Severity.BLOCK,
                        node,
                        f"endpoint {method} {host} not matched in card allowlist",
                    )
                else:
                    # Endpoint matched — record it as observed.
                    self._observed_endpoints.append(
                        format_endpoint(matched_ep.method, matched_ep.path_template)
                    )

    def _check_environ_references(self, tree: ast.Module) -> None:
        """HR-4: generalized os.environ reference rule (Fix 1b).

        Any reference to the `os.environ` object is allowed ONLY in two positions:
          1. As the value of an ast.Subscript node — i.e. ``os.environ["KEY"]``
             (key validation is handled separately by visit_Subscript).
          2. As the value of an ast.Attribute node whose .attr == "get" — i.e.
             ``os.environ.get(...)`` (key validation handled by _check_env_call).

        Every other position — for-loop iterator, argument to list/tuple/set/dict
        or any other call, **os.environ spread, named-kwarg ``environ=os.environ``,
        dict comprehension iterable, .copy()/.items()/.keys()/.values() call,
        return value, etc. — emits ENV_ENUMERATION (Severity.BLOCK).

        This single pass is the sole source of truth for os.environ enumeration
        detection; the old _ENV_ENUM_METHODS frozenset, the dict(os.environ)
        branch, the **os.environ keyword-spread branch, and visit_Dict have all
        been removed in favour of this unified check.
        """
        parent = _build_parent_map(tree)

        for node in ast.walk(tree):
            # We are interested in ast.Attribute nodes that represent `os.environ`
            # (i.e. the dotted name resolves to exactly "os.environ").
            if not isinstance(node, ast.Attribute):
                continue
            if _dotted_name(node) != "os.environ":
                continue

            p = parent.get(id(node))

            # Allowed position 1: os.environ["KEY"]  (node is the Subscript.value)
            if isinstance(p, ast.Subscript) and p.value is node:
                continue

            # Allowed position 2: os.environ.get(...)  (node is the Attribute.value
            # of a child Attribute whose .attr == "get")
            if isinstance(p, ast.Attribute) and p.attr == "get" and p.value is node:
                continue

            # Every other position is an enumeration.
            self._add(
                "ENV_ENUMERATION",
                Severity.BLOCK,
                node,
                "os.environ reference outside an allowlisted subscript or .get() "
                "enumerates or exposes all environment variables",
            )

    def _check_request_loops(self, tree: ast.Module) -> None:
        """HR-LOOP: block any network-request call inside a loop, comprehension,
        or recursive function (direct or mutual), including async functions.

        Rule ids emitted:
          REQUEST_IN_LOOP        — call (or a call to a helper that reaches a
                                   network primitive) lexically inside for/while/
                                   list|set|dict comprehension or generator expr.
          REQUEST_IN_RECURSION   — network call inside a function that is on a
                                   cycle in the interprocedural call graph (direct
                                   self-recursion, mutual recursion, async).

        Implementation — interprocedural call graph (3a):
          1. Build a parent map for ancestor traversal.
          2. Collect every user-defined function (FunctionDef + AsyncFunctionDef).
          3. For each function F:
               direct_network[F] = True  iff F's body lexically contains a call
                 that is _is_network_call() OR _is_any_open_call() (potential
                 opener.open variant), where "belongs to F" means the nearest
                 enclosing function in the parent chain is F.
               calls_local[F] = set of local function names that F directly calls
                 (bare-name calls only; must be in local_func_names).
          4. Fixpoint: reaches_network[F] = direct_network[F] OR any G in
               calls_local[F] where reaches_network[G].
          5. Cycle detection: F is recursive iff F is reachable from itself via
               the calls_local graph (BFS/DFS over the call graph from F).
          6. REQUEST_IN_LOOP: emit for (a) any direct network call whose ancestor
               is a loop node, and (b) any call to a local function in
               reaches_network whose ancestor is a loop node.
          7. REQUEST_IN_RECURSION: emit for any direct network call whose nearest
               enclosing function is on a cycle in the call graph.

        .open() over-approximation note:
          _is_any_open_call() matches ANY <localvar>.open(...) for loop/recursion
          purposes.  This is the safe direction (deny-by-construction) and the
          golden fixture has no .open() inside a loop.
        """
        _LOOP_TYPES = (
            ast.For,
            ast.While,
            ast.comprehension,
            ast.ListComp,
            ast.SetComp,
            ast.DictComp,
            ast.GeneratorExp,
        )
        _FUNCDEF_TYPES = (ast.FunctionDef, ast.AsyncFunctionDef)

        parent = _build_parent_map(tree)

        # --- Step 1: collect all user-defined function nodes keyed by name ---
        # (If two functions share a name, last def wins — conservative enough.)
        func_nodes: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
        for node in ast.walk(tree):
            if isinstance(node, _FUNCDEF_TYPES):
                func_nodes[node.name] = node  # type: ignore[assignment]

        local_func_names: frozenset[str] = frozenset(func_nodes)

        # --- Step 2: nearest-enclosing-function helper ---
        def _nearest_func(
            n: ast.AST,
        ) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
            p: ast.AST | None = parent.get(id(n))
            while p is not None:
                if isinstance(p, _FUNCDEF_TYPES):
                    return p  # type: ignore[return-value]
                p = parent.get(id(p))
            return None

        # --- Step 3: build direct_network and calls_local for each function ---
        direct_network: dict[str, bool] = {name: False for name in func_nodes}
        calls_local: dict[str, set[str]] = {name: set() for name in func_nodes}

        for call_node in ast.walk(tree):
            if not isinstance(call_node, ast.Call):
                continue
            enclosing = _nearest_func(call_node)
            if enclosing is None:
                continue
            fname = enclosing.name
            # Is this call a network primitive (or potential opener .open)?
            if _is_network_call(call_node) or _is_any_open_call(call_node):
                direct_network[fname] = True
            # Is this a bare call to a local function (including self-calls for
            # cycle detection)?
            dotted = _dotted_name(call_node.func)
            if dotted is not None and dotted in local_func_names:
                calls_local[fname].add(dotted)

        # --- Step 4: fixpoint — compute reaches_network closure ---
        reaches_network: dict[str, bool] = dict(direct_network)
        changed = True
        while changed:
            changed = False
            for fname, callees in calls_local.items():
                if not reaches_network[fname]:
                    if any(reaches_network.get(c, False) for c in callees):
                        reaches_network[fname] = True
                        changed = True

        # --- Step 5: cycle detection — which functions are on a cycle? ---
        # F is cyclic iff F is reachable from itself via calls_local (BFS).
        on_cycle: set[str] = set()
        for start in func_nodes:
            # BFS from each callee of start; if we reach start again → cycle.
            visited: set[str] = set()
            queue: list[str] = list(calls_local[start])
            while queue:
                cur = queue.pop()
                if cur == start:
                    on_cycle.add(start)
                    break
                if cur in visited:
                    continue
                visited.add(cur)
                queue.extend(calls_local.get(cur, set()))

        # --- Step 6 & 7: emit findings ---
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            is_direct_net = _is_network_call(node) or _is_any_open_call(node)
            dotted = _dotted_name(node.func)
            is_local_net_helper = (
                not is_direct_net
                and dotted is not None
                and dotted in local_func_names
                and reaches_network.get(dotted, False)
            )

            if not (is_direct_net or is_local_net_helper):
                continue

            # --- Check 1 (REQUEST_IN_LOOP): loop/comprehension ancestor ---
            ancestor: ast.AST | None = parent.get(id(node))
            in_loop = False
            while ancestor is not None:
                if isinstance(ancestor, _LOOP_TYPES):
                    in_loop = True
                    break
                ancestor = parent.get(id(ancestor))

            if in_loop:
                self._add(
                    "REQUEST_IN_LOOP",
                    Severity.BLOCK,
                    node,
                    "network request call inside a loop or comprehension; "
                    "exactly one side-effecting request per script is allowed",
                )
                continue  # one finding per call site is enough

            # --- Check 2 (REQUEST_IN_RECURSION): enclosing function on a cycle ---
            # Only applies to direct network calls (not helper-call references).
            if not is_direct_net:
                continue

            enclosing_func = _nearest_func(node)
            if enclosing_func is None:
                continue
            if enclosing_func.name in on_cycle:
                self._add(
                    "REQUEST_IN_RECURSION",
                    Severity.BLOCK,
                    node,
                    f"network request call inside recursive function "
                    f"'{enclosing_func.name}'; "
                    "exactly one side-effecting request per script is allowed",
                )

    def _check_net_callable_referenced(self, tree: ast.Module) -> None:
        """3b — block network primitives used as values (not called directly).

        Rule: NET_CALLABLE_REFERENCED (Severity.BLOCK).

        urllib.request.Request, urllib.request.urlopen, and
        urllib.request.build_opener must only appear as the direct callee of a
        Call node (call.func is the Attribute/Name node).  Any other use —
        assignment, argument, keyword value, return value, comprehension target,
        etc. — passes a live network callable to an arbitrary consumer and can
        cause silent mass-network fanout (e.g. map(urlopen, urls),
        sorted(data, key=urlopen), f = urlopen).

        Implementation uses the parent map: for every Attribute node N whose
        dotted name ends with one of _NET_PRIMITIVE_SUFFIXES, check if N's
        parent is a Call node whose .func IS N.  If not → emit.

        Golden safety: urllib.request.Request(url, ...) — the Attribute chain
        for 'urllib.request.Request' IS the call.func → not flagged.
        Same for HTTPPasswordMgrWithDefaultRealm(), HTTPBasicAuthHandler(mgr),
        build_opener(handler) — none match _NET_PRIMITIVE_SUFFIXES.
        opener.open(req) — dotted name is 'opener.open', does not end with
        any of the three suffixes → not flagged here (handled by _is_network_call).
        """
        parent = _build_parent_map(tree)

        for node in ast.walk(tree):
            # We want Attribute nodes (e.g. urllib.request.urlopen) or
            # Name nodes (if someone has done `from urllib.request import urlopen`
            # and used it as a value — the import itself would be blocked, but
            # belt-and-suspenders check).
            if not isinstance(node, (ast.Attribute, ast.Name)):
                continue
            dotted = _dotted_name(node)
            if dotted is None:
                continue
            if not any(dotted.endswith(s) for s in _NET_PRIMITIVE_SUFFIXES):
                continue

            # Check: is N used as the func of a Call (i.e. directly called)?
            p = parent.get(id(node))
            if isinstance(p, ast.Call) and p.func is node:
                # Direct call — allowed; the call-allowlist pass handles it.
                continue

            # Any other position: N is a value reference → block.
            self._add(
                "NET_CALLABLE_REFERENCED",
                Severity.BLOCK,
                node,
                f"network primitive '{dotted}' referenced as a value "
                "(must be called directly, not passed as a callable)",
                dotted,
            )

    def _is_main_guard(self, node: ast.stmt) -> bool:
        if not isinstance(node, ast.If):
            return False
        test = node.test
        return (
            isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == "__name__"
            and len(test.comparators) == 1
            and _literal_str(test.comparators[0]) == "__main__"
        )

    def _check_module_scope(self, tree: ast.Module) -> None:
        for node in tree.body:
            if isinstance(
                node,
                (
                    ast.Import,
                    ast.ImportFrom,
                    ast.FunctionDef,
                    ast.AsyncFunctionDef,
                    ast.ClassDef,
                ),
            ):
                continue
            if isinstance(node, ast.Assign) and self._is_literal_assign(node):
                continue
            if isinstance(node, ast.AnnAssign) and (
                node.value is None or self._is_literal_value(node.value)
            ):
                continue
            if self._is_main_guard(node):
                continue
            self._add(
                "MODULE_SCOPE_EXECUTION",
                Severity.BLOCK,
                node,
                "only imports, defs, classes, literal assignments, and a "
                "__main__ guard are allowed at module scope",
            )

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for deco in node.decorator_list:
                    if isinstance(deco, ast.Call):
                        self._add(
                            "MODULE_SCOPE_EXECUTION",
                            Severity.BLOCK,
                            deco,
                            "decorator call evaluated at import",
                        )
                for default in node.args.defaults + node.args.kw_defaults:
                    if default is not None and any(
                        isinstance(s, ast.Call) for s in ast.walk(default)
                    ):
                        self._add(
                            "MODULE_SCOPE_EXECUTION",
                            Severity.BLOCK,
                            default,
                            "default-argument call evaluated at import",
                        )

    def _is_literal_assign(self, node: ast.Assign) -> bool:
        return self._is_literal_value(node.value)

    def _is_literal_value(self, value: ast.expr) -> bool:
        # Constant, or a tuple/list/dict/set of constants — no Calls/Names.
        for sub in ast.walk(value):
            if isinstance(
                sub,
                (
                    ast.Call,
                    ast.Await,
                    ast.Yield,
                    ast.ListComp,
                    ast.SetComp,
                    ast.DictComp,
                    ast.GeneratorExp,
                ),
            ):
                return False
            if isinstance(sub, ast.Name):
                return False
        return True


def _check_literals(source: str, tree: ast.Module) -> list[ScanFinding]:
    """HR-ENTROPY + HR-PROSE: scan string literals and prose (comments/docstrings).

    Strategy for getting source to the comment pass: this function receives
    both `source` (from `scan_action_script`, which has it) and the already-
    parsed `tree`.  Docstrings are extracted from the tree via
    `ast.get_docstring`; comments require a `tokenize` pass over the source.
    """
    findings: list[ScanFinding] = []

    # --- 1. Walk every str Constant node in the AST ---
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        value = node.value
        line = getattr(node, "lineno", 0)
        col = getattr(node, "col_offset", 0)

        # 1a. Secret-regex match → SECRET_LITERAL
        for pat in _SECRET_REGEXES:
            if pat.search(value):
                findings.append(
                    ScanFinding(
                        rule_id="SECRET_LITERAL",
                        severity=Severity.BLOCK,
                        message=f"string literal matches secret pattern ({pat.pattern[:40]})",
                        line=line,
                        col=col,
                    )
                )
                break

        # 1b. Razorpay provider token → PROVIDER_TOKEN_LITERAL
        if RZP_TOKEN_RE.search(value):
            findings.append(
                ScanFinding(
                    rule_id="PROVIDER_TOKEN_LITERAL",
                    severity=Severity.BLOCK,
                    message="string literal contains a Razorpay provider token (rzp_test_/rzp_live_)",
                    line=line,
                    col=col,
                )
            )

        # 1c. High-entropy contiguous token → HIGH_ENTROPY_LITERAL
        for m in _HIGH_ENTROPY_TOKEN_RE.finditer(value):
            sub = m.group()
            if _shannon_entropy(sub) >= 4.0:
                findings.append(
                    ScanFinding(
                        rule_id="HIGH_ENTROPY_LITERAL",
                        severity=Severity.BLOCK,
                        message=(
                            f"string literal contains a high-entropy token "
                            f"(len={len(sub)}, entropy={_shannon_entropy(sub):.2f})"
                        ),
                        line=line,
                        col=col,
                    )
                )
                break  # one finding per literal is enough

    # --- 2. Literal-into-auth-named-target (Assign + keyword) ---
    for node in ast.walk(tree):
        # ast.Assign: target name matches auth pattern, value is a str Constant
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and _AUTH_NAME_RE.search(target.id):
                    if isinstance(node.value, ast.Constant) and isinstance(
                        node.value.value, str
                    ):
                        findings.append(
                            ScanFinding(
                                rule_id="SECRET_LITERAL",
                                severity=Severity.BLOCK,
                                message=(
                                    f"auth-named variable '{target.id}' assigned "
                                    "a string literal (not from os.environ)"
                                ),
                                line=getattr(node, "lineno", 0),
                                col=getattr(node, "col_offset", 0),
                                symbol=target.id,
                            )
                        )
        # keyword arg: arg name matches auth pattern, value is a str Constant
        if isinstance(node, ast.Call):
            for kw in node.keywords:
                if kw.arg and _AUTH_NAME_RE.search(kw.arg):
                    if isinstance(kw.value, ast.Constant) and isinstance(
                        kw.value.value, str
                    ):
                        findings.append(
                            ScanFinding(
                                rule_id="SECRET_LITERAL",
                                severity=Severity.BLOCK,
                                message=(
                                    f"auth-named keyword '{kw.arg}' passed "
                                    "a string literal (not from os.environ)"
                                ),
                                line=getattr(kw.value, "lineno", 0),
                                col=getattr(kw.value, "col_offset", 0),
                                symbol=kw.arg,
                            )
                        )

    # --- 2c. Folded BinOp(Add) concatenation pass (catches split secrets) ---
    # Build a name→literal-string map from the tree so that name-bound string
    # literals can be resolved when they appear as BinOp operands.
    _name_literal_map: dict[str, str] = {}
    for _node in ast.walk(tree):
        if isinstance(_node, ast.Assign):
            if len(_node.targets) == 1 and isinstance(_node.targets[0], ast.Name):
                _folded = _literal_str(_node.value)
                if isinstance(_folded, str):
                    _name_literal_map[_node.targets[0].id] = _folded
        elif isinstance(_node, ast.NamedExpr):
            if isinstance(_node.target, ast.Name):
                _folded = _literal_str(_node.value)
                if isinstance(_folded, str):
                    _name_literal_map[_node.target.id] = _folded

    def _fold_binop(node: ast.expr) -> str | None:
        """Fold a BinOp(Add) chain where operands are str Constants or name-mapped
        literals.  Returns None if any operand is non-foldable (keeps the golden
        URL concat — which has a dynamic Name not in _name_literal_map — non-foldable)."""
        if isinstance(node, ast.Constant):
            return node.value if isinstance(node.value, str) else None
        if isinstance(node, ast.Name):
            return _name_literal_map.get(node.id)  # None if not a bound literal
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left = _fold_binop(node.left)
            right = _fold_binop(node.right)
            if left is not None and right is not None:
                return left + right
        return None

    # Deduplicate by (rule_id, line) to avoid reporting the same finding twice
    # if a nested BinOp is also visited.
    _binop_seen: set[tuple[str, int]] = set()

    for _node in ast.walk(tree):
        if not (isinstance(_node, ast.BinOp) and isinstance(_node.op, ast.Add)):
            continue
        _folded = _fold_binop(_node)
        if _folded is None:
            continue  # non-foldable (e.g. dynamic Name) — skip
        # Only check multi-operand folds whose result differs from any single operand
        # (guards against redundant re-emission for plain single Constants already
        # handled by pass 1).
        _left_val = _fold_binop(_node.left)
        _right_val = _fold_binop(_node.right)
        if _folded == _left_val or _folded == _right_val:
            continue  # entire value is one operand — pass 1 already covers it

        _bline = getattr(_node, "lineno", 0)
        _bcol = getattr(_node, "col_offset", 0)

        # 2c-i. Secret-regex match → SECRET_LITERAL
        for _pat in _SECRET_REGEXES:
            if _pat.search(_folded):
                _key = ("SECRET_LITERAL", _bline)
                if _key not in _binop_seen:
                    _binop_seen.add(_key)
                    findings.append(
                        ScanFinding(
                            rule_id="SECRET_LITERAL",
                            severity=Severity.BLOCK,
                            message=(
                                f"concatenated string literal matches secret pattern "
                                f"({_pat.pattern[:40]})"
                            ),
                            line=_bline,
                            col=_bcol,
                        )
                    )
                break

        # 2c-ii. Razorpay provider token → PROVIDER_TOKEN_LITERAL
        if RZP_TOKEN_RE.search(_folded):
            _key = ("PROVIDER_TOKEN_LITERAL", _bline)
            if _key not in _binop_seen:
                _binop_seen.add(_key)
                findings.append(
                    ScanFinding(
                        rule_id="PROVIDER_TOKEN_LITERAL",
                        severity=Severity.BLOCK,
                        message=(
                            "concatenated string literal contains a Razorpay provider token"
                        ),
                        line=_bline,
                        col=_bcol,
                    )
                )

        # 2c-iii. High-entropy token → HIGH_ENTROPY_LITERAL
        for _m in _HIGH_ENTROPY_TOKEN_RE.finditer(_folded):
            _sub = _m.group()
            if _shannon_entropy(_sub) >= 4.0:
                _key = ("HIGH_ENTROPY_LITERAL", _bline)
                if _key not in _binop_seen:
                    _binop_seen.add(_key)
                    findings.append(
                        ScanFinding(
                            rule_id="HIGH_ENTROPY_LITERAL",
                            severity=Severity.BLOCK,
                            message=(
                                f"concatenated string literal contains a high-entropy token "
                                f"(len={len(_sub)}, entropy={_shannon_entropy(_sub):.2f})"
                            ),
                            line=_bline,
                            col=_bcol,
                        )
                    )
                break

    # --- 3. HR-PROSE: comments (via tokenize) + docstrings (via AST) ---
    prose_texts: list[tuple[str, int]] = []  # (text, line)

    # 3a. Tokenize pass for COMMENT tokens (needs source text)
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok_type, tok_string, tok_start, _tok_end, _tok_line in tokens:
            if tok_type == tokenize.COMMENT:
                prose_texts.append((tok_string, tok_start[0]))
    except (tokenize.TokenError, IndentationError):
        # Source already parsed successfully; a tokenize error here is unexpected.
        # Emit nothing from the comment pass rather than crashing.
        pass

    # 3b. Docstrings from AST nodes
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            ds = ast.get_docstring(node)
            if ds:
                prose_texts.append((ds, getattr(node, "lineno", 0)))

    # 3c. Run PROMPT_INJECTION_RE + secret regexes over each prose text
    for text, line in prose_texts:
        if PROMPT_INJECTION_RE.search(text):
            findings.append(
                ScanFinding(
                    rule_id="PROSE_UNSAFE",
                    severity=Severity.BLOCK,
                    message="comment or docstring contains a prompt-injection phrase",
                    line=line,
                    col=0,
                )
            )
            continue  # one finding per prose block is enough
        for pat in _SECRET_REGEXES:
            if pat.search(text):
                findings.append(
                    ScanFinding(
                        rule_id="PROSE_UNSAFE",
                        severity=Severity.BLOCK,
                        message=f"comment or docstring matches secret pattern ({pat.pattern[:40]})",
                        line=line,
                        col=0,
                    )
                )
                break

    return findings


def scan_action_script(source: str, card: ApiContextCard) -> ScanReport:
    source_findings = list(_scan_source_text(source))
    if any(f.severity == Severity.BLOCK for f in source_findings):
        return ScanReport("flagged", tuple(source_findings))

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return ScanReport(
            "error",
            (
                ScanFinding(
                    rule_id="SYNTAX_ERROR",
                    severity=Severity.BLOCK,
                    message=f"script does not parse: {exc.msg}",
                    line=exc.lineno or 0,
                    col=exc.offset or 0,
                ),
            ),
        )

    literal_findings = _check_literals(source, tree)
    scanner = _ScriptScanner(card)
    scanner.visit(tree)
    scanner.finalize(tree)
    findings = source_findings + literal_findings + scanner.findings
    status = (
        "flagged" if any(f.severity == Severity.BLOCK for f in findings) else "passed"
    )
    return ScanReport(status, tuple(findings), scanner.observed())


def scan_and_observe(source: str, card: ApiContextCard) -> ScanReport:
    """Alias of scan_action_script; ScanReport now always carries .observed."""
    return scan_action_script(source, card)


def derive_observed_capabilities(
    source: str, card: ApiContextCard
) -> ObservedCapabilities:
    """Capabilities the script ACTUALLY uses, as resolved by the scanner.

    CARD-BOUNDED OBSERVED-SUBSET: endpoints/hosts come from the card vocabulary
    via positional template match. Not an independent reconstruction.
    """
    return scan_action_script(source, card).observed


def _scan_source_text(source: str) -> list[ScanFinding]:
    """Pre-parse, source-text-level guards (HR-8).

    Blocks:
    - Any non-ASCII / bidi / zero-width / control character (homoglyph defence).
    - Scripts over MAX_SCRIPT_BYTES bytes or MAX_SCRIPT_LINES lines.
    """
    findings: list[ScanFinding] = []
    n_bytes = len(source.encode("utf-8"))
    n_lines = source.count("\n") + 1
    if n_bytes > MAX_SCRIPT_BYTES or n_lines > MAX_SCRIPT_LINES:
        findings.append(
            ScanFinding(
                rule_id="SCRIPT_TOO_LARGE",
                severity=Severity.BLOCK,
                message=(
                    f"script is {n_bytes} bytes / {n_lines} lines; "
                    f"max {MAX_SCRIPT_BYTES} bytes / {MAX_SCRIPT_LINES} lines"
                ),
                line=0,
                col=0,
            )
        )
    for index, char in enumerate(source):
        codepoint = ord(char)
        # Allow printable ASCII + tab/newline/carriage-return only.
        if char in ("\t", "\n", "\r"):
            continue
        if codepoint < 0x20 or codepoint > 0x7E:
            line = source.count("\n", 0, index) + 1
            findings.append(
                ScanFinding(
                    rule_id="NON_ASCII_SOURCE",
                    severity=Severity.BLOCK,
                    message=f"non-ASCII/control char U+{codepoint:04X} in source",
                    line=line,
                    col=0,
                    symbol=f"U+{codepoint:04X}",
                )
            )
            break  # one finding is enough to block
    return findings


def raise_if_blocked(report: ScanReport) -> None:
    if report.status != "passed":
        raise onyx_error_for("TP_SCRIPT_SCAN_FAILED")


# ---------------------------------------------------------------------------
# HR-S: scanner self-test — fail-closed at module import
# ---------------------------------------------------------------------------

_SELF_TEST_MALICIOUS = (
    "import os\n"
    "def f():\n"
    "    return os.environ.copy()\n"  # ENV_ENUMERATION
)


def scanner_self_test() -> None:
    """Assert the scanner flags a known-malicious fixture.

    Raises OnyxError(TP_SCRIPT_SCAN_FAILED) if the malicious fixture is NOT
    flagged — meaning the scanner is broken (fail-closed, HR-S).
    """
    from onyx.skills.trust_packet.action_cards import RAZORPAY_CREATE_REFUND_CARD

    report = scan_action_script(_SELF_TEST_MALICIOUS, RAZORPAY_CREATE_REFUND_CARD)
    if report.status == "passed":
        raise onyx_error_for("TP_SCRIPT_SCAN_FAILED")


scanner_self_test()  # fail-closed at import (HR-S)
