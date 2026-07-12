"""Reviewer-safe trust-packet error catalog."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError

DOCS_URL = "/docs/superpowers/trust-packet-fixture-quickstart.md"
GITHUB_APP_RUNBOOK_URL = "/deployment/heroku/github-app-runbook.md"


class TrustPacketErrorOwner(StrEnum):
    DEVELOPER = "developer"
    REVIEWER = "reviewer"
    OPERATOR = "operator"
    SWISH = "swish"


@dataclass(frozen=True, slots=True)
class TrustPacketErrorSpec:
    code: str
    problem: str
    cause: str
    fix: str
    docs_url: str
    retryable: bool
    owner: str
    cli_exit_code: int
    ui_copy: str

    @property
    def api_json_shape(self) -> dict[str, str]:
        return {
            "error_code": OnyxErrorCode.INVALID_INPUT.code,
            "detail": f"{self.code}: {self.problem}",
        }


TRUST_PACKET_ERROR_CATALOG: dict[str, TrustPacketErrorSpec] = {
    "TP_MISSING_REQUIRED_FILE": TrustPacketErrorSpec(
        code="TP_MISSING_REQUIRED_FILE",
        problem="Trust packet folder is missing a required file.",
        cause="The generated folder does not include the full review contract.",
        fix="Regenerate or restore the missing file before validation.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.DEVELOPER,
        cli_exit_code=2,
        ui_copy="Required review files are missing.",
    ),
    "TP_SCHEMA_INVALID": TrustPacketErrorSpec(
        code="TP_SCHEMA_INVALID",
        problem="trust_packet.json does not match the v1 schema.",
        cause="A required field, relationship, or value is invalid.",
        fix="Fix trust_packet.json and rerun validation.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.DEVELOPER,
        cli_exit_code=2,
        ui_copy="Trust packet schema validation failed.",
    ),
    "TP_UNSUPPORTED_SCHEMA_VERSION": TrustPacketErrorSpec(
        code="TP_UNSUPPORTED_SCHEMA_VERSION",
        problem="Trust packet schema version is not supported.",
        cause="The folder was produced by a newer or incompatible contract.",
        fix="Migrate the packet to trust_packet.v1 before validation.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.DEVELOPER,
        cli_exit_code=2,
        ui_copy="This trust packet version is not supported.",
    ),
    "TP_UNKNOWN_EVIDENCE": TrustPacketErrorSpec(
        code="TP_UNKNOWN_EVIDENCE",
        problem="A claim or test references evidence that does not exist.",
        cause="The canonical evidence list and relationships are out of sync.",
        fix="Add the missing evidence record or remove the invalid reference.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.DEVELOPER,
        cli_exit_code=2,
        ui_copy="Evidence links are inconsistent.",
    ),
    "TP_UNAPPROVED_SOURCE": TrustPacketErrorSpec(
        code="TP_UNAPPROVED_SOURCE",
        problem="Evidence references a source outside the approved bundle.",
        cause="The source boundary was not enforced before review artifact creation.",
        fix="Use only approved source IDs or block the affected claim.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=2,
        ui_copy="Unapproved source evidence was blocked.",
    ),
    "TP_RUNTIME_SKILL_HAS_CITATION": TrustPacketErrorSpec(
        code="TP_RUNTIME_SKILL_HAS_CITATION",
        problem="Runtime SKILL.md contains review-only citation material.",
        cause="Source provenance leaked into the agent-agnostic runtime file.",
        fix="Move provenance into sources.json, REVIEW.md, or the PR body.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.DEVELOPER,
        cli_exit_code=2,
        ui_copy="Runtime instructions contain review-only source material.",
    ),
    "TP_TOO_FEW_TESTS": TrustPacketErrorSpec(
        code="TP_TOO_FEW_TESTS",
        problem="Trust packet has fewer than five pilot tests.",
        cause="The agreed pilot eval bar is not represented in the packet.",
        fix="Add five approved pilot tests or record a blocking eval decision.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.SWISH,
        cli_exit_code=2,
        ui_copy="Pilot test coverage is below the agreed bar.",
    ),
    "TP_IMPOSSIBLE_READY_STATE": TrustPacketErrorSpec(
        code="TP_IMPOSSIBLE_READY_STATE",
        problem="Trust packet claims Ready while blockers are still present.",
        cause="Readiness status was set without applying dominance rules.",
        fix="Use the shared readiness status function and keep the packet blocked.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.DEVELOPER,
        cli_exit_code=2,
        ui_copy="Ready is blocked by unresolved review issues.",
    ),
    "TP_SOURCE_MISSING_IDENTITY": TrustPacketErrorSpec(
        code="TP_SOURCE_MISSING_IDENTITY",
        problem="Approved source evidence is missing required identity fields.",
        cause="The source snapshot does not include the tenant, connector, credential, document, chunk, version, or approver identity needed for review.",
        fix="Rebuild the approved source snapshot with complete source identity before generation.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=2,
        ui_copy="Approved source identity is incomplete.",
    ),
    "TP_SOURCE_DRIFT": TrustPacketErrorSpec(
        code="TP_SOURCE_DRIFT",
        problem="Approved source content changed after approval.",
        cause="A source content hash, version, ACL snapshot, or approved excerpt hash no longer matches the immutable snapshot.",
        fix="Ask the Swish reviewer to re-approve the changed source bundle before generation.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.SWISH,
        cli_exit_code=5,
        ui_copy="Approved source evidence changed and needs re-approval.",
    ),
    "TP_SOURCE_REVOKED": TrustPacketErrorSpec(
        code="TP_SOURCE_REVOKED",
        problem="Approved source access was revoked.",
        cause="The source snapshot entry is no longer accessible to the approved connector or credential.",
        fix="Restore approved access or remove the source from the bundle and record reviewer approval.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy="Approved source access was revoked.",
    ),
    "TP_SOURCE_CONFLICT": TrustPacketErrorSpec(
        code="TP_SOURCE_CONFLICT",
        problem="Approved source evidence contains unresolved conflict.",
        cause="Two or more approved snippets support incompatible policy outcomes without a reviewer precedence decision.",
        fix="Record a reviewer-approved precedence decision or block the affected claim.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.REVIEWER,
        cli_exit_code=2,
        ui_copy="Source evidence conflicts and needs reviewer decision.",
    ),
    "TP_MISSING_APPROVED_EVIDENCE": TrustPacketErrorSpec(
        code="TP_MISSING_APPROVED_EVIDENCE",
        problem="A policy claim does not map to approved evidence.",
        cause="The claim has no approved snippet from the source snapshot and no blocker explaining the gap.",
        fix="Attach approved evidence to the claim or mark the claim as needs source.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.DEVELOPER,
        cli_exit_code=2,
        ui_copy="A claim needs approved source evidence.",
    ),
    "TP_RETRIEVAL_OUTSIDE_SNAPSHOT": TrustPacketErrorSpec(
        code="TP_RETRIEVAL_OUTSIDE_SNAPSHOT",
        problem="Retrieval returned evidence outside the approved source snapshot.",
        cause="The source snapshot filter did not constrain retrieval tightly enough or the index returned stale data.",
        fix="Stop generation and inspect the source snapshot filter before retrying.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy="Unapproved retrieval result was blocked.",
    ),
    "TP_UNSAFE_DISCLOSURE": TrustPacketErrorSpec(
        code="TP_UNSAFE_DISCLOSURE",
        problem="Review evidence contains unsafe disclosure material.",
        cause="A snippet includes a secret, unsafe prompt-injection instruction, oversized evidence, or sensitive customer data.",
        fix="Redact the snippet or ask Swish to approve a safer evidence excerpt.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=2,
        ui_copy="Unsafe source evidence was blocked or redacted.",
    ),
    "TP_GENERATION_ALREADY_RUNNING": TrustPacketErrorSpec(
        code="TP_GENERATION_ALREADY_RUNNING",
        problem="A draft trust-packet generation run is already in progress.",
        cause="The existing run lock has not expired and a second worker tried to claim it.",
        fix="Wait for the current run to finish or retry after the lock expiry.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy="Draft generation is already running.",
    ),
    "TP_GENERATION_CANCELLED": TrustPacketErrorSpec(
        code="TP_GENERATION_CANCELLED",
        problem="Draft trust-packet generation was cancelled.",
        cause="A reviewer or operator requested cancellation before the run reached a terminal success state.",
        fix="Start a new generation run after confirming the approved source snapshot and eval cases still apply.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=4,
        ui_copy="Draft generation was cancelled.",
    ),
    "TP_CANDIDATE_INVALID_TRANSITION": TrustPacketErrorSpec(
        code="TP_CANDIDATE_INVALID_TRANSITION",
        problem="Candidate state transition is not allowed.",
        cause="A candidate may only advance one step along "
        "DETECTED -> PENDING_GENERATION -> PENDING_PR -> OPENED.",
        fix="Reconcile from the candidate's current state; never skip or reverse states.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.DEVELOPER,
        cli_exit_code=2,
        ui_copy="Candidate could not change state.",
    ),
    "TP_CANDIDATE_NOT_GENERATABLE": TrustPacketErrorSpec(
        code="TP_CANDIDATE_NOT_GENERATABLE",
        problem="Candidate cannot be generated from its current state.",
        cause="Only DETECTED, DRIFT_DETECTED, or FAILED (retry) candidates can be "
        "promoted. The candidate is already in flight, already opened, or dismissed.",
        fix="Wait for the in-flight run to finish, or undismiss the candidate before "
        "requesting generation.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.REVIEWER,
        cli_exit_code=2,
        ui_copy="This candidate can't be generated from its current state.",
    ),
    "TP_CANDIDATE_SPEC_ONLY": TrustPacketErrorSpec(
        code="TP_CANDIDATE_SPEC_ONLY",
        problem="This catalog skill is spec-only and cannot be generated.",
        cause="The slug maps to an action skill or a structure the generation "
        "pipeline does not support yet. Spec-only skills are reviewable packets, "
        "never server-generated or auto-PR'd (DR2/DR7).",
        fix="Review the spec preview in /app/skills. Generation will become "
        "available once the skill's artifact structure is supported.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.REVIEWER,
        cli_exit_code=2,
        ui_copy="This skill is spec-only and can't be generated yet.",
    ),
    "TP_CANDIDATE_EVIDENCE_UNRESOLVED": TrustPacketErrorSpec(
        code="TP_CANDIDATE_EVIDENCE_UNRESOLVED",
        problem="The candidate's source evidence could not be re-resolved server-side.",
        cause="The candidate has no resolvable channel, its stored payload is "
        "malformed, or the indexed Slack evidence is archived, revoked, or gone.",
        fix="Confirm the source channel and indexed evidence still exist, then "
        "retry; if the evidence is permanently gone, dismiss the candidate.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy="This candidate's source evidence could not be re-resolved.",
    ),
    "TP_GENERATION_DEADLINE_EXCEEDED": TrustPacketErrorSpec(
        code="TP_GENERATION_DEADLINE_EXCEEDED",
        problem="Draft trust-packet generation exceeded its internal deadline.",
        cause="The worker did not finish within the run budget enforced by the task body.",
        fix="Inspect checkpoints, keep the source snapshot unchanged, and retry generation.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy="Draft generation timed out before completion.",
    ),
    "TP_GENERATION_ARTIFACT_INVALID": TrustPacketErrorSpec(
        code="TP_GENERATION_ARTIFACT_INVALID",
        problem="Generated draft artifacts failed trust-packet validation.",
        cause="The artifact writer produced files that do not satisfy the canonical trust_packet.v1 contract.",
        fix="Fix the generation input or artifact writer and rerun validation before publishing.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.DEVELOPER,
        cli_exit_code=2,
        ui_copy="Generated review artifacts failed validation.",
    ),
    "TP_LLM_OUTPUT_INVALID": TrustPacketErrorSpec(
        code="TP_LLM_OUTPUT_INVALID",
        problem="LLM output did not parse as the expected strict JSON object.",
        cause="The model returned missing, malformed, or schema-incompatible JSON.",
        fix="Retry with the same approved snapshot or tighten the generation prompt and schema.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.DEVELOPER,
        cli_exit_code=5,
        ui_copy="Model output could not be safely parsed.",
    ),
    "TP_DRAFT_SKILL_INSTALL_BLOCKED": TrustPacketErrorSpec(
        code="TP_DRAFT_SKILL_INSTALL_BLOCKED",
        problem="Draft generation attempted to create an installable skill or sandbox push.",
        cause="Draft review artifacts were coupled to reviewed Skill import or sandbox deployment code.",
        fix="Keep draft generation on filesystem review artifacts only and use the explicit reviewed/imported path in a later phase.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.DEVELOPER,
        cli_exit_code=2,
        ui_copy="Draft generation cannot install or push skills.",
    ),
    "TP_PROMPT_INJECTION_BLOCKED": TrustPacketErrorSpec(
        code="TP_PROMPT_INJECTION_BLOCKED",
        problem="Approved evidence contained prompt-injection text that cannot influence runtime instructions.",
        cause="A source snippet tried to alter generator behavior, add tools, bypass review, or leak secrets.",
        fix="Block or redact the unsafe evidence and ask Swish to approve a safe source excerpt.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=2,
        ui_copy="Unsafe source instructions were blocked.",
    ),
    "TP_PILOT_OUTCOME_INVALID": TrustPacketErrorSpec(
        code="TP_PILOT_OUTCOME_INVALID",
        problem="Pilot outcome evidence is incomplete or inconsistent.",
        cause="Reviewer decision, merge state, exact-head validation, blocker state, or Swish runtime result do not form a coherent pilot record.",
        fix="Record the GitHub reviewer decision, merge state, exact-head check result, blocker state, and Swish-owned runtime test result before closing the pilot.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=2,
        ui_copy="Pilot outcome evidence is incomplete.",
    ),
    "TP_REVIEWED_IMPORT_BLOCKED": TrustPacketErrorSpec(
        code="TP_REVIEWED_IMPORT_BLOCKED",
        problem="The trust packet is not eligible for reviewed import.",
        cause="A merged PR, matching exact-head validation, clear blocker state, and Swish-owned runtime test result are required before import eligibility is recorded.",
        fix="Resolve the missing pilot evidence or keep the Skill Folder review-only.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.REVIEWER,
        cli_exit_code=2,
        ui_copy="Reviewed import is blocked by pilot evidence.",
    ),
    "TP_GITHUB_PUBLISH_LOCKED": TrustPacketErrorSpec(
        code="TP_GITHUB_PUBLISH_LOCKED",
        problem="A trust-packet publication is already updating this bundle.",
        cause="Another worker holds the per-bundle GitHub publish lock.",
        fix="Retry after the active publisher releases the bundle lock.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy="GitHub publishing is already running for this source bundle.",
    ),
    "TP_GITHUB_STALE_HEAD": TrustPacketErrorSpec(
        code="TP_GITHUB_STALE_HEAD",
        problem="The GitHub PR head changed before this run could update it.",
        cause="The expected head SHA no longer matches the current PR head SHA.",
        fix="Refresh the PR state and start a new publish run from the current head.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=9,
        ui_copy="This publish run is stale and did not overwrite the PR.",
    ),
    "TP_GITHUB_UNSAFE_PR_URL": TrustPacketErrorSpec(
        code="TP_GITHUB_UNSAFE_PR_URL",
        problem="The PR URL is not a known safe GitHub pull request URL.",
        cause="The URL is missing, malformed, not HTTPS, not GitHub, or points outside the approved repo.",
        fix="Use the approved GitHub target repo and refresh the PR URL from GitHub.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=2,
        ui_copy="The PR URL is unsafe or unknown.",
    ),
    "TP_GITHUB_PERMISSION_DENIED": TrustPacketErrorSpec(
        code="TP_GITHUB_PERMISSION_DENIED",
        problem="GitHub denied access to the target repository or PR.",
        cause="The GitHub token or app installation does not have the required permissions.",
        fix="Restore GitHub repository permissions and retry publishing.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy="GitHub permission denied.",
    ),
    "TP_GITHUB_APP_UNINSTALLED": TrustPacketErrorSpec(
        code="TP_GITHUB_APP_UNINSTALLED",
        problem="The GitHub app installation is unavailable.",
        cause="The customer uninstalled the GitHub app or revoked its installation.",
        fix="Reinstall or reauthorize the GitHub app for the approved target repository.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.SWISH,
        cli_exit_code=5,
        ui_copy="GitHub app access is unavailable.",
    ),
    "TP_GITHUB_ACTIONS_DISABLED": TrustPacketErrorSpec(
        code="TP_GITHUB_ACTIONS_DISABLED",
        problem="GitHub Actions are disabled for the target repository.",
        cause="The repository cannot run the exact-head validation workflow.",
        fix="Enable GitHub Actions for the repository before marking the PR ready.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.SWISH,
        cli_exit_code=5,
        ui_copy="GitHub Actions are disabled.",
    ),
    "TP_GITHUB_RATE_LIMITED": TrustPacketErrorSpec(
        code="TP_GITHUB_RATE_LIMITED",
        problem="GitHub rate limited the publish request.",
        cause="The GitHub API quota for the token or installation was exhausted.",
        fix="Retry after the GitHub rate limit reset time.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy="GitHub rate limit reached.",
    ),
    "TP_GITHUB_PR_CLOSED": TrustPacketErrorSpec(
        code="TP_GITHUB_PR_CLOSED",
        problem="The matching trust-packet PR is closed.",
        cause="A reviewer closed the PR before this publish run completed.",
        fix="Create a new run after confirming whether the closed PR should remain closed.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.REVIEWER,
        cli_exit_code=9,
        ui_copy="The GitHub PR is closed.",
    ),
    "TP_GITHUB_PR_MERGED": TrustPacketErrorSpec(
        code="TP_GITHUB_PR_MERGED",
        problem="The matching trust-packet PR is already merged.",
        cause="The branch has completed review and should not be overwritten by a draft run.",
        fix="Start a new source-bundle run if Swish needs another update.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.REVIEWER,
        cli_exit_code=9,
        ui_copy="The GitHub PR is already merged.",
    ),
    "TP_GITHUB_BRANCH_DELETED": TrustPacketErrorSpec(
        code="TP_GITHUB_BRANCH_DELETED",
        problem="The trust-packet branch no longer exists.",
        cause="The branch was deleted while the publisher expected to update it.",
        fix="Refresh GitHub state and create a new draft PR if the reviewer approves.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=9,
        ui_copy="The GitHub branch was deleted.",
    ),
    "TP_GITHUB_REPO_MOVED": TrustPacketErrorSpec(
        code="TP_GITHUB_REPO_MOVED",
        problem="The approved GitHub repository was renamed or transferred.",
        cause="The repository identity changed after the source bundle was approved.",
        fix="Ask Swish to approve the new repository target before publishing.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.SWISH,
        cli_exit_code=9,
        ui_copy="The GitHub repository changed and needs approval.",
    ),
    "TP_GITHUB_PR_INACCESSIBLE": TrustPacketErrorSpec(
        code="TP_GITHUB_PR_INACCESSIBLE",
        problem="The GitHub PR could not be accessed.",
        cause="The PR was deleted, hidden by permissions, or returned an unexpected not found response.",
        fix="Refresh GitHub state and verify the PR still exists in the approved repository.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy="The GitHub PR is inaccessible.",
    ),
    "TP_GITHUB_CHECK_STALE": TrustPacketErrorSpec(
        code="TP_GITHUB_CHECK_STALE",
        problem="GitHub validation check state is stale for the current PR head.",
        cause="The latest validation check does not match the current pull request head SHA.",
        fix="Wait for GitHub Actions to run on the current head or rerun checks.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy="GitHub validation is stale for the current PR head.",
    ),
    "TP_GITHUB_PUBLISH_NOT_CONFIGURED": TrustPacketErrorSpec(
        code="TP_GITHUB_PUBLISH_NOT_CONFIGURED",
        problem="Trust-packet GitHub publishing is not configured on this worker.",
        cause=(
            "GITHUB_APP_ID or GITHUB_APP_PRIVATE_KEY env var is unset on this "
            "worker, OR the env vars are set but no github_installs row exists "
            "yet (e.g. the Connect callback has not completed)."
        ),
        fix=(
            "Set GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY on BOTH the web "
            "process AND the PRIMARY Celery worker, then restart both before "
            "retrying. If the env vars are already set, confirm a row exists "
            "in the github_installs table (complete the Connect callback). "
            "See deployment/heroku/github-app-runbook.md."
        ),
        docs_url=GITHUB_APP_RUNBOOK_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy=(
            "Set GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY on both the web "
            "process and the trust-packet worker to publish the draft PR."
        ),
    ),
    "TP_GITHUB_APP_KEY_INVALID": TrustPacketErrorSpec(
        code="TP_GITHUB_APP_KEY_INVALID",
        problem="The GitHub App private key cannot be parsed.",
        cause=(
            "GITHUB_APP_PRIVATE_KEY env var is set but is not a valid RSA PEM string."
        ),
        fix=(
            "Re-set GITHUB_APP_PRIVATE_KEY with the exact .pem content keeping "
            'real newlines (use: heroku config:set GITHUB_APP_PRIVATE_KEY="$(cat app.pem)" '
            "-a <app>). Do NOT use \\\\n-escaped newlines — the app reads the value verbatim. "
            "Set on BOTH the web process AND the PRIMARY Celery worker, then restart both. See "
            "deployment/heroku/github-app-runbook.md."
        ),
        docs_url=GITHUB_APP_RUNBOOK_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy=(
            "The GitHub App key is invalid. Check GITHUB_APP_PRIVATE_KEY on "
            "both web and worker."
        ),
    ),
    "TP_GITHUB_INSTALL_WRONG_ORG": TrustPacketErrorSpec(
        code="TP_GITHUB_INSTALL_WRONG_ORG",
        problem="The GitHub App was installed under an unexpected account.",
        cause="The install completed on a different org/user than the one this tenant expects.",
        fix="Reinstall the App under the expected organization, then return to Connect.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=2,
        ui_copy="That install was on a different account. Reinstall under the expected organization.",
    ),
    "TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS": TrustPacketErrorSpec(
        code="TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS",
        problem="The installer lacked permission to approve the GitHub App.",
        cause="GitHub returned a pending/owner-approval state because the user is not an org admin.",
        fix="Ask a GitHub organization admin to approve the App installation, then retry Connect.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=2,
        ui_copy="A GitHub org admin must approve the App. Ask an admin to approve, then try again.",
    ),
    "TP_GITHUB_INSTALL_NO_REPOS_GRANTED": TrustPacketErrorSpec(
        code="TP_GITHUB_INSTALL_NO_REPOS_GRANTED",
        problem="The GitHub App install granted access to zero repositories.",
        cause="The install completed without selecting any repository for the App.",
        fix="Grant the App access to at least one repository in GitHub, then return to Connect.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=2,
        ui_copy="No repositories were granted. Pick at least one repo for the App and try again.",
    ),
    "TP_GITHUB_INSTALL_OAUTH_STATE_MISMATCH": TrustPacketErrorSpec(
        code="TP_GITHUB_INSTALL_OAUTH_STATE_MISMATCH",
        problem="The GitHub install callback state was missing, forged, expired, or replayed.",
        cause="The signed CSRF state did not verify (bad signature, past expiry, or a burned jti).",
        fix="Start the Connect flow again from Onyx so a fresh signed state is issued.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=2,
        ui_copy="That GitHub connection link was invalid or expired. Start Connect again.",
    ),
    "TP_PLAYGROUND_INPUT_INVALID": TrustPacketErrorSpec(
        code="TP_PLAYGROUND_INPUT_INVALID",
        problem="Playground input must be a single JSON object.",
        cause="The reviewer submitted a body that is not a JSON object (e.g. an array, string, number, or null).",
        fix="Enter a single JSON object (curly-braced) for the candidate's test input and re-run.",
        docs_url=DOCS_URL,
        retryable=False,
        owner=TrustPacketErrorOwner.REVIEWER,
        cli_exit_code=2,
        ui_copy="Playground input must be a single JSON object.",
    ),
    "TP_PLAYGROUND_RUN_FAILED": TrustPacketErrorSpec(
        code="TP_PLAYGROUND_RUN_FAILED",
        problem="The playground run could not produce a grounded result.",
        cause="The model output failed strict JSON parsing or the read-only run service raised an internal trust-packet error.",
        fix="Retry the run; if the failure persists, narrow the test input or re-check the candidate's cited evidence.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.OPERATOR,
        cli_exit_code=5,
        ui_copy="The playground run could not produce a grounded result.",
    ),
    "TP_SCRIPT_SCAN_FAILED": TrustPacketErrorSpec(
        code="TP_SCRIPT_SCAN_FAILED",
        problem="A generated action script failed the static safety scan.",
        cause="The script used a capability outside the trusted action card, an unsafe construct, or a secret literal.",
        fix="Regenerate the script; the scan is deny-by-construction and cannot be overridden.",
        docs_url=DOCS_URL,
        retryable=True,
        owner=TrustPacketErrorOwner.DEVELOPER,
        cli_exit_code=5,
        ui_copy="Generated action script blocked by the safety scan.",
    ),
}


def get_error_spec(code: str) -> TrustPacketErrorSpec:
    return TRUST_PACKET_ERROR_CATALOG[code]


def onyx_error_for(code: str) -> OnyxError:
    spec = get_error_spec(code)
    return OnyxError(
        OnyxErrorCode.INVALID_INPUT,
        f"{spec.code}: {spec.problem}",
    )


def csrf_state_mismatch_error() -> OnyxError:
    """The OAUTH_STATE_MISMATCH path must surface CSRF_FAILURE (403), NOT
    INVALID_INPUT (D-09). Detail carries the trust-packet code for the UI."""
    spec = get_error_spec("TP_GITHUB_INSTALL_OAUTH_STATE_MISMATCH")
    return OnyxError(
        OnyxErrorCode.CSRF_FAILURE,
        f"{spec.code}: {spec.problem}",
    )
