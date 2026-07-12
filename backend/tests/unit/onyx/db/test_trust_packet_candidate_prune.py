from __future__ import annotations

import datetime
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from onyx.db.trust_packet_candidate import prune_superseded_candidate_skills
from onyx.db.trust_packet_candidate import select_superseded_candidate_ids


def _row(
    *,
    slug: str,
    docs: int,
    recurrence: int = 1,
    detected_day: int = 1,
    cluster_hash: str | None = None,
) -> Any:
    class _Row:
        def __init__(self) -> None:
            self.id = uuid4()
            self.skill_slug = slug
            self.cluster_hash = cluster_hash or f"{slug}-{uuid4().hex[:8]}"
            self.evidence_refs = [{"document_id": f"{slug}-D{i}"} for i in range(docs)]
            self.member_candidate_ids = [f"m{i}" for i in range(recurrence)]
            self.detected_at = datetime.datetime(
                2026, 6, detected_day, tzinfo=datetime.timezone.utc
            )

    return _Row()


class _FakeSession:
    def __init__(self, *, delete_rowcount: int = 0) -> None:
        self.execute_calls = 0
        self._delete_rowcount = delete_rowcount

    def execute(self, _stmt: Any) -> Any:
        self.execute_calls += 1
        return SimpleNamespace(rowcount=self._delete_rowcount)


def test_select_keeps_top_n_strongest_per_slug() -> None:
    strong = _row(slug="refund", docs=4)  # strength 0.6
    mid = _row(slug="refund", docs=3)  # 0.5
    weak = _row(slug="refund", docs=2)  # 0.33
    weakest = _row(slug="refund", docs=1)  # 0.0
    doomed = select_superseded_candidate_ids(
        [weakest, strong, weak, mid], keep_per_slug=2
    )
    # Keep the 2 strongest (strong, mid); prune the 2 weakest.
    assert set(doomed) == {weak.id, weakest.id}


def test_select_ranks_by_recency_when_strength_ties() -> None:
    older = _row(slug="refund", docs=3, detected_day=1)
    newer = _row(slug="refund", docs=3, detected_day=9)
    doomed = select_superseded_candidate_ids([older, newer], keep_per_slug=1)
    # Equal strength -> the newer row is kept, the older one is superseded.
    assert doomed == [older.id]


def test_select_bounds_each_slug_independently() -> None:
    rows = [_row(slug="refund", docs=d) for d in (5, 4, 3, 2)] + [
        _row(slug="return_window", docs=d) for d in (5, 4)
    ]
    doomed = select_superseded_candidate_ids(rows, keep_per_slug=2)
    # refund: 4 rows -> prune 2; return_window: 2 rows -> prune 0.
    assert len(doomed) == 2


def test_select_no_prune_when_under_keep() -> None:
    rows = [_row(slug="refund", docs=3), _row(slug="refund", docs=2)]
    assert select_superseded_candidate_ids(rows, keep_per_slug=3) == []


def test_prune_deletes_superseded_and_returns_count() -> None:
    keep_a = _row(slug="refund", docs=4)
    keep_b = _row(slug="refund", docs=3)
    drop = _row(slug="refund", docs=1)
    session = _FakeSession(delete_rowcount=1)
    deleted = prune_superseded_candidate_skills(
        session,  # type: ignore[arg-type]
        keep_per_slug=2,
        prunable_provider=lambda _s: [keep_a, keep_b, drop],
    )
    # Returns the DELETE rowcount (actual rows removed), not the targeted count.
    assert deleted == 1
    # Exactly one DELETE issued; the specific ids are covered by the ranker tests.
    assert session.execute_calls == 1


def test_prune_noop_when_nothing_superseded() -> None:
    session = _FakeSession()
    deleted = prune_superseded_candidate_skills(
        session,  # type: ignore[arg-type]
        keep_per_slug=3,
        prunable_provider=lambda _s: [_row(slug="refund", docs=2)],
    )
    assert deleted == 0
    # No superseded rows -> no DELETE issued at all.
    assert session.execute_calls == 0


def test_prune_rejects_nonpositive_keep() -> None:
    session = _FakeSession()
    with pytest.raises(ValueError):
        prune_superseded_candidate_skills(
            session,  # type: ignore[arg-type]
            keep_per_slug=0,
            prunable_provider=lambda _s: [_row(slug="refund", docs=2)],
        )
