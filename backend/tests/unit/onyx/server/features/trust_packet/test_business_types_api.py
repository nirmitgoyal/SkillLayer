"""Vertical selection endpoints (T6): GET/PUT /trust-packet/business-types.

The store layer is covered by ``test_business_type_store``; here we assert the
route wiring — that GET returns the persisted selection and PUT round-trips the
deduped union through the store.
"""

from __future__ import annotations

from typing import cast

from onyx.db.models import User
from onyx.server.features.trust_packet import api as tp_api
from onyx.skills.trust_packet.catalog import BusinessType


def test_get_returns_stored_selection(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(tp_api, "get_business_types", lambda: (BusinessType.ECOMMERCE,))
    resp = tp_api.get_trust_packet_business_types(_=cast(User, object()))
    assert resp.business_types == [BusinessType.ECOMMERCE]


def test_get_empty_when_unset(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(tp_api, "get_business_types", lambda: ())
    resp = tp_api.get_trust_packet_business_types(_=cast(User, object()))
    assert resp.business_types == []


def test_put_persists_and_returns_union(monkeypatch) -> None:  # noqa: ANN001
    captured: dict[str, object] = {}

    def _fake_set(business_types):  # noqa: ANN001, ANN202
        captured["arg"] = list(business_types)
        # store dedupes/orders; mirror that for the assertion
        seen: list[BusinessType] = []
        for bt in business_types:
            if bt not in seen:
                seen.append(bt)
        return tuple(seen)

    monkeypatch.setattr(tp_api, "set_business_types", _fake_set)
    body = tp_api.BusinessTypeSelectionRequest(
        business_types=[BusinessType.SAAS, BusinessType.SAAS, BusinessType.ECOMMERCE]
    )
    resp = tp_api.set_trust_packet_business_types(body=body, _=cast(User, object()))
    assert resp.business_types == [BusinessType.SAAS, BusinessType.ECOMMERCE]
    assert captured["arg"] == [
        BusinessType.SAAS,
        BusinessType.SAAS,
        BusinessType.ECOMMERCE,
    ]
