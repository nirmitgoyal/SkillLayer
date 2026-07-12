import importlib


def test_pgbouncer_config_defaults(monkeypatch):
    monkeypatch.delenv("PGBOUNCER_ENABLED", raising=False)
    monkeypatch.delenv("PGBOUNCER_HOST", raising=False)
    monkeypatch.delenv("PGBOUNCER_PORT", raising=False)

    import onyx.configs.app_configs as app_configs

    importlib.reload(app_configs)

    assert app_configs.PGBOUNCER_ENABLED is False
    assert app_configs.PGBOUNCER_HOST == "127.0.0.1"
    assert app_configs.PGBOUNCER_PORT == "6432"


def test_pgbouncer_enabled_parses_truthy(monkeypatch):
    monkeypatch.setenv("PGBOUNCER_ENABLED", "true")

    import onyx.configs.app_configs as app_configs

    importlib.reload(app_configs)

    assert app_configs.PGBOUNCER_ENABLED is True


def test_build_connection_string_swaps_host_when_pooler_enabled(monkeypatch):
    monkeypatch.setenv("PGBOUNCER_ENABLED", "true")
    monkeypatch.setenv("PGBOUNCER_HOST", "127.0.0.1")
    monkeypatch.setenv("PGBOUNCER_PORT", "6432")

    import onyx.configs.app_configs as app_configs
    import onyx.db.engine.sql_engine as sql_engine

    importlib.reload(app_configs)
    importlib.reload(sql_engine)

    pooled = sql_engine.build_connection_string(
        db_api="psycopg2",
        user="u",
        password="p",
        host="real-db.example.com",
        port="5432",
        db="onyx",
        use_pooler=True,
    )
    direct = sql_engine.build_connection_string(
        db_api="psycopg2",
        user="u",
        password="p",
        host="real-db.example.com",
        port="5432",
        db="onyx",
        use_pooler=False,
    )

    assert "127.0.0.1:6432" in pooled
    assert "real-db.example.com" not in pooled
    assert "real-db.example.com:5432" in direct


def test_pooled_sync_conn_str_disables_ssl_and_drops_options(monkeypatch):
    """The client→PgBouncer localhost hop is plaintext (auth_type=md5, no TLS)
    and txn-pooled, so an inherited sslmode=require crashes web boot with
    "server does not support SSL, but SSL was required", and per-connection
    libpq `options` (search_path) can't be honored. Both must be stripped when
    routing through the pooler."""
    monkeypatch.setenv("PGBOUNCER_ENABLED", "true")
    monkeypatch.setenv(
        "POSTGRES_URL_QUERY", "sslmode=require&options=-csearch_path%3Dpublic%2Cpg_temp"
    )

    import onyx.configs.app_configs as app_configs
    import onyx.db.engine.sql_engine as sql_engine

    importlib.reload(app_configs)
    importlib.reload(sql_engine)

    pooled = sql_engine.build_connection_string(
        db_api="psycopg2",
        user="u",
        password="p",
        host="real-db.example.com",
        port="5432",
        db="onyx",
        use_pooler=True,
    )

    assert "sslmode=require" not in pooled
    assert "sslmode=disable" in pooled
    assert "options=" not in pooled


def test_pooled_async_conn_str_disables_ssl(monkeypatch):
    monkeypatch.setenv("PGBOUNCER_ENABLED", "true")
    monkeypatch.setenv(
        "POSTGRES_URL_QUERY", "sslmode=require&options=-csearch_path%3Dpublic%2Cpg_temp"
    )

    import onyx.configs.app_configs as app_configs
    import onyx.db.engine.sql_engine as sql_engine

    importlib.reload(app_configs)
    importlib.reload(sql_engine)

    pooled = sql_engine.build_connection_string(
        db_api="asyncpg",
        user="u",
        password="p",
        host="real-db.example.com",
        port="5432",
        db="onyx",
        use_pooler=True,
    )

    # asyncpg carries SSL intent as the `ssl` kwarg, not libpq sslmode.
    assert "ssl=require" not in pooled
    assert "ssl=disable" in pooled
    assert "options=" not in pooled


def test_direct_conn_str_keeps_ssl_require_and_options(monkeypatch):
    """Direct (non-pooler) engines must keep upstream SSL + search_path: only
    the localhost bouncer hop strips them."""
    monkeypatch.setenv("PGBOUNCER_ENABLED", "true")
    monkeypatch.setenv(
        "POSTGRES_URL_QUERY", "sslmode=require&options=-csearch_path%3Dpublic%2Cpg_temp"
    )

    import onyx.configs.app_configs as app_configs
    import onyx.db.engine.sql_engine as sql_engine

    importlib.reload(app_configs)
    importlib.reload(sql_engine)

    direct = sql_engine.build_connection_string(
        db_api="psycopg2",
        user="u",
        password="p",
        host="real-db.example.com",
        port="5432",
        db="onyx",
        use_pooler=False,
    )

    assert "sslmode=require" in direct
    assert "options=" in direct


def test_build_connection_string_direct_when_flag_off(monkeypatch):
    monkeypatch.setenv("PGBOUNCER_ENABLED", "false")

    import onyx.configs.app_configs as app_configs
    import onyx.db.engine.sql_engine as sql_engine

    importlib.reload(app_configs)
    importlib.reload(sql_engine)

    conn = sql_engine.build_connection_string(
        db_api="psycopg2",
        user="u",
        password="p",
        host="real-db.example.com",
        port="5432",
        db="onyx",
        use_pooler=True,  # requested, but flag off → ignored
    )
    assert "real-db.example.com:5432" in conn


def test_init_engine_builds_pooled_connection_string(monkeypatch):
    monkeypatch.setenv("PGBOUNCER_ENABLED", "true")

    import onyx.configs.app_configs as app_configs
    import onyx.db.engine.sql_engine as sql_engine

    importlib.reload(app_configs)
    importlib.reload(sql_engine)

    captured = {}

    def fake_create_engine(conn_str, **_kwargs):
        captured["conn_str"] = conn_str

        class _E:
            def dispose(self):
                pass

        return _E()

    monkeypatch.setattr(sql_engine, "create_engine", fake_create_engine)
    monkeypatch.setattr(
        sql_engine, "POSTGRES_HOST", "real-db.example.com", raising=False
    )

    sql_engine.SqlEngine.reset_engine()
    sql_engine.SqlEngine.init_engine(pool_size=2, max_overflow=2)

    assert "127.0.0.1:6432" in captured["conn_str"]
    assert "real-db.example.com" not in captured["conn_str"]
    sql_engine.SqlEngine.reset_engine()


def test_alembic_env_guard_engine_stays_direct():
    """The `release` dyno never starts the per-dyno PgBouncer, so every
    SqlEngine.init_engine call in alembic/env.py MUST pass use_pooler=False —
    otherwise `alembic upgrade` routes to 127.0.0.1:6432 and the release fails
    with "connection refused" when PGBOUNCER_ENABLED=true."""
    import ast
    from pathlib import Path

    env_path = Path(__file__).resolve().parents[5] / "backend" / "alembic" / "env.py"
    tree = ast.parse(env_path.read_text())

    init_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "init_engine"
    ]
    assert init_calls, "expected SqlEngine.init_engine calls in alembic/env.py"

    for call in init_calls:
        use_pooler_kwargs = [kw for kw in call.keywords if kw.arg == "use_pooler"]
        assert use_pooler_kwargs, (
            f"init_engine at line {call.lineno} in alembic/env.py must pass "
            "use_pooler=False (release dyno has no PgBouncer)"
        )
        kw_value = use_pooler_kwargs[0].value
        assert isinstance(kw_value, ast.Constant) and kw_value.value is False, (
            f"init_engine at line {call.lineno} must set use_pooler=False"
        )


def test_get_session_with_tenant_accepts_use_pooler_arg():
    import inspect

    import onyx.db.engine.sql_engine as sql_engine

    sig = inspect.signature(sql_engine.get_session_with_tenant)
    assert "use_pooler" in sig.parameters
    assert sig.parameters["use_pooler"].default is True


def test_cache_lock_acquires_direct_session(monkeypatch):
    import onyx.cache.postgres_backend as pgb

    calls = {}

    class _Ctx:
        def __enter__(self):
            class _S:
                def execute(self_inner, *_a, **_k):
                    class _R:
                        def scalar(self_r):
                            return True

                    return _R()

            return _S()

        def __exit__(self, *a):
            return False

    def fake_get_session_with_tenant(*, tenant_id=None, use_pooler=True):  # noqa: ARG001
        calls["use_pooler"] = use_pooler
        return _Ctx()

    monkeypatch.setattr(
        "onyx.db.engine.sql_engine.get_session_with_tenant",
        fake_get_session_with_tenant,
    )

    lock = pgb.PostgresCacheLock(lock_id=123, timeout=None, tenant_id="public")
    lock.acquire(blocking=False)

    assert calls["use_pooler"] is False
