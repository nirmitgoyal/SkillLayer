from pathlib import Path

ENTRYPOINT = (
    Path(__file__).resolve().parents[5]
    / "backend"
    / "scripts"
    / "heroku_backend_entrypoint.sh"
)


def _start_fn_body() -> str:
    text = ENTRYPOINT.read_text()
    start = text.index("start_pgbouncer_if_enabled()")
    # function body ends at the next top-level "}" on its own line
    end = text.index("\n}", start)
    return text[start:end]


def test_pgbouncer_runs_foreground_not_daemonized():
    body = _start_fn_body()
    executable_lines = [
        line for line in body.splitlines() if not line.lstrip().startswith("#")
    ]
    assert not any("pgbouncer -d" in line for line in executable_lines), (
        "must not daemonize: -d detaches stdout + can't restart"
    )
    assert "pgbouncer /tmp/pgbouncer.ini" in body


def test_pgbouncer_has_restart_loop():
    body = _start_fn_body()
    assert "while true" in body
    # under `set -e` the loop must tolerate a non-zero pgbouncer exit
    assert "|| true" in body


def test_pgbouncer_keeps_readiness_probe():
    body = _start_fn_body()
    assert "pgbouncer_is_listening" in body
    assert "failed to become ready" in body
