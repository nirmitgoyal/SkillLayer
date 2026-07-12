from onyx.configs.app_configs import TRUST_PACKET_DRIFT_JACCARD_THRESHOLD
from onyx.configs.app_configs import TRUST_PACKET_DRIFT_MAX_SKILLS
from onyx.configs.app_configs import TRUST_PACKET_DRIFT_MIN_INTERVAL_HOURS


def test_drift_threshold_default() -> None:
    assert TRUST_PACKET_DRIFT_JACCARD_THRESHOLD == 0.7


def test_drift_cadence_default_is_24h() -> None:
    assert TRUST_PACKET_DRIFT_MIN_INTERVAL_HOURS == 24


def test_drift_max_skills_is_positive() -> None:
    assert TRUST_PACKET_DRIFT_MAX_SKILLS > 0
