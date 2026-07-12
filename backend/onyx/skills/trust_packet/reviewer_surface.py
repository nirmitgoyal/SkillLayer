"""Reviewer-surface value objects for generated action skills (Phase B3).

Pure, read-only. Given a codegen packet's artifact root, recomputes the scan
verdict (the B1 scanner is pure/stdlib) on the ON-DISK script bytes and derives
the egress summary from the reconciled manifest.json. Returns None for
placeholder (non-codegen) packets. No I/O beyond reading the packet folder.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from onyx.skills.trust_packet.action_cards import get_card
from onyx.skills.trust_packet.errors import onyx_error_for
from onyx.skills.trust_packet.script_safety import scan_action_script

__all__ = [
    "EgressSummaryView",
    "ReviewerSurface",
    "ScanFindingView",
    "ScanVerdictView",
    "ScriptArtifactView",
    "build_reviewer_surface",
]


@dataclass(frozen=True, slots=True)
class ScanFindingView:
    rule_id: str
    severity: str
    message: str
    line: int


@dataclass(frozen=True, slots=True)
class ScanVerdictView:
    status: str
    findings: tuple[ScanFindingView, ...]

    @property
    def is_flagged(self) -> bool:
        return self.status != "passed"


@dataclass(frozen=True, slots=True)
class EgressSummaryView:
    action: str
    reversible: bool
    allowed_hosts: tuple[str, ...]
    allowed_endpoints: tuple[str, ...]
    required_env_vars: tuple[str, ...]
    required_scopes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ScriptArtifactView:
    path: str
    language: str
    body: str


@dataclass(frozen=True, slots=True)
class ReviewerSurface:
    script_artifacts: tuple[ScriptArtifactView, ...]
    capability_manifest: Mapping[str, object]
    scan_verdict: ScanVerdictView
    egress_summary: EgressSummaryView


def _str_tuple(value: object) -> tuple[str, ...]:
    if isinstance(value, list):
        return tuple(str(item) for item in value)
    return ()


def build_reviewer_surface(artifact_root: Path) -> ReviewerSurface | None:
    manifest_path = artifact_root / "scripts" / "manifest.json"
    if not manifest_path.is_file():
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    action = manifest.get("action")
    if not isinstance(action, str) or not action:
        return None  # placeholder packet — no reviewer surface

    entrypoint = manifest.get("entrypoint")
    if not isinstance(entrypoint, str):
        raise onyx_error_for("TP_SCHEMA_INVALID")
    script_path = artifact_root.joinpath(*entrypoint.split("/"))
    body = script_path.read_text(encoding="utf-8")

    card = get_card(action)  # fail-closed on an unknown action
    report = scan_action_script(body, card)
    verdict = ScanVerdictView(
        status=report.status,
        findings=tuple(
            ScanFindingView(
                rule_id=f.rule_id,
                severity=str(f.severity),
                message=f.message,
                line=f.line,
            )
            for f in report.findings
        ),
    )
    egress = EgressSummaryView(
        action=action,
        reversible=bool(manifest.get("reversible", False)),
        allowed_hosts=_str_tuple(manifest.get("allowed_hosts")),
        allowed_endpoints=_str_tuple(manifest.get("allowed_endpoints")),
        required_env_vars=_str_tuple(manifest.get("required_env_vars")),
        required_scopes=_str_tuple(manifest.get("required_scopes")),
    )
    script_view = ScriptArtifactView(path=entrypoint, language="python", body=body)
    return ReviewerSurface(
        script_artifacts=(script_view,),
        capability_manifest=manifest,
        scan_verdict=verdict,
        egress_summary=egress,
    )
