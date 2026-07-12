"""Readiness status precedence for trust-packet review projection."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel
from pydantic import ConfigDict


class ReadinessStatus(StrEnum):
    PERMISSION_DENIED = "permission_denied"
    VALIDATION_FAILED = "validation_failed"
    NEEDS_SOURCE = "needs_source"
    SOURCE_CONFLICT = "source_conflict"
    BLOCKED = "blocked"
    STALE = "stale"
    CI_PENDING = "ci_pending"
    GENERATION_IN_PROGRESS = "generation_in_progress"
    DRAFT = "draft"
    READY = "ready"


class ReadinessSignals(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    has_permission_denied: bool = False
    has_validation_failed: bool = False
    has_missing_evidence: bool = False
    has_source_conflict: bool = False
    has_blocker: bool = False
    is_stale: bool = False
    is_superseded: bool = False
    ci_pending: bool = False
    generation_in_progress: bool = False
    has_safe_pr_url: bool = False
    github_check_passed: bool = False


def compute_readiness_status(signals: ReadinessSignals) -> ReadinessStatus:
    if signals.has_permission_denied:
        return ReadinessStatus.PERMISSION_DENIED
    if signals.has_validation_failed:
        return ReadinessStatus.VALIDATION_FAILED
    if signals.has_missing_evidence:
        return ReadinessStatus.NEEDS_SOURCE
    if signals.has_source_conflict:
        return ReadinessStatus.SOURCE_CONFLICT
    if signals.has_blocker:
        return ReadinessStatus.BLOCKED
    if signals.is_stale or signals.is_superseded:
        return ReadinessStatus.STALE
    if signals.ci_pending:
        return ReadinessStatus.CI_PENDING
    if signals.generation_in_progress:
        return ReadinessStatus.GENERATION_IN_PROGRESS
    if signals.has_safe_pr_url and signals.github_check_passed:
        return ReadinessStatus.READY
    return ReadinessStatus.DRAFT
