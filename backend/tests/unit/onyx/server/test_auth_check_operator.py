"""Regression test for the operator-route auth check.

Operator routes are gated by ``Depends(current_operator)`` (an EE dependency).
``check_router_auth`` only treats a route as authenticated if one of its
top-level dependencies is in a fixed allowlist. ``current_operator`` was
missing from that allowlist, so mounting the operator router made
``check_ee_router_auth`` raise ``RuntimeError`` at EE boot under multi-tenancy.

This test mounts a route gated by ``current_operator`` and asserts the auth
check passes. EE must be enabled so that ``fetch_ee_implementation_or_noop``
inside ``check_router_auth`` resolves the real ``current_operator`` (the same
object the route depends on) rather than a noop -- otherwise the comparison
could never match and the test would not exercise the real code path.
"""

from fastapi import APIRouter
from fastapi import Depends
from fastapi import FastAPI

from onyx.server.auth_check import check_router_auth
from onyx.utils.variable_functionality import global_version


def test_current_operator_route_passes_auth_check() -> None:
    # Ensure EE is active so the EE dependency resolves to the real function
    # (not a noop) both for the route and inside check_router_auth.
    global_version.set_ee()

    from ee.onyx.auth.users import current_operator

    app = FastAPI()
    router = APIRouter()

    @router.get("/operator/_probe")
    def _probe(_: object = Depends(current_operator)) -> None:
        return None

    app.include_router(router)

    # Must not raise RuntimeError("Did not find user dependency ...").
    check_router_auth(app)
