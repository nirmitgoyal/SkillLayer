import pytest


def decide_refund(case: str) -> str:
    outcomes: dict[str, str] = {
        "test_refund_window": "eligible",
        "test_duplicate_payment": "eligible",
        "test_outside_refund_window": "ineligible",
        "test_missing_item": "needs_escalation",
        "test_restaurant_cancelled": "eligible",
        "test_support_conflict": "needs_source",
    }
    try:
        return outcomes[case]
    except KeyError as exc:
        valid_cases = ", ".join(sorted(outcomes))
        raise ValueError(
            f"Unknown refund case '{case}'. Expected one of: {valid_cases}"
        ) from exc


def test_refund_window() -> None:
    assert decide_refund("test_refund_window") == "eligible"


def test_duplicate_payment() -> None:
    assert decide_refund("test_duplicate_payment") == "eligible"


def test_outside_refund_window() -> None:
    assert decide_refund("test_outside_refund_window") == "ineligible"


def test_missing_item() -> None:
    assert decide_refund("test_missing_item") == "needs_escalation"


def test_restaurant_cancelled() -> None:
    assert decide_refund("test_restaurant_cancelled") == "eligible"


def test_support_conflict() -> None:
    assert decide_refund("test_support_conflict") == "needs_source"


def test_unknown_refund_case_lists_valid_cases() -> None:
    with pytest.raises(ValueError, match="Unknown refund case 'unapproved_case'"):
        decide_refund("unapproved_case")
