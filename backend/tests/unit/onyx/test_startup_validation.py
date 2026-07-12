"""Tests for startup validation in no-vector-DB mode.

Verifies that DISABLE_VECTOR_DB raises RuntimeError when combined with
incompatible settings (MULTI_TENANT, ENABLE_CRAFT).
"""

from unittest.mock import patch

import pytest


class TestValidateNoVectorDbSettings:
    @patch("onyx.main.DISABLE_VECTOR_DB", False)
    def test_no_error_when_vector_db_enabled(self) -> None:
        from onyx.main import validate_no_vector_db_settings

        validate_no_vector_db_settings()

    @patch("onyx.main.DISABLE_VECTOR_DB", True)
    @patch("onyx.main.MULTI_TENANT", False)
    @patch("onyx.server.features.build.configs.ENABLE_CRAFT", False)
    def test_no_error_when_no_conflicts(self) -> None:
        from onyx.main import validate_no_vector_db_settings

        validate_no_vector_db_settings()

    @patch("onyx.main.DISABLE_VECTOR_DB", True)
    @patch("onyx.main.MULTI_TENANT", True)
    def test_raises_on_multi_tenant(self) -> None:
        from onyx.main import validate_no_vector_db_settings

        with pytest.raises(RuntimeError, match="MULTI_TENANT"):
            validate_no_vector_db_settings()

    @patch("onyx.main.DISABLE_VECTOR_DB", True)
    @patch("onyx.main.MULTI_TENANT", False)
    @patch("onyx.server.features.build.configs.ENABLE_CRAFT", True)
    def test_raises_on_enable_craft(self) -> None:
        from onyx.main import validate_no_vector_db_settings

        with pytest.raises(RuntimeError, match="ENABLE_CRAFT"):
            validate_no_vector_db_settings()

    @patch("onyx.main.DISABLE_VECTOR_DB", True)
    @patch("onyx.main.MULTI_TENANT", True)
    @patch("onyx.server.features.build.configs.ENABLE_CRAFT", True)
    def test_multi_tenant_checked_before_craft(self) -> None:
        """MULTI_TENANT is checked first, so it should be the error raised."""
        from onyx.main import validate_no_vector_db_settings

        with pytest.raises(RuntimeError, match="MULTI_TENANT"):
            validate_no_vector_db_settings()


class TestValidateStartupSettings:
    def test_runs_full_production_guardrail_first(self) -> None:
        from unittest.mock import Mock
        from unittest.mock import patch

        from onyx.main import validate_startup_settings

        calls: list[str] = []

        def mark(name: str) -> Mock:
            mock = Mock()
            mock.side_effect = lambda: calls.append(name)
            return mock

        with (
            patch(
                "onyx.main.validate_startup_production_readiness", mark("production")
            ),
            patch("onyx.main.validate_no_vector_db_settings", mark("no_vector")),
            patch("onyx.main.validate_cache_backend_settings", mark("cache")),
            patch("onyx.main.validate_registry", mark("registry")),
        ):
            validate_startup_settings()

        assert calls == ["production", "no_vector", "cache", "registry"]
