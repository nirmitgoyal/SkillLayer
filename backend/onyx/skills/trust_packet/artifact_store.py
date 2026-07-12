"""Shared-storage mirror for trust-packet artifact folders.

Generation writes the artifact folder (``trust_packet.json`` + sidecars) to a
local path under ``TRUST_PACKET_ARTIFACT_ROOT``. On Heroku (and any multi-dyno
deploy) that path lives on the *writing* dyno's ephemeral disk, so the web dyno
that later builds the projection cannot see it and 500s with FileNotFoundError.

This module tars the folder into a single blob in the shared ``FileStore`` at
generation time and rehydrates it on read, so every dyno can reconstruct the
folder on demand. The blob id is derived deterministically from ``artifact_root``
(which is persisted verbatim on both the generation-run and projection-cache
rows), so no schema change is needed to look the blob up again.
"""

from __future__ import annotations

import hashlib
import io
import tarfile
from pathlib import Path

from onyx.configs.constants import FileOrigin
from onyx.file_store.file_store import FileStore
from onyx.skills.trust_packet.authoring_lifecycle import DEFAULT_AUTHORING_ARTIFACT_ROOT
from onyx.utils.logger import setup_logger

logger = setup_logger()

# FileStore blob bookkeeping. The file_type doubles as a namespace check on read.
_ARTIFACT_FILE_TYPE = "application/gzip"
_ARTIFACT_ID_PREFIX = "trust_packet_artifact__"
# Sentinel proving a folder is materialized locally (the file the reader needs).
_PACKET_SENTINEL = "trust_packet.json"


def _stable_key(artifact_root: Path) -> str:
    """Path-derived identity that is identical across dynos.

    Prefer the path *relative* to the configured artifact base so the id stays
    stable even if the base differs between environments; fall back to the full
    posix path otherwise. Pure string transform — never touches the filesystem,
    because the folder may not exist on the dyno doing the lookup.
    """
    try:
        return artifact_root.relative_to(DEFAULT_AUTHORING_ARTIFACT_ROOT).as_posix()
    except ValueError:
        return artifact_root.as_posix()


def artifact_file_id(artifact_root: Path) -> str:
    """Deterministic FileStore blob id for an artifact folder."""
    digest = hashlib.sha256(_stable_key(artifact_root).encode("utf-8")).hexdigest()
    return f"{_ARTIFACT_ID_PREFIX}{digest}"


def persist_artifact_folder(artifact_root: Path, *, file_store: FileStore) -> str:
    """Tar ``artifact_root`` into a single shared-store blob. Returns the blob id.

    Idempotent: re-persisting the same folder replaces the prior blob.
    """
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for path in sorted(artifact_root.rglob("*")):
            if path.is_file():
                tar.add(path, arcname=path.relative_to(artifact_root).as_posix())
    buffer.seek(0)

    file_id = artifact_file_id(artifact_root)
    # Replace any prior blob so regeneration/republish stays consistent.
    file_store.delete_file(file_id, error_on_missing=False)
    file_store.save_file(
        content=buffer,
        display_name=None,
        file_origin=FileOrigin.SKILL_BUNDLE,
        file_type=_ARTIFACT_FILE_TYPE,
        file_id=file_id,
    )
    return file_id


def hydrate_artifact_folder(artifact_root: Path, *, file_store: FileStore) -> bool:
    """Ensure ``artifact_root`` exists locally, fetching it from the FileStore.

    Returns True if the folder is present locally afterwards (already there or
    rehydrated), False if nothing is persisted to fall back on (legacy
    local-only runs) — callers then surface the original not-found behavior.
    """
    if (artifact_root / _PACKET_SENTINEL).is_file():
        return True

    file_id = artifact_file_id(artifact_root)
    if not file_store.has_file(file_id, FileOrigin.SKILL_BUNDLE, _ARTIFACT_FILE_TYPE):
        logger.warning(
            "No shared-store blob for trust-packet artifact_root=%s file_id=%s",
            artifact_root,
            file_id,
        )
        return False

    blob = file_store.read_file(file_id, mode="b")
    artifact_root.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(blob.read()), mode="r:gz") as tar:
        _safe_extractall(tar, artifact_root)
    return True


def _safe_extractall(tar: tarfile.TarFile, dest: Path) -> None:
    """Extract guarding against path traversal / absolute members."""
    # filter="data" blocks path-traversal / absolute members (PEP 706, py>=3.11.4).
    tar.extractall(dest, filter="data")
