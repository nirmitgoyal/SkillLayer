"""Regression: candidate routes must resolve their DB-session dependency
*through the ASGI app*, not just when the handler is called directly.

The candidate routes originally declared
``db_session: Session = Depends(get_session_with_current_tenant)``.
``get_session_with_current_tenant`` is a ``@contextmanager`` — it returns a
``_GeneratorContextManager``, which is NOT a FastAPI-style generator
dependency. FastAPI cannot drive its teardown, so production returned HTTP 500
``'_GeneratorContextManager' object has no attribute 'throw'`` for every
candidate route.

The sibling routes in the same router that use ``Depends(get_session)`` (a
plain generator dependency) work fine. These tests exercise the route *through
the app* so the dependency resolution that breaks in production is actually
covered — the existing unit tests call the handler functions directly with a
``Mock`` session and therefore never caught this.
"""

from __future__ import annotations

import datetime
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from onyx.auth.users import current_curator_or_admin_user
from onyx.db.engine import sql_engine
from onyx.db.models import User
from onyx.server.features.trust_packet import api as tp_api
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus

_NOW = datetime.datetime(2026, 6, 13, 12, 0, tzinfo=datetime.timezone.utc)
_USER = cast(User, SimpleNamespace(email="dana@acme.test", id=uuid.uuid4()))


def _row() -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        title="Discount Approver",
        skill_slug="discount_approver",
        skill_summary="Approves discounts.",
        confidence=0.42,
        status=CandidateSkillStatus.DETECTED.value,
        channel_name="#sales",
        detected_at=_NOW,
        updated_at=_NOW,
        status_updated_at=_NOW,
        source_bundle_hash=None,
        generation_run_id=None,
        evidence_refs=[{"document_id": "d1"}, {"document_id": "d2"}],
        candidate_payload={},
        pr_url=None,
        dismissed_at=None,
    )


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Mount the real trust-packet router and resolve the *real* session
    dependency through FastAPI — but without a database.

    Both the broken (``get_session_with_current_tenant``) and the working
    (``get_session``) dependencies bottom out in
    ``sql_engine.get_session_with_tenant``; patching that innermost context
    manager lets the real dependency wrappers run unchanged while yielding a
    ``Mock`` session, so the test exercises FastAPI's dependency resolution
    rather than a stand-in.
    """

    @contextmanager
    def _fake_session(*, tenant_id: str) -> Generator[Session, None, None]:  # noqa: ARG001
        yield Mock(spec=Session)

    monkeypatch.setattr(sql_engine, "get_session_with_tenant", _fake_session)
    monkeypatch.setattr(tp_api, "_now", lambda: _NOW)
    # Candidate projection resolves the tenant GitHub target from the install
    # row; with no real DB, stub the lookup to "App not installed".
    monkeypatch.setattr(tp_api, "get_github_install", lambda _db: None)
    monkeypatch.setattr(
        tp_api,
        "list_all_candidate_skills",
        lambda db_session, *, include_dismissed: [_row()],  # noqa: ARG005
    )

    app = FastAPI()
    app.include_router(tp_api.router)
    app.dependency_overrides[current_curator_or_admin_user] = lambda: _USER

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_list_candidates_route_resolves_session_dependency(
    client: TestClient,
) -> None:
    response = client.get("/trust-packet/candidates")

    assert response.status_code == 200, response.text
    assert "_GeneratorContextManager" not in response.text
    assert len(response.json()["candidates"]) == 1


def test_list_candidates_route_passes_include_dismissed(
    client: TestClient,
) -> None:
    response = client.get("/trust-packet/candidates?include_dismissed=true")

    assert response.status_code == 200, response.text
