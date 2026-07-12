from __future__ import annotations

from sqlalchemy import Table

from onyx.db.models import CANDIDATE_SKILL_STATUS_VALUES
from onyx.db.models import CandidateSkill
from onyx.skills.trust_packet.candidate_state import CandidateSkillStatus


def _candidate_skills_table() -> Table:
    table = CandidateSkill.__table__
    assert isinstance(table, Table)
    return table


def test_status_values_match_enum() -> None:
    assert CANDIDATE_SKILL_STATUS_VALUES == tuple(s.value for s in CandidateSkillStatus)


def test_model_has_state_columns() -> None:
    columns = set(_candidate_skills_table().columns.keys())
    for name in (
        "status",
        "status_updated_at",
        "generation_run_id",
        "source_bundle_hash",
        "pr_url",
    ):
        assert name in columns


def test_status_check_constraint_present() -> None:
    constraint_names = {c.name for c in _candidate_skills_table().constraints}
    assert "ck_candidate_skills_status" in constraint_names
