from __future__ import annotations

import importlib
import os
from collections.abc import Iterator
from types import ModuleType
from unittest.mock import patch

import pytest


def _reload_app_configs() -> ModuleType:
    import onyx.configs.app_configs as module

    return importlib.reload(module)


@pytest.fixture(autouse=True)
def restore_app_configs() -> Iterator[None]:
    yield
    _reload_app_configs()


def test_opensearch_managed_cluster_flags_default_to_enabled() -> None:
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("OPENSEARCH_CLUSTER_SETTINGS_ENABLED", None)
        os.environ.pop("OPENSEARCH_SEARCH_PIPELINES_ENABLED", None)

        module = _reload_app_configs()

    assert module.OPENSEARCH_CLUSTER_SETTINGS_ENABLED is True
    assert module.OPENSEARCH_SEARCH_PIPELINES_ENABLED is True


def test_opensearch_managed_cluster_flags_can_be_disabled() -> None:
    with patch.dict(
        os.environ,
        {
            "OPENSEARCH_CLUSTER_SETTINGS_ENABLED": "false",
            "OPENSEARCH_SEARCH_PIPELINES_ENABLED": "false",
        },
    ):
        module = _reload_app_configs()

    assert module.OPENSEARCH_CLUSTER_SETTINGS_ENABLED is False
    assert module.OPENSEARCH_SEARCH_PIPELINES_ENABLED is False
