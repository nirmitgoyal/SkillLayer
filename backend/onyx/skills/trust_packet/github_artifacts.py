"""GitHub PR body and workflow renderers for trust packets."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

from onyx.skills.trust_packet.schema import RuntimeProfile
from onyx.skills.trust_packet.schema import TrustPacket
from onyx.skills.trust_packet.validator import RUNTIME_CITATION_MARKERS

TRUST_PACKET_WORKFLOW_PATH = ".github/workflows/skilllayer-trust-packet-validate.yml"
SAFE_SKILL_SLUG_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
ADDITIONAL_RUNTIME_CITATION_MARKERS: Final[tuple[str, ...]] = (
    "notion://",
    "support://",
)
WORKFLOW_RUNTIME_CITATION_MARKERS: Final[tuple[str, ...]] = (
    *RUNTIME_CITATION_MARKERS,
    *ADDITIONAL_RUNTIME_CITATION_MARKERS,
)
INLINE_MARKDOWN_ESCAPE_CHARS: Final[frozenset[str]] = frozenset(r"\`*_[]#+-!|>")
# actions/checkout v4 tag: https://github.com/actions/checkout/tree/v4
GITHUB_ACTIONS_CHECKOUT_SHA: Final[str] = "34e114876b0b11c390a56381ad16ebd13914f8d5"
# actions/setup-python v5.6.0 tag: https://github.com/actions/setup-python/tree/v5.6.0
GITHUB_ACTIONS_SETUP_PYTHON_SHA: Final[str] = "a26af69be951a213d495a4c3e4e4022e16d87065"


def render_pr_body(
    *,
    packet: TrustPacket,
    run_id: str,
    branch_key: str,
    artifact_root: Path,
) -> str:
    skill_slug = _validate_skill_slug(packet.skill_slug)
    approved_sources = "\n".join(
        f"- {_safe_code_span(source.source_id)} "
        f"({_escape_inline_markdown(source.source_type.value)}): "
        f"{_escape_inline_markdown(source.title)}"
        for source in packet.approved_sources
    )
    claims = "\n".join(
        f"- {_safe_code_span(claim.id)}: {_escape_inline_markdown(claim.text)}"
        for claim in packet.claims
    )
    tests = "\n".join(
        f"- {_safe_code_span(test.id)}: {_escape_inline_markdown(test.name)} -> "
        f"{_safe_code_span(test.status.value)}"
        for test in packet.tests
    )
    blockers = "\n".join(
        f"- {_safe_code_span(blocker.code)}: {_escape_inline_markdown(blocker.message)}"
        for blocker in packet.blockers
    )
    if not blockers:
        blockers = "- No blockers recorded in the draft packet."

    edge_cases = _markdown_literal_block(
        _read_artifact_text(artifact_root / "edge_cases.md")
    )
    runtime_profiles = _render_runtime_profiles(
        artifact_root=artifact_root,
        profiles=packet.runtime_profiles,
    )

    return (
        f"# {skill_slug} trust packet\n\n"
        "## Summary\n\n"
        f"Draft review PR for `{skill_slug}`.\n\n"
        f"- Generation run ID: {_safe_code_span(run_id)}\n"
        f"- Branch key: {_safe_code_span(branch_key)}\n"
        f"- Source bundle hash: {_safe_code_span(packet.source_bundle_hash)}\n"
        f"- Schema version: {_safe_code_span(packet.schema_version)}\n\n"
        "## Approved Sources\n\n"
        f"{approved_sources}\n\n"
        "## Policy Claims\n\n"
        f"{claims}\n\n"
        "## Edge Cases\n\n"
        f"{edge_cases}\n"
        "## Tests\n\n"
        f"{tests}\n\n"
        "## Blockers\n\n"
        f"{blockers}\n\n"
        "## Runtime Install/Test Instructions\n\n"
        f"{runtime_profiles}\n"
        "## Skill Folder Runtime Boundary\n\n"
        "Runtime `SKILL.md` is citation-free and agent-agnostic. "
        "Source provenance belongs in review artifacts and this PR body, not in runtime instructions.\n\n"
        "## Risks\n\n"
        "- GitHub Actions must pass on the exact PR head before any reviewer UI can project Ready.\n"
        "- Swish owns ElevenLabs runtime testing outside skiLLLayer V1.\n\n"
        "## Reviewer Checklist\n\n"
        "- Confirm the approved source bundle.\n"
        "- Confirm every policy claim has approved evidence or a blocker.\n"
        "- Confirm generated tests cover the accepted pilot cases.\n"
        "- Confirm `SKILL.md` has no source citations.\n"
        "- Confirm the GitHub validation check ran against the latest PR head SHA.\n"
    )


def render_exact_head_workflow(*, skill_slug: str) -> str:
    safe_skill_slug = _validate_skill_slug(skill_slug)
    runtime_citation_regex = "|".join(WORKFLOW_RUNTIME_CITATION_MARKERS)
    workflow = """name: skilllayer-trust-packet-validate

on:
  pull_request:
    types: [opened, reopened, synchronize, ready_for_review]

permissions:
  contents: read

jobs:
  validate-trust-packet:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout exact PR head
        uses: actions/checkout@__CHECKOUT_SHA__
        with:
          ref: ${{ github.event.pull_request.head.sha }}

      - name: Set up Python
        uses: actions/setup-python@__SETUP_PYTHON_SHA__
        with:
          python-version: "3.12"

      - name: Verify exact PR head
        env:
          EXPECTED_HEAD_SHA: ${{ github.event.pull_request.head.sha }}
        run: |
          test "$(git rev-parse HEAD)" = "$EXPECTED_HEAD_SHA"
          echo "validated_head_sha=$EXPECTED_HEAD_SHA" >> "$GITHUB_STEP_SUMMARY"

      - name: Check required trust-packet files
        run: |
          test -f __SKILL_SLUG__/trust_packet.json
          test -f __SKILL_SLUG__/SKILL.md
          test -f __SKILL_SLUG__/approved_sources.json
          test -f __SKILL_SLUG__/sources.json
          test -f __SKILL_SLUG__/edge_cases.md
          test -f __SKILL_SLUG__/REVIEW.md
          test -d __SKILL_SLUG__/tests
          test -d __SKILL_SLUG__/runtimes
          test -d __SKILL_SLUG__/scripts
          test -f __SKILL_SLUG__/scripts/manifest.json
          test -f __SKILL_SLUG__/scripts/manifest.sha256 || echo "no codegen sidecar (placeholder packet)"

      - name: Validate trust-packet contract
        run: |
          python - <<'PY'
          import json
          import re
          from pathlib import Path
          from pathlib import PurePosixPath

          SKILL_SLUG = "__SKILL_SLUG__"
          ALLOWED_REVIEW_STATUSES = {
              "draft",
              "blocked",
              "validation_failed",
              "stale",
              "ready",
          }
          ALLOWED_SOURCE_TYPES = {
              "notion",
              "document",
              "slack",
              "support",
              "other",
          }
          SOURCE_BUNDLE_HASH_PATTERN = re.compile(r"^sha256:[a-f0-9]{64}$")
          RUNTIME_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
          root = Path(SKILL_SLUG)
          packet = json.loads((root / "trust_packet.json").read_text(encoding="utf-8"))
          approved_sources_sidecar = json.loads(
              (root / "approved_sources.json").read_text(encoding="utf-8")
          )
          sources_sidecar = json.loads((root / "sources.json").read_text(encoding="utf-8"))

          errors = []

          def fail(message):
              errors.append(message)

          def require_object(value, context):
              if not isinstance(value, dict):
                  fail(context + " must be an object")
                  return {}
              return value

          def require_text(value, context):
              if not isinstance(value, str) or not value.strip():
                  fail(context + " must be a non-empty string")
                  return ""
              return value

          def require_list(value, context, min_length=0):
              if not isinstance(value, list):
                  fail(context + " must be a list")
                  return []
              if len(value) < min_length:
                  fail(context + " must contain at least " + str(min_length) + " item(s)")
              return value

          def require_text_list(value, context, min_length=0):
              values = require_list(value, context, min_length)
              for index, value in enumerate(values):
                  require_text(value, context + "[" + str(index) + "]")
              return values

          def require_fields(obj, context, fields):
              for field in fields:
                  require_text(obj.get(field), context + "." + field)

          def collect_ids(items, context, field):
              seen = set()
              for index, item in enumerate(items):
                  item_context = context + "[" + str(index) + "]"
                  item_id = require_text(require_object(item, item_context).get(field), item_context + "." + field)
                  if not item_id:
                      continue
                  if item_id in seen:
                      fail("duplicate " + context + " " + field + " " + item_id)
                  seen.add(item_id)
              return seen

          packet = require_object(packet, "packet")
          required_top_level_strings = (
              "schema_version",
              "skill_slug",
              "generated_at",
              "source_bundle_hash",
              "review_status",
          )
          for field in required_top_level_strings:
              require_text(packet.get(field), "packet." + field)

          if packet.get("schema_version") != "trust_packet.v1":
              fail("schema_version must be trust_packet.v1")
          if packet.get("skill_slug") != SKILL_SLUG:
              fail("skill_slug must be " + SKILL_SLUG)
          if packet.get("review_status") not in ALLOWED_REVIEW_STATUSES:
              fail("review_status must be one of " + ", ".join(sorted(ALLOWED_REVIEW_STATUSES)))
          source_bundle_hash = packet.get("source_bundle_hash")
          if (
              isinstance(source_bundle_hash, str)
              and not SOURCE_BUNDLE_HASH_PATTERN.fullmatch(source_bundle_hash)
          ):
              fail("source_bundle_hash must match sha256:<64 lowercase hex>")

          approved_sources = require_list(packet.get("approved_sources"), "packet.approved_sources", 1)
          evidence = require_list(packet.get("evidence"), "packet.evidence", 1)
          claims = require_list(packet.get("claims"), "packet.claims", 1)
          tests = require_list(packet.get("tests"), "packet.tests", 5)
          blockers = require_list(packet.get("blockers"), "packet.blockers")
          runtime_profiles = require_list(packet.get("runtime_profiles"), "packet.runtime_profiles", 1)

          if approved_sources_sidecar != approved_sources:
              fail("approved_sources.json must match trust_packet.json approved_sources")

          approved_source_ids = set()
          for index, source in enumerate(approved_sources):
              context = "approved_sources[" + str(index) + "]"
              source = require_object(source, context)
              source_id = require_text(source.get("source_id"), context + ".source_id")
              if source_id in approved_source_ids:
                  fail("duplicate approved source id " + source_id)
              if source_id:
                  approved_source_ids.add(source_id)
              require_fields(
                  source,
                  context,
                  (
                      "source_type",
                      "title",
                      "url_or_document_id",
                      "approved_by",
                      "approved_at",
                      "allowed_scope",
                      "connector_or_import_source",
                  ),
              )
              source_type = source.get("source_type")
              if isinstance(source_type, str) and source_type not in ALLOWED_SOURCE_TYPES:
                  fail("source_type must be one of " + ", ".join(sorted(ALLOWED_SOURCE_TYPES)))
              require_text_list(source.get("allowed_data_points"), context + ".allowed_data_points", 1)

          evidence_ids = collect_ids(evidence, "evidence", "id")
          claim_ids = collect_ids(claims, "claims", "id")
          blocker_ids = collect_ids(blockers, "blockers", "id")
          collect_ids(tests, "tests", "id")

          evidence_by_id = {}
          for index, item in enumerate(evidence):
              context = "evidence[" + str(index) + "]"
              item = require_object(item, context)
              evidence_id = require_text(item.get("id"), context + ".id")
              if evidence_id:
                  evidence_by_id[evidence_id] = item
              source_id = require_text(item.get("source_id"), context + ".source_id")
              if source_id and source_id not in approved_source_ids:
                  fail("every evidence source must be approved: " + source_id)
              for claim_id in require_text_list(item.get("claim_ids"), context + ".claim_ids", 1):
                  if claim_id not in claim_ids:
                      fail("evidence " + str(evidence_id) + " references unknown claim " + claim_id)
              require_fields(item, context, ("retrieval_snippet", "synced_at", "content_hash"))
              content_hash = item.get("content_hash")
              if (
                  isinstance(content_hash, str)
                  and not SOURCE_BUNDLE_HASH_PATTERN.fullmatch(content_hash)
              ):
                  fail("content_hash must match sha256:<64 lowercase hex>")

          expected_sources = []
          source_by_id = {
              source.get("source_id"): source
              for source in approved_sources
              if isinstance(source, dict)
          }
          for item in evidence:
              if not isinstance(item, dict):
                  continue
              source = source_by_id.get(item.get("source_id"))
              if not isinstance(source, dict):
                  continue
              expected_sources.append(
                  {
                      "claim_ids": item.get("claim_ids"),
                      "id": item.get("id"),
                      "source_id": item.get("source_id"),
                      "source_type": source.get("source_type"),
                      "title": source.get("title"),
                  }
              )
          if sources_sidecar != expected_sources:
              fail("sources.json must match trust_packet.json evidence summary")

          claim_by_id = {}
          for index, claim in enumerate(claims):
              context = "claims[" + str(index) + "]"
              claim = require_object(claim, context)
              claim_id = require_text(claim.get("id"), context + ".id")
              if claim_id:
                  claim_by_id[claim_id] = claim
              require_text(claim.get("text"), context + ".text")
              claim_evidence_ids = require_text_list(claim.get("evidence_ids"), context + ".evidence_ids")
              claim_blocker_ids = require_text_list(claim.get("blocker_ids"), context + ".blocker_ids")
              if not claim_evidence_ids and not claim_blocker_ids:
                  fail("claim {claim_id} must have evidence or blockers".format(claim_id=claim_id))
              for evidence_id in claim_evidence_ids:
                  if evidence_id not in evidence_ids:
                      fail("claim " + str(claim_id) + " references unknown evidence " + evidence_id)
              for blocker_id in claim_blocker_ids:
                  if blocker_id not in blocker_ids:
                      fail("claim " + str(claim_id) + " references unknown blocker " + blocker_id)

          for evidence_id, item in evidence_by_id.items():
              for claim_id in item.get("claim_ids", []):
                  claim = claim_by_id.get(claim_id)
                  if claim is not None and evidence_id not in claim.get("evidence_ids", []):
                      fail("claim " + claim_id + " does not list evidence " + evidence_id)

          for claim_id, claim in claim_by_id.items():
              for evidence_id in claim.get("evidence_ids", []):
                  item = evidence_by_id.get(evidence_id)
                  if item is not None and claim_id not in item.get("claim_ids", []):
                      fail("evidence " + evidence_id + " does not list claim " + claim_id)

          for index, blocker in enumerate(blockers):
              context = "blockers[" + str(index) + "]"
              blocker = require_object(blocker, context)
              blocker_id = require_text(blocker.get("id"), context + ".id")
              require_fields(blocker, context, ("code", "message", "owner"))
              if not isinstance(blocker.get("retryable"), bool):
                  fail(context + ".retryable must be a boolean")
              for claim_id in require_text_list(blocker.get("claim_ids"), context + ".claim_ids"):
                  if claim_id not in claim_ids:
                      fail("blocker " + str(blocker_id) + " references unknown claim " + claim_id)

          for index, generated_test in enumerate(tests):
              context = "tests[" + str(index) + "]"
              generated_test = require_object(generated_test, context)
              test_id = require_text(generated_test.get("id"), context + ".id")
              require_fields(generated_test, context, ("name", "expected_behavior", "status"))
              status = generated_test.get("status")
              if isinstance(status, str) and status not in {"pass", "fail", "needs_source"}:
                  fail("test " + str(test_id) + " has invalid status " + status)
              for claim_id in require_text_list(generated_test.get("claim_ids"), context + ".claim_ids", 1):
                  if claim_id not in claim_ids:
                      fail("test {test_id} references unknown claim".format(test_id=test_id) + " " + claim_id)
              for evidence_id in require_text_list(generated_test.get("evidence_ids"), context + ".evidence_ids"):
                  if evidence_id not in evidence_ids:
                      fail("test " + str(test_id) + " references unknown evidence " + evidence_id)

          if packet.get("review_status") == "ready" and blockers:
              fail("ready trust packet cannot contain blockers")

          for index, profile in enumerate(runtime_profiles):
              context = "runtime_profiles[" + str(index) + "]"
              profile = require_object(profile, context)
              require_fields(
                  profile,
                  context,
                  ("runtime", "profile_path", "install_instructions", "test_instructions", "owner"),
              )
              runtime = profile.get("runtime")
              if isinstance(runtime, str) and not RUNTIME_SLUG_PATTERN.fullmatch(runtime):
                  fail("runtime must match ^[a-z0-9][a-z0-9_-]*$")
              profile_path_value = profile.get("profile_path")
              if not isinstance(profile_path_value, str) or not profile_path_value.strip():
                  continue
              profile_path = PurePosixPath(profile_path_value)
              if (
                  not profile_path.parts
                  or profile_path.is_absolute()
                  or ".." in profile_path.parts
              ):
                  fail("runtime profile_path must be relative and stay inside the trust packet folder")
                  continue
              runtime_file = root.joinpath(*profile_path.parts)
              if not runtime_file.is_file():
                  fail("runtime profile file missing: " + profile_path_value)

          if errors:
              raise SystemExit("\\n".join(errors))
          PY

      - name: Check runtime skill has no review citations
        run: |
          ! grep -Ei "__RUNTIME_CITATION_REGEX__" __SKILL_SLUG__/SKILL.md

      - name: Install generated test dependencies
        run: |
          python -m pip install pytest

      - name: Run deterministic generated tests
        run: |
          python -m pytest __SKILL_SLUG__/tests

      - name: Verify capability integrity and source hygiene (no execution)
        run: |
          python - <<'PY'
          import hashlib
          import json
          import pathlib
          import sys

          slug = "__SKILL_SLUG__"
          scripts = pathlib.Path(slug) / "scripts"
          # HR-8: ASCII-only + byte-size cap over every published script.
          MAX_SCRIPT_BYTES = 3000
          for py in sorted(scripts.glob("*.py")):
              data = py.read_bytes()
              if len(data) > MAX_SCRIPT_BYTES:
                  print(f"script too large: {py}", file=sys.stderr)
                  sys.exit(1)
              try:
                  data.decode("ascii")
              except UnicodeDecodeError:
                  print(f"non-ascii script: {py}", file=sys.stderr)
                  sys.exit(1)
          # Integrity: codegen packets ship scripts/manifest.sha256 binding the
          # script + manifest bytes. The server-side scan is authoritative; CI
          # only corroborates that published bytes match the recorded digests.
          sidecar = scripts / "manifest.sha256"
          if sidecar.is_file():
              recorded = json.loads(sidecar.read_text(encoding="utf-8"))
              for rel, want in recorded.items():
                  got = hashlib.sha256(
                      (pathlib.Path(slug) / rel).read_bytes()
                  ).hexdigest()
                  if got != want:
                      print(f"integrity mismatch: {rel}", file=sys.stderr)
                      sys.exit(1)
          print("capability integrity + hygiene OK")
          PY

      - name: Compile generated scripts (no execution)
        run: |
          python -m py_compile __SKILL_SLUG__/scripts/*.py
"""
    return (
        workflow.replace("__SKILL_SLUG__", safe_skill_slug)
        .replace("__RUNTIME_CITATION_REGEX__", runtime_citation_regex)
        .replace("__CHECKOUT_SHA__", GITHUB_ACTIONS_CHECKOUT_SHA)
        .replace("__SETUP_PYTHON_SHA__", GITHUB_ACTIONS_SETUP_PYTHON_SHA)
    )


def _read_artifact_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def _render_runtime_profiles(
    *,
    artifact_root: Path,
    profiles: list[RuntimeProfile],
) -> str:
    rendered_profiles: list[str] = []
    for profile in profiles:
        runtime = _validate_runtime_slug(profile.runtime)
        runtime_profile = _markdown_literal_block(
            _read_artifact_text(artifact_root / "runtimes" / f"{runtime}.md")
        )
        rendered_profiles.append(f"### {_safe_code_span(runtime)}\n\n{runtime_profile}")
    return "\n".join(rendered_profiles)


def _validate_skill_slug(skill_slug: str) -> str:
    return _validate_slug(skill_slug, field_name="skill_slug")


def _validate_runtime_slug(runtime: str) -> str:
    return _validate_slug(runtime, field_name="runtime")


def _validate_slug(value: str, *, field_name: str) -> str:
    if not SAFE_SKILL_SLUG_PATTERN.fullmatch(value):
        raise ValueError(f"invalid {field_name}: {value}")
    return value


def _escape_inline_markdown(value: str) -> str:
    collapsed = " ".join(value.split())
    escaped_chars: list[str] = []
    for char in collapsed:
        if char in INLINE_MARKDOWN_ESCAPE_CHARS:
            escaped_chars.append("\\")
        escaped_chars.append(char)
    return "".join(escaped_chars)


def _markdown_literal_block(value: str) -> str:
    max_fence_run = max(
        (len(match.group(0)) for match in re.finditer(r"`+", value)),
        default=0,
    )
    fence = "`" * max(3, max_fence_run + 1)
    return f"{fence}text\n{value}\n{fence}\n"


def _safe_code_span(value: str) -> str:
    collapsed = " ".join(value.split())
    max_backtick_run = max(
        (len(match.group(0)) for match in re.finditer(r"`+", collapsed)),
        default=0,
    )
    fence = "`" * (max_backtick_run + 1)
    if max_backtick_run:
        return f"{fence} {collapsed} {fence}"
    return f"{fence}{collapsed}{fence}"
