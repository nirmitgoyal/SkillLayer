from __future__ import annotations

from unittest.mock import MagicMock

from onyx.db import trust_packet_candidate as tpc


def _capture_session() -> tuple[MagicMock, list[object]]:
    """Return a session whose .scalars(stmt).all() records the stmt it saw."""
    captured: list[object] = []
    session = MagicMock()

    def _scalars(stmt: object) -> MagicMock:
        captured.append(stmt)
        result = MagicMock()
        result.all.return_value = []
        return result

    session.scalars.side_effect = _scalars
    return session, captured


def test_list_all_excludes_dismissed_by_default() -> None:
    session, captured = _capture_session()
    rows = tpc.list_all_candidate_skills(session)
    assert rows == []
    compiled = str(captured[0])
    # Default excludes dismissed and orders by detected_at DESC.
    assert "dismissed_at IS NULL" in compiled
    assert "detected_at DESC" in compiled


def test_list_all_includes_dismissed_when_requested() -> None:
    session, captured = _capture_session()
    tpc.list_all_candidate_skills(session, include_dismissed=True)
    compiled = str(captured[0])
    assert "dismissed_at IS NULL" not in compiled
    assert "detected_at DESC" in compiled
