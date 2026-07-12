import importlib
import os
from types import ModuleType
from unittest.mock import patch


def _reload_app_configs() -> ModuleType:
    """Reload the module so the env vars are re-read at import time."""
    import onyx.configs.app_configs as module

    return importlib.reload(module)


def _reload_sql_engine() -> ModuleType:
    """Reload sql_engine after app_configs so it picks up the freshly parsed
    constants. Required because sql_engine binds them at import time."""
    _reload_app_configs()
    import onyx.db.engine.sql_engine as module

    return importlib.reload(module)


def test_pool_timeout_defaults_to_ten_seconds() -> None:
    """Default must stay well under common 30s upstream request limits (e.g.
    Heroku's H12) so a saturated pool fails fast instead of hanging the request
    for the full SQLAlchemy default of 30s."""
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("POSTGRES_POOL_TIMEOUT", None)
        module = _reload_app_configs()
        assert module.POSTGRES_POOL_TIMEOUT == 10


def test_pool_timeout_respects_override() -> None:
    with patch.dict(os.environ, {"POSTGRES_POOL_TIMEOUT": "3"}):
        module = _reload_app_configs()
        assert module.POSTGRES_POOL_TIMEOUT == 3


def test_pool_timeout_falls_back_on_garbage() -> None:
    with patch.dict(os.environ, {"POSTGRES_POOL_TIMEOUT": "not-an-int"}):
        module = _reload_app_configs()
        assert module.POSTGRES_POOL_TIMEOUT == 10


def test_pool_timeout_wired_into_sync_engine() -> None:
    """The configured timeout must actually reach the QueuePool — otherwise the
    engine silently keeps SQLAlchemy's 30s default."""
    with patch.dict(os.environ, {"POSTGRES_POOL_TIMEOUT": "7"}):
        module = _reload_sql_engine()
        module.SqlEngine.init_engine(
            pool_size=2,
            max_overflow=2,
            use_iam=False,
            connection_string="postgresql+psycopg2://u:p@localhost:5432/db",
        )
        engine = module.SqlEngine.get_engine()
        # QueuePool stores the checkout timeout on `_timeout`.
        assert engine.pool._timeout == 7
