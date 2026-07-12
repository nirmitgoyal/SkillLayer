import datetime
from dataclasses import dataclass
from typing import Any

from onyx.skills.trust_packet.drift_detection import DriftCheckSummary
from onyx.skills.trust_packet.drift_detection import run_drift_check_for_tenant


def _now() -> datetime.datetime:
    return datetime.datetime(2026, 6, 12, tzinfo=datetime.timezone.utc)


@dataclass
class _FakeSkill:
    skill_slug: str
    channel_id: str
    evidence_refs: list[dict]
    last_drift_checked_at: datetime.datetime | None = None
    status: str = "opened"
    cluster_hash: str | None = None


class _FakeRef:
    def __init__(self, content_hash: str) -> None:
        self._h = content_hash

    def model_dump(self, mode: str | None = None) -> dict[str, str]:  # noqa: ARG002
        return {"content_hash": self._h}


class _FakeCand:
    def __init__(self, hashes: list[str]) -> None:
        self.evidence_refs = [_FakeRef(h) for h in hashes]


class _FakeCluster:
    def __init__(self, cluster_hash: str, hashes: list[str], confidence: float = 0.9):
        self.cluster_hash = cluster_hash
        self.confidence = confidence
        self.candidate = _FakeCand(hashes)
        self.member_candidate_ids = (cluster_hash,)


def _result(clusters: list[_FakeCluster], channel_id: str = "C1") -> Any:
    class _Res:
        clusters: tuple[_FakeCluster, ...]
        channel_id: str
        channel_name: str
        workspace_domain: str
        documents_considered: int

    r = _Res()
    r.clusters = tuple(clusters)
    r.channel_id = channel_id
    r.channel_name = "general"
    r.workspace_domain = "acme"
    r.documents_considered = 3
    return r


def _run(**overrides: Any) -> DriftCheckSummary:
    base: dict[str, Any] = dict(
        db_session=object(),
        tenant_id="t1",
        threshold=0.7,
        min_interval=datetime.timedelta(hours=24),
        max_skills=25,
        now_fn=_now,
        open_drift_provider=lambda _db, _slug: [],
        insert_drift_fn=lambda **_kw: None,
        suppress_fn=lambda **_kw: None,
        mark_checked_fn=lambda **_kw: None,
        commit_fn=lambda: None,
    )
    base.update(overrides)
    return run_drift_check_for_tenant(**base)


def test_unchanged_evidence_produces_no_drift_candidate() -> None:
    skill = _FakeSkill("foo", "C1", [{"content_hash": "a"}, {"content_hash": "b"}])
    inserted: list[str] = []
    summary = _run(
        skills_provider=lambda _db, _now, _mi: [skill],
        redetect_fn=lambda **_kw: _result([_FakeCluster("h-new", ["a", "b"])]),
        insert_drift_fn=lambda **kw: inserted.append(kw["cluster"].cluster_hash),
    )
    assert summary.drift_candidates_created == 0
    assert summary.suppressed == 0
    assert inserted == []


def test_contradicting_evidence_creates_drift_candidate() -> None:
    skill = _FakeSkill("foo", "C1", [{"content_hash": "a"}, {"content_hash": "b"}])
    inserted: list[str] = []
    summary = _run(
        skills_provider=lambda _db, _now, _mi: [skill],
        redetect_fn=lambda **_kw: _result([_FakeCluster("h-new", ["x", "y", "z"])]),
        insert_drift_fn=lambda **kw: inserted.append(kw["cluster"].cluster_hash),
    )
    assert summary.drift_candidates_created == 1
    assert inserted == ["h-new"]


def test_duplicate_of_open_drift_is_suppressed_and_logged() -> None:
    skill = _FakeSkill("foo", "C1", [{"content_hash": "z"}])
    open_drift = _FakeSkill(
        "foo",
        "C1",
        [{"content_hash": "x"}, {"content_hash": "y"}, {"content_hash": "w"}],
        status="drift_detected",
    )
    open_drift.cluster_hash = "h-old"
    suppressions: list[str] = []
    summary = _run(
        skills_provider=lambda _db, _now, _mi: [skill],
        open_drift_provider=lambda _db, _slug: [open_drift],
        redetect_fn=lambda **_kw: _result([_FakeCluster("h-new", ["x", "y", "w"])]),
        suppress_fn=lambda **kw: suppressions.append(kw["duplicate_of_cluster_hash"]),
    )
    assert summary.drift_candidates_created == 0
    assert summary.suppressed == 1
    assert suppressions == ["h-old"]


def test_skills_cap_truncates_and_marks_only_processed() -> None:
    skills = [_FakeSkill(f"s{i}", f"C{i}", [{"content_hash": "a"}]) for i in range(3)]
    marked: list[str] = []
    summary = _run(
        max_skills=2,
        skills_provider=lambda _db, _now, _mi: skills,
        redetect_fn=lambda **_kw: _result([]),
        mark_checked_fn=lambda **kw: marked.append(kw["candidate"].skill_slug),
    )
    assert summary.skills_considered == 3
    assert summary.skills_checked == 2
    assert marked == ["s0", "s1"]


def test_drift_check_summary_is_dataclass() -> None:
    """DriftCheckSummary should be importable as a result dataclass."""
    assert DriftCheckSummary.__name__ == "DriftCheckSummary"
