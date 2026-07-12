from __future__ import annotations

import re
import shutil
from pathlib import Path

from onyx.skills.trust_packet.github_artifacts import GITHUB_ACTIONS_CHECKOUT_SHA
from onyx.skills.trust_packet.github_artifacts import GITHUB_ACTIONS_SETUP_PYTHON_SHA
from onyx.skills.trust_packet.github_artifacts import render_exact_head_workflow
from onyx.skills.trust_packet.github_artifacts import render_pr_body
from onyx.skills.trust_packet.schema import ReviewBlocker
from onyx.skills.trust_packet.schema import RuntimeProfile
from onyx.skills.trust_packet.schema import TrustPacket
from onyx.skills.trust_packet.validator import RUNTIME_CITATION_MARKERS

FIXTURE_ROOT = (
    Path(__file__).resolve().parents[4]
    / "fixtures"
    / "trust_packet"
    / "refund_eligibility_valid"
)


def _packet() -> TrustPacket:
    return TrustPacket.model_validate_json(
        (FIXTURE_ROOT / "trust_packet.json").read_text(encoding="utf-8")
    )


def test_pr_body_uses_packet_skill_slug_in_title() -> None:
    packet = _packet().model_copy(update={"skill_slug": "chargeback_triage"})

    body = render_pr_body(
        packet=packet,
        run_id="run-1",
        branch_key="skilllayer/chargeback_triage/" + "1" * 64,
        artifact_root=FIXTURE_ROOT,
    )

    assert "# chargeback_triage trust packet" in body
    assert "# refund_eligibility trust packet" not in body


def test_pr_body_escapes_packet_inline_markdown() -> None:
    packet = _packet()
    source = packet.approved_sources[0].model_copy(
        update={
            "title": "Refund\n## Injected source heading\n- [ ] injected source checklist"
        }
    )
    claim = packet.claims[0].model_copy(
        update={
            "text": "Claim\n## Injected claim heading\n- [ ] injected claim checklist"
        }
    )
    generated_test = packet.tests[0].model_copy(
        update={"name": "Test\n## Injected test heading\n- [ ] injected test checklist"}
    )
    blocker = ReviewBlocker(
        id="blocker_markdown_injection",
        code="needs_source",
        message="Blocker\n## Injected blocker heading\n- [ ] injected blocker checklist",
        owner="swish",
        retryable=False,
        claim_ids=[],
    )
    packet = packet.model_copy(
        update={
            "approved_sources": [source, *packet.approved_sources[1:]],
            "claims": [claim, *packet.claims[1:]],
            "tests": [generated_test, *packet.tests[1:]],
            "blockers": [blocker],
        }
    )

    body = render_pr_body(
        packet=packet,
        run_id="run-1",
        branch_key="skilllayer/refund_eligibility/" + "1" * 64,
        artifact_root=FIXTURE_ROOT,
    )

    assert "## Injected source heading" not in body
    assert "## Injected claim heading" not in body
    assert "## Injected test heading" not in body
    assert "## Injected blocker heading" not in body
    assert "- [ ] injected source checklist" not in body
    assert "- [ ] injected claim checklist" not in body
    assert "- [ ] injected test checklist" not in body
    assert "- [ ] injected blocker checklist" not in body
    assert r"\#\# Injected source heading" in body
    assert r"\- \[ \] injected blocker checklist" in body


def test_pr_body_escapes_packet_inline_identifiers() -> None:
    packet = _packet()
    source = packet.approved_sources[0].model_copy(
        update={"source_id": "src_bad`\n## Injected source id heading"}
    )
    claim = packet.claims[0].model_copy(
        update={"id": "claim_bad`\n## Injected claim id heading"}
    )
    generated_test = packet.tests[0].model_copy(
        update={"id": "test_bad`\n## Injected test id heading"}
    )
    blocker = ReviewBlocker(
        id="blocker_markdown_injection",
        code="needs_source`\n## Injected blocker code heading",
        message="Missing approved source.",
        owner="swish",
        retryable=False,
        claim_ids=[],
    )
    packet = packet.model_copy(
        update={
            "approved_sources": [source, *packet.approved_sources[1:]],
            "claims": [claim, *packet.claims[1:]],
            "tests": [generated_test, *packet.tests[1:]],
            "blockers": [blocker],
        }
    )

    body = render_pr_body(
        packet=packet,
        run_id="run-1",
        branch_key="skilllayer/refund_eligibility/" + "1" * 64,
        artifact_root=FIXTURE_ROOT,
    )

    assert "`src_bad`" not in body
    assert "`claim_bad`" not in body
    assert "`test_bad`" not in body
    assert "`needs_source`" not in body
    assert "## Injected source id heading" in body
    assert "## Injected claim id heading" in body
    assert "## Injected test id heading" in body
    assert "## Injected blocker code heading" in body
    assert "\n## Injected source id heading" not in body
    assert "\n## Injected claim id heading" not in body
    assert "\n## Injected test id heading" not in body
    assert "\n## Injected blocker code heading" not in body
    assert "`` src_bad` ## Injected source id heading ``" in body
    assert "`` needs_source` ## Injected blocker code heading ``" in body


def test_pr_body_escapes_artifact_markdown_sections(tmp_path: Path) -> None:
    artifact_root = tmp_path / "refund_eligibility_valid"
    shutil.copytree(FIXTURE_ROOT, artifact_root)
    (artifact_root / "edge_cases.md").write_text(
        "# Edge Cases\n\n## Injected edge heading\n- [ ] injected edge checklist\n"
        "Injected setext heading\n===\n1. injected ordered item\n```",
        encoding="utf-8",
    )
    (artifact_root / "runtimes" / "elevenlabs.md").write_text(
        "# ElevenLabs\n\n## Injected runtime heading\n- [ ] injected runtime checklist\n",
        encoding="utf-8",
    )

    body = render_pr_body(
        packet=_packet(),
        run_id="run-1",
        branch_key="skilllayer/refund_eligibility/" + "1" * 64,
        artifact_root=artifact_root,
    )

    assert "## Injected edge heading" in body
    assert "## Injected runtime heading" in body
    assert "- [ ] injected edge checklist" in body
    assert "- [ ] injected runtime checklist" in body
    assert "Injected setext heading\n===" in body
    assert "1. injected ordered item" in body
    assert "````text\n# Edge Cases" in body
    assert "\n````\n\n## Tests" in body


def test_pr_body_renders_each_packet_runtime_profile(tmp_path: Path) -> None:
    artifact_root = tmp_path / "refund_eligibility_valid"
    shutil.copytree(FIXTURE_ROOT, artifact_root)
    (artifact_root / "runtimes" / "elevenlabs.md").write_text(
        "# ElevenLabs Runtime Profile\n\nPrimary runtime body.\n",
        encoding="utf-8",
    )
    (artifact_root / "runtimes" / "voice_agent.md").write_text(
        "# Voice Agent Runtime Profile\n\nSecond runtime body.\n",
        encoding="utf-8",
    )
    packet = _packet()
    voice_agent_profile = RuntimeProfile(
        runtime="voice_agent",
        profile_path="runtimes/not_used_by_pr_body.md",
        install_instructions="Install the generated skill in the voice agent.",
        test_instructions="Run the approved voice-agent cases.",
        owner="swish",
    )
    packet = packet.model_copy(
        update={
            "runtime_profiles": [
                packet.runtime_profiles[0],
                voice_agent_profile,
            ]
        }
    )

    body = render_pr_body(
        packet=packet,
        run_id="run-1",
        branch_key="skilllayer/refund_eligibility/" + "1" * 64,
        artifact_root=artifact_root,
    )

    assert "## Runtime Install/Test Instructions" in body
    assert "### `elevenlabs`" in body
    assert "### `voice_agent`" in body
    assert "# ElevenLabs Runtime Profile\n\nPrimary runtime body." in body
    assert "# Voice Agent Runtime Profile\n\nSecond runtime body." in body
    assert "not_used_by_pr_body.md" not in body
    assert body.index("### `elevenlabs`") < body.index("### `voice_agent`")


def test_pr_body_contains_required_reviewer_sections() -> None:
    body = render_pr_body(
        packet=_packet(),
        run_id="00000000-0000-0000-0000-000000000456",
        branch_key=(
            "skilllayer/refund_eligibility/"
            "1111111111111111111111111111111111111111111111111111111111111111"
        ),
        artifact_root=FIXTURE_ROOT,
    )

    assert "## Summary" in body
    assert "## Approved Sources" in body
    assert "src_notion_refund_policy" in body
    assert "## Policy Claims" in body
    assert "claim_refund_window" in body
    assert "## Edge Cases" in body
    assert "## Tests" in body
    assert "## Runtime Install/Test Instructions" in body
    assert "Swish owns runtime testing" in body
    assert "## Risks" in body
    assert "## Reviewer Checklist" in body
    assert "00000000-0000-0000-0000-000000000456" in body
    assert "skilllayer/refund_eligibility/" in body


def test_pr_body_does_not_copy_runtime_citations_into_skill_text() -> None:
    body = render_pr_body(
        packet=_packet(),
        run_id="run-1",
        branch_key="skilllayer/refund_eligibility/" + "1" * 64,
        artifact_root=FIXTURE_ROOT,
    )

    skill_section_start = body.index("## Skill Folder Runtime Boundary")
    skill_boundary = body[skill_section_start:]
    assert "Runtime `SKILL.md` is citation-free" in skill_boundary
    assert "notion://" not in skill_boundary


def test_exact_head_workflow_checks_pr_head_and_required_files() -> None:
    workflow = render_exact_head_workflow(skill_slug="refund_eligibility")

    assert "name: skilllayer-trust-packet-validate" in workflow
    assert f"uses: actions/checkout@{GITHUB_ACTIONS_CHECKOUT_SHA}" in workflow
    assert f"uses: actions/setup-python@{GITHUB_ACTIONS_SETUP_PYTHON_SHA}" in workflow
    assert "github.event.pull_request.head.sha" in workflow
    assert 'test "$(git rev-parse HEAD)" = "$EXPECTED_HEAD_SHA"' in workflow
    assert "refund_eligibility/trust_packet.json" in workflow
    assert "refund_eligibility/SKILL.md" in workflow
    assert "refund_eligibility/approved_sources.json" in workflow
    assert "refund_eligibility/sources.json" in workflow
    assert "refund_eligibility/REVIEW.md" in workflow
    assert "test -d refund_eligibility/runtimes" in workflow
    assert "test -d refund_eligibility/scripts" in workflow
    assert "test -f refund_eligibility/scripts/manifest.json" in workflow
    assert "python -m py_compile refund_eligibility/scripts/*.py" in workflow
    assert "python -m pytest refund_eligibility/tests" in workflow
    assert "source_id" in workflow
    assert "notion://" in workflow


def test_exact_head_workflow_does_not_hardcode_refund_runtime_file() -> None:
    workflow = render_exact_head_workflow(skill_slug="send_targeted_discount_offer")

    assert "send_targeted_discount_offer/runtimes/elevenlabs.md" not in workflow
    assert "runtime profile file missing:" in workflow


def test_exact_head_workflow_rejects_invalid_skill_slug() -> None:
    invalid_slugs = [
        "Refund_Eligibility",
        "refund eligibility",
        "../refund_eligibility",
        "refund_eligibility; echo pwned",
        "-refund_eligibility",
    ]

    for invalid_slug in invalid_slugs:
        try:
            render_exact_head_workflow(skill_slug=invalid_slug)
        except ValueError as exc:
            assert "invalid skill_slug" in str(exc)
        else:
            raise AssertionError(f"expected ValueError for {invalid_slug}")


def test_exact_head_workflow_runtime_marker_check_matches_validator() -> None:
    workflow = render_exact_head_workflow(skill_slug="refund_eligibility")

    for marker in RUNTIME_CITATION_MARKERS:
        assert marker in workflow
    assert "notion://" in workflow
    assert "support://" in workflow


def test_exact_head_workflow_runtime_marker_check_is_case_insensitive() -> None:
    workflow = render_exact_head_workflow(skill_slug="refund_eligibility")
    marker_pattern = workflow.split('! grep -Ei "')[1].split('"')[0]

    assert "grep -Ei" in workflow
    assert re.search(marker_pattern, "Use SOURCE_ID in generated skill.", re.IGNORECASE)


def test_exact_head_workflow_installs_pytest_before_generated_tests() -> None:
    workflow = render_exact_head_workflow(skill_slug="refund_eligibility")

    assert f"uses: actions/setup-python@{GITHUB_ACTIONS_SETUP_PYTHON_SHA}" in workflow
    assert "python -m pip install pytest" in workflow
    assert workflow.index("python -m pip install pytest") < workflow.index(
        "python -m pytest refund_eligibility/tests"
    )


def test_exact_head_workflow_contains_self_contained_contract_validation() -> None:
    workflow = render_exact_head_workflow(skill_slug="refund_eligibility")

    assert "Validate trust-packet contract" in workflow
    assert "approved_source_ids" in workflow
    assert "evidence_ids" in workflow
    assert "claim_ids" in workflow
    assert "blocker_ids" in workflow
    assert "every evidence source must be approved" in workflow
    assert "claim {claim_id} must have evidence or blockers" in workflow
    assert "test {test_id} references unknown claim" in workflow
    assert "ready trust packet cannot contain blockers" in workflow
    assert "runtime profile_path must be relative" in workflow
    assert "runtime profile file missing" in workflow


def test_exact_head_workflow_contains_schema_equivalence_markers() -> None:
    workflow = render_exact_head_workflow(skill_slug="refund_eligibility")

    assert "ALLOWED_REVIEW_STATUSES" in workflow
    assert "draft" in workflow
    assert "blocked" in workflow
    assert "validation_failed" in workflow
    assert "stale" in workflow
    assert "ready" in workflow
    assert "SOURCE_BUNDLE_HASH_PATTERN" in workflow
    assert r"^sha256:[a-f0-9]{64}$" in workflow
    assert "source_bundle_hash must match sha256:<64 lowercase hex>" in workflow
    assert "content_hash must match sha256:<64 lowercase hex>" in workflow
    assert "ALLOWED_SOURCE_TYPES" in workflow
    assert "notion" in workflow
    assert "document" in workflow
    assert "slack" in workflow
    assert "support" in workflow
    assert "other" in workflow
    assert "RUNTIME_SLUG_PATTERN" in workflow
    assert "runtime must match ^[a-z0-9][a-z0-9_-]*$" in workflow


def test_exact_head_workflow_checks_sidecar_consistency() -> None:
    workflow = render_exact_head_workflow(skill_slug="refund_eligibility")

    assert (
        "approved_sources.json must match trust_packet.json approved_sources"
        in workflow
    )
    assert "sources.json must match trust_packet.json evidence summary" in workflow


def test_workflow_has_integrity_and_ascii_step() -> None:
    yaml = render_exact_head_workflow(skill_slug="refund_eligibility")
    assert "manifest.sha256" in yaml
    assert "sha256" in yaml
    assert "ascii" in yaml or "isascii" in yaml
    assert "import onyx" not in yaml


def test_workflow_runs_only_data_only_test_dir() -> None:
    yaml = render_exact_head_workflow(skill_slug="refund_eligibility")
    assert "python -m pytest refund_eligibility/tests" in yaml


def test_script_size_cap_constants_stay_in_sync() -> None:
    from onyx.skills.trust_packet.action_codegen import MAX_GENERATED_SCRIPT_CHARS
    from onyx.skills.trust_packet.script_safety import MAX_SCRIPT_BYTES

    assert MAX_GENERATED_SCRIPT_CHARS == MAX_SCRIPT_BYTES == 3000
    # the CI heredoc must use the same cap
    assert "MAX_SCRIPT_BYTES = 3000" in render_exact_head_workflow(
        skill_slug="refund_eligibility"
    )
