from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from onyx.skills.trust_packet import validator as trust_packet_validator
from onyx.skills.trust_packet.schema import TrustPacket
from onyx.skills.trust_packet.validator import REQUIRED_TRUST_PACKET_FILE_PATTERNS
from onyx.skills.trust_packet.validator import validate_trust_packet_folder

FIXTURE_ROOT = (
    Path(__file__).resolve().parents[4]
    / "fixtures"
    / "trust_packet"
    / "refund_eligibility_valid"
)


def _copy_fixture(tmp_path: Path) -> Path:
    target = tmp_path / "refund_eligibility"
    shutil.copytree(FIXTURE_ROOT, target)
    return target


def _issue_codes(root: Path) -> list[str]:
    return [issue.code for issue in validate_trust_packet_folder(root).issues]


def test_valid_fixture_passes(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)

    result = validate_trust_packet_folder(root)

    assert result.is_valid is True
    assert result.issues == ()


def test_required_file_patterns_are_declared_once() -> None:
    assert REQUIRED_TRUST_PACKET_FILE_PATTERNS == (
        "trust_packet.json",
        "SKILL.md",
        "approved_sources.json",
        "sources.json",
        "edge_cases.md",
        "tests/test_*.py",
        "runtimes/*.md",
        "scripts/*.py",
        "scripts/manifest.json",
        "REVIEW.md",
    )


def test_generic_test_and_runtime_file_names_pass(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    test_file = root / "tests" / "test_refund_eligibility.py"
    runtime_file = root / "runtimes" / "elevenlabs.md"
    renamed_runtime_path = "runtimes/elevenlabs_agent.md"

    test_file.rename(root / "tests" / "test_skill_contract.py")
    runtime_file.rename(root / renamed_runtime_path)

    packet_path = root / "trust_packet.json"
    data = json.loads(packet_path.read_text(encoding="utf-8"))
    data["runtime_profiles"][0]["profile_path"] = renamed_runtime_path
    packet_path.write_text(json.dumps(data), encoding="utf-8")

    result = validate_trust_packet_folder(root)

    assert result.is_valid is True


def test_missing_required_file_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    (root / "REVIEW.md").unlink()

    assert _issue_codes(root) == ["TP_MISSING_REQUIRED_FILE"]


def test_missing_generated_test_file_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    (root / "tests" / "test_refund_eligibility.py").unlink()

    assert _issue_codes(root) == ["TP_MISSING_REQUIRED_FILE"]


def test_missing_runtime_profile_file_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    (root / "runtimes" / "elevenlabs.md").unlink()

    assert _issue_codes(root) == ["TP_MISSING_REQUIRED_FILE"]


def test_missing_declared_runtime_profile_file_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    runtime_file = root / "runtimes" / "elevenlabs.md"
    runtime_file.rename(root / "runtimes" / "unused_runtime.md")

    assert _issue_codes(root) == ["TP_MISSING_REQUIRED_FILE"]


def test_unsafe_runtime_profile_path_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    packet_path = root / "trust_packet.json"
    data = json.loads(packet_path.read_text(encoding="utf-8"))
    data["runtime_profiles"][0]["profile_path"] = "../elevenlabs.md"
    packet_path.write_text(json.dumps(data), encoding="utf-8")

    assert _issue_codes(root) == ["TP_SCHEMA_INVALID"]


def test_runtime_skill_citations_fail(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    (root / "SKILL.md").write_text(
        "# refund_eligibility\n\nUse source_id src_notion_refund_policy.\n",
        encoding="utf-8",
    )

    assert "TP_RUNTIME_SKILL_HAS_CITATION" in _issue_codes(root)


def test_sources_sidecar_mismatch_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    sources_path = root / "sources.json"
    sources = json.loads(sources_path.read_text(encoding="utf-8"))
    sources[0]["title"] = "Tampered source title"
    sources_path.write_text(json.dumps(sources), encoding="utf-8")

    assert "TP_SCHEMA_INVALID" in _issue_codes(root)


def test_unapproved_evidence_source_reports_issue(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = _copy_fixture(tmp_path)
    packet = TrustPacket.model_validate_json(
        (root / "trust_packet.json").read_text(encoding="utf-8")
    )
    packet.evidence[0].source_id = "src_unknown_refund_policy"

    def load_packet_without_relationship_validation(
        _packet_path: Path,
    ) -> tuple[TrustPacket, None]:
        return packet, None

    monkeypatch.setattr(
        trust_packet_validator,
        "_load_packet",
        load_packet_without_relationship_validation,
    )

    result = validate_trust_packet_folder(root)

    assert any(
        issue.code == "TP_UNAPPROVED_SOURCE"
        and "evidence_refund_window" in issue.message
        and "src_unknown_refund_policy" in issue.message
        for issue in result.issues
    )


def test_too_few_tests_fail(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    packet_path = root / "trust_packet.json"
    data = json.loads(packet_path.read_text(encoding="utf-8"))
    data["tests"] = data["tests"][:4]
    packet_path.write_text(json.dumps(data), encoding="utf-8")

    assert "TP_TOO_FEW_TESTS" in _issue_codes(root)


def test_ready_with_blocker_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    packet_path = root / "trust_packet.json"
    data = json.loads(packet_path.read_text(encoding="utf-8"))
    data["review_status"] = "ready"
    data["blockers"] = [
        {
            "id": "blocker_missing_policy",
            "code": "needs_source",
            "message": "Missing source for refund exception.",
            "owner": "swish",
            "retryable": False,
            "claim_ids": [],
        }
    ]
    packet_path.write_text(json.dumps(data), encoding="utf-8")

    assert "TP_IMPOSSIBLE_READY_STATE" in _issue_codes(root)


def test_invalid_schema_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    packet_path = root / "trust_packet.json"
    data = json.loads(packet_path.read_text(encoding="utf-8"))
    data["schema_version"] = "trust_packet.v9"
    packet_path.write_text(json.dumps(data), encoding="utf-8")

    assert _issue_codes(root) == ["TP_SCHEMA_INVALID"]


def test_missing_script_file_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    (root / "scripts" / "skill.py").unlink()

    assert _issue_codes(root) == ["TP_MISSING_REQUIRED_FILE"]


def test_missing_script_manifest_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    (root / "scripts" / "manifest.json").unlink()

    assert _issue_codes(root) == ["TP_MISSING_REQUIRED_FILE"]


def test_manifest_runtime_not_in_profiles_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    manifest_path = root / "scripts" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["runtime"] = "no_such_runtime"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    assert "TP_SCHEMA_INVALID" in _issue_codes(root)


def test_manifest_entrypoint_missing_file_fails(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path)
    manifest_path = root / "scripts" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["entrypoint"] = "scripts/nope.py"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    assert "TP_SCHEMA_INVALID" in _issue_codes(root)
