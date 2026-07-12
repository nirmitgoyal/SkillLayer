"""Unit tests for the vertical Suggest-Skills catalog (T4)."""

from onyx.skills.trust_packet.catalog import BusinessType
from onyx.skills.trust_packet.catalog import CATALOG
from onyx.skills.trust_packet.catalog import catalog_entry_for_slug
from onyx.skills.trust_packet.catalog import catalog_for
from onyx.skills.trust_packet.catalog import CATALOG_VERSION
from onyx.skills.trust_packet.catalog import CatalogEntry
from onyx.skills.trust_packet.catalog import CatalogSkillKind
from onyx.skills.trust_packet.catalog import is_generatable
from onyx.skills.trust_packet.catalog import SUPPORTED_STRUCTURE_REFERENCE_SLUGS


def test_catalog_shape_is_valid() -> None:
    # Every BusinessType has an entry, and every value is a tuple of CatalogEntry.
    assert set(CATALOG) == set(BusinessType)
    for business_type, entries in CATALOG.items():
        assert isinstance(entries, tuple)
        assert entries, f"{business_type} catalog is empty"
        for entry in entries:
            assert isinstance(entry, CatalogEntry)
        # Slugs are unique within a vertical.
        slugs = [entry.slug for entry in entries]
        assert len(slugs) == len(set(slugs)), f"duplicate slug in {business_type}"
    assert isinstance(CATALOG_VERSION, str) and CATALOG_VERSION


def test_ecommerce_has_decision_and_action_skills() -> None:
    entries = CATALOG[BusinessType.ECOMMERCE]
    kinds = {entry.kind for entry in entries}
    assert CatalogSkillKind.DECISION in kinds
    assert CatalogSkillKind.ACTION in kinds


def test_eng_support_has_decision_and_action_skills() -> None:
    entries = CATALOG[BusinessType.ENG_SUPPORT]
    kinds = {entry.kind for entry in entries}
    assert CatalogSkillKind.DECISION in kinds
    assert CatalogSkillKind.ACTION in kinds


def test_eng_support_single_generatable_is_support_request_eligibility() -> None:
    # The eng/support vertical reuses the one supported structure
    # (refund_eligibility) for a single generatable flagship; every other decision
    # is spec preview / skeleton and actions are spec-only.
    generatable = [
        entry.slug
        for entry in CATALOG[BusinessType.ENG_SUPPORT]
        if is_generatable(entry)
    ]
    assert generatable == ["support_request_eligibility"]


def test_generatable_ecommerce_slugs() -> None:
    # One artifact structure is supported (refund_eligibility); the two slugs
    # that reuse it are generatable. refund_eligibility is the decision skill;
    # issue_refund additionally carries the executable Razorpay refund script.
    # Everything else is spec preview / skeleton.
    generatable = [
        entry.slug for entry in CATALOG[BusinessType.ECOMMERCE] if is_generatable(entry)
    ]
    assert generatable == ["refund_eligibility", "issue_refund"]


def test_action_skills_are_never_generatable() -> None:
    for entries in CATALOG.values():
        for entry in entries:
            if entry.kind is CatalogSkillKind.ACTION:
                assert not is_generatable(entry), f"{entry.slug} must be spec-only"


def test_unsupported_decision_structure_is_not_generatable() -> None:
    (entry,) = [
        e for e in CATALOG[BusinessType.ECOMMERCE] if e.slug == "return_window_check"
    ]
    assert entry.kind is CatalogSkillKind.DECISION
    assert not is_generatable(entry)


def test_catalog_for_unions_and_dedupes_by_slug() -> None:
    # cancellation_eligibility exists in BOTH e-commerce and saas -> appears once.
    selected = catalog_for((BusinessType.ECOMMERCE, BusinessType.SAAS))
    slugs = [entry.slug for entry in selected]
    assert slugs.count("cancellation_eligibility") == 1
    # First business type wins the slug; the e-commerce entry is kept.
    ecommerce_slugs = {entry.slug for entry in CATALOG[BusinessType.ECOMMERCE]}
    saas_only = [
        entry.slug
        for entry in CATALOG[BusinessType.SAAS]
        if entry.slug not in ecommerce_slugs
    ]
    for slug in saas_only:
        assert slug in slugs


def test_catalog_for_empty_selection_is_empty() -> None:
    assert catalog_for(()) == ()


def test_catalog_for_single_type_matches_catalog() -> None:
    assert catalog_for((BusinessType.FINTECH,)) == CATALOG[BusinessType.FINTECH]


def test_catalog_for_keeps_first_type_entry_on_slug_collision() -> None:
    # "first business type wins" is the documented tie-break. e-commerce and saas
    # both define cancellation_eligibility with different summaries, so pin which
    # entry survives — a reversed dedup loop would pass the count-only assertions.
    selected = catalog_for((BusinessType.ECOMMERCE, BusinessType.SAAS))
    kept = next(e for e in selected if e.slug == "cancellation_eligibility")
    ecommerce_entry = next(
        e
        for e in CATALOG[BusinessType.ECOMMERCE]
        if e.slug == "cancellation_eligibility"
    )
    assert kept == ecommerce_entry


def test_catalog_entry_for_slug_finds_known_slug() -> None:
    entry = catalog_entry_for_slug("refund_eligibility")
    assert entry is not None
    assert entry.slug == "refund_eligibility"
    assert is_generatable(entry)


def test_catalog_entry_for_slug_finds_action_slug() -> None:
    entry = catalog_entry_for_slug("execute_refund")
    assert entry is not None
    assert entry.kind is CatalogSkillKind.ACTION
    assert not is_generatable(entry)


def test_catalog_entry_for_slug_returns_none_for_legacy_slug() -> None:
    assert catalog_entry_for_slug("not_a_catalog_slug") is None


def test_is_generatable_kind_gate_blocks_supported_structure_action() -> None:
    # Isolate the DECISION gate from the structure gate: an action whose structure
    # IS supported must still be non-generatable (DR7 spec-only). A regression
    # dropping the kind check would otherwise slip through.
    supported = next(iter(SUPPORTED_STRUCTURE_REFERENCE_SLUGS))
    action_entry = CatalogEntry(
        slug="execute_refund",
        title="Execute refund",
        kind=CatalogSkillKind.ACTION,
        summary="Issue the refund.",
        structure_reference_slug=supported,
    )
    assert not is_generatable(action_entry)
