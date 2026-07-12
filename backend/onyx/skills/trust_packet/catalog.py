"""Vertical "Suggest Skills" catalog (design 2026-06-20, Approach C).

WHAT-to-suggest is a deterministic per-vertical LOOKUP, not LLM mining: the
floor is `CATALOG[business_type]` LEFT JOIN the mined/grounded candidate rows by
slug. This module is the single source of truth for that catalog.

Design decisions encoded here:
- Catalog storage is a versioned Python module, not a DB table (v1; review step 1).
- A skill is generatable only when its artifact STRUCTURE is supported today.
  Per `authoring_schema.SUPPORTED_STRUCTURE_REFERENCE_SLUG` that is exactly
  `refund_eligibility` (one structure). Everything else renders as a spec
  preview / skeleton — never auto-PR, never server-generate (DR2, eng finding 4).
- Action skills are spec-only in v1: reviewable packets, never executable or
  generatable from `/app/skills` (DR7 / codex C5).

Consumers (later tasks): the post-parse fill filter (T5) drops slugs not in the
catalog; the read-time compose endpoint (T3) joins the catalog floor against
candidate rows; the business-type setter (T6) validates against `BusinessType`;
manual-generate (T11) rejects non-`is_generatable` slugs server-side.
"""

from collections.abc import Mapping
from enum import Enum
from types import MappingProxyType

from pydantic import BaseModel
from pydantic import ConfigDict

from onyx.skills.trust_packet.authoring_schema import default_structure_reference_slug
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_STRUCTURE_REFERENCE_SLUG

# Bump when an entry's semantics change so previously-filled rows can be flagged
# stale rather than silently re-attached (codex C7 / T15 stamps this onto fills).
CATALOG_VERSION = "2026-06-20-v1"

# The set of artifact structures the generation pipeline can actually build today.
# A frozenset (not the bare constant) so widening support later is a one-line edit
# and `is_generatable` keeps working unchanged.
SUPPORTED_STRUCTURE_REFERENCE_SLUGS: frozenset[str] = frozenset(
    {SUPPORTED_STRUCTURE_REFERENCE_SLUG}
)


class BusinessType(str, Enum):
    """Workspace vertical. Mirrored client-side in
    `web/src/lib/trustPacket/suggestionFloor.interfaces.ts`. v1 ships e-commerce;
    saas/fintech are catalog sketches that illustrate the vertical-keyed shape.
    eng_support is grounded against engineering + customer-support Slack evidence
    (incident/bug triage plus support eligibility/escalation)."""

    ECOMMERCE = "ecommerce"
    SAAS = "saas"
    FINTECH = "fintech"
    ENG_SUPPORT = "eng_support"


class CatalogSkillKind(str, Enum):
    """Decision skills can ground + generate; action skills are spec-only (DR7)."""

    DECISION = "decision"
    ACTION = "action"


class CatalogEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    slug: str
    title: str
    kind: CatalogSkillKind
    summary: str
    # The artifact structure this skill grounds against. Generatable only when
    # this is in SUPPORTED_STRUCTURE_REFERENCE_SLUGS (see `is_generatable`).
    structure_reference_slug: str


def is_generatable(entry: CatalogEntry) -> bool:
    """True only when this catalog entry can be generated today.

    Two gates, both required:
    - it is a DECISION skill (action skills are spec-only in v1 — DR7/C5), and
    - its structure is one the generation pipeline supports today (DR2).
    """
    return (
        entry.kind is CatalogSkillKind.DECISION
        and entry.structure_reference_slug in SUPPORTED_STRUCTURE_REFERENCE_SLUGS
    )


def _decision(
    slug: str,
    title: str,
    summary: str,
    *,
    structure_reference_slug: str | None = None,
) -> CatalogEntry:
    return CatalogEntry(
        slug=slug,
        title=title,
        kind=CatalogSkillKind.DECISION,
        summary=summary,
        structure_reference_slug=(
            structure_reference_slug or default_structure_reference_slug(slug)
        ),
    )


def _action(slug: str, title: str, summary: str) -> CatalogEntry:
    # Action structure_reference is never consulted (actions are never
    # generatable), but we keep the field populated for a uniform shape.
    return CatalogEntry(
        slug=slug,
        title=title,
        kind=CatalogSkillKind.ACTION,
        summary=summary,
        structure_reference_slug=default_structure_reference_slug(slug),
    )


# --- E-commerce / support: the v1 vertical (The Assignment validates this one) ---

_ECOMMERCE: tuple[CatalogEntry, ...] = (
    # refund_eligibility is the one structure supported today -> the only
    # generatable entry in v1 (everything else is spec preview / skeleton).
    _decision(
        "refund_eligibility",
        "Refund eligibility",
        "Is this refund request within policy?",
        structure_reference_slug=SUPPORTED_STRUCTURE_REFERENCE_SLUG,
    ),
    # issue_refund reuses the one supported structure (refund_eligibility) so it
    # is generatable, and its slug is pinned to the payments runtime in
    # authoring_lifecycle -> the OD-6 codegen bundles the executable Razorpay
    # refund script (scripts/refund.py) into the packet. It is the executable
    # counterpart of refund_eligibility (the decision skill): decide, then issue.
    _decision(
        "issue_refund",
        "Issue refund",
        "Issue the approved refund via the PSP (Razorpay test mode).",
        structure_reference_slug=SUPPORTED_STRUCTURE_REFERENCE_SLUG,
    ),
    _decision(
        "return_window_check",
        "Return window check",
        "Is the item still inside the return window?",
    ),
    _decision(
        "order_status_lookup",
        "Order status lookup",
        "Where is my order / what's its state?",
    ),
    _decision(
        "warranty_coverage",
        "Warranty coverage",
        "Is this issue covered under warranty?",
    ),
    _decision(
        "discount_approval",
        "Discount approval",
        "Can we grant this discount / price-match?",
    ),
    _decision(
        "cancellation_eligibility",
        "Cancellation eligibility",
        "Can this order or subscription be cancelled?",
    ),
    _decision(
        "escalation_routing",
        "Escalation routing",
        "Does this ticket need a human or specialist?",
    ),
    _decision(
        "chargeback_response",
        "Chargeback response",
        "How should we respond to this dispute?",
    ),
    _decision(
        "store_credit_eligibility",
        "Store credit eligibility",
        "Does the customer qualify for credit or a loyalty perk?",
    ),
    _action("execute_refund", "Execute refund", "Issue the refund via the PSP."),
    _action("issue_store_credit", "Issue store credit", "Grant store credit."),
    _action(
        "apply_discount_code", "Apply discount code", "Apply a discount or price-match."
    ),
    _action("cancel_order", "Cancel order", "Cancel the order or subscription."),
    _action(
        "initiate_return",
        "Initiate return",
        "Start a return and generate a return label.",
    ),
    _action("reship_order", "Reship order", "Reship a lost or damaged order."),
    _action(
        "escalate_ticket",
        "Escalate ticket",
        "Create a human/specialist escalation (e.g. Zendesk/Jira).",
    ),
)

# --- SaaS: sketch only (not validated in v1; illustrates the vertical shape) ---

_SAAS: tuple[CatalogEntry, ...] = (
    _decision(
        "cancellation_eligibility",
        "Cancellation eligibility",
        "Can this subscription be cancelled under the contract?",
    ),
    _decision(
        "refund_proration_check",
        "Refund proration check",
        "What proration applies to this mid-cycle refund?",
    ),
    _decision(
        "seat_change_approval",
        "Seat change approval",
        "Can this seat add/remove be approved?",
    ),
    _decision(
        "plan_downgrade_check",
        "Plan downgrade check",
        "Is this plan downgrade allowed right now?",
    ),
    _decision(
        "access_reinstatement",
        "Access reinstatement",
        "Should suspended access be reinstated?",
    ),
    _decision(
        "trial_extension_approval",
        "Trial extension approval",
        "Can this trial extension be granted?",
    ),
    _decision(
        "sla_breach_check",
        "SLA breach check",
        "Has an SLA been breached for this account?",
    ),
    _action("cancel_subscription", "Cancel subscription", "Cancel the subscription."),
    _action(
        "apply_proration_credit",
        "Apply proration credit",
        "Apply a proration credit to the account.",
    ),
    _action("change_seats", "Change seats", "Add or remove seats."),
    _action("reset_access", "Reset access", "Restore suspended account access."),
    _action("extend_trial", "Extend trial", "Extend the trial period."),
)

# --- Fintech: sketch only (compliance-heavy; most actions route to escalation) ---

_FINTECH: tuple[CatalogEntry, ...] = (
    _decision(
        "kyc_status_check", "KYC status check", "What is this account's KYC status?"
    ),
    _decision(
        "transaction_dispute_eligibility",
        "Transaction dispute eligibility",
        "Is this transaction eligible for dispute?",
    ),
    _decision(
        "account_unlock_eligibility",
        "Account unlock eligibility",
        "Can this locked account be unlocked?",
    ),
    _decision(
        "fee_waiver_approval",
        "Fee waiver approval",
        "Can this fee be waived?",
    ),
    _decision(
        "aml_flag_review",
        "AML flag review",
        "How should this AML flag be handled?",
    ),
    _action(
        "issue_fee_reversal",
        "Issue fee reversal",
        "Reverse a fee on the account.",
    ),
    _action("unlock_account", "Unlock account", "Unlock the account."),
)


# --- Engineering & Support: grounded against this workspace's eng + support
# Slack evidence (incident/bug triage in #bugs/#all-trace/#p-performance-improvements,
# refund/eligibility + escalation in #customer_support). support_request_eligibility
# is the one structure supported today -> the single generatable entry; every other
# decision renders as spec preview / skeleton and actions are spec-only (DR2/DR7). ---

_ENG_SUPPORT: tuple[CatalogEntry, ...] = (
    # support_request_eligibility reuses the one supported structure
    # (refund_eligibility) -> the only generatable entry here, matching the
    # refund/eligibility-heavy support evidence this vertical grounds against.
    _decision(
        "support_request_eligibility",
        "Support request eligibility",
        "Is this customer support request actionable under policy?",
        structure_reference_slug=SUPPORTED_STRUCTURE_REFERENCE_SLUG,
    ),
    _decision(
        "bug_report_triage",
        "Bug report triage",
        "What severity/priority is this bug report and who should own it?",
    ),
    _decision(
        "integration_failure_triage",
        "Integration failure triage",
        "Which integration is failing and how urgent is it?",
    ),
    _decision(
        "incident_severity_assessment",
        "Incident severity assessment",
        "How severe is this incident, and does it warrant paging on-call?",
    ),
    _decision(
        "release_blocker_check",
        "Release blocker check",
        "Is this issue a release blocker?",
    ),
    _decision(
        "regression_ownership_routing",
        "Regression ownership routing",
        "Which team or owner should take this regression?",
    ),
    _decision(
        "performance_regression_check",
        "Performance regression check",
        "Is this a real performance regression worth acting on?",
    ),
    _decision(
        "duplicate_issue_check",
        "Duplicate issue check",
        "Is this report a duplicate of a known issue?",
    ),
    _decision(
        "support_escalation_routing",
        "Support escalation routing",
        "Does this ticket need a human or specialist?",
    ),
    _action(
        "create_linear_issue",
        "Create Linear issue",
        "Open a Linear issue from a Slack bug report.",
    ),
    _action(
        "page_on_call",
        "Page on-call",
        "Page the on-call engineer for an incident.",
    ),
    _action(
        "open_incident",
        "Open incident",
        "Open an incident record or channel.",
    ),
    _action(
        "assign_issue_owner",
        "Assign issue owner",
        "Assign an owner or team to the issue.",
    ),
    _action(
        "escalate_support_ticket",
        "Escalate support ticket",
        "Create a human/specialist support escalation (e.g. Zendesk/Jira).",
    ),
)


_CATALOG: dict[BusinessType, tuple[CatalogEntry, ...]] = {
    BusinessType.ECOMMERCE: _ECOMMERCE,
    BusinessType.SAAS: _SAAS,
    BusinessType.FINTECH: _FINTECH,
    BusinessType.ENG_SUPPORT: _ENG_SUPPORT,
}

# Exposed read-only so no consumer (T3 compose, T6 setter) can mutate the single
# source of truth for the rest of the worker process (pre-merge adversarial review).
CATALOG: Mapping[BusinessType, tuple[CatalogEntry, ...]] = MappingProxyType(_CATALOG)


def catalog_entry_for_slug(slug: str) -> CatalogEntry | None:
    """The catalog entry for a slug across all verticals, or ``None`` when the
    slug is not in any catalog (a legacy/free-form mined slug).

    First match wins on a cross-vertical slug collision, mirroring
    ``catalog_for`` precedence. Used by manual-generate (T11) to reject
    action/non-generatable catalog slugs server-side regardless of which
    vertical the reviewer is browsing."""
    for entries in CATALOG.values():
        for entry in entries:
            if entry.slug == slug:
                return entry
    return None


def catalog_for(business_types: tuple[BusinessType, ...]) -> tuple[CatalogEntry, ...]:
    """Selection step: the union of the catalogs for the given types, deduped by
    slug, in stable order (first business type wins on a slug collision). An empty
    input yields an empty floor; the caller blocks the button when the type is
    unset (decision 6 / step 7)."""
    seen: set[str] = set()
    selected: list[CatalogEntry] = []
    for business_type in business_types:
        for entry in CATALOG.get(business_type, ()):
            if entry.slug in seen:
                continue
            seen.add(entry.slug)
            selected.append(entry)
    return tuple(selected)


__all__ = [
    "CATALOG",
    "CATALOG_VERSION",
    "BusinessType",
    "CatalogEntry",
    "CatalogSkillKind",
    "SUPPORTED_STRUCTURE_REFERENCE_SLUGS",
    "catalog_entry_for_slug",
    "catalog_for",
    "is_generatable",
]
