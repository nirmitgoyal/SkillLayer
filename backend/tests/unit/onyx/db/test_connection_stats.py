from onyx.db.connection_stats import ConnectionPressureResult
from onyx.db.connection_stats import evaluate_connection_pressure


def test_below_threshold_is_info() -> None:
    result = evaluate_connection_pressure(count=10, threshold=32)
    assert result == ConnectionPressureResult(
        count=10,
        threshold=32,
        is_warning=False,
        message="db_connection_pressure count=10 threshold=32",
    )


def test_at_threshold_is_not_warning() -> None:
    # Spec: WARNING only when count > threshold. Equal is still INFO.
    result = evaluate_connection_pressure(count=32, threshold=32)
    assert result.is_warning is False


def test_above_threshold_is_warning() -> None:
    result = evaluate_connection_pressure(count=33, threshold=32)
    assert result.is_warning is True
    assert result.message == "db_connection_pressure count=33 threshold=32"
