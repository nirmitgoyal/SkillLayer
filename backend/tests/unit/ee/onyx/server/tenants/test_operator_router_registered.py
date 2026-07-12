from ee.onyx.server.tenants.api import router


def test_operator_companies_route_is_registered() -> None:
    paths = {route.path for route in router.routes}
    assert "/operator/companies" in paths
    assert "/operator/companies/invite" in paths
