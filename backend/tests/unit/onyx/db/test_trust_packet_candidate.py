from __future__ import annotations

from types import SimpleNamespace
from typing import cast

from sqlalchemy.orm import Session

from onyx.db.trust_packet_candidate import list_known_candidate_identifiers


def test_list_known_candidate_identifiers_returns_title_slug_pairs() -> None:
    rows = [
        SimpleNamespace(
            title="Targeted 10% Discount", skill_slug="targeted_10_discount"
        ),
        SimpleNamespace(title="Refund Triage", skill_slug="refund_triage"),
    ]

    class _Result:
        def all(self) -> list[SimpleNamespace]:
            return rows

    class _FakeSession:
        def __init__(self) -> None:
            self.statements: list[object] = []

        def execute(self, stmt: object) -> _Result:
            self.statements.append(stmt)
            return _Result()

    session = _FakeSession()
    result = list_known_candidate_identifiers(cast(Session, session))

    assert result == (
        ("Targeted 10% Discount", "targeted_10_discount"),
        ("Refund Triage", "refund_triage"),
    )
    assert len(session.statements) == 1
