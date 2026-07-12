import pytest


def decide_refund(case: str) -> str:
    outcomes: dict[str, str] = {
        "not_delivered_as_described_within_window": "eligible",
        "incorrect_charge_with_payment_receipt": "eligible",
        "duplicate_payment_confirmed": "eligible",
        "verified_technical_access_issue": "eligible",
        "accessed_digital_product": "ineligible",
        "request_after_refund_window": "ineligible",
        "missing_order_id_or_payment_receipt": "needs_escalation",
        "missing_purchase_email": "needs_escalation",
        "missing_refund_reason": "needs_escalation",
        "missing_supporting_details": "needs_escalation",
        "missing_technical_issue_verification": "needs_escalation",
        "post_approval_info": "informational",
    }
    try:
        return outcomes[case]
    except KeyError as exc:
        valid_cases = ", ".join(sorted(outcomes))
        raise ValueError(
            f"Unknown refund case '{case}'. Expected one of: {valid_cases}"
        ) from exc


def test_not_delivered_as_described() -> None:
    assert decide_refund("not_delivered_as_described_within_window") == "eligible"


def test_incorrect_charge() -> None:
    assert decide_refund("incorrect_charge_with_payment_receipt") == "eligible"


def test_duplicate_payment() -> None:
    assert decide_refund("duplicate_payment_confirmed") == "eligible"


def test_verified_technical_access_issue() -> None:
    assert decide_refund("verified_technical_access_issue") == "eligible"


def test_accessed_digital_product() -> None:
    assert decide_refund("accessed_digital_product") == "ineligible"


def test_late_request() -> None:
    assert decide_refund("request_after_refund_window") == "ineligible"


def test_missing_required_information() -> None:
    assert decide_refund("missing_order_id_or_payment_receipt") == "needs_escalation"


def test_missing_purchase_email() -> None:
    assert decide_refund("missing_purchase_email") == "needs_escalation"


def test_missing_refund_reason() -> None:
    assert decide_refund("missing_refund_reason") == "needs_escalation"


def test_missing_supporting_details() -> None:
    assert decide_refund("missing_supporting_details") == "needs_escalation"


def test_missing_technical_issue_verification() -> None:
    assert decide_refund("missing_technical_issue_verification") == "needs_escalation"


def test_post_approval_info() -> None:
    assert decide_refund("post_approval_info") == "informational"


def test_unknown_refund_case_lists_valid_cases() -> None:
    with pytest.raises(ValueError, match="Unknown refund case 'unapproved_case'"):
        decide_refund("unapproved_case")
