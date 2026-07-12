import importlib.util
from pathlib import Path

import pytest

RENDER_SCRIPT = (
    Path(__file__).resolve().parents[5]
    / "backend"
    / "deployment"
    / "pgbouncer"
    / "render_pgbouncer_config.py"
)


@pytest.fixture
def render_module(monkeypatch, tmp_path):
    """Load the (pure-stdlib) render script by file path and redirect its output
    paths to tmp. File-path load avoids depending on `deployment` being an
    importable package."""
    spec = importlib.util.spec_from_file_location(
        "render_pgbouncer_config_under_test", RENDER_SCRIPT
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "OUT_INI", tmp_path / "pgbouncer.ini")
    monkeypatch.setattr(mod, "OUT_AUTH", tmp_path / "userlist.txt")
    return mod


def _render(mod, monkeypatch, **env):
    monkeypatch.setenv(
        "DATABASE_URL", "postgres://dbuser:secretpw@real-db.example.com:5432/onyx"
    )
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    assert mod.main() == 0
    return mod.OUT_INI.read_text(), mod.OUT_AUTH.read_text()


def test_render_includes_pooler_health_and_sizing_knobs(render_module, monkeypatch):
    ini, _ = _render(render_module, monkeypatch)
    assert "server_check_query = select 1" in ini
    assert "server_check_delay = 10" in ini  # default
    assert "query_wait_timeout = 10" in ini  # default
    assert "reserve_pool_size = 0" in ini
    assert "default_pool_size = 2" in ini  # default
    # logfile stays empty: pgbouncer runs foreground -> stderr -> heroku logs
    assert "logfile =\n" in ini or "logfile = \n" in ini


def test_render_admin_user_from_database_url(render_module, monkeypatch):
    ini, _ = _render(render_module, monkeypatch)
    assert "admin_users = dbuser" in ini


def test_render_knobs_are_env_overridable(render_module, monkeypatch):
    ini, _ = _render(
        render_module,
        monkeypatch,
        PGBOUNCER_SERVER_CHECK_DELAY="0",
        PGBOUNCER_QUERY_WAIT_TIMEOUT="15",
        PGBOUNCER_DEFAULT_POOL_SIZE="3",
    )
    assert "server_check_delay = 0" in ini
    assert "query_wait_timeout = 15" in ini
    assert "default_pool_size = 3" in ini


def test_render_userlist_still_plaintext(render_module, monkeypatch):
    _, auth = _render(render_module, monkeypatch)
    assert auth == '"dbuser" "secretpw"\n'
