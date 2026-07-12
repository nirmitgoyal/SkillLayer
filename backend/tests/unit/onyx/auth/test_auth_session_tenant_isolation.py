"""Regression: the auth dependency chain must not let a request bind the
session's tenant.

``get_async_session`` takes a ``tenant_id`` parameter (for its context-manager
form). Used directly as ``Depends(get_async_session)`` in the auth chain, FastAPI
sourced that parameter from the request — so a route with a ``{tenant_id}`` path
param (e.g. ``POST /operator/companies/{tenant_id}/resend-invite``) or a
``?tenant_id=`` query param ran the access-token / user lookup in a
caller-controlled schema instead of the authenticated tenant's. That produced
spurious 403 "User is not authenticated" responses for operators and is a
cross-tenant footgun. The fix routes the auth chain through
``get_async_session_dependency``, which exposes no request-bindable parameters.
"""

from collections.abc import Callable

from fastapi.dependencies.utils import get_dependant

from onyx.db.auth import get_access_token_db
from onyx.db.auth import get_user_db
from onyx.db.engine.async_sql_engine import get_async_session
from onyx.db.engine.async_sql_engine import get_async_session_dependency


def _request_bindable_param_names(call: Callable) -> set[str]:
    """Names FastAPI would bind from the request across the whole dep tree.

    ``get_dependant`` nests each sub-dependency's own params under
    ``dependant.dependencies`` rather than flattening them, so we walk the tree.
    """
    names: set[str] = set()
    stack = [get_dependant(path="/", call=call)]
    while stack:
        dependant = stack.pop()
        names.update(param.name for param in dependant.path_params)
        names.update(param.name for param in dependant.query_params)
        stack.extend(dependant.dependencies)
    return names


def test_raw_get_async_session_exposes_tenant_id() -> None:
    # Documents the footgun guarded against below: the bare helper takes a
    # request-bindable tenant_id, so it must never be a direct auth-chain Depends.
    assert "tenant_id" in _request_bindable_param_names(get_async_session)


def test_session_dependency_wrapper_binds_nothing() -> None:
    assert _request_bindable_param_names(get_async_session_dependency) == set()


def test_auth_chain_session_deps_do_not_bind_tenant_id() -> None:
    # If this fails, an authenticated request can choose the schema its own
    # auth check runs in via {tenant_id} in the path or ?tenant_id= in the query.
    assert "tenant_id" not in _request_bindable_param_names(get_access_token_db)
    assert "tenant_id" not in _request_bindable_param_names(get_user_db)
