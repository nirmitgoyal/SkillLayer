from __future__ import annotations

import json
from pathlib import Path

from onyx.skills.trust_packet.reviewer_surface import build_reviewer_surface

# A clean Razorpay refund body that passes the shipped scanner. Reuse the golden.
from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
    GOOD_RAZORPAY_REFUND_SCRIPT,
)

_MANIFEST = {
    "manifest_version": "capability_manifest.v1",
    "runtime": "payments",
    "entrypoint": "scripts/refund.py",
    "description": "Issue a TEST-mode Razorpay refund.",
    "action": "razorpay.refund.create",
    "reversible": True,
    "allowed_hosts": ["api.razorpay.com"],
    "allowed_endpoints": ["POST /v1/payments/{payment_id}/refund"],
    "required_env_vars": ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET"],
    "required_scopes": [],
}


def _write_codegen_scripts(root: Path, body: str = GOOD_RAZORPAY_REFUND_SCRIPT) -> None:
    scripts = root / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "refund.py").write_text(body, encoding="utf-8")
    (scripts / "manifest.json").write_text(
        json.dumps(_MANIFEST, indent=2, sort_keys=True), encoding="utf-8"
    )


def test_returns_none_for_non_codegen_packet(tmp_path: Path) -> None:
    # Placeholder packet: scripts/ absent (or manifest without action).
    assert build_reviewer_surface(tmp_path) is None


def test_codegen_surface_passes_and_summarizes_egress(tmp_path: Path) -> None:
    _write_codegen_scripts(tmp_path)
    surface = build_reviewer_surface(tmp_path)
    assert surface is not None
    assert surface.scan_verdict.status == "passed"
    assert surface.scan_verdict.is_flagged is False
    assert surface.egress_summary.action == "razorpay.refund.create"
    assert surface.egress_summary.allowed_hosts == ("api.razorpay.com",)
    assert surface.egress_summary.required_env_vars == (
        "RAZORPAY_KEY_ID",
        "RAZORPAY_KEY_SECRET",
    )
    assert surface.script_artifacts[0].path == "scripts/refund.py"
    assert surface.script_artifacts[0].body == GOOD_RAZORPAY_REFUND_SCRIPT


def test_tampered_script_recomputes_flagged(tmp_path: Path) -> None:
    # A body that the scanner blocks (import not on the card allowlist) →
    # verdict recomputed as flagged, proving post-publish tamper detection.
    tampered = "import socket\n\n\ndef run():\n    socket.socket()\n"
    _write_codegen_scripts(tmp_path, body=tampered)
    surface = build_reviewer_surface(tmp_path)
    assert surface is not None
    assert surface.scan_verdict.status == "flagged"
    assert surface.scan_verdict.is_flagged is True
    assert any(f.rule_id for f in surface.scan_verdict.findings)
