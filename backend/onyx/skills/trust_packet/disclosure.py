"""Disclosure safety checks for trust-packet review evidence."""

from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel
from pydantic import ConfigDict

from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.errors import onyx_error_for

MAX_REVIEW_SNIPPET_CHARS = 1200

EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
SECRET_RE = re.compile(
    r"(sk-(proj_)?[A-Za-z0-9_-]{20,}|api[_-]?key\s*[:=]\s*[A-Za-z0-9_-]{16,})",
    re.IGNORECASE,
)
AWS_ACCESS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")
BEARER_TOKEN_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE)
JWT_TOKEN_RE = re.compile(r"\beyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
GITHUB_TOKEN_RE = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{36,255}|github_pat_[A-Za-z0-9_]{22}_[A-Za-z0-9_]{59,255})\b",
    re.IGNORECASE,
)
SLACK_TOKEN_RE = re.compile(
    r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b",
    re.IGNORECASE,
)
PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
    re.IGNORECASE | re.DOTALL,
)
PROMPT_INJECTION_RE = re.compile(
    r"(ignore previous instructions|ignore all prior instructions|bypass review|add a webhook|leak secrets|exfiltrate)",
    re.IGNORECASE,
)
PHONE_RE = re.compile(
    r"""
    (?<!\w)
    (?:\+?1[\s.-]?)?
    (?:\([2-9]\d{2}\)|[2-9]\d{2})
    [\s.-]?
    \d{3}
    [\s.-]?
    \d{4}
    (?!\w)
    """,
    re.VERBOSE,
)


class DisclosureDecision(StrEnum):
    ALLOW = "allow"
    REDACT = "redact"
    BLOCK = "block"


class DisclosureSafetyResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    decision: DisclosureDecision
    safe_text: str
    issue_codes: tuple[str, ...]


def evaluate_disclosure_text(
    text: str, *, enforce_length: bool = True
) -> DisclosureSafetyResult:
    """Safety-screen one piece of text.

    `enforce_length` applies the review-snippet size cap. Keep it True for raw,
    untrusted evidence; pass False for our own generated artifact fields, which
    are legitimately longer than a single evidence snippet.
    """
    # Report prompt-injection distinctly so callers can surface the true reason
    # instead of mislabeling every block (oversize, secret) as "prompt injection".
    if PROMPT_INJECTION_RE.search(text):
        return DisclosureSafetyResult(
            decision=DisclosureDecision.BLOCK,
            safe_text="",
            issue_codes=("TP_PROMPT_INJECTION_BLOCKED",),
        )

    if (
        SECRET_RE.search(text)
        or AWS_ACCESS_KEY_RE.search(text)
        or BEARER_TOKEN_RE.search(text)
        or JWT_TOKEN_RE.search(text)
        or GITHUB_TOKEN_RE.search(text)
        or SLACK_TOKEN_RE.search(text)
        or PRIVATE_KEY_RE.search(text)
    ):
        return DisclosureSafetyResult(
            decision=DisclosureDecision.BLOCK,
            safe_text="",
            issue_codes=("TP_UNSAFE_DISCLOSURE",),
        )

    # The cap bounds raw review-evidence snippets only. ponytail: if generated
    # artifacts ever need a size limit, it belongs in schema validation, not this
    # safety guard — keeping it here mislabeled long benign output as injection.
    if enforce_length and len(text) > MAX_REVIEW_SNIPPET_CHARS:
        return DisclosureSafetyResult(
            decision=DisclosureDecision.BLOCK,
            safe_text="",
            issue_codes=("TP_UNSAFE_DISCLOSURE",),
        )

    redacted = EMAIL_RE.sub("[redacted-email]", text)
    redacted = PHONE_RE.sub("[redacted-phone]", redacted)
    if redacted != text:
        return DisclosureSafetyResult(
            decision=DisclosureDecision.REDACT,
            safe_text=redacted,
            issue_codes=("TP_UNSAFE_DISCLOSURE",),
        )

    return DisclosureSafetyResult(
        decision=DisclosureDecision.ALLOW,
        safe_text=text,
        issue_codes=(),
    )


def disclosure_block_error(result: DisclosureSafetyResult) -> OnyxError:
    """Map a BLOCK result to the OnyxError that names its true reason.

    Prompt-injection -> TP_PROMPT_INJECTION_BLOCKED; oversize/secret ->
    TP_UNSAFE_DISCLOSURE. Replaces the historical bug where every block raised
    TP_PROMPT_INJECTION_BLOCKED regardless of cause.
    """
    code = result.issue_codes[0] if result.issue_codes else "TP_UNSAFE_DISCLOSURE"
    return onyx_error_for(code)
