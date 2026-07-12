from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import cast

import pytest

from onyx.db.models import User
from onyx.server.features.trust_packet import api as tp_api

_TENANT_ID = "tenant_acme"


def test_run_detection_enqueues_for_current_tenant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    monkeypatch.setattr(tp_api, "get_current_tenant_id", lambda: _TENANT_ID)
    monkeypatch.setattr(
        tp_api,
        "enqueue_trust_packet_detection",
        lambda *, app, tenant_id, mode, reasoning_effort, business_types: calls.append(
            {
                "app": app,
                "tenant_id": tenant_id,
                "mode": mode,
                "reasoning_effort": reasoning_effort,
                "business_types": business_types,
            }
        ),
    )

    response = tp_api.run_trust_packet_detection_route(
        body=None,
        _=cast(User, SimpleNamespace(email="dana@acme.test", id=uuid.uuid4())),
    )

    assert response.enqueued is True
    assert response.tenant_id == _TENANT_ID
    assert len(calls) == 1
    assert calls[0]["app"] is tp_api.celery_app
    assert calls[0]["tenant_id"] == _TENANT_ID
    # No overrides supplied → all pass through as None (legacy, no catalog vertical).
    assert calls[0]["reasoning_effort"] is None
    assert calls[0]["business_types"] is None


def test_run_detection_defaults_to_full_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(tp_api, "get_current_tenant_id", lambda: _TENANT_ID)
    monkeypatch.setattr(
        tp_api,
        "enqueue_trust_packet_detection",
        lambda **kwargs: calls.append({"mode": kwargs["mode"]}),
    )

    response = tp_api.run_trust_packet_detection_route(
        body=None,
        _=cast(User, SimpleNamespace(email="dana@acme.test", id=uuid.uuid4())),
    )

    assert response.enqueued is True
    assert calls[0]["mode"] == "full"


def test_run_detection_accepts_incremental_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(tp_api, "get_current_tenant_id", lambda: _TENANT_ID)
    monkeypatch.setattr(
        tp_api,
        "enqueue_trust_packet_detection",
        lambda **kwargs: calls.append({"mode": kwargs["mode"]}),
    )

    tp_api.run_trust_packet_detection_route(
        body=tp_api.TrustPacketDetectionRunRequest(mode="incremental"),
        _=cast(User, SimpleNamespace(email="dana@acme.test", id=uuid.uuid4())),
    )

    assert calls[0]["mode"] == "incremental"


def test_run_detection_forwards_selected_business_types(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Catalog-fill wiring: the selected vertical(s) ride the request body and are
    # forwarded to the enqueue as their string values (re-parsed by the task).
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(tp_api, "get_current_tenant_id", lambda: _TENANT_ID)
    monkeypatch.setattr(
        tp_api,
        "enqueue_trust_packet_detection",
        lambda **kwargs: calls.append({"business_types": kwargs["business_types"]}),
    )

    tp_api.run_trust_packet_detection_route(
        body=tp_api.TrustPacketDetectionRunRequest(
            business_types=[tp_api.BusinessType.ECOMMERCE, tp_api.BusinessType.SAAS]
        ),
        _=cast(User, SimpleNamespace(email="dana@acme.test", id=uuid.uuid4())),
    )

    # Forwarded as enum VALUES (string) so they survive the Celery JSON boundary.
    assert calls[0]["business_types"] == ["ecommerce", "saas"]


def test_run_detection_empty_business_types_stays_legacy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # An omitted/empty vertical list is the legacy/drift path (None), never an
    # empty catalog that would drop every candidate.
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(tp_api, "get_current_tenant_id", lambda: _TENANT_ID)
    monkeypatch.setattr(
        tp_api,
        "enqueue_trust_packet_detection",
        lambda **kwargs: calls.append({"business_types": kwargs["business_types"]}),
    )

    tp_api.run_trust_packet_detection_route(
        body=tp_api.TrustPacketDetectionRunRequest(business_types=[]),
        _=cast(User, SimpleNamespace(email="dana@acme.test", id=uuid.uuid4())),
    )

    assert calls[0]["business_types"] is None
