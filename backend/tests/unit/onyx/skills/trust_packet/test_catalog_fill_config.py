"""Config knobs for catalog-fill mode window caps (T2 / codex C8 cap-relax)."""

from onyx.configs.app_configs import (
    TRUST_PACKET_DETECTION_CATALOG_MAX_WINDOWS_PER_CHANNEL,
)
from onyx.configs.app_configs import TRUST_PACKET_DETECTION_CATALOG_WINDOW_DOCS
from onyx.configs.app_configs import TRUST_PACKET_DETECTION_MAX_WINDOWS_PER_CHANNEL
from onyx.configs.app_configs import TRUST_PACKET_DETECTION_WINDOW_DOCS


def test_catalog_window_caps_relaxed_beyond_open_ended_defaults() -> None:
    # Catalog selection is deterministic, so the sweep must not cap out known
    # catalog evidence (C8). The catalog-mode caps are >= the open-ended defaults.
    assert (
        TRUST_PACKET_DETECTION_CATALOG_WINDOW_DOCS >= TRUST_PACKET_DETECTION_WINDOW_DOCS
    )
    assert (
        TRUST_PACKET_DETECTION_CATALOG_MAX_WINDOWS_PER_CHANNEL
        >= TRUST_PACKET_DETECTION_MAX_WINDOWS_PER_CHANNEL
    )


def test_catalog_window_caps_are_positive() -> None:
    assert TRUST_PACKET_DETECTION_CATALOG_WINDOW_DOCS > 0
    assert TRUST_PACKET_DETECTION_CATALOG_MAX_WINDOWS_PER_CHANNEL > 0
