"""Unit tests for cross-dyno trust-packet artifact persistence.

These cover the bug where generation writes the artifact folder to a celery
worker dyno's ephemeral local disk, but the web dyno serving the projection
reads from its own (empty) disk -> FileNotFoundError. The fix mirrors the
folder through the shared FileStore so any dyno can rehydrate it on read.
"""

from __future__ import annotations

import io
import shutil
from pathlib import Path
from typing import Any
from typing import IO

from onyx.configs.constants import FileOrigin
from onyx.file_store.file_store import FileStore
from onyx.skills.trust_packet.artifact_store import artifact_file_id
from onyx.skills.trust_packet.artifact_store import hydrate_artifact_folder
from onyx.skills.trust_packet.artifact_store import persist_artifact_folder


class _InMemoryFileStore(FileStore):
    """Minimal byte-store double standing in for any FileStore backend.

    All persistence/extraction logic under test lives in artifact_store; this
    double only holds opaque bytes keyed by file_id, exactly like the real
    Postgres/S3/GCS backends do at the blob layer.
    """

    def __init__(self) -> None:
        self._blobs: dict[str, bytes] = {}

    def initialize(self) -> None:
        return None

    def has_file(self, file_id: str, file_origin: FileOrigin, file_type: str) -> bool:
        del file_origin, file_type
        return file_id in self._blobs

    def save_file(
        self,
        content: IO,
        display_name: str | None,
        file_origin: FileOrigin,
        file_type: str,
        file_metadata: dict[str, Any] | None = None,
        file_id: str | None = None,
    ) -> str:
        del display_name, file_origin, file_type, file_metadata
        assert file_id is not None, "trust-packet artifacts must use a deterministic id"
        self._blobs[file_id] = content.read()
        return file_id

    def read_file(
        self, file_id: str, mode: str | None = None, use_tempfile: bool = False
    ) -> IO[bytes]:
        del mode, use_tempfile
        return io.BytesIO(self._blobs[file_id])

    # --- unused abstract surface (not exercised by these tests) ---
    def read_file_record(self, file_id: str) -> Any:
        raise NotImplementedError

    def get_file_size(self, file_id: str, db_session: Any | None = None) -> int | None:
        raise NotImplementedError

    def delete_file(self, file_id: str, error_on_missing: bool = True) -> None:
        del error_on_missing
        self._blobs.pop(file_id, None)

    def get_file_with_mime_type(self, file_id: str) -> Any:
        raise NotImplementedError

    def change_file_id(self, old_file_id: str, new_file_id: str) -> None:
        raise NotImplementedError

    def list_files_by_prefix(self, prefix: str) -> list[Any]:
        raise NotImplementedError


def _write_packet_folder(root: Path) -> None:
    """Write a representative trust-packet folder (flat files + nested dirs)."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "trust_packet.json").write_text('{"skill_slug": "refund_eligibility"}')
    (root / "SKILL.md").write_text("# Refund Eligibility\n")
    (root / "approved_sources.json").write_text("[]")
    (root / "sources.json").write_text("[]")
    (root / "edge_cases.md").write_text("- none\n")
    (root / "REVIEW.md").write_text("draft\n")
    (root / "tests").mkdir()
    (root / "tests" / "test_refund_eligibility.py").write_text(
        "def test_x():\n    pass\n"
    )
    (root / "runtimes").mkdir()
    (root / "runtimes" / "python.md").write_text("python runtime\n")


def test_hydrate_reconstructs_folder_after_local_dir_lost(tmp_path: Path) -> None:
    artifact_root = (
        tmp_path
        / "trust-packet"
        / "refund_eligibility"
        / "abc123"
        / "refund_eligibility"
    )
    _write_packet_folder(artifact_root)
    store = _InMemoryFileStore()

    persist_artifact_folder(artifact_root, file_store=store)

    # Simulate the read happening on a different dyno: the local tree is gone.
    shutil.rmtree(artifact_root)
    assert not (artifact_root / "trust_packet.json").exists()

    hydrated = hydrate_artifact_folder(artifact_root, file_store=store)

    assert hydrated is True
    assert (
        artifact_root / "trust_packet.json"
    ).read_text() == '{"skill_slug": "refund_eligibility"}'
    # nested files survive the round-trip
    assert (artifact_root / "tests" / "test_refund_eligibility.py").is_file()
    assert (artifact_root / "runtimes" / "python.md").read_text() == "python runtime\n"


def test_hydrate_is_noop_when_folder_already_present(tmp_path: Path) -> None:
    artifact_root = tmp_path / "tp" / "refund_eligibility"
    _write_packet_folder(artifact_root)
    store = _InMemoryFileStore()
    # nothing persisted, but the folder is already local -> must not fail or fetch
    assert hydrate_artifact_folder(artifact_root, file_store=store) is True


def test_hydrate_returns_false_when_nothing_persisted(tmp_path: Path) -> None:
    artifact_root = tmp_path / "tp" / "missing"
    store = _InMemoryFileStore()
    assert hydrate_artifact_folder(artifact_root, file_store=store) is False
    assert not artifact_root.exists()


def test_artifact_file_id_is_stable_and_path_derived(tmp_path: Path) -> None:
    root = (
        tmp_path
        / "trust-packet"
        / "refund_eligibility"
        / "abc123"
        / "refund_eligibility"
    )
    # deterministic: same path -> same id (cross-dyno the artifact_root string is identical)
    assert artifact_file_id(root) == artifact_file_id(Path(str(root)))
    # distinct artifact roots -> distinct ids
    other = (
        tmp_path
        / "trust-packet"
        / "refund_eligibility"
        / "def456"
        / "refund_eligibility"
    )
    assert artifact_file_id(root) != artifact_file_id(other)
