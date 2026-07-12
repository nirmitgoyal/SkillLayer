"""Offline trust-packet folder validation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from pathlib import PurePosixPath
from typing import cast
from typing import Final

from pydantic import ValidationError

from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.schema import ReviewStatus
from onyx.skills.trust_packet.schema import TrustPacket

REQUIRED_TRUST_PACKET_FILE_PATTERNS: Final[tuple[str, ...]] = (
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

RUNTIME_CITATION_MARKERS: Final[tuple[str, ...]] = (
    "http://",
    "https://",
    "source_id",
    "sources.json",
    "approved_sources.json",
    "retrieval_snippet",
)


@dataclass(frozen=True, slots=True)
class TrustPacketValidationIssue:
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class TrustPacketValidationResult:
    issues: tuple[TrustPacketValidationIssue, ...]

    @property
    def is_valid(self) -> bool:
        return not self.issues

    def raise_if_invalid(self) -> None:
        if self.issues:
            raise onyx_error_for(self.issues[0].code)


def _issue(code: str, message: str) -> TrustPacketValidationIssue:
    return TrustPacketValidationIssue(code=code, message=message)


def _load_packet(
    packet_path: Path,
) -> tuple[TrustPacket | None, TrustPacketValidationIssue | None]:
    try:
        return TrustPacket.model_validate_json(
            packet_path.read_text(encoding="utf-8")
        ), None
    except (json.JSONDecodeError, ValidationError, OSError) as exc:
        return None, _issue("TP_SCHEMA_INVALID", str(exc))


def _load_json_file(
    path: Path,
) -> tuple[object | None, TrustPacketValidationIssue | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except (json.JSONDecodeError, OSError) as exc:
        return None, _issue("TP_SCHEMA_INVALID", str(exc))


def _safe_relative_path(path: str) -> PurePosixPath | None:
    posix_path = PurePosixPath(path)
    if not posix_path.parts or posix_path.is_absolute() or ".." in posix_path.parts:
        return None
    return posix_path


def validate_trust_packet_folder(root: Path) -> TrustPacketValidationResult:
    issues: list[TrustPacketValidationIssue] = []

    for required_pattern in REQUIRED_TRUST_PACKET_FILE_PATTERNS:
        if not any(path.is_file() for path in root.glob(required_pattern)):
            issues.append(
                _issue(
                    "TP_MISSING_REQUIRED_FILE",
                    f"missing required file: {required_pattern}",
                )
            )

    packet: TrustPacket | None = None
    packet_path = root / "trust_packet.json"
    if packet_path.is_file():
        packet, packet_issue = _load_packet(packet_path)
        if packet_issue is not None:
            issues.append(packet_issue)

    skill_md_path = root / "SKILL.md"
    if skill_md_path.is_file():
        skill_md = skill_md_path.read_text(encoding="utf-8").lower()
        if any(marker in skill_md for marker in RUNTIME_CITATION_MARKERS):
            issues.append(
                _issue(
                    "TP_RUNTIME_SKILL_HAS_CITATION",
                    "runtime SKILL.md contains review-only source material",
                )
            )

    if packet is not None:
        approved_sources_path = root / "approved_sources.json"
        if approved_sources_path.is_file():
            approved_sources, approved_sources_issue = _load_json_file(
                approved_sources_path
            )
            if approved_sources_issue is not None:
                issues.append(approved_sources_issue)
            elif approved_sources != packet.model_dump(mode="json")["approved_sources"]:
                issues.append(
                    _issue(
                        "TP_SCHEMA_INVALID",
                        "approved_sources.json must match trust_packet.json approved_sources",
                    )
                )

        sources_path = root / "sources.json"
        if sources_path.is_file():
            sources, sources_issue = _load_json_file(sources_path)
            if sources_issue is not None:
                issues.append(sources_issue)
            else:
                source_by_id = {
                    source.source_id: source for source in packet.approved_sources
                }
                expected_sources: list[dict[str, object]] = []
                for evidence in packet.evidence:
                    source = source_by_id.get(evidence.source_id)
                    if source is None:
                        issues.append(
                            _issue(
                                "TP_UNAPPROVED_SOURCE",
                                (
                                    f"evidence {evidence.id} references unapproved "
                                    f"source {evidence.source_id}"
                                ),
                            )
                        )
                        continue
                    expected_sources.append(
                        {
                            "claim_ids": evidence.claim_ids,
                            "id": evidence.id,
                            "source_id": evidence.source_id,
                            "source_type": source.source_type.value,
                            "title": source.title,
                        }
                    )
                if sources != expected_sources:
                    issues.append(
                        _issue(
                            "TP_SCHEMA_INVALID",
                            "sources.json must match trust_packet.json evidence summary",
                        )
                    )

        if len(packet.tests) < 5:
            issues.append(
                _issue(
                    "TP_TOO_FEW_TESTS",
                    f"expected at least 5 tests, found {len(packet.tests)}",
                )
            )
        if packet.review_status == ReviewStatus.READY and packet.blockers:
            issues.append(
                _issue(
                    "TP_IMPOSSIBLE_READY_STATE",
                    "ready trust packet cannot contain blockers",
                )
            )
        for profile in packet.runtime_profiles:
            profile_path = _safe_relative_path(profile.profile_path)
            if profile_path is None:
                issues.append(
                    _issue(
                        "TP_SCHEMA_INVALID",
                        "runtime profile_path must be a relative path inside the trust packet folder",
                    )
                )
                continue
            has_runtime_file = any(
                path.is_file() for path in root.glob("runtimes/*.md")
            )
            if has_runtime_file and not root.joinpath(*profile_path.parts).is_file():
                issues.append(
                    _issue(
                        "TP_MISSING_REQUIRED_FILE",
                        f"missing runtime profile file: {profile.profile_path}",
                    )
                )

        has_script_file = any(path.is_file() for path in root.glob("scripts/*.py"))
        manifest_path = root / "scripts" / "manifest.json"
        if has_script_file and manifest_path.is_file():
            manifest, manifest_issue = _load_json_file(manifest_path)
            if manifest_issue is not None:
                issues.append(manifest_issue)
            elif not isinstance(manifest, dict):
                issues.append(
                    _issue(
                        "TP_SCHEMA_INVALID",
                        "scripts/manifest.json must be a JSON object",
                    )
                )
            else:
                # manifest is guaranteed to be dict here
                manifest_dict = cast(dict[str, object], manifest)
                runtime_names = {profile.runtime for profile in packet.runtime_profiles}
                manifest_runtime = manifest_dict.get("runtime")
                if manifest_runtime not in runtime_names:
                    issues.append(
                        _issue(
                            "TP_SCHEMA_INVALID",
                            "scripts/manifest.json runtime must match a runtime profile",
                        )
                    )
                entrypoint = manifest_dict.get("entrypoint")
                entrypoint_path = (
                    _safe_relative_path(entrypoint)
                    if isinstance(entrypoint, str)
                    else None
                )
                if (
                    entrypoint_path is None
                    or not root.joinpath(*entrypoint_path.parts).is_file()
                ):
                    issues.append(
                        _issue(
                            "TP_SCHEMA_INVALID",
                            "scripts/manifest.json entrypoint must reference an existing script file",
                        )
                    )

    return TrustPacketValidationResult(issues=tuple(issues))


def raise_if_invalid_trust_packet_folder(root: Path) -> None:
    validate_trust_packet_folder(root).raise_if_invalid()
