"""DB helpers for trust-packet GitHub publication locks."""

from __future__ import annotations

import hashlib
import struct

from sqlalchemy import text
from sqlalchemy.orm import Session


def try_acquire_publish_advisory_lock(
    db_session: Session,
    branch_key: str,
) -> bool:
    lock_id = _advisory_lock_id(branch_key)
    acquired = db_session.scalar(
        text("SELECT pg_try_advisory_xact_lock(:lock_id)"),
        {"lock_id": lock_id},
    )
    return bool(acquired)


def _advisory_lock_id(value: str) -> int:
    digest = hashlib.sha256(value.encode("utf-8")).digest()
    return struct.unpack("!q", digest[:8])[0]
