"""Durable draft trust-packet generation state helpers."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from enum import StrEnum
from typing import Iterable

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from onyx.skills.trust_packet.errors import onyx_error_for

HASH_PATTERN = r"^sha256:[a-f0-9]{64}$"


class TrustPacketGenerationStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    CANCEL_REQUESTED = "cancel_requested"
    CANCELLED = "cancelled"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    DEADLINE_EXCEEDED = "deadline_exceeded"


class TrustPacketRetryClassification(StrEnum):
    RETRYABLE = "retryable"
    TERMINAL = "terminal"


class TrustPacketGenerationCheckpointName(StrEnum):
    RUN_CREATED = "run_created"
    SNAPSHOT_LOADED = "snapshot_loaded"
    RETRIEVAL_VERIFIED = "retrieval_verified"
    CLAIMS_EXTRACTED = "claims_extracted"
    ARTIFACTS_WRITTEN = "artifacts_written"
    VALIDATED = "validated"


TERMINAL_GENERATION_STATUSES = frozenset(
    {
        TrustPacketGenerationStatus.CANCELLED,
        TrustPacketGenerationStatus.SUCCEEDED,
        TrustPacketGenerationStatus.FAILED,
        TrustPacketGenerationStatus.DEADLINE_EXCEEDED,
    }
)


class TrustPacketGenerationState(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    idempotency_key: str = Field(pattern=HASH_PATTERN)
    status: TrustPacketGenerationStatus
    lock_expires_at: datetime | None = None
    internal_deadline_at: datetime | None = None
    cancel_requested_at: datetime | None = None


def derive_generation_idempotency_key(
    *,
    skill_slug: str,
    source_bundle_hash: str,
    eval_case_ids: Iterable[str],
    artifact_version: str = "trust_packet.v1",
) -> str:
    payload = {
        "artifact_version": artifact_version,
        "eval_case_ids": sorted(eval_case_ids),
        "skill_slug": skill_slug,
        "source_bundle_hash": source_bundle_hash,
    }
    encoded_payload = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    return f"sha256:{hashlib.sha256(encoded_payload).hexdigest()}"


def is_terminal_generation_status(status: TrustPacketGenerationStatus) -> bool:
    return status in TERMINAL_GENERATION_STATUSES


def next_generation_status(
    current_status: TrustPacketGenerationStatus,
    requested_status: TrustPacketGenerationStatus,
) -> TrustPacketGenerationStatus:
    if (
        is_terminal_generation_status(current_status)
        and requested_status != current_status
    ):
        raise ValueError(
            f"Cannot change terminal generation status {current_status.value}."
        )
    if current_status == TrustPacketGenerationStatus.CANCEL_REQUESTED:
        return TrustPacketGenerationStatus.CANCELLED
    return requested_status


def can_claim_generation_lock(
    state: TrustPacketGenerationState,
    *,
    now: datetime,
) -> bool:
    if is_terminal_generation_status(state.status):
        return False
    if state.status == TrustPacketGenerationStatus.CANCEL_REQUESTED:
        return False
    if state.lock_expires_at is None:
        return True
    return state.lock_expires_at <= now


def ensure_generation_can_continue(
    state: TrustPacketGenerationState,
    *,
    now: datetime,
) -> None:
    if state.status in {
        TrustPacketGenerationStatus.CANCEL_REQUESTED,
        TrustPacketGenerationStatus.CANCELLED,
    }:
        raise onyx_error_for("TP_GENERATION_CANCELLED")
    if state.cancel_requested_at is not None:
        raise onyx_error_for("TP_GENERATION_CANCELLED")
    if state.status == TrustPacketGenerationStatus.DEADLINE_EXCEEDED:
        raise onyx_error_for("TP_GENERATION_DEADLINE_EXCEEDED")
    if state.status in {
        TrustPacketGenerationStatus.SUCCEEDED,
        TrustPacketGenerationStatus.FAILED,
    }:
        raise onyx_error_for("TP_GENERATION_ARTIFACT_INVALID")
    if state.internal_deadline_at is not None and state.internal_deadline_at <= now:
        raise onyx_error_for("TP_GENERATION_DEADLINE_EXCEEDED")
